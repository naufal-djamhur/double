from typing import Any
from .manager import manager


async def emit(task_id: str, event: str, data: dict[str, Any]) -> None:
    await manager.broadcast({"event": event, "task_id": task_id, **data})


async def task_status(task_id: str, status: str, **extra) -> None:
    await emit(task_id, "task_status_changed", {"status": status, **extra})


async def agent_message(task_id: str, role: str, content: str) -> None:
    await emit(task_id, "agent_message", {"role": role, "content": content})


async def agent_handoff(task_id: str, from_agent: str, to_agent: str, records_count: int = 0) -> None:
    await emit(task_id, "agent_handoff", {
        "from_agent": from_agent,
        "to_agent": to_agent,
        "records_count": records_count,
    })


async def qa_check(task_id: str, check: str, status: str, details: str) -> None:
    await emit(task_id, "qa_check", {"check": check, "status": status, "details": details})
