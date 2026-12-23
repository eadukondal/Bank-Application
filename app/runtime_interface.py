"""Runtime interface shared by the LangGraph and Google ADK implementations.

Each runtime runs the investigation up to the human-review gate and produces
a normalized CaseReport. The analyst disposition is an application-level
control applied afterwards; LangGraph additionally resumes its checkpointed
graph, while ADK treats the gate as purely application-level.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .models import Case, CaseReport, Disposition


class InvestigationRuntime(ABC):
    name: str = "base"

    @abstractmethod
    def investigate(self, case: Case) -> CaseReport:
        """Run the pipeline until the human-review gate; return the report."""

    def on_disposition(self, case: Case, disposition: Disposition) -> None:
        """Hook invoked after the analyst disposition is recorded."""


_RUNTIME_NAMES = ("langgraph", "adk")

# Runtimes are cached: LangGraph keeps per-case checkpoints and ADK keeps
# per-case sessions in instance state, so the same instance must handle both
# investigate() and on_disposition() for a given case.
_RUNTIMES: dict[str, "InvestigationRuntime"] = {}


def available_runtimes() -> list[str]:
    return list(_RUNTIME_NAMES)


def get_runtime(name: str) -> InvestigationRuntime:
    name = (name or "").lower()
    if name in _RUNTIMES:
        return _RUNTIMES[name]
    if name == "langgraph":
        from .langgraph_runtime import LangGraphRuntime
        runtime: InvestigationRuntime = LangGraphRuntime()
    elif name == "adk":
        from .google_adk_runtime import AdkRuntime
        runtime = AdkRuntime()
    else:
        raise ValueError(
            f"unknown runtime '{name}'; expected one of {list(_RUNTIME_NAMES)}"
        )
    _RUNTIMES[name] = runtime
    return runtime


def reset_runtimes() -> None:
    """Tests call this to drop cached runtime state between cases."""
    _RUNTIMES.clear()
