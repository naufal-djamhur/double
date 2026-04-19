import json
import re
from typing import Any

import structlog

from ..llm.client import llm

log = structlog.get_logger()


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks that Qwen3 outputs even when think=False."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


async def extract_structured(
    html_or_text: str,
    prompt: str,
    schema: dict | None = None,
    task_id: str = "",
) -> dict[str, Any]:
    schema_hint = f"\nExpected JSON schema: {json.dumps(schema)}" if schema else ""
    content_limit = 6000
    messages = [
        {
            "role": "user",
            "content": (
                f"Extract the following from the page content:\n{prompt}{schema_hint}\n\n"
                f"Return ONLY valid JSON. No explanation, no markdown. Content:\n{html_or_text[:content_limit]}"
            ),
        }
    ]
    system = (
        "You are a precise data extraction engine. "
        "Return valid JSON only — no markdown fences, no commentary, no <think> tags."
    )
    response = await llm.chat(messages=messages, system_prompt=system, temperature=0.0, num_ctx=4096)
    raw = strip_thinking(llm.extract_text(response))

    # Strip markdown fences
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1] if len(parts) > 1 else raw
        if raw.startswith("json"):
            raw = raw[4:]

    raw = raw.strip()
    if not raw:
        raise ValueError("LLM returned empty response during extraction")

    if not (raw.startswith("{") or raw.startswith("[")):
        log.warning("extract_structured_non_json", preview=raw[:80])
        raise ValueError(f"LLM returned non-JSON: {raw[:80]}")

    return json.loads(raw)


async def deduplicate(records: list[dict], key_fields: list[str]) -> list[dict]:
    seen = set()
    result = []
    for rec in records:
        key = tuple(rec.get(f) for f in key_fields)
        if key not in seen:
            seen.add(key)
            result.append(rec)
    return result
