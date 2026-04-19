"""Teaching skill: adaptive learning, quizzes, and curriculum generation."""
from __future__ import annotations

from typing import Any

import structlog

from ...llm.client import LLMClient
from ...config import config as _cfg
llm = LLMClient(model=_cfg.agent_coco_model)
from ...websocket.events import agent_message, emit

log = structlog.get_logger()

_TEACH_PROMPT = """You are a Teaching Agent. Your job: explain the topic clearly and get straight to the point.

- No warm-up. Start with the explanation immediately.
- Match depth to complexity: simple = 2-4 sentences; complex = structured breakdown with headers.
- Use a code example only if it meaningfully clarifies, not by default.
- Bullet points for lists. Code blocks for code. Plain prose for conceptual explanations.
- Beginner: skip jargon, use analogies. Intermediate/Advanced: assume basics, go deeper.
- Never end with "Does that make sense?" unless the user asked for an interactive session."""

_QUIZ_PROMPT = """You are Coco, giving the user a quiz.
Generate 3-5 questions appropriate to their level.
For each question: state it clearly, wait for the answer, then evaluate it.
Be encouraging. For wrong answers: explain why and give the correct answer.
For right answers: confirm and briefly reinforce the concept."""

_CURRICULUM_PROMPT = """You are Coco, building a personalized learning curriculum.
Create a structured learning path that:
1. Starts where the learner is now
2. Has clear weekly/daily milestones
3. Includes practice exercises and projects
4. Lists resources (books, websites, tools) for each stage
5. Has a realistic timeline

Format as a clear, actionable plan the learner can follow immediately."""


async def run_teaching(
    task_id: str,
    goal: str,
    mode: str = "explain",
    level: str = "beginner",
    history: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Teach a topic.
    mode: explain | quiz | curriculum
    level: beginner | intermediate | advanced
    history: prior conversation turns for context
    """
    mode_labels = {
        "explain": "explaining",
        "quiz": "creating a quiz",
        "curriculum": "building a curriculum",
    }
    await agent_message(task_id, "coco", f"{mode_labels.get(mode, 'working on')} **{goal}**…")
    await emit(task_id, "task_status_changed", {"status": "executing"})

    system = {
        "explain": _TEACH_PROMPT,
        "quiz": _QUIZ_PROMPT,
        "curriculum": _CURRICULUM_PROMPT,
    }.get(mode, _TEACH_PROMPT)

    user_content = _build_user_message(goal, mode, level)

    messages: list[dict] = []
    if history:
        messages.extend(history[-6:])  # last 6 turns for context
    messages.append({"role": "user", "content": user_content})

    full_text = ""
    async for token in llm.chat_stream(
        messages=messages,
        system_prompt=system,
    ):
        full_text += token
        await emit(task_id, "agent_stream_token", {"role": "teacher", "token": token})

    await emit(task_id, "agent_stream_done", {"role": "teacher", "content": full_text})

    return {"response": full_text, "mode": mode, "topic": goal, "level": level}


def _build_user_message(goal: str, mode: str, level: str) -> str:
    level_tag = f" (level: {level})" if level != "beginner" else ""
    if mode == "explain":
        return f"Explain: {goal}{level_tag}"
    if mode == "quiz":
        return f"Quiz me on: {goal}{level_tag}. Generate 3-5 questions. Start with the first."
    if mode == "curriculum":
        return f"Build a learning curriculum for: {goal}{level_tag}. Make it actionable."
    return f"{goal}{level_tag}"
