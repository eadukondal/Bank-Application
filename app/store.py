"""In-memory persistence: case store and append-only audit log."""
from __future__ import annotations

import threading
from typing import Optional

from .models import AuditEvent, Case, CaseStatus, utcnow


class AuditStore:
    """Append-only audit trace. Events are never updated or deleted."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._seq = 0
        self._lock = threading.Lock()

    def append(self, case_id: str, actor: str, action: str,
               payload: dict | None = None) -> AuditEvent:
        with self._lock:
            self._seq += 1
            event = AuditEvent(
                event_id=f"EVT-{self._seq:06d}",
                case_id=case_id,
                actor=actor,
                action=action,
                payload=payload or {},
            )
            self._events.append(event)
            self._persist(event)
            return event

    @staticmethod
    def _persist(event: AuditEvent) -> None:
        """Mirror each event to the durable JSONL audit file (append-only)."""
        from . import settings
        if not settings.AUDIT_LOG_FILE:
            return
        try:
            with open(settings.AUDIT_LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(event.model_dump_json() + "\n")
        except OSError:
            pass  # in-memory trace remains authoritative for the process

    def for_case(self, case_id: str) -> list[AuditEvent]:
        return [e for e in self._events if e.case_id == case_id]

    def all(self) -> list[AuditEvent]:
        return list(self._events)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._seq = 0


class CaseStore:
    def __init__(self) -> None:
        self._cases: dict[str, Case] = {}
        self._lock = threading.Lock()

    def create(self, case: Case) -> Case:
        with self._lock:
            if case.case_id in self._cases:
                raise ValueError(f"case {case.case_id} already exists")
            self._cases[case.case_id] = case
            return case

    def get(self, case_id: str) -> Optional[Case]:
        return self._cases.get(case_id)

    def save(self, case: Case) -> Case:
        with self._lock:
            case.updated_at = utcnow()
            self._cases[case.case_id] = case
            return case

    def list(self, status: CaseStatus | None = None) -> list[Case]:
        cases = list(self._cases.values())
        if status is not None:
            cases = [c for c in cases if c.status == status]
        return sorted(cases, key=lambda c: c.created_at)

    def clear(self) -> None:
        with self._lock:
            self._cases.clear()


# Process-wide singletons; tests reset them via reset_stores().
audit_store = AuditStore()
case_store = CaseStore()


def reset_stores() -> None:
    audit_store.clear()
    case_store.clear()
