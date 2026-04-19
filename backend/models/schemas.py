from datetime import datetime
from typing import Any

from pydantic import BaseModel

from .task import AgentType, TaskStatus


# ── Task schemas ──────────────────────────────────────────────────────────────

class TaskCreate(BaseModel):
    goal: str
    agent_type: AgentType | None = None  # None = auto-route


class AgentStepOut(BaseModel):
    id: str
    iteration: int
    thought: str | None
    action: dict | None
    observation: str | None
    screenshot: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class TaskOut(BaseModel):
    id: str
    title: str
    goal: str
    agent_type: str
    status: str
    result: Any | None
    error: str | None
    current_step: int
    total_steps: int
    token_usage: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    steps: list[AgentStepOut] = []

    class Config:
        from_attributes = True


# ── Message schemas ───────────────────────────────────────────────────────────

class MessageCreate(BaseModel):
    content: str
    agent_type: AgentType | None = None  # force-route override


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    task_id: str | None
    created_at: datetime

    class Config:
        from_attributes = True


# ── Inter-agent message types ─────────────────────────────────────────────────

class TaskSpec(BaseModel):
    title: str
    goal: str
    requirements: list[str]
    acceptance_criteria: list[str]
    agent_type: AgentType


class ScrapeResult(BaseModel):
    task_id: str
    url: str
    records: list[dict[str, Any]]
    total_pages: int
    token_usage: int


class CodeOutput(BaseModel):
    task_id: str
    files_written: list[str]
    commands_run: list[str]
    output: str
    success: bool


# ── ReAct loop types ──────────────────────────────────────────────────────────

class Thought(BaseModel):
    text: str
    confidence: float = 1.0


class Action(BaseModel):
    tool: str
    parameters: dict[str, Any]


class Observation(BaseModel):
    success: bool
    result: Any
    error: str | None = None


class AgentStepData(BaseModel):
    iteration: int
    thought: Thought
    action: Action
    observation: Observation


# ── WebSocket event schemas ───────────────────────────────────────────────────

class WSEvent(BaseModel):
    event: str
    data: dict[str, Any]
