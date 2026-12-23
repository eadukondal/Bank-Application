"""Synthetic banking policy corpus, pre-chunked for retrieval.

Every chunk carries document/version/section/chunk references so retrieved
passages can be cited in case reports.
"""
from __future__ import annotations

from pydantic import BaseModel


class PolicyChunk(BaseModel):
    document_id: str
    version: str
    section: str
    chunk_id: str
    title: str
    text: str


POLICY_CHUNKS: list[PolicyChunk] = [
    PolicyChunk(
        document_id="POL-UAT", version="2.1", section="3.1",
        chunk_id="POL-UAT-2.1-3.1-a", title="Unauthorized transactions",
        text=(
            "A card-not-present transaction claimed as unauthorized must be "
            "routed to an analyst when the initiating device is not recognized "
            "or when authentication evidence is missing or unconfirmed."
        ),
    ),
    PolicyChunk(
        document_id="POL-UAT", version="2.1", section="3.2",
        chunk_id="POL-UAT-2.1-3.2-a", title="Geographic mismatch",
        text=(
            "A material mismatch between the customer-reported location and the "
            "transaction-associated location is a risk indicator that requires "
            "documented reconciliation before any disposition."
        ),
    ),
    PolicyChunk(
        document_id="POL-UAT", version="2.1", section="4.1",
        chunk_id="POL-UAT-2.1-4.1-a", title="Escalation threshold",
        text=(
            "Disputes at or above INR 40000 with two or more unverified "
            "signals (device, location or authentication) must be routed to "
            "senior review."
        ),
    ),
    PolicyChunk(
        document_id="POL-DUP", version="1.4", section="2.1",
        chunk_id="POL-DUP-1.4-2.1-a", title="Duplicate payment handling",
        text=(
            "A duplicate-payment claim is supported when two posted "
            "transactions share amount, currency, channel and beneficiary or "
            "merchant within a short window on the same recognized device."
        ),
    ),
    PolicyChunk(
        document_id="POL-DUP", version="1.4", section="2.2",
        chunk_id="POL-DUP-1.4-2.2-a", title="Duplicate verification",
        text=(
            "Before recommending resolution of a duplicate claim, confirm "
            "whether the customer received goods or services for both "
            "postings; unresolved confirmation keeps the case in review."
        ),
    ),
    PolicyChunk(
        document_id="POL-DSP", version="3.0", section="5.1",
        chunk_id="POL-DSP-3.0-5.1-a", title="Human decision requirement",
        text=(
            "No automated system may issue refunds, freeze funds or record a "
            "final fraud determination. All case dispositions require an "
            "authorized analyst decision with recorded rationale."
        ),
    ),
    PolicyChunk(
        document_id="POL-DSP", version="3.0", section="5.2",
        chunk_id="POL-DSP-3.0-5.2-a", title="Evidence standards",
        text=(
            "Analyst-facing reports must cite evidence identifiers and policy "
            "source references. When material evidence is missing, the "
            "recommendation must state what is missing and abstain from "
            "policy conclusions that depend on it."
        ),
    ),
    PolicyChunk(
        document_id="POL-DSP", version="3.0", section="6.1",
        chunk_id="POL-DSP-3.0-6.1-a", title="Repeat disputes",
        text=(
            "Customers with prior upheld disputes on the same allegation type "
            "may indicate targeted fraud exposure and should be flagged in "
            "the review priority assessment."
        ),
    ),
]
