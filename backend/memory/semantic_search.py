"""
Semantic Search — embeds text chunks and retrieves the most relevant ones
using cosine similarity.

Uses Ollama's embedding endpoint (nomic-embed-text or similar).
Falls back to TF-IDF–like keyword matching when embeddings aren't available.
"""
from __future__ import annotations

import json
import math
from typing import Optional

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import config
from .models import EmbeddingRecord

log = structlog.get_logger()

EMBED_MODEL = "nomic-embed-text"
EMBED_DIM = 768  # nomic-embed-text dimension


class SemanticSearch:
    """Manages text embeddings and semantic retrieval."""

    def __init__(self) -> None:
        self._embed_available: bool | None = None

    async def _check_embed_available(self) -> bool:
        """Check if the embedding model is available in Ollama."""
        if self._embed_available is not None:
            return self._embed_available
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(f"{config.ollama_base_url}/api/tags")
                models = [m["name"] for m in r.json().get("models", [])]
                self._embed_available = any(
                    EMBED_MODEL in m for m in models
                )
        except Exception:
            self._embed_available = False
        log.info("embed_check", available=self._embed_available)
        return self._embed_available

    async def _get_embedding(self, text: str) -> list[float] | None:
        """Get embedding vector from Ollama."""
        if not await self._check_embed_available():
            return None
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                r = await client.post(
                    f"{config.ollama_base_url}/api/embed",
                    json={"model": EMBED_MODEL, "input": text[:2000]},
                )
                r.raise_for_status()
                data = r.json()
                # Ollama returns {"embeddings": [[...]]}
                embeddings = data.get("embeddings", [])
                if embeddings:
                    return embeddings[0]
        except Exception as exc:
            log.warning("embed_error", error=str(exc))
        return None

    async def index(
        self,
        db: AsyncSession,
        text: str,
        source_type: str,
        source_id: str,
    ) -> EmbeddingRecord:
        """Embed and store a text chunk."""
        vec = await self._get_embedding(text)

        record = EmbeddingRecord(
            source_type=source_type,
            source_id=source_id,
            text=text[:2000],
            embedding=json.dumps(vec) if vec else None,
            model=EMBED_MODEL,
        )
        db.add(record)
        await db.flush()
        log.debug("semantic_indexed", source_type=source_type, has_vec=vec is not None)
        return record

    async def search(
        self,
        db: AsyncSession,
        query: str,
        limit: int = 5,
        source_type: str | None = None,
    ) -> list[dict]:
        """Find the most semantically similar stored texts.

        Returns list of {"text": ..., "score": ..., "source_type": ..., "source_id": ...}.
        """
        query_vec = await self._get_embedding(query)

        stmt = select(EmbeddingRecord)
        if source_type:
            stmt = stmt.where(EmbeddingRecord.source_type == source_type)
        stmt = stmt.limit(500)  # cap DB scan
        result = await db.execute(stmt)
        records = list(result.scalars().all())

        if not records:
            return []

        if query_vec:
            # Vector cosine similarity
            scored = []
            for rec in records:
                if not rec.embedding:
                    continue
                vec = json.loads(rec.embedding)
                score = _cosine_similarity(query_vec, vec)
                scored.append((rec, score))
            scored.sort(key=lambda x: x[1], reverse=True)
            return [
                {
                    "text": rec.text,
                    "score": round(score, 4),
                    "source_type": rec.source_type,
                    "source_id": rec.source_id,
                }
                for rec, score in scored[:limit]
            ]
        else:
            # Fallback: keyword overlap
            query_words = set(query.lower().split())
            scored = []
            for rec in records:
                rec_words = set(rec.text.lower().split())
                overlap = len(query_words & rec_words)
                if overlap > 0:
                    score = overlap / max(len(query_words), 1)
                    scored.append((rec, score))
            scored.sort(key=lambda x: x[1], reverse=True)
            return [
                {
                    "text": rec.text,
                    "score": round(score, 4),
                    "source_type": rec.source_type,
                    "source_id": rec.source_id,
                }
                for rec, score in scored[:limit]
            ]

    async def get_context_block(
        self,
        db: AsyncSession,
        query: str,
        limit: int = 3,
    ) -> str:
        """Build a context block of relevant past content."""
        results = await self.search(db, query, limit=limit)
        if not results:
            return ""

        lines = ["## Relevant Past Context"]
        for r in results:
            lines.append(f"- [{r['source_type']}] {r['text'][:300]}")
        return "\n".join(lines)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
