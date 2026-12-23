# FinTrust Bank - AI-Assisted Dispute Investigation

Explainable, human-governed investigation system for card-payment and
digital-transfer disputes. It organizes fragmented evidence, attaches cited
policy passages, and recommends a review route — an authorized analyst always
makes the disposition. **No automatic refunds, freezes or fraud verdicts.**

Two interchangeable agentic runtimes implement the same investigation behind
one interface, with parity tests proving they produce equivalent normalized
reports on the same fixtures:

- **LangGraph** — typed `StateGraph` with per-case checkpoints
  (`MemorySaver`, `thread_id = case_id`) and a `interrupt()` pause inside the
  human-review node, resumed by `Command(resume=...)` on disposition.
- **Google ADK** — a `SequentialAgent` coordinator of five specialist
  `BaseAgent`s exchanging results through ADK session state; the approval
  gate is application-level.

Both orchestrate the same five shared steps (`app/steps.py`):

```
intake -> evidence -> risk -> policy -> report -> [HUMAN REVIEW] -> close
```

## Layers

| Layer | Module | Notes |
|---|---|---|
| Presentation | `app/ui/streamlit_app.py` | complaint intake, case status, analyst queue |
| Microservice | `app/api/main.py` | FastAPI; header auth (`X-User-Id`, `X-Role`) |
| LLM / API key | `app/llm_client.py`, `app/settings.py`, `.env` | Gemini client + `GOOGLE_API_KEY` (see below) |
| GenAI knowledge | `app/policy_rag.py` | embeddings + RAG w/ citations + abstention |
| Orchestration | `app/langgraph_runtime.py`, `app/google_adk_runtime.py` | two runtimes, one interface (`app/runtime_interface.py`) |
| Evidence tools | `app/evidence.py` | read-only transaction/device/history services, outage-safe |
| Input safety | `app/security.py` | prompt-injection detection + sanitization |
| Review & audit | `app/service.py`, `app/store.py` | analyst-only disposition; append-only audit (in-memory + `audit_log.jsonl`) |

### Where the LLM / API key lives

- **`.env`** — put your `GOOGLE_API_KEY=` here (see `.env.example`); also
  `LLM_MODE`, `EMBED_MODE`, `INVESTIGATION_RUNTIME`
- **`app/settings.py`** — reads `.env` / environment variables
- **`app/llm_client.py`** — `MockLLM` (offline, default) vs `GeminiLLM`
- **`app/langgraph_runtime.py`** — LangGraph implementation
- **`app/google_adk_runtime.py`** — Google ADK implementation

## Synthetic data

All records are fictional training data (`app/fixtures.py`,
`app/policy_corpus.py`). Reference case: `BFS-FRD-1001` / `CUST-1024` /
`TXN-98765` — a disputed ₹45,000 online card payment, customer in Bengaluru,
transaction associated with Mumbai, unrecognized device, authentication
evidence not yet confirmed → routes to **senior_review / high**.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# deterministic offline mode (default when no GOOGLE_API_KEY)
export LLM_MODE=mock EMBED_MODE=mock

# API
.venv/bin/uvicorn app.api.main:app --port 8000        # docs at /docs

# UI (second terminal)
.venv/bin/streamlit run app/ui/streamlit_app.py
```

## API

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/complaints?runtime=langgraph\|adk` | customer | create case, run investigation to review gate |
| GET | `/cases?status=` | any | list cases |
| GET | `/cases/{id}` `/report` `/audit` | any | case detail, report, audit trail |
| POST | `/cases/{id}/review` | analyst | disposition (approve/reject route + rationale) |

Auth headers: `X-User-Id: <id>` (required; role is resolved server-side from
the `USERS` registry in `app/api/auth.py` — `X-Role` is only a consistency
check and cannot escalate). Customers see and submit only their own cases;
analysts see all and are the only ones who can disposition.

Registered demo users: `CUST-1024`, `CUST-2048`, `CUST-3072` (customers);
`AN-1`, `AN-7` (analysts).

```bash
curl -X POST "localhost:8000/complaints?runtime=langgraph" \
  -H "X-User-Id: CUST-1024" -H "X-Role: customer" -H "Content-Type: application/json" \
  -d '{"customer_id":"CUST-1024","transaction_id":"TXN-98765",
       "complaint_text":"I did not authorize this ₹45,000 payment; I was in Bengaluru.",
       "reported_location":"Bengaluru"}'

curl -X POST localhost:8000/cases/BFS-FRD-1001/review \
  -H "X-User-Id: AN-7" -H "X-Role: analyst" -H "Content-Type: application/json" \
  -d '{"decision":"approve_route","rationale":"evidence supports escalation"}'
```

## LangGraph vs Google ADK

| Aspect | LangGraph (`app/langgraph_runtime.py`) | Google ADK (`app/google_adk_runtime.py`) |
|---|---|---|
| Orchestration model | Explicit `StateGraph` of nodes + edges | `SequentialAgent` coordinator of `BaseAgent`s |
| State | Typed `InvestigationState` dict | ADK session `state` + event `state_delta` |
| Checkpointing | `MemorySaver` per `thread_id = case_id` | `InMemorySessionService` per `session_id = case_id` |
| Human gate | `interrupt()` inside the review node; resumed by `Command(resume=disposition)` — the `finalize` node then runs | Application-level: pipeline ends at the report; the disposition is written back to session state as an approval-gate event |
| Failure surface | Node exceptions abort invoke → `INVESTIGATION_FAILED` audit | Agent exceptions propagate via events → `INVESTIGATION_FAILED` audit |
| Fit | Precise control-flow/state-machine modelling, durable resume | Agent-centric composition and tooling ecosystem |

Both consume the same steps (`app/steps.py`), so `tests/test_parity.py`
asserts identical normalized reports on shared fixtures.

## Security & safety

- **AuthN/Z**: `X-User-Id` resolved against a server-side `USERS` registry;
  `X-Role` cannot escalate; analysts required for `/review`.
- **Ownership**: customers read/submit only their own cases (IDOR-safe).
- **Prompt injection**: complaint text is scanned for instruction-like
  patterns; matches are neutralized before the LLM and flagged as
  `possible_prompt_injection` for the analyst (`app/security.py`).
- **Tool outage**: evidence services degrade to `tool_error` evidence items
  instead of crashing (`app/evidence.py`).
- **Human-governed**: no code path issues refunds, freezes or verdicts;
  every disposition records analyst id, rationale, route and timestamp.
- **Audit**: append-only `EVT-*` events mirrored to `audit_log.jsonl`.

## Tests

```bash
.venv/bin/python -m pytest tests/ -q     # 35 tests
```

Coverage: extraction, policy RAG citations + abstention, cross-runtime
parity on shared fixtures (`tests/test_parity.py`), full API review flow,
access control (401/403/404), role-spoofing and IDOR rejection, prompt
injection, tool-outage fallback, and duplicate/unauthorized scenarios
(`tests/test_security.py`, `tests/test_api.py`).

Engineering workflow evidence: `docs/DEVIN_WORKFLOW.md`.

## Real Gemini

Set `GOOGLE_API_KEY` (and optionally `LLM_MODE=gemini`,
`EMBED_MODE=gemini`) to swap the deterministic mock extractor/embedder for
Gemini structured output + embeddings; orchestration, tools and the
human-gate are unchanged.
