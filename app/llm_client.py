"""LLM abstraction.

`MockLLM` is a deterministic, offline implementation used by default and in
tests so the whole system runs without external credentials. `GeminiLLM`
uses google-genai structured output when a GOOGLE_API_KEY is configured.
"""
from __future__ import annotations

import json
import re
from typing import Optional, Protocol

from . import settings
from .models import AllegationType, ComplaintExtraction, ComplaintSubmission

_KNOWN_CITIES = [
    "bengaluru", "bangalore", "mumbai", "delhi", "chennai", "hyderabad",
    "pune", "kolkata", "jaipur", "ahmedabad", "kochi", "lucknow",
]

_UNAUTHORIZED_PAT = re.compile(
    r"(did not (authori[sz]e|make|initiate)|unauthori[sz]ed|not (made|done) by me|"
    r"fraudulent|stolen card|card (was )?stolen)", re.I)
_DUPLICATE_PAT = re.compile(
    r"(charged twice|double.?charged|duplicate|debited (twice|two times)|"
    r"two (transactions|debits|charges))", re.I)
_SUSPICIOUS_PAT = re.compile(
    r"(suspicious|"
    r"(do(es)?\s+not|don'?t|did\s+not|didn'?t)\s+recognize|"
    r"unknown\s+(transaction|charge|merchant)|"
    r"never\s+(heard|shopped)|"
    r"(did|do)\s+(n'?t\s+|not\s+)?(make|do)\s+this)", re.I)
_AMOUNT_PAT = re.compile(
    r"(?:₹|rs\.?|inr)\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.I)
_MERCHANT_PAT = re.compile(
    r"(?:at|from|merchant|store)\s+([A-Z][A-Za-z&]+(?:\s+[A-Z][A-Za-z&]+)*)")


class LLMClient(Protocol):
    def extract_complaint(self, submission: ComplaintSubmission) -> ComplaintExtraction:
        ...

    def summarize_report(self, facts: dict) -> str:
        ...


class MockLLM:
    """Deterministic rule-based stand-in for an LLM."""

    def extract_complaint(self, submission: ComplaintSubmission) -> ComplaintExtraction:
        text = submission.complaint_text or ""
        lower = text.lower()

        allegation = submission.allegation_type
        if allegation is None:
            if _UNAUTHORIZED_PAT.search(text):
                allegation = AllegationType.UNAUTHORIZED
            elif _DUPLICATE_PAT.search(text):
                allegation = AllegationType.DUPLICATE
            elif _SUSPICIOUS_PAT.search(text):
                allegation = AllegationType.SUSPICIOUS
            else:
                allegation = AllegationType.SUSPICIOUS

        amount: Optional[float] = None
        m = _AMOUNT_PAT.search(text)
        if m:
            amount = float(m.group(1).replace(",", ""))

        cities = [c.title() for c in _KNOWN_CITIES if c in lower]
        # Normalise the common alias.
        cities = ["Bengaluru" if c == "Bangalore" else c for c in cities]
        claimed_location = submission.reported_location or (cities[0] if cities else None)

        merchants = _MERCHANT_PAT.findall(text)

        unknown_fields: list[str] = []
        if amount is None:
            unknown_fields.append("amount")
        if claimed_location is None:
            unknown_fields.append("claimed_location")
        if not merchants:
            unknown_fields.append("merchant")

        article = "an" if allegation.value[0] in "aeiou" else "a"
        summary_bits = [f"Customer alleges {article} {allegation.value} transaction"]
        if amount is not None:
            summary_bits.append(f"of INR {amount:,.2f}")
        if claimed_location:
            summary_bits.append(f"while located in {claimed_location}")
        summary = " ".join(summary_bits) + "."

        return ComplaintExtraction(
            allegation_type=allegation,
            amount=amount,
            currency="INR" if amount is not None else None,
            claimed_location=claimed_location,
            merchant_mentions=merchants,
            facts={"complaint_text": text},
            unknown_fields=unknown_fields,
            validation_flags=[],
            summary=summary,
        )

    def summarize_report(self, facts: dict) -> str:
        parts = [f"{k}={v}" for k, v in facts.items()]
        return "Evidence summary: " + "; ".join(parts)


class GeminiLLM:
    """Gemini-backed implementation using structured JSON output."""

    def __init__(self) -> None:
        from google import genai  # lazy import; optional dependency surface
        self._client = genai.Client(api_key=settings.GOOGLE_API_KEY)
        self._model = settings.GEMINI_MODEL

    def extract_complaint(self, submission: ComplaintSubmission) -> ComplaintExtraction:
        from google.genai import types

        prompt = (
            "You are the complaint-intake assistant for FinTrust Bank. Extract "
            "structured facts from the dispute complaint below. Output JSON only.\n"
            f"allegation_type hint: {submission.allegation_type}\n"
            f"reported_location hint: {submission.reported_location}\n"
            f"complaint: {submission.complaint_text}\n"
            "Fields: allegation_type (unauthorized|duplicate|suspicious), amount, "
            "currency, claimed_location, merchant_mentions, facts (object), "
            "unknown_fields, validation_flags, summary."
        )
        resp = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ComplaintExtraction,
            ),
        )
        data = json.loads(resp.text)
        return ComplaintExtraction(**data)

    def summarize_report(self, facts: dict) -> str:
        resp = self._client.models.generate_content(
            model=self._model,
            contents=(
                "Summarise this fraud-dispute evidence for a bank analyst in two "
                f"sentences. Do not conclude fraud. Evidence: {json.dumps(facts)}"
            ),
        )
        return resp.text.strip()


_llm: Optional[LLMClient] = None


def get_llm() -> LLMClient:
    global _llm
    if _llm is None:
        mode = settings.resolved_llm_mode()
        _llm = GeminiLLM() if mode == "gemini" else MockLLM()
    return _llm


def reset_llm() -> None:
    """Tests call this after changing env settings."""
    global _llm
    _llm = None
