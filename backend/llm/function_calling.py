import json
import re
from typing import Any

import structlog

log = structlog.get_logger()


def parse_tool_call(content: str) -> dict[str, Any] | None:
    """Extract JSON tool call from LLM response, handling markdown fences."""
    # Try direct JSON first
    text = content.strip()

    # Strip ```json ... ``` or ``` ... ```
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()

    # Find first { ... } block
    brace_match = re.search(r"\{[\s\S]*\}", text)
    if brace_match:
        text = brace_match.group(0)

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        log.warning("json_parse_failed", error=str(exc), content=content[:200])
        return None


def build_tools_schema(tools: list[dict]) -> list[dict]:
    """Convert simple tool definitions to OpenAI function-calling schema."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            },
        }
        for t in tools
    ]


def extract_tool_calls_from_response(response: dict) -> list[dict[str, Any]]:
    """Handle both native tool_calls and JSON-in-content patterns."""
    choice = response["choices"][0]
    message = choice["message"]

    # Native tool_calls
    if message.get("tool_calls"):
        calls = []
        for tc in message["tool_calls"]:
            fn = tc["function"]
            try:
                args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
            except json.JSONDecodeError:
                args = {}
            calls.append({"tool": fn["name"], "parameters": args})
        return calls

    # Fallback: JSON embedded in content
    content = message.get("content", "")
    parsed = parse_tool_call(content)
    if parsed and "tool" in parsed:
        return [parsed]
    if parsed and "action" in parsed:
        return [{"tool": parsed["action"], "parameters": {k: v for k, v in parsed.items() if k != "action"}}]

    return []
