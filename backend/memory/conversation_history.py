"""
Conversation History — stores and retrieves conversation turns
with a sliding-window approach for context injection.
"""
from __future__ import annotations

from typing import Optional

import structlog
from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ConversationTurn

log = structlog.get_logger()

# Default limits
DEFAULT_WINDOW = 20  # last N turns to include
MAX_TOKEN_BUDGET = 4000  # rough token cap for context


class ConversationHistory:
    """Manages conversation persistence and retrieval."""

    def __init__(self, session_id: str = "default") -> None:
        self.session_id = session_id

    async def add_turn(
        self,
        db: AsyncSession,
        role: str,
        content: str,
        token_count: int = 0,
    ) -> ConversationTurn:
        """Persist a new conversation turn."""
        turn = ConversationTurn(
            session_id=self.session_id,
            role=role,
            content=content,
            token_count=token_count or _estimate_tokens(content),
        )
        db.add(turn)
        await db.flush()
        return turn

    async def get_recent(
        self,
        db: AsyncSession,
        limit: int = DEFAULT_WINDOW,
        max_tokens: int = MAX_TOKEN_BUDGET,
    ) -> list[dict]:
        """Get the most recent turns within a token budget.

        Returns a list of  {"role": ..., "content": ...}  dicts suitable
        for injecting into an LLM messages array.
        """
        result = await db.execute(
            select(ConversationTurn)
            .where(ConversationTurn.session_id == self.session_id)
            .order_by(ConversationTurn.created_at.desc())
            .limit(limit)
        )
        turns = list(reversed(result.scalars().all()))

        # Trim to fit token budget (newest first)
        messages: list[dict] = []
        budget = max_tokens
        for turn in reversed(turns):
            if budget <= 0:
                break
            budget -= turn.token_count or _estimate_tokens(turn.content)
            messages.insert(0, {"role": turn.role, "content": turn.content})

        return messages

    async def get_summary_stats(self, db: AsyncSession) -> dict:
        """Get stats about the conversation history."""
        count_result = await db.execute(
            select(sa_func.count(ConversationTurn.id))
            .where(ConversationTurn.session_id == self.session_id)
        )
        total_turns = count_result.scalar() or 0

        token_result = await db.execute(
            select(sa_func.sum(ConversationTurn.token_count))
            .where(ConversationTurn.session_id == self.session_id)
        )
        total_tokens = token_result.scalar() or 0

        return {
            "session_id": self.session_id,
            "total_turns": total_turns,
            "total_tokens": total_tokens,
        }

    async def clear(self, db: AsyncSession) -> int:
        """Delete all turns in this session. Returns count deleted."""
        from sqlalchemy import delete
        result = await db.execute(
            delete(ConversationTurn)
            .where(ConversationTurn.session_id == self.session_id)
        )
        await db.flush()
        return result.rowcount  # type: ignore[return-value]


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token for English."""
    return max(1, len(text) // 4)
