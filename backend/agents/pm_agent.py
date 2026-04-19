import json
import re
from pathlib import Path
from typing import Any

from .base import BaseAgent
from ..models.task import AgentType
from ..tools.file_tools import FILE_TOOLS
from ..websocket.events import agent_message


_PROMPT = (Path(__file__).parent / "prompts" / "pm_system.md").read_text(encoding="utf-8")
_DECOMPOSE_PROMPT = (Path(__file__).parent / "prompts" / "pm_decompose.md").read_text(encoding="utf-8")


class PMAgent(BaseAgent):
    agent_type = AgentType.PM
    system_prompt = _PROMPT

    def _register_tools(self) -> None:
        for t in FILE_TOOLS:
            self.tools.register(t["name"], t["description"], t["parameters"], t["fn"])

        async def create_task_spec(task_id: str, title: str, goal: str, requirements: list,
                                   acceptance_criteria: list, target_agent: str = "coding", **_):
            return {
                "title": title, "goal": goal,
                "requirements": requirements,
                "acceptance_criteria": acceptance_criteria,
                "target_agent": target_agent,
            }

        self.tools.register(
            "create_task_spec",
            "Output a structured task specification",
            {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "goal": {"type": "string"},
                    "requirements": {"type": "array", "items": {"type": "string"}},
                    "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
                    "target_agent": {"type": "string", "enum": ["coding", "scraping"]},
                },
                "required": ["title", "goal", "requirements", "acceptance_criteria"],
            },
            create_task_spec,
        )

        async def done(task_id: str, result: Any = None, reason: str = "", **_):
            return result or reason

        self.tools.register("done", "Signal task completion", {
            "type": "object",
            "properties": {"result": {}, "reason": {"type": "string"}},
        }, done)

    async def run(self, task_id: str, goal: str, **kwargs) -> Any:
        """Single streaming LLM call — no ReAct loop overhead."""
        import structlog
        from ..websocket.events import emit
        from ..database import AsyncSessionLocal
        from ..models.message import Message

        log = structlog.get_logger()
        log.info("pm_run_start", task_id=task_id, goal=goal[:80])

        full_text = ""
        try:
            async for token in self.llm.chat_stream(
                messages=[{"role": "user", "content": goal}],
                system_prompt=self.system_prompt,
            ):
                full_text += token
                await emit(task_id, "agent_stream_token", {"role": "pm", "token": token})

            log.info("pm_run_done", task_id=task_id, chars=len(full_text))

        except Exception as exc:
            log.error("pm_run_error", task_id=task_id, error=str(exc))
            # Emit partial content + error so user sees what was generated
            if full_text:
                full_text += f"\n\n---\n⚠️ Generation stopped: {exc}"
            else:
                full_text = f"⚠️ PM Agent error: {exc}"
            await emit(task_id, "error_occurred", {"type": "pm_error", "message": str(exc)})

        await emit(task_id, "agent_stream_done", {"role": "pm", "content": full_text})

        async with AsyncSessionLocal() as db:
            db.add(Message(role="pm", content=full_text, task_id=task_id))
            await db.commit()

        return full_text

    async def decompose_spec(self, task_id: str, spec: str) -> list[dict]:
        """Break a full project spec into an ordered list of atomic file-level tasks."""
        await agent_message(task_id, "pm", "Decomposing spec into atomic tasks…")

        # Chunk spec if too long — send first 6000 chars (fits in 4096 ctx with prompt)
        spec_chunk = spec[:6000]

        response = await self.llm.chat(
            messages=[{"role": "user", "content": f"Project specification:\n\n{spec_chunk}"}],
            system_prompt=_DECOMPOSE_PROMPT,
            temperature=0.1,
        )
        raw = self.llm.extract_text(response)

        # Strip markdown fences
        fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
        if fence:
            raw = fence.group(1)
        arr = re.search(r"\[[\s\S]*\]", raw)
        if arr:
            try:
                tasks = json.loads(arr.group(0))
                await agent_message(task_id, "pm", f"Generated {len(tasks)} tasks.")
                return tasks
            except json.JSONDecodeError:
                pass

        await agent_message(task_id, "pm", "Warning: could not parse task list, returning empty.")
        return []
