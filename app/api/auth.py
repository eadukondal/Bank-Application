"""Header authentication with a server-side user/role registry.

`X-User-Id` identifies the caller; the role is resolved from the registry —
the optional `X-Role` header is only checked for consistency, it cannot
escalate privileges. Consequential actions (case review) require the analyst
role. Customers may only read their own cases (enforced in api/main.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException

# Demo registry; a real deployment would query the IdP/customer directory.
USERS: dict[str, str] = {
    "CUST-1024": "customer",
    "CUST-2048": "customer",
    "CUST-3072": "customer",
    "AN-1": "analyst",
    "AN-7": "analyst",
}


@dataclass
class Principal:
    user_id: str
    role: str  # "customer" | "analyst"


def get_principal(
    x_user_id: str = Header(default="", alias="X-User-Id"),
    x_role: str = Header(default="", alias="X-Role"),
) -> Principal:
    if not x_user_id:
        raise HTTPException(status_code=401, detail="missing X-User-Id header")
    role = USERS.get(x_user_id)
    if role is None:
        raise HTTPException(status_code=401, detail="unknown user")
    if x_role and x_role.lower() != role:
        raise HTTPException(
            status_code=403,
            detail="X-Role does not match the registered role for this user",
        )
    return Principal(user_id=x_user_id, role=role)


def require_analyst(p: Principal = Depends(get_principal)) -> Principal:
    if p.role != "analyst":
        raise HTTPException(status_code=403, detail="analyst role required")
    return p
