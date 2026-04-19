import structlog
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..agents.orchestrator import route_and_run
from ..database import get_db
from ..models.message import Message
from ..models.schemas import MessageCreate, MessageOut
from ..models.task import AgentType, Task, TaskStatus

log = structlog.get_logger()
router = APIRouter(prefix="/chat", tags=["chat"])


class MessageCreateWithFile(MessageCreate):
    file_id: str | None = None
    file_path: str | None = None
    filename: str | None = None


@router.post("/message", response_model=MessageOut)
async def send_message(
    body: MessageCreateWithFile,
    bg: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    user_msg = Message(role="user", content=body.content)
    db.add(user_msg)
    await db.commit()
    await db.refresh(user_msg)

    task = Task(
        title=body.content[:100],
        goal=body.content,
        agent_type=AgentType.COCO,
        status=TaskStatus.PENDING,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    user_msg.task_id = task.id
    await db.commit()

    from .tasks import _run_task
    bg.add_task(_run_task, task.id, body.content, AgentType.COCO, {
        "file_path": body.file_path,
        "filename": body.filename,
    })

    return user_msg


@router.get("/messages", response_model=list[MessageOut])
async def get_messages(limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Message).order_by(Message.created_at.desc()).limit(limit)
    )
    messages = result.scalars().all()
    return list(reversed(messages))
