"""Streamlit portal for FinTrust dispute investigations.

Customer view: submit a complaint and track case status.
Analyst view: review queue with evidence, policy citations and disposition.

Run:  streamlit run app/ui/streamlit_app.py
Requires the FastAPI service (uvicorn app.api.main:app).
"""
from __future__ import annotations

import os

import httpx
import streamlit as st

API_URL = os.getenv("BANK_API_URL", "http://localhost:8000")

st.set_page_config(page_title="FinTrust Dispute Portal", layout="wide")
st.title("FinTrust Bank - Dispute Investigation Portal")

# --- Sidebar: identity -----------------------------------------------------
with st.sidebar:
    st.header("Signed-in user")
    user_id = st.text_input("User ID", value="CUST-1024")
    role = st.selectbox("Role", ["customer", "analyst"])
    st.caption("Role is verified server-side against the user registry "
               "(CUST-* = customer, AN-* = analyst).")
    runtime = st.selectbox("Investigation runtime", ["langgraph", "adk"])
    st.caption(f"API: {API_URL}")

HEADERS = {"X-User-Id": user_id, "X-Role": role}


def api(method: str, path: str, **kw):
    try:
        resp = httpx.request(method, f"{API_URL}{path}",
                             headers=HEADERS, timeout=60, **kw)
    except httpx.HTTPError as exc:
        st.error(f"API unreachable: {exc}")
        return None
    if resp.status_code >= 400:
        st.error(f"{resp.status_code}: {resp.json().get('detail', resp.text)}")
        return None
    return resp.json()


tab_submit, tab_status, tab_queue = st.tabs(
    ["Submit complaint", "Case status", "Analyst review queue"])

# --- Submit complaint ------------------------------------------------------
with tab_submit:
    st.subheader("Report a disputed transaction")
    with st.form("complaint_form"):
        c1, c2 = st.columns(2)
        customer_id = c1.text_input("Customer ID", value="CUST-1024")
        transaction_id = c2.text_input("Transaction ID", value="TXN-98765")
        allegation = c1.selectbox(
            "Allegation type",
            ["", "unauthorized", "duplicate", "suspicious"])
        reported_location = c2.text_input("Your location at the time",
                                          value="Bengaluru")
        complaint_text = st.text_area(
            "Describe the issue",
            value=("I did not authorize this ₹45,000 online card payment. "
                   "I was in Bengaluru at the time."))
        submitted = st.form_submit_button("Submit complaint")

    if submitted:
        payload = {
            "customer_id": customer_id,
            "transaction_id": transaction_id,
            "complaint_text": complaint_text,
            "reported_location": reported_location or None,
            "allegation_type": allegation or None,
        }
        case = api("POST", f"/complaints?runtime={runtime}", json=payload)
        if case:
            st.success(f"Case {case['case_id']} created - status: "
                       f"{case['status']}")
            st.session_state["last_case"] = case["case_id"]

# --- Case status -----------------------------------------------------------
with tab_status:
    st.subheader("Look up a case")
    case_id = st.text_input("Case ID",
                            value=st.session_state.get("last_case",
                                                       "BFS-FRD-1001"))
    if st.button("Fetch status"):
        case = api("GET", f"/cases/{case_id}")
        if case:
            st.write(f"**Status:** {case['status']}  |  "
                     f"**Customer:** {case['customer_id']}  |  "
                     f"**Transaction:** {case['transaction_id']}")
            if case.get("report"):
                rec = case["report"]["recommendation"]
                st.info(
                    f"Recommended route: `{rec['route']}` "
                    f"(priority: {rec['priority']}, "
                    f"human review required: {rec['human_review_required']})")
            if case.get("disposition"):
                d = case["disposition"]
                st.success(f"Dispositioned by {d['analyst_id']}: "
                           f"{d['decision']} -> {d['final_route']}")
            audit = api("GET", f"/cases/{case_id}/audit")
            if audit:
                with st.expander("Audit trail"):
                    for e in audit:
                        st.write(f"`{e['event_id']}` {e['timestamp']} "
                                 f"**{e['action']}** by {e['actor']}")

# --- Analyst queue ---------------------------------------------------------
with tab_queue:
    st.subheader("Cases awaiting human review")
    if role != "analyst":
        st.warning("Select the 'analyst' role in the sidebar to review cases.")
    cases = api("GET", "/cases?status=awaiting_review") or []
    if not cases:
        st.write("No cases awaiting review.")
    for case in cases:
        rid = case["case_id"]
        with st.expander(f"{rid} - {case['complaint']['complaint_text'][:80]}"):
            report = api("GET", f"/cases/{rid}/report")
            if not report:
                continue

            st.markdown("**Complaint extraction**")
            st.json(report["extraction"])

            st.markdown("**Evidence**")
            for item in report["evidence"]:
                st.write(f"- `{item['evidence_id']}` "
                         f"({item['source']}/{item['kind']})")

            st.markdown("**Risk assessment**")
            risk = report["risk"]
            st.write("Indicators:", risk["indicators"] or "none")
            st.write("Contradictions:", risk["contradictions"] or "none")
            st.write("Missing evidence:", risk["missing_evidence"] or "none")

            st.markdown("**Policy citations**")
            if report["policy"]["abstained"]:
                st.warning("Policy retrieval abstained: "
                           + report["policy"]["abstain_reason"])
            for c in report["policy"]["citations"]:
                st.write(
                    f"- `{c['document_id']} v{c['version']} "
                    f"s{c['section']} ({c['chunk_id']}, "
                    f"score {c['score']})` - {c['excerpt'][:140]}...")

            rec = report["recommendation"]
            st.info(f"Recommended: `{rec['route']}` "
                    f"(priority {rec['priority']}) - {rec['rationale']}")

            with st.form(f"review_{rid}"):
                decision = st.radio("Decision", ["approve_route",
                                               "reject_route"],
                                    horizontal=True)
                route = st.selectbox(
                    "Final route",
                    ["standard_review", "senior_review", "manual_triage"],
                    index=["standard_review", "senior_review",
                           "manual_triage"].index(rec["route"]))
                rationale = st.text_input("Rationale (required)",
                                          key=f"rat_{rid}")
                if st.form_submit_button("Record disposition"):
                    if not rationale.strip():
                        st.error("Rationale is required.")
                    else:
                        res = api("POST", f"/cases/{rid}/review", json={
                            "decision": decision,
                            "rationale": rationale,
                            "final_route": route,
                        })
                        if res:
                            st.success(f"{rid} closed: {res['status']}")
                            st.rerun()
