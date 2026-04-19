"""
Memory Manager — unified interface that ties together:
  ├─ Conversation History (persisted turns, sliding window)
  ├─ Entity Memory (people, projects, companies)
  ├─ Semantic Search (embeddings via Ollama)
  └─ Auto-extraction (LLM-powered fact mining)

Usage:
    from backend.memory.manager import memory_manager
    context = await memory_manager.build_context(db, user_message)
    # → inject `context` into agent system prompt
"""
from __future__ import annotations

import asyncio
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from .conversation_history import ConversationHistory
from .entity_memory import EntityMemory
from .semantic_search import SemanticSearch
from .auto_extraction import AutoExtractor

log = structlog.get_logger()


class MemoryManager:
    """Orchestrates all memory subsystems.

    The main entry points are:
      - ``on_user_message(db, message)`` — call when the user sends a message
      - ``on_assistant_message(db, message)`` — call when the assistant replies
      - ``build_context(db, query)`` — build a context block for the LLM
      - ``get_status(db)`` — get a summary of the memory state
    """

    def __init__(self, session_id: str = "default") -> None:
        self.session_id = session_id
        self.history = ConversationHistory(session_id)
        self.entities = EntityMemory()
        self.search = SemanticSearch()
        self.extractor = AutoExtractor()

    async def on_user_message(
        self,
        db: AsyncSession,
        message: str,
    ) -> dict[str, Any]:
        """Process a new user message through the memory pipeline.

        1. Store conversation turn
        2. Index for semantic search
        3. Auto-extract entities and facts (background-safe)
        """
        # 1. Store turn
        turn = await self.history.add_turn(db, role="user", content=message)
        await db.commit()

        # 2. Semantic index
        try:
            await self.search.index(
                db, text=message, source_type="conversation", source_id=turn.id
            )
            await db.commit()
        except Exception as exc:
            log.warning("memory_index_error", error=str(exc))

        # 3. Auto-extract in background — never block the main response
        turn_id = turn.id

        async def _bg_extract() -> None:
            try:
                from ..database import AsyncSessionLocal
                async with AsyncSessionLocal() as bg_db:
                    extraction = await self.extractor.extract(
                        bg_db, message=message, role="user", turn_id=turn_id
                    )
                    await bg_db.commit()
                    log.info(
                        "memory_user_message",
                        session=self.session_id,
                        turn_id=turn_id,
                        extracted=extraction,
                    )
            except Exception as exc:
                log.warning("memory_extract_error", error=str(exc))

        asyncio.create_task(_bg_extract())

        return {"turn_id": turn_id}

    async def on_assistant_message(
        self,
        db: AsyncSession,
        message: str,
    ) -> dict[str, Any]:
        """Process an assistant reply through the memory pipeline."""
        turn = await self.history.add_turn(db, role="assistant", content=message)
        await db.commit()

        # Index for semantic search
        try:
            await self.search.index(
                db, text=message, source_type="conversation", source_id=turn.id
            )
            await db.commit()
        except Exception as exc:
            log.warning("memory_index_error", error=str(exc))

        return {"turn_id": turn.id}

    async def build_context(
        self,
        db: AsyncSession,
        query: str,
        max_history_turns: int = 10,
        max_semantic_results: int = 3,
    ) -> str:
        """Build a personalized context block to inject before agent execution.

        Returns a string that can be prepended/appended to the system prompt
        containing:
          - Recent conversation history
          - Relevant past context (semantic search)
          - Known entities
          - Key facts
        """
        blocks: list[str] = []

        # 1. Recent conversation history
        try:
            recent = await self.history.get_recent(db, limit=max_history_turns)
            if recent:
                history_lines = ["## Recent Conversation"]
                for msg in recent[-6:]:  # Keep it concise
                    role = msg["role"].capitalize()
                    content = msg["content"][:200]
                    history_lines.append(f"**{role}**: {content}")
                blocks.append("\n".join(history_lines))
        except Exception as exc:
            log.warning("memory_history_error", error=str(exc))

        # 2. Semantic search for relevant past content
        try:
            semantic_ctx = await self.search.get_context_block(
                db, query=query, limit=max_semantic_results
            )
            if semantic_ctx:
                blocks.append(semantic_ctx)
        except Exception as exc:
            log.warning("memory_semantic_error", error=str(exc))

        # 3. Entity context
        try:
            entity_ctx = await self.entities.get_context_block(db, limit=8)
            if entity_ctx:
                blocks.append(entity_ctx)
        except Exception as exc:
            log.warning("memory_entity_error", error=str(exc))

        # 4. Facts context
        try:
            facts_ctx = await self.extractor.get_facts_context_block(db, limit=8)
            if facts_ctx:
                blocks.append(facts_ctx)
        except Exception as exc:
            log.warning("memory_facts_error", error=str(exc))

        if not blocks:
            return ""

        return (
            "---\n"
            "# 🧠 Memory Context (auto-injected)\n"
            "Use this context to personalize your response. "
            "Reference known entities and facts naturally.\n\n"
            + "\n\n".join(blocks)
            + "\n---"
        )

    async def get_status(self, db: AsyncSession) -> dict[str, Any]:
        """Get a summary of the memory state."""
        history_stats = await self.history.get_summary_stats(db)
        entities = await self.entities.get_all(db)
        facts = await self.extractor.get_facts(db, limit=50)

        return {
            "session_id": self.session_id,
            "conversation": history_stats,
            "entities": {
                "total": len(entities),
                "items": [
                    {
                        "name": e.name,
                        "type": e.entity_type,
                        "description": e.description,
                        "mentions": e.mention_count,
                    }
                    for e in entities[:20]
                ],
            },
            "facts": {
                "total": len(facts),
                "items": facts[:20],
            },
        }

    async def clear_all(self, db: AsyncSession) -> dict[str, int]:
        """Clear all memory for this session."""
        deleted_turns = await self.history.clear(db)
        # entities and facts are shared across sessions — don't delete
        await db.commit()
        return {"deleted_turns": deleted_turns}


# ── Global singleton ──────────────────────────────────────────────────────
memory_manager = MemoryManager()
