"""FastAPI application: case management, reports, review and audit views."""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query

from .. import service
from ..models import (
    AuditEvent, Case, CaseReport, CaseStatus, ComplaintSubmission,
    DispositionRequest,
)
from .auth import Principal, get_principal, require_analyst

app = FastAPI(
    title="FinTrust Dispute Investigation API",
    version="0.1.0",
    description=(
        "AI-assisted fraud/dispute investigation. The system organizes "
        "evidence and recommends a review route; an authorized analyst "
        "always makes the disposition."
    ),
)


def _owned_or_404(case: Case, principal: Principal) -> Case:
    """Customers may only read their own cases; analysts see all."""
    if principal.role == "customer" and case.customer_id != principal.user_id:
        raise HTTPException(status_code=404, detail="case not found")
    return case


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "runtimes": service.runtimes()}


@app.post("/complaints", response_model=Case, status_code=201)
def submit_complaint(
    submission: ComplaintSubmission,
    runtime: Optional[str] = Query(
        default=None, description="langgraph | adk (default from env)"),
    principal: Principal = Depends(get_principal),
) -> Case:
    if (principal.role == "customer"
            and submission.customer_id != principal.user_id):
        raise HTTPException(
            status_code=403,
            detail="customers may only submit complaints for their own account")
    try:
        return service.submit_complaint(
            submission, runtime_name=runtime, actor=principal.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/cases", response_model=list[Case])
def list_cases(
    status: Optional[CaseStatus] = None,
    principal: Principal = Depends(get_principal),
) -> list[Case]:
    cases = service.list_cases(status)
    if principal.role == "customer":
        cases = [c for c in cases if c.customer_id == principal.user_id]
    return cases


@app.get("/cases/{case_id}", response_model=Case)
def get_case(case_id: str,
             principal: Principal = Depends(get_principal)) -> Case:
    try:
        return _owned_or_404(service.get_case(case_id), principal)
    except service.NotFoundError:
        raise HTTPException(status_code=404, detail=f"case {case_id} not found")


@app.get("/cases/{case_id}/report", response_model=CaseReport)
def get_report(case_id: str,
               principal: Principal = Depends(get_principal)) -> CaseReport:
    try:
        case = _owned_or_404(service.get_case(case_id), principal)
    except service.NotFoundError:
        raise HTTPException(status_code=404, detail=f"case {case_id} not found")
    if case.report is None:
        raise HTTPException(status_code=409, detail="report not yet generated")
    return case.report


@app.get("/cases/{case_id}/audit", response_model=list[AuditEvent])
def get_audit(case_id: str,
              principal: Principal = Depends(get_principal)) -> list[AuditEvent]:
    try:
        _owned_or_404(service.get_case(case_id), principal)
        return service.get_audit(case_id)
    except service.NotFoundError:
        raise HTTPException(status_code=404, detail=f"case {case_id} not found")


@app.post("/cases/{case_id}/review", response_model=Case)
def review_case(case_id: str,
                request: DispositionRequest,
                analyst: Principal = Depends(require_analyst)) -> Case:
    """Analyst-only gate: the sole path that dispositions a case."""
    try:
        return service.submit_review(case_id, analyst.user_id, request)
    except service.NotFoundError:
        raise HTTPException(status_code=404, detail=f"case {case_id} not found")
    except service.ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
