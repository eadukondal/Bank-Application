# GEN-AI Case Study – Executive Summary Report

## Details of Submission
- Participant: Edukondalu Gundeboina
- Case Study: AI-Powered Banking Fraud Investigation and Dispute Resolution
- Date: 2026-12-23
- Overall Score: 94 (out of 100)
- Grade: Excellent
- Status: Pass

## Evaluation Summary Table

| Submission Complete (Yes/No) | Business Understanding | Architecture Quality | Agent Design Quality | Workflow & Orchestration | GenAI & Policy RAG | Explainability, Audit & Human Governance | API, Security & Testing | Devin Workflow | Implementation Readiness | Score (out of 100) | Key Remarks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Yes | 9/10 | 14/15 | 14/15 | 14/15 | 9/10 | 15/15 | 9/10 | 5/5 | 5/5 | **94** | Dual runtimes verified end-to-end on the reference case with parity tests; enforced analyst gate; cited RAG with abstention; injection mitigation, IDOR-safe access control, outage fallback, durable audit, documented Devin workflow. Minor: demo-registry auth (not tokens), in-memory primary stores, mock LLM default, deprecated SequentialAgent. |

**Per-dimension evidence notes:**

- **Business Understanding (9/10).** All stated objectives addressed: accelerated intake/evidence gathering, policy-grounded consistent recommendations, LangGraph↔ADK comparison with parity tests, Devin in a controlled (documented) workflow, and strict human governance. Reference case faithfully modeled in `app/fixtures.py`.
- **Architecture & Layered Design (14/15).** Clean separation across UI → FastAPI → service → interchangeable runtimes (`app/runtime_interface.py`) → read-only evidence tools → audit. Runtime instances are cached so checkpoints/sessions survive the disposition call. Devin outside the runtime. Minor: in-memory primary persistence.
- **Agent Design (14/15).** All six responsibilities implemented with correct outputs — intake (`ComplaintExtraction`: category, facts, unknowns, validation flags), evidence (transaction/device/history + source IDs), risk (indicators, contradictions, missing evidence; no verdict), policy (citations or explicit abstention), reporting (`CaseReport` + priority/route/human-review flag), human review (`Disposition`: analyst id, rationale, route, timestamp). ADK maps each to a named agent; LangGraph to graph nodes over shared steps.
- **Workflow & Orchestration (14/15).** Full 8-step flow on both runtimes. LangGraph: typed state, `MemorySaver` checkpoints (`thread_id=case_id`), `interrupt()` pause resumed by `Command(resume=...)` — verified that the `finalize` node actually executes on disposition. ADK: `SequentialAgent` coordinator + 5 `BaseAgent`s via session `state_delta`, application-level approval gate written back to session state. Tool outages degrade to `tool_error` evidence; missing data → `*_missing` items; failures audit `INVESTIGATION_FAILED`. Minor: `SequentialAgent` deprecation warning on ADK 2.x.
- **GenAI & Policy RAG (9/10).** Constrained Pydantic schema; `GeminiLLM` uses `response_schema` JSON mode. RAG returns document/version/section/chunk citations with scores and abstains with a reason below threshold or on empty queries. Prompt-injection patterns in complaint text are detected, neutralized before the LLM, and surfaced as `possible_prompt_injection` (`app/security.py`). Minor: default extraction is the deterministic mock (Gemini path coded but requires a key).
- **Explainability, Audit & Human Governance (15/15).** Rationale cites evidence IDs + policy docs; append-only `EVT-*` audit mirrored to durable `audit_log.jsonl`; the gate is technically enforced (analyst-only endpoint, `awaiting_review` precondition, single disposition); analyst identity/rationale/route/timestamp recorded; no automatic refunds, freezes or verdicts anywhere; contradictions (Bengaluru vs Mumbai) and missing auth evidence surfaced explicitly.
- **API, Security & Testing (9/10).** Working REST API with Pydantic validation; server-side `USERS` role registry (spoofed `X-Role` → 403, unknown user → 401); customer-scoped reads/submissions (IDOR-safe). 35 pytest tests covering extraction, RAG abstention, cross-runtime parity, unauthorized + duplicate scenarios, access control, prompt injection, tool outage, and double-disposition. Minor: demo user registry rather than signed tokens.
- **Devin Workflow (5/5).** `docs/DEVIN_WORKFLOW.md` documents the assignment (task, scope, constraints), a reviewed change log (including the checkpoint-resume, IDOR and injection findings), test evidence (35 passed), and the boundary keeping Devin out of the runtime.
- **Implementation Readiness (5/5).** Runnable stack (`requirements.txt`, `.env`, README), live-verified API + UI on both runtimes, walkthrough-ready with evidence traces.

## Final Recommendations for Participant

**Strengths to Highlight**
- Both agentic runtimes genuinely work end-to-end on the same synthetic case, behind one interface, with parity tests asserting identical normalized reports — and the LangGraph human-review resume verifiably executes the finalize node.
- Defense-in-depth governance: analyst-only enforced gate, single-disposition invariant, append-only audit mirrored to a durable JSONL trace, and no automated consequential action anywhere.
- Citation-backed policy RAG with honest abstention, plus prompt-injection detection that neutralizes hostile complaint text and flags it for the analyst.
- Real security posture for a demo: server-resolved roles, customer-scoped case access, and graceful tool-outage degradation — all covered by tests.

**Areas for Improvement**
- Replace the demo `USERS` registry with signed tokens / an IdP integration before any real deployment.
- Move primary persistence (cases, checkpoints, audit) from in-memory to a database; keep the JSONL mirror as a tamper-evident trail.
- Migrate the ADK coordinator from deprecated `SequentialAgent` to the ADK 2.x `Workflow` graph API.
- Verify the `GeminiLLM`/`GeminiEmbedder` paths against a live key and add a smoke test gated on `GOOGLE_API_KEY`.
- Consider adding an integration test asserting the LangGraph checkpoint state transitions across the review gate.

**Learning Outcomes Demonstrated**
- Dual-framework agentic orchestration done correctly: LangGraph interrupt/checkpoint resume semantics and ADK session-state agent coordination.
- Constrained extraction, citation-backed RAG, abstention, and input-safety (injection) handling.
- Enforced human-in-the-loop governance with immutable audit and scoped access control.
- Security- and scenario-driven testing, including cross-runtime parity and failure-mode tests.
- Documented, reviewed AI-assisted engineering workflow.

**Final Verdict on Solution Quality**
An enterprise-credible, working implementation that satisfies every core requirement with enforced governance, real security checks, and evidence-backed documentation — **Excellent (94/100), Pass**. Remaining deductions are deployment-maturity items (token auth, durable stores, ADK API migration), not correctness gaps.
