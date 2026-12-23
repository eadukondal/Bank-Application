import pytest
from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)

CUST = {"X-User-Id": "CUST-1024", "X-Role": "customer"}
ANALYST = {"X-User-Id": "AN-7", "X-Role": "analyst"}

PAYLOAD = {
    "case_id": "BFS-FRD-1001",
    "customer_id": "CUST-1024",
    "transaction_id": "TXN-98765",
    "complaint_text": "I did not authorize this ₹45,000 payment; I was in Bengaluru.",
    "reported_location": "Bengaluru",
}


@pytest.mark.parametrize("rt", ["langgraph", "adk"])
def test_full_review_flow(rt):
    r = client.post(f"/complaints?runtime={rt}", json=PAYLOAD, headers=CUST)
    assert r.status_code == 201, r.text
    case = r.json()
    assert case["status"] == "awaiting_review"
    assert case["report"]["recommendation"]["human_review_required"] is True

    r = client.get("/cases/BFS-FRD-1001/report", headers=CUST)
    assert r.status_code == 200
    assert r.json()["runtime"] == rt

    # customers cannot review
    r = client.post("/cases/BFS-FRD-1001/review",
                    json={"decision": "approve_route", "rationale": "ok"},
                    headers=CUST)
    assert r.status_code == 403

    r = client.post("/cases/BFS-FRD-1001/review",
                    json={"decision": "approve_route",
                          "rationale": "evidence supports escalation"},
                    headers=ANALYST)
    assert r.status_code == 200, r.text
    closed = r.json()
    assert closed["status"] == "closed"
    assert closed["disposition"]["analyst_id"] == "AN-7"
    assert closed["disposition"]["final_route"] == "senior_review"

    actions = [e["action"] for e in
               client.get("/cases/BFS-FRD-1001/audit", headers=ANALYST).json()]
    assert actions[0] == "CASE_CREATED"
    assert "REPORT_GENERATED" in actions
    assert "REVIEW_QUEUED" in actions
    assert actions[-1] == "CASE_DISPOSITIONED"

    # no double disposition
    r = client.post("/cases/BFS-FRD-1001/review",
                    json={"decision": "approve_route", "rationale": "again"},
                    headers=ANALYST)
    assert r.status_code == 409


def test_missing_auth_header():
    assert client.get("/cases").status_code == 401


def test_case_not_found():
    assert client.get("/cases/NOPE", headers=CUST).status_code == 404


def test_review_reject_with_route_override():
    client.post("/complaints", json=PAYLOAD, headers=CUST)
    r = client.post("/cases/BFS-FRD-1001/review",
                    json={"decision": "reject_route",
                          "rationale": "needs more evidence first",
                          "final_route": "manual_triage"},
                    headers=ANALYST)
    assert r.status_code == 200
    assert r.json()["disposition"]["final_route"] == "manual_triage"


def test_duplicate_payment_scenario():
    payload = {
        "customer_id": "CUST-2048",
        "transaction_id": "TXN-45001",
        "complaint_text": "I was charged twice by City Utilities, two debits of Rs. 8,200.",
        "allegation_type": "duplicate",
        "reported_location": "Chennai",
    }
    r = client.post("/complaints?runtime=langgraph", json=payload,
                    headers={"X-User-Id": "CUST-2048", "X-Role": "customer"})
    assert r.status_code == 201, r.text
    report = r.json()["report"]
    assert report["extraction"]["allegation_type"] == "duplicate"
    assert "possible_duplicate_pair" in report["risk"]["indicators"]
    assert any(c["document_id"] == "POL-DUP"
               for c in report["policy"]["citations"])


def test_audit_events_have_ids_and_are_append_only():
    client.post("/complaints", json=PAYLOAD, headers=CUST)
    audit = client.get("/cases/BFS-FRD-1001/audit", headers=CUST).json()
    ids = [e["event_id"] for e in audit]
    assert ids == sorted(ids)
    assert all(i.startswith("EVT-") for i in ids)
