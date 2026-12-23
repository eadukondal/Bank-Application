"""Policy retrieval (RAG) with citations and explicit abstention.

Default embedder is a deterministic hashed bag-of-words vector so the system
works fully offline; set EMBED_MODE=gemini with GOOGLE_API_KEY to use Gemini
embeddings instead.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Optional, Protocol

from .models import PolicyCitation, PolicyRetrieval
from .policy_corpus import POLICY_CHUNKS, PolicyChunk

_DIM = 256
_TOKEN_PAT = re.compile(r"[a-z0-9]+")
_DEFAULT_THRESHOLD = 0.15


def _tokens(text: str) -> list[str]:
    return _TOKEN_PAT.findall(text.lower())


class Embedder(Protocol):
    def embed(self, text: str) -> list[float]:
        ...


class HashEmbedder:
    """Deterministic hashed bag-of-words embedding."""

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * _DIM
        for tok in _tokens(text):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            vec[h % _DIM] += 1.0
        return vec


class GeminiEmbedder:
    def __init__(self) -> None:
        from google import genai
        self._client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY", ""))
        self._model = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")

    def embed(self, text: str) -> list[float]:
        resp = self._client.models.embed_content(model=self._model, contents=text)
        return list(resp.embeddings[0].values)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


_embedder: Optional[Embedder] = None
_index: Optional[list[tuple[PolicyChunk, list[float]]]] = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        mode = os.getenv("EMBED_MODE", "auto").lower()
        if mode == "gemini" or (mode == "auto" and os.getenv("GOOGLE_API_KEY")):
            _embedder = GeminiEmbedder()
        else:
            _embedder = HashEmbedder()
    return _embedder


def _get_index() -> list[tuple[PolicyChunk, list[float]]]:
    global _index
    if _index is None:
        emb = get_embedder()
        _index = [
            (chunk, emb.embed(f"{chunk.title} {chunk.text}"))
            for chunk in POLICY_CHUNKS
        ]
    return _index


def reset_index() -> None:
    """Tests call this after changing embed config."""
    global _index, _embedder
    _index = None
    _embedder = None


def retrieve_policy(
    query: str,
    top_k: int = 3,
    threshold: float = _DEFAULT_THRESHOLD,
) -> PolicyRetrieval:
    """Return cited policy passages, or an explicit abstention.

    Abstains (instead of guessing) when the query is empty or no chunk clears
    the similarity threshold.
    """
    if not query or not query.strip():
        return PolicyRetrieval(
            abstained=True,
            abstain_reason="empty query: no allegation or evidence context to retrieve against",
        )

    emb = get_embedder()
    qvec = emb.embed(query)
    scored = [
        (_cosine(qvec, cvec), chunk)
        for chunk, cvec in _get_index()
    ]
    scored.sort(key=lambda t: t[0], reverse=True)

    citations = [
        PolicyCitation(
            document_id=chunk.document_id,
            version=chunk.version,
            section=chunk.section,
            chunk_id=chunk.chunk_id,
            excerpt=chunk.text,
            score=round(score, 4),
        )
        for score, chunk in scored[:top_k]
        if score >= threshold
    ]

    if not citations:
        return PolicyRetrieval(
            abstained=True,
            abstain_reason=(
                f"no policy passage met similarity threshold {threshold} "
                "for this query"
            ),
        )
    return PolicyRetrieval(citations=citations)
