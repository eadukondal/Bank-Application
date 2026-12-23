# Devin AI Engineering Workflow — FinTrust Case Study

This document records how Devin AI was used for software engineering on this
project, per the case study requirement. **Devin operates outside the
investigation runtime** — it builds, tests and reviews the supporting code;
it never participates in case decisions.

## 1. Engineering assignment

**Task definition.** Implement the FinTrust Bank AI-assisted fraud/dispute
investigation system end-to-end in Python: a complaint-intake portal,
FastAPI case-management microservice, GenAI extraction and cited policy RAG,
two interchangeable agentic runtimes (LangGraph and Google ADK) behind one
interface, an enforced analyst decision gate, and an append-only audit trail.

**Scope.** Presentation, microservice, GenAI knowledge, orchestration,
agent/evidence, and review/audit layers; synthetic fixtures including the
reference case `BFS-FRD-1001 / CUST-1024 / TXN-98765`; pytest coverage
including LangGraph↔ADK parity on shared fixtures.

**Constraints.** Human-governed only — no automatic refunds, freezes or fraud
verdicts; read-only evidence tools; abstain when policy/evidence is missing;
all data fictional; offline-deterministic mode must work without API keys.

## 2. Reviewed changes (change log with review notes)

| # | Change | Review finding / reason | Evidence |
|---|--------|--------------------------|----------|
| 1 | Initial implementation (all layers) | Baseline build | `pytest`: 20 passed |
| 2 | ADK report capture via event `state_delta` | RuntimeError — session object not updated by runner | `test_full_review_flow[adk]` |
| 3 | RAG threshold 0.10 → 0.15 | Gibberish query scored 0.102 and did not abstain | `test_abstains_on_unrelated_query` |
| 4 | `from __future__` ordering in `settings.py` | SyntaxError on import | test collection |
| 5 | **Code review pass** — findings below | Self-review of the submission | — |
| 5a | Cached runtime singletons in `runtime_interface.get_runtime` | LangGraph `on_disposition` resume was dead code: a fresh `MemorySaver` had no checkpoint for the thread; finalize node never ran | verified: graph state `('human_review',)` → `()`/`closed` after review |
| 5b | Server-side `USERS` role registry in `api/auth.py` | `X-Role` was self-asserted — privilege escalation | `test_role_spoofing_rejected`, `test_unknown_user_rejected` |
| 5c | Ownership checks in `api/main.py` | IDOR: any user could read any customer's case/report/audit | `test_customer_cannot_view_others_case`, `test_customer_list_cases_scoped_to_self`, `test_customer_cannot_submit_for_another_customer` |
| 5d | `app/security.py` injection scan + sanitize in intake | No prompt-injection mitigation existed | `test_injection_*` (6 cases) |
| 5e | Evidence-tool outage fallback (`tool_error` items) | Service exceptions would crash the pipeline | `test_tool_outage_degrades_gracefully` |
| 5f | Durable audit mirror to `audit_log.jsonl` | Audit was in-memory only | verified JSONL output |
| 5g | `_SUSPICIOUS_PAT` regex fix ("do not recognize"), grammar, merchant extraction | Pattern could never match; "a unauthorized" grammar | `test_extraction.py` |

## 3. Test evidence

```
$ .venv/bin/python -m pytest tests/ -v
tests/test_api.py::test_full_review_flow[langgraph] PASSED
tests/test_api.py::test_full_review_flow[adk] PASSED
tests/test_api.py::test_missing_auth_header PASSED
tests/test_api.py::test_case_not_found PASSED
tests/test_api.py::test_review_reject_with_route_override PASSED
tests/test_api.py::test_duplicate_payment_scenario PASSED
tests/test_api.py::test_audit_events_have_ids_and_are_append_only PASSED
tests/test_extraction.py (6 tests) PASSED
tests/test_parity.py (4 tests incl. cross-runtime parity) PASSED
tests/test_policy_rag.py (4 tests incl. abstention) PASSED
tests/test_security.py (12 tests: auth, IDOR, injection, outage) PASSED
======================== 35 passed, 3 warnings in 2.68s ========================
```

## 4. Boundary

Devin's role is engineering: implementation, debugging, test authoring, and
code review. It is not invoked by, nor does it influence, any agent in the
investigation runtime; the analyst decision gate is unaffected by its use.
