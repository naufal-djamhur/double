import asyncio
from datetime import datetime, timezone
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..agents.orchestrator import route_and_run
from ..database import get_db
from ..models.schemas import TaskCreate, TaskOut
from ..models.task import AgentType, Task, TaskStatus
from ..websocket.events import task_status

log = structlog.get_logger()
router = APIRouter(prefix="/tasks", tags=["tasks"])


async def _run_task(task_id: str, goal: str, agent_type: AgentType | None, kwargs: dict):
    from ..database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if not task:
            return
        task.status = TaskStatus.PLANNING
        await db.commit()

    try:
        result = await route_and_run(task_id, goal, agent_type, **kwargs)

        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)
            if task:
                task.status = TaskStatus.DONE
                task.result = result if isinstance(result, dict) else {"output": str(result)}
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
    except Exception as exc:
        log.error("task_failed", task_id=task_id, error=str(exc))
        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)
            if task:
                task.status = TaskStatus.FAILED
                task.error = str(exc)
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
        await task_status(task_id, "failed", error=str(exc))


@router.post("", response_model=TaskOut)
async def create_task(body: TaskCreate, bg: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    task = Task(
        title=body.goal[:100],
        goal=body.goal,
        agent_type=body.agent_type or "auto",
        status=TaskStatus.PENDING,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    bg.add_task(_run_task, task.id, body.goal, body.agent_type, {})
    return task


@router.get("", response_model=list[TaskOut])
async def list_tasks(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Task).options(selectinload(Task.steps)).order_by(Task.created_at.desc()).limit(50)
    )
    return result.scalars().all()


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await db.get(Task, task_id, options=[selectinload(Task.steps)])
    if not task:
        raise HTTPException(404, "Task not found")
    return task


@router.post("/{task_id}/cancel")
async def cancel_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(404)
    task.status = TaskStatus.CANCELLED
    await db.commit()
    return {"ok": True}


@router.get("/{task_id}/download")
async def download_results(task_id: str, fmt: str = "json", db: AsyncSession = Depends(get_db)):
    from fastapi.responses import JSONResponse, Response
    task = await db.get(Task, task_id)
    if not task or not task.result:
        raise HTTPException(404)
    if fmt == "csv":
        import csv, io
        records = task.result.get("records", [task.result])
        buf = io.StringIO()
        if records:
            w = csv.DictWriter(buf, fieldnames=records[0].keys())
            w.writeheader()
            w.writerows(records)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={task_id}.csv"})
    return JSONResponse(task.result)
