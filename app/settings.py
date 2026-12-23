"""Settings: API keys and runtime configuration.

Reads from the environment / `.env` file. `GOOGLE_API_KEY` is only needed
for the Gemini-backed LLM/embeddings; the default mock modes need no keys.
"""
from __future__ import annotations

import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# LLM mode: "auto" (default), "gemini" or "mock".
# auto -> gemini when GOOGLE_API_KEY is set, otherwise deterministic mock.
LLM_MODE = os.getenv("LLM_MODE", "auto").lower()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

# Investigation runtime: "langgraph" (default) or "adk".
DEFAULT_RUNTIME = os.getenv("INVESTIGATION_RUNTIME", "langgraph").lower()

# Append-only audit events are also mirrored to this JSONL file (empty = off).
AUDIT_LOG_FILE = os.getenv("AUDIT_LOG_FILE", "audit_log.jsonl")


def resolved_llm_mode() -> str:
    if LLM_MODE in ("gemini", "mock"):
        return LLM_MODE
    return "gemini" if GOOGLE_API_KEY else "mock"
