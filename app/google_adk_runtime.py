"""Google ADK investigation runtime.

A SequentialAgent coordinator runs five specialist agents (ADK ``BaseAgent``
subclasses) that execute the shared pipeline steps and pass results through
ADK session state. The human-review approval gate is application-level: the
pipeline ends at a recommendation, and the analyst disposition is recorded
into session state afterwards.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator, Callable

from google.adk.agents import BaseAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from . import steps
from .models import (
    Case, CaseReport, ComplaintExtraction, Disposition, EvidenceItem,
    PolicyRetrieval, RiskAssessment,
)
from .runtime_interface import InvestigationRuntime


def _step_intake(case: Case, state: dict) -> Any:
    return steps.run_intake(case)


def _step_evidence(case: Case, state: dict) -> Any:
    return steps.collect_evidence(case)


def _step_risk(case: Case, state: dict) -> Any:
    return steps.assess_risk(
        case,
        ComplaintExtraction(**state["extraction"]),
        [EvidenceItem(**i) for i in state["evidence"]],
    )


def _step_policy(case: Case, state: dict) -> Any:
    return steps.run_policy_retrieval(
        ComplaintExtraction(**state["extraction"]),
        RiskAssessment(**state["risk"]),
        case,
    )


def _step_report(case: Case, state: dict) -> Any:
    return steps.build_report(
        case,
        runtime="adk",
        extraction=ComplaintExtraction(**state["extraction"]),
        items=[EvidenceItem(**i) for i in state["evidence"]],
        risk=RiskAssessment(**state["risk"]),
        policy=PolicyRetrieval(**state["policy"]),
    )


_STEP_FUNCS: dict[str, Callable[[Case, dict], Any]] = {
    "intake": _step_intake,
    "evidence": _step_evidence,
    "risk": _step_risk,
    "policy": _step_policy,
    "report": _step_report,
}


def _as_payload(result: Any) -> Any:
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    if isinstance(result, list):
        return [
            i.model_dump(mode="json") if hasattr(i, "model_dump") else i
            for i in result
        ]
    return result


class StepAgent(BaseAgent):
    """Specialist ADK agent wrapping one shared pipeline step."""

    step_name: str = ""
    output_key: str = ""

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        case = Case(**state["case"])
        result = _as_payload(_STEP_FUNCS[self.step_name](case, dict(state)))

        # Canonical ADK state hand-off: state_delta is applied to the session
        # when the runner appends the event; direct assignment covers any
        # session implementation that does not apply deltas eagerly.
        state[self.output_key] = result
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            actions=EventActions(state_delta={self.output_key: result}),
            content=types.Content(
                role="model",
                parts=[types.Part(text=f"{self.step_name} step complete")],
            ),
        )


def _build_coordinator() -> SequentialAgent:
    return SequentialAgent(
        name="investigation_coordinator",
        sub_agents=[
            StepAgent(name="complaint_intake_agent",
                      step_name="intake", output_key="extraction",
                      description="Extracts complaint facts into a constrained schema."),
            StepAgent(name="evidence_agent",
                      step_name="evidence", output_key="evidence",
                      description="Collects transaction, device and history evidence via read-only tools."),
            StepAgent(name="risk_indicator_agent",
                      step_name="risk", output_key="risk",
                      description="Reconciles risk indicators, contradictions and missing evidence."),
            StepAgent(name="policy_retrieval_agent",
                      step_name="policy", output_key="policy",
                      description="Retrieves cited policy passages or abstains."),
            StepAgent(name="reporting_agent",
                      step_name="report", output_key="report",
                      description="Builds the normalized case report and routing recommendation."),
        ],
    )


class AdkRuntime(InvestigationRuntime):
    name = "adk"

    APP_NAME = "fintrust_investigation"

    def __init__(self) -> None:
        self._session_service = InMemorySessionService()
        self._sessions: dict[str, str] = {}  # case_id -> session_id

    async def _run_pipeline(self, case: Case) -> dict:
        coordinator = _build_coordinator()
        runner = Runner(
            agent=coordinator,
            app_name=self.APP_NAME,
            session_service=self._session_service,
        )
        session = await self._session_service.create_session(
            app_name=self.APP_NAME,
            user_id="system",
            session_id=case.case_id,
            state={"case": case.model_dump(mode="json")},
        )
        self._sessions[case.case_id] = session.id
        report: dict | None = None
        async for event in runner.run_async(
            user_id="system",
            session_id=session.id,
            new_message=types.Content(
                role="user",
                parts=[types.Part(text=f"Investigate case {case.case_id}")],
            ),
        ):
            delta = getattr(event.actions, "state_delta", None) if event.actions else None
            if delta and "report" in delta:
                report = delta["report"]
        if report is None:
            # fall back to the stored session state
            stored = await self._session_service.get_session(
                app_name=self.APP_NAME,
                user_id="system",
                session_id=session.id,
            )
            if stored is not None and "report" in stored.state:
                report = stored.state["report"]
        if report is None:
            raise RuntimeError(
                f"ADK pipeline for {case.case_id} ended without a report"
            )
        return report

    def investigate(self, case: Case) -> CaseReport:
        report = asyncio.run(self._run_pipeline(case))
        return CaseReport(**report)

    def on_disposition(self, case: Case, disposition: Disposition) -> None:
        """Application-level approval gate: record the analyst disposition
        into the ADK session via an audit event. Never blocks disposition."""
        session_id = self._sessions.get(case.case_id)
        if session_id is None:
            return

        async def _apply() -> None:
            session = await self._session_service.get_session(
                app_name=self.APP_NAME,
                user_id="system",
                session_id=session_id,
            )
            if session is None:
                return
            event = Event(
                author="approval_gate",
                actions=EventActions(state_delta={
                    "disposition": disposition.model_dump(mode="json"),
                    "status": "closed",
                }),
            )
            append = getattr(self._session_service, "append_event", None)
            if append is not None:
                res = append(session, event)
                if asyncio.iscoroutine(res):
                    await res
            else:
                session.state.update(event.actions.state_delta)

        try:
            asyncio.run(_apply())
        except Exception:
            pass  # disposition is already recorded in the audit log
