from pathlib import Path
from typing import Any

from .base import BaseAgent
from ..models.task import AgentType
from ..tools.file_tools import FILE_TOOLS
from ..tools.shell_tools import SHELL_TOOLS
from ..websocket.events import agent_message


_PROMPT = (Path(__file__).parent / "prompts" / "coder_system.md").read_text(encoding="utf-8")
_TASK_PROMPT = (Path(__file__).parent / "prompts" / "coder_task.md").read_text(encoding="utf-8")

# Tokens to reserve for the generated file — keep context_files under this
_MAX_CONTEXT_CHARS = 3000


class CodingAgent(BaseAgent):
    agent_type = AgentType.CODING
    system_prompt = _PROMPT

    def __init__(self) -> None:
        from ..config import config
        super().__init__(model=config.agent_coding_model)

    def _register_tools(self) -> None:
        for t in FILE_TOOLS + SHELL_TOOLS:
            self.tools.register(t["name"], t["description"], t["parameters"], t["fn"])

        async def code_lint(task_id: str, path: str, **_) -> dict:
            from ..tools.shell_tools import shell_exec
            return await shell_exec(task_id, f"python -m ruff check {path} --fix")

        self.tools.register("code_lint", "Lint Python file with ruff", {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        }, code_lint)

        async def done(task_id: str, result: Any = None, reason: str = "", **_):
            return result or reason

        self.tools.register("done", "Signal task completion", {
            "type": "object",
            "properties": {"result": {}, "reason": {"type": "string"}},
        }, done)

    async def run(self, task_id: str, goal: str, **kwargs) -> Any:
        await agent_message(task_id, "coding", f"Starting: {goal}")
        result, tokens = await self.react_loop(task_id, goal)
        await agent_message(task_id, "coding", f"Done. Tokens: {tokens}")
        return result

    async def implement_task(self, task_id: str, sub_task: dict, output_dir: str = ".") -> dict:
        """
        Implement a single atomic task (one file).
        sub_task keys: title, description, file_path, context_files
        """
        title = sub_task.get("title", "")
        description = sub_task.get("description", "")
        file_path = sub_task.get("file_path", "")
        context_files: list[str] = sub_task.get("context_files", [])

        await agent_message(task_id, "coding", f"[{title}] Writing {file_path}…")

        # Build context block from existing files (truncated to fit ctx window)
        context_block = ""
        total_chars = 0
        for cf in context_files:
            full_path = Path(output_dir) / cf
            if full_path.exists():
                content = full_path.read_text(encoding="utf-8", errors="replace")
                snippet = content[:800]  # max 800 chars per context file
                if total_chars + len(snippet) > _MAX_CONTEXT_CHARS:
                    break
                context_block += f"\n\n--- {cf} ---\n{snippet}"
                total_chars += len(snippet)

        goal = (
            f"Task: {title}\n\n"
            f"File to write: {output_dir}/{file_path}\n\n"
            f"Instructions:\n{description}"
        )
        if context_block:
            goal += f"\n\nExisting files for reference:{context_block}"

        result, tokens = await self.react_loop(task_id, goal, context={"system": _TASK_PROMPT})
        await agent_message(task_id, "coding", f"[{title}] Done ({tokens} tokens)")
        return {"file": file_path, "tokens": tokens, "result": result}
