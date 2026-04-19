"""
Model lifecycle manager.
Tracks which Ollama model is currently loaded in VRAM and unloads it
when a different model is requested. Must be called while holding the
LLM semaphore so switches are always serialized.
"""
from __future__ import annotations

import structlog

log = structlog.get_logger()


class ModelManager:
    def __init__(self) -> None:
        self._current: str | None = None

    async def ensure(self, model: str) -> None:
        """
        Ensure `model` is the active model in VRAM.
        Call this inside the semaphore — never concurrently.
        """
        if self._current == model:
            return

        if self._current:
            log.info("model_unloading", model=self._current)
            await self._unload(self._current)

        self._current = model
        log.info("model_switched", model=model)

    @property
    def current(self) -> str | None:
        return self._current

    @staticmethod
    async def _unload(model: str) -> None:
        from ..config import config
        from .vram_manager import unload_model
        await unload_model(config.ollama_base_url, model)


model_manager = ModelManager()
