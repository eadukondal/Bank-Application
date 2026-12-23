"""Synthetic reference data - fictional training data only.

Includes the reference case from the case study:
  BFS-FRD-1001 / CUST-1024 / TXN-98765 - disputed Rs.45,000 online card
  payment; customer in Bengaluru, transaction associated with Mumbai,
  unrecognized device, authentication evidence not yet confirmed.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .models import (
    AllegationType, AuthStatus, CustomerProfile, DeviceSignal,
    PriorDispute, Transaction,
)

T = datetime  # alias for readable fixture timestamps


def _ts(y, mo, d, h=0, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------

CUSTOMERS: dict[str, CustomerProfile] = {
    "CUST-1024": CustomerProfile(
        customer_id="CUST-1024",
        name="Aarav Shah",
        home_location="Bengaluru",
        prior_disputes=[
            PriorDispute(
                case_id="BFS-FRD-0912",
                transaction_id="TXN-55120",
                allegation_type=AllegationType.UNAUTHORIZED,
                outcome="upheld",
                closed_at=_ts(2025, 9, 14),
            )
        ],
    ),
    "CUST-2048": CustomerProfile(
        customer_id="CUST-2048",
        name="Meera Iyer",
        home_location="Chennai",
        prior_disputes=[],
    ),
    "CUST-3072": CustomerProfile(
        customer_id="CUST-3072",
        name="Rohan Verma",
        home_location="Delhi",
        prior_disputes=[
            PriorDispute(
                case_id="BFS-FRD-0770",
                transaction_id="TXN-44001",
                allegation_type=AllegationType.DUPLICATE,
                outcome="rejected",
                closed_at=_ts(2025, 6, 2),
            ),
            PriorDispute(
                case_id="BFS-FRD-0811",
                transaction_id="TXN-44890",
                allegation_type=AllegationType.DUPLICATE,
                outcome="upheld",
                closed_at=_ts(2025, 7, 19),
            ),
        ],
    ),
}

# --------------------------------------------------------------------------
# Transactions
# --------------------------------------------------------------------------

TRANSACTIONS: dict[str, Transaction] = {
    "TXN-98765": Transaction(
        transaction_id="TXN-98765",
        customer_id="CUST-1024",
        amount=45000.00,
        currency="INR",
        channel="card_online",
        merchant="BrightCart Electronics",
        timestamp=_ts(2026, 12, 20, 14, 32),
        status="posted",
        location="Mumbai",
        device_id="DEV-X9F2",
    ),
    "TXN-45001": Transaction(
        transaction_id="TXN-45001",
        customer_id="CUST-2048",
        amount=8200.00,
        currency="INR",
        channel="upi",
        beneficiary="City Utilities",
        timestamp=_ts(2026, 12, 18, 9, 5),
        status="posted",
        location="Chennai",
        device_id="DEV-A110",
    ),
    "TXN-45002": Transaction(
        transaction_id="TXN-45002",
        customer_id="CUST-2048",
        amount=8200.00,
        currency="INR",
        channel="upi",
        beneficiary="City Utilities",
        timestamp=_ts(2026, 12, 18, 9, 6),
        status="posted",
        location="Chennai",
        device_id="DEV-A110",
    ),
    "TXN-77010": Transaction(
        transaction_id="TXN-77010",
        customer_id="CUST-3072",
        amount=21500.00,
        currency="INR",
        channel="card_online",
        merchant="TravelPort Flights",
        timestamp=_ts(2026, 12, 21, 22, 48),
        status="posted",
        location="Delhi",
        device_id="DEV-B420",
    ),
}

# --------------------------------------------------------------------------
# Device signals
# --------------------------------------------------------------------------

DEVICES: dict[str, DeviceSignal] = {
    "DEV-X9F2": DeviceSignal(
        device_id="DEV-X9F2",
        recognized=False,
        auth_status=AuthStatus.UNKNOWN,   # auth evidence not yet confirmed
        login_events=[],
    ),
    "DEV-A110": DeviceSignal(
        device_id="DEV-A110",
        recognized=True,
        auth_status=AuthStatus.VERIFIED,
        login_events=["2026-12-18T09:04Z otp_verified", "2026-12-18T09:06Z session_active"],
    ),
    "DEV-B420": DeviceSignal(
        device_id="DEV-B420",
        recognized=True,
        auth_status=AuthStatus.UNVERIFIED,
        login_events=["2026-12-21T22:45Z password_failed", "2026-12-21T22:47Z otp_requested"],
    ),
}

# Next case sequence for POST /complaints when no case_id is supplied.
_case_seq = {"n": 1002}


def next_case_id() -> str:
    n = _case_seq["n"]
    _case_seq["n"] += 1
    return f"BFS-FRD-{n}"
