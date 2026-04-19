from ..llm.client import llm
from ..llm.function_calling import parse_tool_call


async def generate_plan(goal: str, start_url: str) -> list[dict]:
    """Ask LLM to generate a step-by-step action plan for the scraping goal."""
    messages = [
        {
            "role": "user",
            "content": (
                f"Generate a step-by-step browser action plan to achieve this goal:\n"
                f"Goal: {goal}\nStarting URL: {start_url}\n\n"
                "Return a JSON array of steps. Each step: "
                '{"step": 1, "action": "navigate|click|type|extract|scroll|wait", "description": "...", "target": "..."}'
                "\nReturn ONLY the JSON array."
            ),
        }
    ]
    system = (
        "You are a web scraping planner. Analyze the goal and produce a minimal, "
        "efficient action plan. Think about: what page to visit, what to search, "
        "what selectors to use, when to extract data, how to paginate."
    )
    response = await llm.chat(messages=messages, system_prompt=system, temperature=0.1)
    raw = llm.extract_text(response)

    import json, re
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if fence:
        raw = fence.group(1)
    arr_match = re.search(r"\[[\s\S]*\]", raw)
    if arr_match:
        try:
            return json.loads(arr_match.group(0))
        except Exception:
            pass

    return [{"step": 1, "action": "navigate", "description": "Navigate to start URL", "target": start_url}]
