"""
Orchestrator — entry point for all task execution.

Flow:
  1. Memory Manager processes the user message
  2. Memory Manager builds personalized context
  3. Gateway classifies intent → routes to appropriate agent(s)
  4. Memory Manager stores the response
"""
from __future__ import annotations

import structlog

from ..models.task import AgentType
from ..database import AsyncSessionLocal

log = structlog.get_logger()


async def route_and_run(
    task_id: str,
    goal: str,
    agent_type: AgentType | str | None = None,
    file_path: str | None = None,
    filename: str | None = None,
    **kwargs,
) -> object:
    from .gateway import classify_and_route
    from ..memory.manager import memory_manager

    memory_context = ""

    # ── 1. Process user message through memory pipeline ──────────────────────
    try:
        async with AsyncSessionLocal() as db:
            await memory_manager.on_user_message(db, goal)
    except Exception as exc:
        log.warning("memory_ingest_error", error=str(exc))

    # ── 2. Build personalized context ────────────────────────────────────────
    try:
        async with AsyncSessionLocal() as db:
            memory_context = await memory_manager.build_context(db, query=goal)
    except Exception as exc:
        log.warning("memory_context_error", error=str(exc))

    # ── 3. Gateway classifies + routes ───────────────────────────────────────
    result = await classify_and_route(
        task_id=task_id,
        goal=goal,
        file_path=file_path,
        filename=filename,
        memory_context=memory_context,
        **kwargs,
    )

    # ── 4. Store assistant response in memory ────────────────────────────────
    try:
        result_text = result if isinstance(result, str) else str(result)
        if result_text and len(result_text) > 10:
            async with AsyncSessionLocal() as db:
                await memory_manager.on_assistant_message(db, result_text[:3000])
    except Exception as exc:
        log.warning("memory_store_response_error", error=str(exc))

    return result


# Keep for backward compatibility — no longer used internally
async def classify_intent(message: str) -> str:
    return AgentType.COCO
