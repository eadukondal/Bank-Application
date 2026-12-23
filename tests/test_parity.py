"""Parity: the same fixture run through LangGraph and ADK must produce the
same normalized recommendation and evidence."""
from app import service
from app.models import CaseReport


def _normalized(report: CaseReport) -> dict:
    d = report.model_dump(mode="json")
    for k in ("runtime", "generated_at", "case_id"):
        d.pop(k, None)
    return d


def test_reference_case_parity(reference_submission):
    lg_case = service.submit_complaint(
        reference_submission, runtime_name="langgraph", actor="t")
    adk_sub = reference_submission.model_copy(update={"case_id": "BFS-FRD-1002"})
    adk_case = service.submit_complaint(
        adk_sub, runtime_name="adk", actor="t")

    lg, adk = lg_case.report, adk_case.report
    assert lg.runtime == "langgraph"
    assert adk.runtime == "adk"
    assert _normalized(lg) == _normalized(adk)


def test_reference_case_expected_recommendation(reference_submission):
    case = service.submit_complaint(
        reference_submission, runtime_name="langgraph", actor="t")
    rec = case.report.recommendation
    # Rs.45,000 + unrecognized device + missing auth + geo mismatch
    assert rec.route.value == "senior_review"
    assert rec.priority.value == "high"
    assert rec.human_review_required is True
    assert "geo_mismatch" in case.report.risk.indicators
    assert "authentication_evidence" in case.report.risk.missing_evidence
    assert case.report.policy.citations  # cited, not abstained


def test_missing_transaction_case_parity(reference_submission):
    for rt in ("langgraph", "adk"):
        sub = reference_submission.model_copy(update={
            "case_id": f"BFS-FRD-9{ '0' if rt == 'langgraph' else '1'}99",
            "transaction_id": "TXN-DOES-NOT-EXIST",
        })
        case = service.submit_complaint(sub, runtime_name=rt, actor="t")
        assert case.report.recommendation.route.value == "manual_triage"
        assert "transaction_record" in case.report.risk.missing_evidence


def test_evidence_ids_present(reference_submission):
    case = service.submit_complaint(
        reference_submission, runtime_name="langgraph", actor="t")
    ids = {e.evidence_id for e in case.report.evidence}
    assert ids == {"EV-TXN-TXN-98765", "EV-DEV-DEV-X9F2", "EV-HIST-CUST-1024"}
