"""
Coco — the unified AI assistant agent.
Routes to specialized skills based on intent while maintaining a single,
consistent personality across all interactions.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import structlog

from .base import BaseAgent
from ..llm.client import LLMClient, llm
from ..models.task import AgentType
from ..websocket.events import agent_message, emit, task_status

log = structlog.get_logger()

_SYSTEM = (Path(__file__).parent / "prompts" / "coco_system.md").read_text(encoding="utf-8")

_INTENT_PROMPT = """Classify the user's message into ONE skill category.
Return JSON only — no other text.

Skills:
- chat: general conversation, opinions, simple questions, greetings
- research: research a topic, find information, web search, fact-check
- scrape: extract structured data from a SPECIFIC website URL
- document: analyze/summarize an uploaded file or document
- code: write, debug, explain, or review code
- pm: product planning, PRDs, user stories, feature specs, roadmaps
- teach: learn a topic, get an explanation, quiz, or learning plan
- build: build an entire project from scratch (multiple files)

Respond: {"skill": "<skill>", "confidence": 0.0-1.0}"""


class CocoAgent(BaseAgent):
    agent_type = AgentType.COCO
    system_prompt = _SYSTEM

    def __init__(self) -> None:
        from ..config import config
        super().__init__(model=config.agent_coco_model)

    def _register_tools(self) -> None:
        pass  # Coco uses skill modules, not the tool registry

    # ── Intent classification ─────────────────────────────────────────────────

    _SCRAPE_KW = {"scrape", "crawl", "extract from", "get data from", "harga", "price", "tokopedia",
                  "shopee", "lazada", "bukalapak", "booking", "website data"}
    _RESEARCH_KW = {"research", "find info", "look up", "search for", "what is", "who is",
                    "tell me about", "explain", "wikipedia", "berita", "news about"}
    _CODE_KW = {"write code", "debug", "fix bug", "implement", "function", "class", "script",
                "python", "javascript", "typescript", "sql", "program"}
    _TEACH_KW = {"teach", "explain", "how does", "what is", "learn", "understand", "logarithm",
                 "algorithm", "concept", "tutorial", "ajarkan", "jelaskan"}
    _PM_KW = {"prd", "product requirement", "user story", "roadmap", "feature spec", "backlog"}
    _BUILD_KW = {"build a", "create a project", "generate project", "scaffold"}

    def _fast_classify(self, message: str) -> str | None:
        low = message.lower()
        # URL present → scrape
        if re.search(r'https?://', message):
            return "scrape"
        if any(k in low for k in self._SCRAPE_KW):
            return "scrape"
        if any(k in low for k in self._PM_KW):
            return "pm"
        if any(k in low for k in self._BUILD_KW):
            return "build"
        if any(k in low for k in self._CODE_KW):
            return "code"
        if any(k in low for k in self._RESEARCH_KW):
            return "research"
        if any(k in low for k in self._TEACH_KW):
            return "teach"
        return None  # ambiguous — fall through to LLM

    async def _classify(self, message: str) -> str:
        fast = self._fast_classify(message)
        if fast:
            log.debug("coco_classify_fast", skill=fast)
            return fast
        try:
            resp = await llm.chat(
                messages=[{"role": "user", "content": f"Message: {message[:400]}"}],
                system_prompt=_INTENT_PROMPT,
                temperature=0.0,
                num_ctx=512,
            )
            raw = llm.extract_text(resp).strip()
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                data = json.loads(m.group())
                return data.get("skill", "chat")
        except Exception as exc:
            log.warning("coco_classify_error", error=str(exc))
        return "chat"

    # ── Main entry point ──────────────────────────────────────────────────────

    async def run(
        self,
        task_id: str,
        goal: str,
        file_id: str | None = None,
        file_path: str | None = None,
        filename: str | None = None,
        start_url: str = "",
        memory_context: str = "",
        **kwargs,
    ) -> Any:
        self._memory_context = memory_context
        await task_status(task_id, "planning")

        skill = await self._classify(goal)

        # If a file was uploaded, force document skill
        if file_path and skill not in ("document",):
            skill = "document"

        log.info("coco_skill", task_id=task_id, skill=skill, goal=goal[:80])
        await emit(task_id, "agent_action", {
            "action": {"tool": skill, "parameters": {"goal": goal[:120]}},
            "iteration": 1,
        })

        try:
            if skill == "research":
                result = await self._run_research(task_id, goal)
                await self._save_coco_message(result.get("report", ""), task_id, role="researcher")
                return result

            if skill == "scrape":
                result = await self._run_scrape(task_id, goal, start_url)
                records = result.get("records", [])
                if records:
                    lines = [f"Scraped **{len(records)}** record(s):\n"]
                    for i, r in enumerate(records[:10]):
                        row = " | ".join(f"**{k}**: {v}" for k, v in list(r.items())[:5])
                        lines.append(f"{i + 1}. {row}")
                    if len(records) > 10:
                        lines.append(f"\n…and {len(records) - 10} more.")
                    summary = "\n".join(lines)
                else:
                    summary = "Scraping complete — no records found."
                await emit(task_id, "agent_stream_done", {"role": "scraping", "content": summary})
                await self._save_coco_message(summary, task_id, role="scraping")
                return result

            if skill == "document":
                result = await self._run_document(task_id, goal, file_path, filename)
                await self._save_coco_message(result.get("answer", ""), task_id, role="coco")
                return result

            if skill == "code":
                return await self._run_code(task_id, goal)

            if skill == "pm":
                return await self._run_pm(task_id, goal)

            if skill == "teach":
                result = await self._run_teach(task_id, goal)
                await self._save_coco_message(result.get("response", ""), task_id, role="teacher")
                return result

            if skill == "build":
                return await self._run_build(task_id, goal)

            # Default: conversational chat
            return await self._run_chat(task_id, goal, memory_context=memory_context)

        except Exception as exc:
            log.error("coco_skill_error", task_id=task_id, skill=skill, error=str(exc))
            await agent_message(task_id, "coco", f"Something went wrong: {exc}")
            raise

    # ── Skill dispatchers ─────────────────────────────────────────────────────

    async def _save_coco_message(self, content: str, task_id: str, role: str = "coco") -> None:
        if not content:
            return
        from ..database import AsyncSessionLocal
        from ..models.message import Message
        async with AsyncSessionLocal() as db:
            db.add(Message(role=role, content=content, task_id=task_id))
            await db.commit()

    async def _run_chat(self, task_id: str, goal: str, memory_context: str = "") -> str:
        """General conversational response with memory-augmented context."""
        await task_status(task_id, "executing")

        # Build system prompt with memory context
        system = _SYSTEM
        if memory_context:
            system = f"{_SYSTEM}\n\n{memory_context}"

        full_text = ""
        async for token in llm.chat_stream(
            messages=[{"role": "user", "content": goal}],
            system_prompt=system,
        ):
            full_text += token
            await emit(task_id, "agent_stream_token", {"role": "coco", "token": token})

        await emit(task_id, "agent_stream_done", {"role": "coco", "content": full_text})
        await task_status(task_id, "done")

        from ..database import AsyncSessionLocal
        from ..models.message import Message
        async with AsyncSessionLocal() as db:
            db.add(Message(role="coco", content=full_text, task_id=task_id))
            await db.commit()

        return full_text

    async def _run_research(self, task_id: str, goal: str) -> dict:
        from .skills.research import run_research
        result = await run_research(task_id, goal)
        await task_status(task_id, "done", records=len(result.get("sources", [])))
        return result

    async def _run_scrape(self, task_id: str, goal: str, start_url: str) -> dict:
        from .scraping_agent import ScrapingAgent
        agent = ScrapingAgent()
        result = await agent.run(task_id=task_id, goal=goal, start_url=start_url)
        return result

    async def _run_document(
        self,
        task_id: str,
        goal: str,
        file_path: str | None,
        filename: str | None,
    ) -> dict:
        if not file_path:
            await agent_message(task_id, "coco",
                "I'd love to analyze a document! Please upload a PDF or text file.")
            await task_status(task_id, "done")
            return {"message": "No document uploaded"}
        from .skills.documents import run_document
        result = await run_document(task_id, goal, file_path, filename or "")
        await task_status(task_id, "done")
        return result

    async def _run_code(self, task_id: str, goal: str) -> Any:
        from .coding_agent import CodingAgent
        agent = CodingAgent()
        result = await agent.run(task_id=task_id, goal=goal)
        return result

    async def _run_pm(self, task_id: str, goal: str) -> str:
        from .pm_agent import PMAgent
        agent = PMAgent()
        result = await agent.run(task_id=task_id, goal=goal)
        await task_status(task_id, "done")
        return result

    async def _run_teach(self, task_id: str, goal: str) -> dict:
        # Determine teaching mode from the message
        goal_lower = goal.lower()
        if any(w in goal_lower for w in ["quiz", "test me", "question", "exam"]):
            mode = "quiz"
        elif any(w in goal_lower for w in ["curriculum", "plan", "roadmap", "schedule", "syllabus"]):
            mode = "curriculum"
        else:
            mode = "explain"

        # Determine level
        if any(w in goal_lower for w in ["advanced", "expert", "deep dive", "senior"]):
            level = "advanced"
        elif any(w in goal_lower for w in ["intermediate", "some experience", "familiar"]):
            level = "intermediate"
        else:
            level = "beginner"

        from .skills.teaching import run_teaching
        result = await run_teaching(task_id, goal, mode=mode, level=level)
        await task_status(task_id, "done")
        return result

    async def _run_build(self, task_id: str, goal: str) -> Any:
        from ..pipeline.project_builder import ProjectBuilder
        builder = ProjectBuilder(output_dir=".")
        return await builder.build(task_id=task_id, spec=goal)
