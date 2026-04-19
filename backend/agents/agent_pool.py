"""
Agent pool — registry of all available agents, their model configs, and a
unified run() entry point. All imports are lazy to prevent circular imports.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import structlog

log = structlog.get_logger()


@dataclass
class AgentConfig:
    model: str
    vram_mb: int
    description: str


def _configs() -> dict[str, AgentConfig]:
    from ..config import config
    return {
        "scraping": AgentConfig(
            model=config.agent_scraping_model,
            vram_mb=config.agent_scraping_vram_mb,
            description="Browser automation, web scraping, price extraction from URLs and known sites",
        ),
        "coding": AgentConfig(
            model=config.agent_coding_model,
            vram_mb=config.agent_coding_vram_mb,
            description="Code generation, debugging, data analysis scripts, writing Python/JS/SQL",
        ),
        "reasoning": AgentConfig(
            model=config.agent_reasoning_model,
            vram_mb=config.agent_reasoning_vram_mb,
            description="Structured analysis, planning, strategy, breaking down complex problems",
        ),
        "coco": AgentConfig(
            model=config.agent_coco_model,
            vram_mb=5500,
            description="General chat, teaching, research, document analysis, product management",
        ),
    }


class AgentPool:
    def __init__(self) -> None:
        self._cache: dict[str, AgentConfig] | None = None

    def configs(self) -> dict[str, AgentConfig]:
        if self._cache is None:
            self._cache = _configs()
        return self._cache

    def get(self, name: str) -> AgentConfig | None:
        return self.configs().get(name)

    def descriptions(self) -> dict[str, str]:
        return {name: cfg.description for name, cfg in self.configs().items()}

    def model_for(self, name: str) -> str:
        cfg = self.get(name)
        if cfg:
            return cfg.model
        from ..config import config
        return config.ollama_model

    async def run(self, agent_name: str, task_id: str, goal: str, **kwargs) -> Any:
        from ..llm.client import LLMClient

        log.info("pool_run", agent=agent_name, model=self.model_for(agent_name), task_id=task_id)

        if agent_name == "scraping":
            from .scraping_agent import ScrapingAgent
            return await ScrapingAgent().run(task_id=task_id, goal=goal, **kwargs)

        if agent_name == "coding":
            from .coding_agent import CodingAgent
            return await CodingAgent().run(task_id=task_id, goal=goal, **kwargs)

        if agent_name == "reasoning":
            from .reasoning_agent import ReasoningAgent
            return await ReasoningAgent().run(task_id=task_id, goal=goal, **kwargs)

        # Default: coco handles chat, research, teach, pm, documents
        from .coco import CocoAgent
        return await CocoAgent().run(task_id=task_id, goal=goal, **kwargs)


agent_pool = AgentPool()
