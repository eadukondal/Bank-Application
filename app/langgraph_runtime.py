"""LangGraph investigation runtime.

Explicit typed state, durable per-case checkpoints (MemorySaver keyed by
case_id) and a `interrupt()` pause inside the human-review node, resumed by
`Command(resume=...)` when the analyst records a disposition.
"""
from __future__ import annotations

from typing import Any, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import steps
from .models import Case, CaseReport, Disposition
from .runtime_interface import InvestigationRuntime
from .store import case_store


class InvestigationState(TypedDict, total=False):
    case_id: str
    extraction: dict
    evidence: list[dict]
    risk: dict
    policy: dict
    report: dict
    disposition: dict
    status: str


def _case(case_id: str) -> Case:
    case = case_store.get(case_id)
    if case is None:
        raise KeyError(f"case {case_id} not found")
    return case


def intake_node(state: InvestigationState) -> dict[str, Any]:
    ext = steps.run_intake(_case(state["case_id"]))
    return {"extraction": ext.model_dump(mode="json"), "status": "investigating"}


def evidence_node(state: InvestigationState) -> dict[str, Any]:
    items = steps.collect_evidence(_case(state["case_id"]))
    return {"evidence": [i.model_dump(mode="json") for i in items]}


def risk_node(state: InvestigationState) -> dict[str, Any]:
    case = _case(state["case_id"])
    from .models import ComplaintExtraction, EvidenceItem
    ext = ComplaintExtraction(**state["extraction"])
    items = [EvidenceItem(**i) for i in state["evidence"]]
    return {"risk": steps.assess_risk(case, ext, items).model_dump(mode="json")}


def policy_node(state: InvestigationState) -> dict[str, Any]:
    case = _case(state["case_id"])
    from .models import ComplaintExtraction, RiskAssessment
    ext = ComplaintExtraction(**state["extraction"])
    risk = RiskAssessment(**state["risk"])
    return {"policy": steps.run_policy_retrieval(ext, risk, case).model_dump(mode="json")}


def report_node(state: InvestigationState) -> dict[str, Any]:
    case = _case(state["case_id"])
    from .models import (
        ComplaintExtraction, EvidenceItem, PolicyRetrieval, RiskAssessment,
    )
    report = steps.build_report(
        case,
        runtime="langgraph",
        extraction=ComplaintExtraction(**state["extraction"]),
        items=[EvidenceItem(**i) for i in state["evidence"]],
        risk=RiskAssessment(**state["risk"]),
        policy=PolicyRetrieval(**state["policy"]),
    )
    return {"report": report.model_dump(mode="json"), "status": "awaiting_review"}


def human_review_node(state: InvestigationState) -> dict[str, Any]:
    """Pauses the graph until an analyst disposition is supplied."""
    disposition = interrupt({
        "gate": "human_review",
        "case_id": state["case_id"],
        "report": state["report"],
    })
    return {"disposition": disposition}


def finalize_node(state: InvestigationState) -> dict[str, Any]:
    return {"status": "closed"}


def build_graph() -> Any:
    builder = StateGraph(InvestigationState)
    builder.add_node("intake", intake_node)
    builder.add_node("evidence", evidence_node)
    builder.add_node("risk", risk_node)
    builder.add_node("policy", policy_node)
    builder.add_node("report", report_node)
    builder.add_node("human_review", human_review_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "evidence")
    builder.add_edge("evidence", "risk")
    builder.add_edge("risk", "policy")
    builder.add_edge("policy", "report")
    builder.add_edge("report", "human_review")
    builder.add_edge("human_review", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=MemorySaver())


class LangGraphRuntime(InvestigationRuntime):
    name = "langgraph"

    def __init__(self) -> None:
        self._graph = build_graph()

    @staticmethod
    def _config(case_id: str) -> dict:
        return {"configurable": {"thread_id": case_id}}

    def investigate(self, case: Case) -> CaseReport:
        config = self._config(case.case_id)
        self._graph.invoke(
            {"case_id": case.case_id, "status": "investigating"},
            config=config,
        )
        state = self._graph.get_state(config)
        report = state.values.get("report")
        if report is None:
            raise RuntimeError(
                f"langgraph run for {case.case_id} ended without a report; "
                f"next nodes: {state.next}"
            )
        return CaseReport(**report)

    def on_disposition(self, case: Case, disposition: Disposition) -> None:
        config = self._config(case.case_id)
        state = self._graph.get_state(config)
        if not state.next:  # nothing left to resume (e.g. reruns)
            return
        self._graph.invoke(
            Command(resume=disposition.model_dump(mode="json")),
            config=config,
        )
