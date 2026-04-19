import json
from typing import Any

import structlog

from ..database import AsyncSessionLocal
from ..models.task import Task

log = structlog.get_logger()


async def save_checkpoint(task_id: str, state: dict[str, Any]) -> None:
    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if task:
            task.checkpoint = state
            await db.commit()
            log.debug("checkpoint_saved", task_id=task_id)


async def load_checkpoint(task_id: str) -> dict[str, Any] | None:
    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if task and task.checkpoint:
            return task.checkpoint
    return None


async def clear_checkpoint(task_id: str) -> None:
    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if task:
            task.checkpoint = None
            await db.commit()
