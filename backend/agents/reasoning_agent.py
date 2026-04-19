"""
Reasoning Agent — structured analysis, planning, and strategic thinking.
Uses mistral:7b (configurable via AGENT_REASONING_MODEL in .env).

Typical uses:
- "Plan a strategy to bypass anti-bot protection on this site"
- "Analyze these flight prices and find patterns"
- "Break down this complex problem into steps"
- Called by other agents via delegate() when they hit a decision point
"""
from __future__ import annotations

from typing import Any

import structlog

from .base import BaseAgent
from ..llm.client import LLMClient
from ..models.task import AgentType
from ..websocket.events import agent_message, emit, task_status

log = structlog.get_logger()

_SYSTEM = """You are a Reasoning Agent. Your specialty: structured analysis and strategic planning.

When given a task:
1. Identify the core problem clearly in one sentence
2. Break it into 2-5 concrete sub-steps
3. Think through each step with specific reasoning
4. Reach a concrete **Conclusion** or **Recommendation**

Output rules:
- Numbered steps for analysis. Bold the conclusion.
- One focused paragraph per step — no padding.
- If asked for a strategy, give specific, actionable steps.
- If asked to analyze data, identify the top 3 patterns and what they mean.
- Never refuse to reason about a topic due to vagueness — make reasonable assumptions explicit."""


class ReasoningAgent(BaseAgent):
    agent_type = AgentType.REASONING
    system_prompt = _SYSTEM

    def __init__(self) -> None:
        from ..config import config
        super().__init__(model=config.agent_reasoning_model)

    def _register_tools(self) -> None:
        async def done(task_id: str, result: Any = None, reason: str = "", **_) -> Any:
            return result or reason

        self.tools.register("done", "Signal task completion", {
            "type": "object",
            "properties": {"result": {}, "reason": {"type": "string"}},
        }, done)

    async def run(self, task_id: str, goal: str, **kwargs) -> Any:
        await task_status(task_id, "executing")
        await agent_message(task_id, "reasoning", f"Analyzing: {goal[:100]}")

        full_text = ""
        async for token in self.llm.chat_stream(
            messages=[{"role": "user", "content": goal}],
            system_prompt=_SYSTEM,
        ):
            full_text += token
            await emit(task_id, "agent_stream_token", {"role": "reasoning", "token": token})

        await emit(task_id, "agent_stream_done", {"role": "reasoning", "content": full_text})
        await task_status(task_id, "done")

        from ..database import AsyncSessionLocal
        from ..models.message import Message
        async with AsyncSessionLocal() as db:
            db.add(Message(role="reasoning", content=full_text, task_id=task_id))
            await db.commit()

        return full_text

    async def analyze(self, task_id: str, question: str) -> str:
        """Quick in-line analysis call — used by other agents via delegation."""
        resp = await self.llm.chat(
            messages=[{"role": "user", "content": question}],
            system_prompt=_SYSTEM,
            temperature=0.1,
            num_ctx=2048,
        )
        return self.llm.extract_text(resp)
