"""Application service: complaint intake -> investigation -> human review."""
from __future__ import annotations

from typing import Optional

from . import settings
from .fixtures import next_case_id
from .models import (
    AuditEvent, Case, CaseStatus, ComplaintSubmission, Disposition,
    DispositionRequest,
)
from .runtime_interface import available_runtimes, get_runtime
from .store import audit_store, case_store


class NotFoundError(KeyError):
    pass


class ConflictError(RuntimeError):
    pass


def submit_complaint(
    submission: ComplaintSubmission,
    runtime_name: Optional[str] = None,
    actor: str = "customer",
) -> Case:
    """Create a case and run the investigation up to the review gate."""
    runtime_name = (runtime_name or settings.DEFAULT_RUNTIME).lower()
    runtime = get_runtime(runtime_name)

    case = Case(
        case_id=submission.case_id or next_case_id(),
        customer_id=submission.customer_id,
        transaction_id=submission.transaction_id,
        complaint=submission,
    )
    case_store.create(case)
    audit_store.append(case.case_id, actor, "CASE_CREATED",
                       {"transaction_id": case.transaction_id})

    case.status = CaseStatus.INVESTIGATING
    case_store.save(case)
    audit_store.append(case.case_id, f"runtime:{runtime.name}",
                       "INVESTIGATION_STARTED")

    try:
        report = runtime.investigate(case)
    except Exception as exc:
        audit_store.append(case.case_id, f"runtime:{runtime.name}",
                           "INVESTIGATION_FAILED", {"error": str(exc)})
        raise

    case.report = report
    case.status = CaseStatus.AWAITING_REVIEW
    case_store.save(case)
    audit_store.append(case.case_id, f"runtime:{runtime.name}",
                       "REPORT_GENERATED", {
                           "priority": report.recommendation.priority.value,
                           "route": report.recommendation.route.value,
                           "evidence_ids": [e.evidence_id for e in report.evidence],
                           "policy_docs": sorted(
                               {c.document_id for c in report.policy.citations}
                           ),
                           "policy_abstained": report.policy.abstained,
                       })
    audit_store.append(case.case_id, "system", "REVIEW_QUEUED")
    return case


def list_cases(status: Optional[CaseStatus] = None) -> list[Case]:
    return case_store.list(status)


def get_case(case_id: str) -> Case:
    case = case_store.get(case_id)
    if case is None:
        raise NotFoundError(case_id)
    return case


def get_audit(case_id: str) -> list[AuditEvent]:
    get_case(case_id)
    return audit_store.for_case(case_id)


def submit_review(case_id: str, analyst_id: str,
                  request: DispositionRequest) -> Case:
    """Record the analyst disposition - the only path that closes a case."""
    case = get_case(case_id)
    if case.status != CaseStatus.AWAITING_REVIEW:
        raise ConflictError(
            f"case {case_id} is {case.status.value}; only "
            f"{CaseStatus.AWAITING_REVIEW.value} cases can be reviewed"
        )
    if case.report is None:
        raise ConflictError(f"case {case_id} has no investigation report")

    final_route = request.final_route or case.report.recommendation.route
    disposition = Disposition(
        analyst_id=analyst_id,
        decision=request.decision,
        rationale=request.rationale,
        final_route=final_route,
    )
    case.disposition = disposition
    case.status = CaseStatus.CLOSED
    case_store.save(case)

    runtime = get_runtime(case.report.runtime)
    runtime.on_disposition(case, disposition)

    audit_store.append(case_id, analyst_id, "CASE_DISPOSITIONED", {
        "decision": disposition.decision.value,
        "final_route": disposition.final_route.value,
        "rationale": disposition.rationale,
    })
    return case


def runtimes() -> list[str]:
    return available_runtimes()
