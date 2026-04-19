from abc import ABC, abstractmethod
from typing import Any

import structlog

from ..config import config
from ..llm.client import LLMClient, llm
from ..models.schemas import Action, AgentStepData, Observation, Thought
from ..models.task import AgentType, TaskStatus
from ..tools.registry import ToolRegistry
from ..websocket.events import emit

log = structlog.get_logger()


class BaseAgent(ABC):
    agent_type: AgentType
    system_prompt: str = ""

    def __init__(self, model: str | None = None) -> None:
        self.llm: LLMClient = LLMClient(model=model) if model else llm
        self.tools: ToolRegistry = ToolRegistry()
        self._register_tools()

    @abstractmethod
    def _register_tools(self) -> None:
        pass

    @abstractmethod
    async def run(self, task_id: str, goal: str, **kwargs) -> Any:
        pass

    async def react_loop(
        self,
        task_id: str,
        goal: str,
        context: dict[str, Any] | None = None,
    ) -> tuple[Any, int]:
        """
        Core ReAct loop: Reason → Act → Observe until done or max_iterations.
        Returns (result, total_tokens_used).
        """
        messages: list[dict] = []
        total_tokens = 0
        result = None

        user_content = f"Goal: {goal}"
        if context:
            user_content += f"\n\nContext:\n{context}"
        messages.append({"role": "user", "content": user_content})

        for iteration in range(config.max_iterations):
            await emit(task_id, "agent_thinking", {"iteration": iteration + 1, "task_id": task_id})

            # Reason + choose tool
            response = await self.llm.chat(
                messages=messages,
                system_prompt=self.system_prompt,
                tools=self.tools.schemas(),
            )
            total_tokens += self.llm.token_usage(response)

            tool_calls = self.llm.extract_tool_calls(response)
            thought_text = self.llm.extract_text(response)

            thought = Thought(text=thought_text or "(tool call)")
            await emit(task_id, "agent_thinking", {"thought": thought_text, "iteration": iteration + 1})

            # No tool call → treat response as final answer
            if not tool_calls:
                log.info("react_no_tool_call", task_id=task_id, iteration=iteration)
                result = thought_text
                break

            tool_call = tool_calls[0]
            action = Action(tool=tool_call["tool"], parameters=tool_call.get("parameters", {}))
            await emit(task_id, "agent_action", {"action": action.model_dump(), "iteration": iteration + 1})

            # Execute tool
            observation = await self._execute_tool(task_id, action)
            await emit(task_id, "agent_observation", {"observation": observation.model_dump(), "iteration": iteration + 1})

            step = AgentStepData(
                iteration=iteration + 1,
                thought=thought,
                action=action,
                observation=observation,
            )
            await self._persist_step(task_id, step)

            # Append assistant turn + tool result to messages
            messages.append({"role": "assistant", "content": thought_text or "", "tool_calls": [
                {"id": f"call_{iteration}", "type": "function", "function": {
                    "name": action.tool,
                    "arguments": str(action.parameters),
                }}
            ]})
            messages.append({
                "role": "tool",
                "tool_call_id": f"call_{iteration}",
                "content": str(observation.result) if observation.success else f"Error: {observation.error}",
            })

            # Check for done signal
            if action.tool == "done":
                result = observation.result
                break

            if not observation.success:
                retries = sum(1 for m in messages if '"role": "tool"' in str(m) and "Error" in str(m))
                if retries >= config.max_retries:
                    log.warning("max_retries_reached", task_id=task_id)
                    break

        return result, total_tokens

    async def _execute_tool(self, task_id: str, action: Action) -> Observation:
        try:
            fn = self.tools.get(action.tool)
            if fn is None:
                return Observation(success=False, result=None, error=f"Unknown tool: {action.tool}")
            result = await fn(task_id=task_id, **action.parameters)
            return Observation(success=True, result=result)
        except Exception as exc:
            log.warning("tool_error", tool=action.tool, error=str(exc))
            return Observation(success=False, result=None, error=str(exc))

    async def delegate(self, task_id: str, subtask_goal: str, to_agent: str) -> Any:
        """Delegate a subtask to another agent. Used for agent-to-agent communication."""
        from .agent_pool import agent_pool
        from ..websocket.events import agent_handoff
        log.info("agent_delegate", from_agent=str(self.agent_type), to_agent=to_agent, task_id=task_id)
        await agent_handoff(task_id, str(self.agent_type), to_agent)
        return await agent_pool.run(to_agent, task_id=task_id, goal=subtask_goal)

    async def _persist_step(self, task_id: str, step: AgentStepData) -> None:
        from ..database import AsyncSessionLocal
        from ..models.task import AgentStep

        async with AsyncSessionLocal() as db:
            db_step = AgentStep(
                task_id=task_id,
                iteration=step.iteration,
                thought=step.thought.text,
                action=step.action.model_dump(),
                observation=str(step.observation.result),
            )
            db.add(db_step)
            await db.commit()
