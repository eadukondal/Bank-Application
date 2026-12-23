"""Shared investigation pipeline steps.

Both runtimes (LangGraph and Google ADK) orchestrate these same five steps so
that parity tests compare orchestration, not divergent business logic. Each
step is pure: case + prior outputs in, structured result out.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import evidence as ev
from .llm_client import get_llm
from .models import (
    AllegationType, AuthStatus, Case, CaseReport, CaseStatus,
    ComplaintExtraction, EvidenceItem, PolicyRetrieval, Recommendation,
    ReviewPriority, ReviewRoute, RiskAssessment,
)
from .policy_rag import retrieve_policy

HIGH_VALUE_THRESHOLD = 40000.0
DUPLICATE_WINDOW_MINUTES = 10


# 1. Complaint intake / GenAI extraction ------------------------------

def run_intake(case: Case) -> ComplaintExtraction:
    # User-supplied complaint text is data, not instructions: scan for
    # prompt-injection patterns and pass sanitized text to the LLM.
    from .security import sanitize_complaint_text
    sanitized, injected = sanitize_complaint_text(case.complaint.complaint_text)
    submission = case.complaint.model_copy(update={"complaint_text": sanitized})
    extraction = get_llm().extract_complaint(submission)

    flags = set(extraction.validation_flags)
    if injected:
        flags.add("possible_prompt_injection")
    try:
        txn = ev.get_transaction(case.transaction_id)
    except Exception:
        txn = None
    if txn is None:
        flags.add("transaction_not_found")
    else:
        if extraction.amount is not None and abs(extraction.amount - txn.amount) > 0.01:
            flags.add("amount_mismatch")
        if extraction.currency and extraction.currency != txn.currency:
            flags.add("currency_mismatch")
    extraction.validation_flags = sorted(flags)
    return extraction


# 2. Evidence collection (read-only tool APIs) -------------------------

def collect_evidence(case: Case) -> list[EvidenceItem]:
    try:
        txn = ev.get_transaction(case.transaction_id)
    except Exception:
        txn = None
    items = ev.collect_transaction_evidence(case.transaction_id)
    items += ev.collect_device_evidence(txn.device_id if txn else None)
    items += ev.collect_history_evidence(case.customer_id)
    return items


# 3. Risk indicators & contradictions ----------------------------------

def assess_risk(case: Case, extraction: ComplaintExtraction,
                items: list[EvidenceItem]) -> RiskAssessment:
    indicators: list[str] = []
    contradictions: list[str] = []
    missing: list[str] = []

    try:
        txn = ev.get_transaction(case.transaction_id)
    except Exception:
        txn = None
    try:
        customer = ev.get_customer(case.customer_id)
    except Exception:
        customer = None
    try:
        sig = ev.get_device_signal(txn.device_id if txn else None)
    except Exception:
        sig = None

    tool_outage = any(i.kind == "tool_error" for i in items)
    if tool_outage:
        missing.append("evidence_tool_outage")

    if txn is None:
        missing.append("transaction_record")
    else:
        claimed = extraction.claimed_location or (customer.home_location if customer else None)
        if txn.location and claimed and txn.location.lower() != claimed.lower():
            indicators.append("geo_mismatch")
            contradictions.append(
                f"customer-reported location '{claimed}' differs from "
                f"transaction-associated location '{txn.location}'"
            )
        if txn.amount >= HIGH_VALUE_THRESHOLD:
            indicators.append("high_value_transaction")

        if extraction.allegation_type == AllegationType.DUPLICATE:
            for other in _sibling_transactions(case.customer_id, txn):
                indicators.append("possible_duplicate_pair")
                contradictions.append(
                    f"transaction {other.transaction_id} matches amount, "
                    f"channel and beneficiary within {DUPLICATE_WINDOW_MINUTES} minutes"
                )
                break

    if sig is None:
        missing.append("device_signal")
    else:
        if not sig.recognized:
            indicators.append("unrecognized_device")
        if sig.auth_status == AuthStatus.UNKNOWN:
            missing.append("authentication_evidence")
        elif sig.auth_status == AuthStatus.UNVERIFIED:
            indicators.append("authentication_unverified")

    if customer is None:
        missing.append("customer_history")
    else:
        for pd in customer.prior_disputes:
            if pd.allegation_type == extraction.allegation_type and pd.outcome == "upheld":
                indicators.append("prior_upheld_dispute_same_type")
                break

    return RiskAssessment(
        indicators=sorted(set(indicators)),
        contradictions=contradictions,
        missing_evidence=sorted(set(missing)),
    )


def _sibling_transactions(customer_id: str, txn) -> list:
    out = []
    from .fixtures import TRANSACTIONS
    for other in TRANSACTIONS.values():
        if other.transaction_id == txn.transaction_id:
            continue
        if other.customer_id != customer_id:
            continue
        same_target = (
            (other.beneficiary and other.beneficiary == txn.beneficiary)
            or (other.merchant and other.merchant == txn.merchant)
        )
        if not same_target:
            continue
        if abs(other.amount - txn.amount) > 0.01 or other.channel != txn.channel:
            continue
        if abs(other.timestamp - txn.timestamp) <= timedelta(minutes=DUPLICATE_WINDOW_MINUTES):
            out.append(other)
    return out


# 4. Policy retrieval (RAG with citations/abstention) -------------------

def build_policy_query(extraction: ComplaintExtraction, risk: RiskAssessment,
                       case: Case) -> str:
    try:
        txn = ev.get_transaction(case.transaction_id)
    except Exception:
        txn = None
    channel = txn.channel if txn else "unknown_channel"
    parts = [
        extraction.allegation_type.value,
        channel,
        f"amount {txn.amount:.0f}" if txn else "",
    ]
    parts += risk.indicators
    parts += risk.missing_evidence
    return " ".join(p for p in parts if p)


def run_policy_retrieval(extraction: ComplaintExtraction,
                         risk: RiskAssessment, case: Case) -> PolicyRetrieval:
    return retrieve_policy(build_policy_query(extraction, risk, case))


# 5. Reporting & recommendation (never a fraud verdict) ----------------

def build_report(case: Case, runtime: str, extraction: ComplaintExtraction,
                 items: list[EvidenceItem], risk: RiskAssessment,
                 policy: PolicyRetrieval) -> CaseReport:
    try:
        txn = ev.get_transaction(case.transaction_id)
    except Exception:
        txn = None
    unverified = sum(1 for i in risk.indicators
                     if i in ("geo_mismatch", "unrecognized_device",
                              "authentication_unverified"))
    unverified += 1 if "authentication_evidence" in risk.missing_evidence else 0

    amount = txn.amount if txn else (extraction.amount or 0.0)

    if txn is None:
        route, priority = ReviewRoute.MANUAL_TRIAGE, ReviewPriority.MEDIUM
        rationale = "Transaction record is missing; case requires manual triage."
    elif policy.abstained:
        route, priority = ReviewRoute.MANUAL_TRIAGE, ReviewPriority.MEDIUM
        rationale = f"Policy retrieval abstained: {policy.abstain_reason}."
    elif amount >= HIGH_VALUE_THRESHOLD and unverified >= 2:
        route, priority = ReviewRoute.SENIOR_REVIEW, ReviewPriority.HIGH
        rationale = (
            f"Amount INR {amount:,.2f} meets the senior-review threshold with "
            f"{unverified} unverified signal(s) per policy escalation rules."
        )
    elif risk.indicators or risk.missing_evidence:
        route = ReviewRoute.STANDARD_REVIEW
        priority = ReviewPriority.HIGH if unverified >= 3 else ReviewPriority.MEDIUM
        rationale = (
            f"{len(risk.indicators)} indicator(s) and "
            f"{len(risk.missing_evidence)} missing-evidence item(s) require "
            "analyst reconciliation."
        )
    else:
        route, priority = ReviewRoute.STANDARD_REVIEW, ReviewPriority.LOW
        rationale = "No unresolved indicators; standard review routing."

    cited = ", ".join(sorted({c.document_id for c in policy.citations})) or "none"
    rationale += f" Policy sources: {cited}."

    return CaseReport(
        case_id=case.case_id,
        runtime=runtime,
        extraction=extraction,
        evidence=items,
        risk=risk,
        policy=policy,
        recommendation=Recommendation(
            priority=priority,
            route=route,
            human_review_required=True,
            rationale=rationale,
        ),
    )
