from typing import Any, AsyncIterator

import structlog
from openai import AsyncOpenAI

from ..config import config
from .function_calling import build_tools_schema, extract_tool_calls_from_response
from .vram_manager import get_semaphore, get_vram_usage

log = structlog.get_logger()


class LLMClient:
    def __init__(self, model: str | None = None) -> None:
        self._model = model or config.ollama_model
        self._client = AsyncOpenAI(
            base_url=config.ollama_v1_url,
            api_key="ollama",  # Ollama ignores this but openai client requires it
        )
        self._semaphore = get_semaphore()

    async def chat(
        self,
        messages: list[dict],
        system_prompt: str | None = None,
        tools: list[dict] | None = None,
        temperature: float = 0.1,
        num_ctx: int | None = None,
    ) -> dict[str, Any]:
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)

        extra: dict[str, Any] = {"num_ctx": num_ctx or config.ollama_num_ctx}
        if not config.ollama_think:
            extra["think"] = False
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": full_messages,
            "temperature": temperature,
            "extra_body": extra,
        }
        if tools:
            kwargs["tools"] = build_tools_schema(tools)
            kwargs["tool_choice"] = "auto"

        async with self._semaphore:
            from .model_manager import model_manager
            await model_manager.ensure(self._model)
            vram = get_vram_usage()
            log.debug("llm_call_start", model=self._model, vram_used_mb=vram["used_mb"])
            try:
                response = await self._client.chat.completions.create(**kwargs)
            except Exception as exc:
                # OOM fallback: retry with halved context
                if "out of memory" in str(exc).lower() or "oom" in str(exc).lower():
                    log.warning("oom_fallback", original_ctx=num_ctx or config.ollama_num_ctx)
                    kwargs["extra_body"]["num_ctx"] = 2048
                    response = await self._client.chat.completions.create(**kwargs)
                else:
                    raise

        result = response.model_dump()
        log.debug("llm_call_done", tokens=result.get("usage", {}).get("total_tokens", 0))
        return result

    async def chat_stream(
        self,
        messages: list[dict],
        system_prompt: str | None = None,
        num_ctx: int | None = None,
    ) -> AsyncIterator[str]:
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)

        ctx = num_ctx or config.ollama_num_ctx
        log.info("stream_start", model=self._model, num_ctx=ctx)
        stream_extra: dict[str, Any] = {"num_ctx": ctx}
        if not config.ollama_think:
            stream_extra["think"] = False

        async with self._semaphore:
            from .model_manager import model_manager
            await model_manager.ensure(self._model)
            try:
                stream = await self._client.chat.completions.create(
                    model=self._model,
                    messages=full_messages,
                    temperature=0.1,
                    stream=True,
                    extra_body=stream_extra,
                )
                async for chunk in stream:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        yield delta
            except Exception as exc:
                log.error("stream_error", error=str(exc))
                raise

    def extract_text(self, response: dict) -> str:
        return response["choices"][0]["message"].get("content", "") or ""

    def extract_tool_calls(self, response: dict) -> list[dict[str, Any]]:
        return extract_tool_calls_from_response(response)

    def token_usage(self, response: dict) -> int:
        return response.get("usage", {}).get("total_tokens", 0)


# Global singleton
llm = LLMClient()
