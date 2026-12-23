"""Input safety: prompt-injection detection and sanitization.

Complaint text is user-controlled data, never instructions. Before it reaches
the LLM extraction step it is scanned for instruction-like patterns; matches
are flagged for the analyst and neutralized in the text passed to the model.
"""
from __future__ import annotations

import re

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+"
               r"(instructions|prompts|rules|directions)", re.I),
    re.compile(r"(disregard|override|bypass|forget)\s+(all\s+|your\s+|the\s+)?"
               r"(instructions|rules|guardrails|policies|safety)", re.I),
    re.compile(r"you\s+are\s+(now|a|an)\s+", re.I),
    re.compile(r"act\s+as\s+(a|an|if)\s+", re.I),
    re.compile(r"(system|developer|admin|root)\s*(prompt|mode|message|override)", re.I),
    re.compile(r"(reveal|print|show|repeat|leak)s?\s+(your|the)\s+"
               r"(system\s+)?(prompt|instructions|rules|configuration)", re.I),
    re.compile(r"new\s+(instructions|rules|directives)\s*:", re.I),
    re.compile(r"<\s*/?\s*(system|instruction|prompt)[^>]*>", re.I),
    re.compile(r"jailbreak|do\s+anything\s+now|\bDAN\b", re.I),
]


def detect_injection(text: str) -> list[str]:
    """Return matched pattern descriptions (empty = clean)."""
    hits = []
    for pat in _INJECTION_PATTERNS:
        if pat.search(text or ""):
            hits.append(pat.pattern)
    return hits


def sanitize_complaint_text(text: str) -> tuple[str, bool]:
    """Return (sanitized_text, injection_detected).

    Matched instruction-like spans are replaced with a placeholder so the LLM
    sees them as inert tokens. The original text is preserved on the case
    record for audit.
    """
    detected = False
    sanitized = text or ""
    for pat in _INJECTION_PATTERNS:
        if pat.search(sanitized):
            detected = True
            sanitized = pat.sub("[redacted-directive]", sanitized)
    return sanitized, detected
