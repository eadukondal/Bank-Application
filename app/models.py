"""Domain models for the FinTrust dispute-investigation system.

All records are synthetic training data. The system never makes final fraud
decisions: it produces evidence-backed recommendations that always require a
human analyst disposition.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------

class AllegationType(str, Enum):
    UNAUTHORIZED = "unauthorized"
    DUPLICATE = "duplicate"
    SUSPICIOUS = "suspicious"


class CaseStatus(str, Enum):
    INTAKE = "intake"
    INVESTIGATING = "investigating"
    AWAITING_REVIEW = "awaiting_review"
    CLOSED = "closed"


class ReviewPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReviewRoute(str, Enum):
    """Routing recommendation - never an automatic disposition."""
    STANDARD_REVIEW = "standard_review"
    SENIOR_REVIEW = "senior_review"
    MANUAL_TRIAGE = "manual_triage"


class AuthStatus(str, Enum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    UNKNOWN = "unknown"


class DispositionDecision(str, Enum):
    APPROVE_ROUTE = "approve_route"
    REJECT_ROUTE = "reject_route"


# --------------------------------------------------------------------------
# Reference data (read-only evidence sources)
# --------------------------------------------------------------------------

class Transaction(BaseModel):
    transaction_id: str
    customer_id: str
    amount: float
    currency: str = "INR"
    channel: str                      # e.g. card_online, upi, wire
    merchant: Optional[str] = None
    beneficiary: Optional[str] = None
    timestamp: datetime
    status: str                       # posted, pending, reversed
    location: Optional[str] = None    # transaction-associated location
    device_id: Optional[str] = None


class DeviceSignal(BaseModel):
    device_id: Optional[str]
    recognized: bool
    auth_status: AuthStatus = AuthStatus.UNKNOWN
    login_events: list[str] = Field(default_factory=list)


class PriorDispute(BaseModel):
    case_id: str
    transaction_id: str
    allegation_type: AllegationType
    outcome: str                      # e.g. upheld, rejected, withdrawn
    closed_at: datetime


class CustomerProfile(BaseModel):
    customer_id: str
    name: str
    home_location: str
    prior_disputes: list[PriorDispute] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Intake / GenAI extraction
# --------------------------------------------------------------------------

class ComplaintSubmission(BaseModel):
    """Payload accepted by POST /complaints."""
    customer_id: str
    transaction_id: str
    complaint_text: str
    allegation_type: Optional[AllegationType] = None
    reported_location: Optional[str] = None
    case_id: Optional[str] = None     # optional client-supplied reference id


class ComplaintExtraction(BaseModel):
    """Constrained schema produced by the GenAI intake step."""
    allegation_type: AllegationType
    amount: Optional[float] = None
    currency: Optional[str] = None
    claimed_location: Optional[str] = None
    merchant_mentions: list[str] = Field(default_factory=list)
    facts: dict[str, Any] = Field(default_factory=dict)
    unknown_fields: list[str] = Field(default_factory=list)
    validation_flags: list[str] = Field(default_factory=list)
    summary: str = ""


# --------------------------------------------------------------------------
# Evidence, policy, risk, recommendation
# --------------------------------------------------------------------------

class EvidenceItem(BaseModel):
    evidence_id: str
    source: str                       # e.g. transaction_service
    kind: str                         # e.g. transaction, device, history
    content: dict[str, Any]
    refs: list[str] = Field(default_factory=list)


class PolicyCitation(BaseModel):
    document_id: str
    version: str
    section: str
    chunk_id: str
    excerpt: str
    score: float


class PolicyRetrieval(BaseModel):
    citations: list[PolicyCitation] = Field(default_factory=list)
    abstained: bool = False
    abstain_reason: Optional[str] = None


class RiskAssessment(BaseModel):
    indicators: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    priority: ReviewPriority
    route: ReviewRoute
    human_review_required: bool = True   # invariant: always True
    rationale: str


class CaseReport(BaseModel):
    case_id: str
    runtime: str                        # "langgraph" | "adk"
    extraction: ComplaintExtraction
    evidence: list[EvidenceItem]
    risk: RiskAssessment
    policy: PolicyRetrieval
    recommendation: Recommendation
    generated_at: datetime = Field(default_factory=utcnow)


class Disposition(BaseModel):
    analyst_id: str
    decision: DispositionDecision
    rationale: str
    final_route: ReviewRoute
    recorded_at: datetime = Field(default_factory=utcnow)


class DispositionRequest(BaseModel):
    """Payload accepted by POST /cases/{id}/review."""
    decision: DispositionDecision
    rationale: str
    final_route: Optional[ReviewRoute] = None   # defaults to recommended route


# --------------------------------------------------------------------------
# Case record + audit
# --------------------------------------------------------------------------

class Case(BaseModel):
    case_id: str
    customer_id: str
    transaction_id: str
    complaint: ComplaintSubmission
    status: CaseStatus = CaseStatus.INTAKE
    report: Optional[CaseReport] = None
    disposition: Optional[Disposition] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class AuditEvent(BaseModel):
    event_id: str
    case_id: str
    actor: str                          # system, runtime name, or user id
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=utcnow)
