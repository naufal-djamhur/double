"""
ProjectBuilder: PM decomposes spec → Coder implements each file sequentially.

Flow:
  1. PMAgent.decompose_spec(spec) → ordered task list
  2. Save task list to DB as sub-tasks
  3. For each sub-task (in priority order, respecting dependencies):
       a. CodingAgent.implement_task(sub_task, output_dir)
       b. Mark sub-task done
       c. Emit progress via WebSocket
  4. Emit project_complete
"""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any

import structlog

from ..agents.pm_agent import PMAgent
from ..agents.coding_agent import CodingAgent
from ..database import AsyncSessionLocal
from ..models.task import Task, TaskStatus
from ..websocket.events import agent_message, emit, task_status

log = structlog.get_logger()


class ProjectBuilder:
    def __init__(self, output_dir: str = ".") -> None:
        self.pm = PMAgent()
        self.coder = CodingAgent()
        self.output_dir = output_dir

    async def build(self, task_id: str, spec: str) -> dict[str, Any]:
        await task_status(task_id, "planning")
        await agent_message(task_id, "pm", "Reading spec and generating task list…")

        # Phase 1: PM decomposes spec into ordered tasks
        sub_tasks = await self.pm.decompose_spec(task_id, spec)
        if not sub_tasks:
            await task_status(task_id, "failed", error="PM could not decompose spec")
            return {"error": "decomposition failed"}

        total = len(sub_tasks)
        await emit(task_id, "task_status_changed", {
            "status": "executing",
            "total_steps": total,
            "current_step": 0,
        })

        # Phase 2: Sort by priority / respect declared dependencies
        ordered = _topo_sort(sub_tasks)

        results: list[dict] = []
        failed: list[dict] = []
        completed_ids: set[str] = set()
        total_tokens = 0

        # Phase 3: Implement each file
        for i, sub_task in enumerate(ordered, 1):
            sub_id = sub_task.get("id", f"task-{i:03d}")

            # Ensure output directory exists
            file_path = sub_task.get("file_path", "")
            if file_path:
                full_dir = Path(self.output_dir) / Path(file_path).parent
                full_dir.mkdir(parents=True, exist_ok=True)

            await emit(task_id, "task_status_changed", {
                "status": "executing",
                "current_step": i,
                "total_steps": total,
                "current_file": file_path,
            })

            try:
                result = await self.coder.implement_task(
                    task_id=task_id,
                    sub_task=sub_task,
                    output_dir=self.output_dir,
                )
                results.append({**result, "sub_task_id": sub_id})
                total_tokens += result.get("tokens", 0)
                completed_ids.add(sub_id)
                log.info("sub_task_done", sub_id=sub_id, file=file_path, tokens=result.get("tokens"))
            except Exception as exc:
                log.error("sub_task_failed", sub_id=sub_id, error=str(exc))
                failed.append({"sub_task_id": sub_id, "file": file_path, "error": str(exc)})
                # Continue — don't abort the whole build on one failure

            # Persist progress
            await _update_task_progress(task_id, i, total, total_tokens)

        summary = {
            "files_written": [r["file"] for r in results],
            "failed": failed,
            "total_tasks": total,
            "completed": len(results),
            "total_tokens": total_tokens,
        }

        status = "done" if not failed else "done"  # partial success still = done
        await task_status(task_id, status, **summary)
        await agent_message(
            task_id, "coding",
            f"Build complete. {len(results)}/{total} files written. "
            f"{len(failed)} failed. {total_tokens} tokens used."
        )
        return summary


def _topo_sort(tasks: list[dict]) -> list[dict]:
    """Sort tasks by priority, respecting dependency order."""
    id_map = {t.get("id", f"task-{i:03d}"): t for i, t in enumerate(tasks)}
    visited: set[str] = set()
    result: list[dict] = []

    def visit(task_id: str):
        if task_id in visited:
            return
        visited.add(task_id)
        t = id_map.get(task_id)
        if not t:
            return
        for dep in t.get("dependencies", []):
            visit(dep)
        result.append(t)

    for tid in id_map:
        visit(tid)

    # Secondary sort by declared priority within the topo order
    result.sort(key=lambda t: t.get("priority", 99))
    return result


async def _update_task_progress(task_id: str, current: int, total: int, tokens: int) -> None:
    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if task:
            task.current_step = current
            task.total_steps = total
            task.token_usage = tokens
            await db.commit()
