"""Read-only evidence services.

These are the approved tool APIs the agents call. They never mutate banking
state and never perform refunds, freezes or fraud decisions.
"""
from __future__ import annotations

from typing import Optional

from .fixtures import CUSTOMERS, DEVICES, TRANSACTIONS
from .models import (
    AuthStatus, CustomerProfile, DeviceSignal, EvidenceItem, Transaction,
)


def get_transaction(transaction_id: str) -> Optional[Transaction]:
    return TRANSACTIONS.get(transaction_id)


def get_device_signal(device_id: Optional[str]) -> Optional[DeviceSignal]:
    if not device_id:
        return None
    return DEVICES.get(device_id)


def get_customer(customer_id: str) -> Optional[CustomerProfile]:
    return CUSTOMERS.get(customer_id)


def _outage_item(source: str, kind: str, ref: str, exc: Exception) -> EvidenceItem:
    """Degrade gracefully on tool outage: report it as evidence instead of
    crashing the investigation."""
    return EvidenceItem(
        evidence_id=f"EV-{kind.upper()}-OUTAGE",
        source=source,
        kind="tool_error",
        content={"error": f"{source} unavailable: {exc}"},
        refs=[ref],
    )


def collect_transaction_evidence(transaction_id: str) -> list[EvidenceItem]:
    try:
        txn = get_transaction(transaction_id)
    except Exception as exc:
        return [_outage_item("transaction_service", "txn",
                             f"txn:{transaction_id}", exc)]
    if txn is None:
        return [EvidenceItem(
            evidence_id=f"EV-TXN-{transaction_id}-MISSING",
            source="transaction_service",
            kind="transaction_missing",
            content={"transaction_id": transaction_id},
            refs=[f"txn:{transaction_id}"],
        )]
    return [EvidenceItem(
        evidence_id=f"EV-TXN-{transaction_id}",
        source="transaction_service",
        kind="transaction",
        content=txn.model_dump(mode="json"),
        refs=[f"txn:{transaction_id}"],
    )]


def collect_device_evidence(device_id: Optional[str]) -> list[EvidenceItem]:
    try:
        sig = get_device_signal(device_id)
    except Exception as exc:
        return [_outage_item("device_service", "dev",
                             f"dev:{device_id or 'unknown'}", exc)]
    if sig is None:
        return [EvidenceItem(
            evidence_id="EV-DEV-MISSING",
            source="device_service",
            kind="device_missing",
            content={"device_id": device_id},
            refs=[f"dev:{device_id or 'unknown'}"],
        )]
    return [EvidenceItem(
        evidence_id=f"EV-DEV-{device_id}",
        source="device_service",
        kind="device",
        content=sig.model_dump(mode="json"),
        refs=[f"dev:{device_id}"],
    )]


def collect_history_evidence(customer_id: str) -> list[EvidenceItem]:
    try:
        cust = get_customer(customer_id)
    except Exception as exc:
        return [_outage_item("customer_history_service", "hist",
                             f"cust:{customer_id}", exc)]
    if cust is None:
        return [EvidenceItem(
            evidence_id=f"EV-HIST-{customer_id}-MISSING",
            source="customer_history_service",
            kind="history_missing",
            content={"customer_id": customer_id},
            refs=[f"cust:{customer_id}"],
        )]
    return [EvidenceItem(
        evidence_id=f"EV-HIST-{customer_id}",
        source="customer_history_service",
        kind="history",
        content=cust.model_dump(mode="json"),
        refs=[f"cust:{customer_id}"],
    )]


def missing_auth_status(sig: Optional[DeviceSignal]) -> bool:
    return sig is None or sig.auth_status == AuthStatus.UNKNOWN
