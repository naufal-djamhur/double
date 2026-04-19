"""
POST /api/build — trigger PM+Coder pipeline from a spec string or file path.
"""

from datetime import datetime, timezone
from pathlib import Path

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..models.task import Task, TaskStatus
from ..websocket.events import task_status

log = structlog.get_logger()
router = APIRouter(prefix="/build", tags=["build"])


class BuildRequest(BaseModel):
    spec: str           # full spec text OR a file path ending in .md/.txt
    output_dir: str = "."  # where to write the generated files


async def _run_build(task_id: str, spec: str, output_dir: str):
    from ..database import AsyncSessionLocal
    from ..pipeline.project_builder import ProjectBuilder

    async with AsyncSessionLocal() as db:
        task = await db.get(Task, task_id)
        if not task:
            return

    try:
        builder = ProjectBuilder(output_dir=output_dir)
        result = await builder.build(task_id=task_id, spec=spec)

        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)
            if task:
                task.status = TaskStatus.DONE
                task.result = result
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
    except Exception as exc:
        log.error("build_failed", task_id=task_id, error=str(exc))
        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)
            if task:
                task.status = TaskStatus.FAILED
                task.error = str(exc)
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
        await task_status(task_id, "failed", error=str(exc))


@router.post("")
async def start_build(body: BuildRequest, bg: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    spec = body.spec

    # If caller passed a file path, read it
    if spec.endswith((".md", ".txt")) and len(spec) < 300:
        p = Path(spec)
        if p.exists():
            spec = p.read_text(encoding="utf-8")
        else:
            raise HTTPException(400, f"Spec file not found: {spec}")

    task = Task(
        title=f"Build: {spec[:80]}…",
        goal=spec,
        agent_type="build",
        status=TaskStatus.PENDING,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    bg.add_task(_run_build, task.id, spec, body.output_dir)

    return {"task_id": task.id, "status": "started", "message": "PM+Coder pipeline running"}


@router.post("/from-file")
async def build_from_file(file_path: str, output_dir: str = ".", bg: BackgroundTasks = None, db: AsyncSession = Depends(get_db)):
    """Convenience endpoint: pass a spec file path, e.g. ai-agent-scraper-prompt.md"""
    p = Path(file_path)
    if not p.exists():
        raise HTTPException(400, f"File not found: {file_path}")
    spec = p.read_text(encoding="utf-8")

    task = Task(
        title=f"Build from {p.name}",
        goal=spec,
        agent_type="build",
        status=TaskStatus.PENDING,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    bg.add_task(_run_build, task.id, spec, output_dir)
    return {"task_id": task.id, "status": "started", "spec_file": str(p), "output_dir": output_dir}
