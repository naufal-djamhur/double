"""
Gateway — classifies incoming requests and routes to the appropriate agent(s).

Classification order:
  1. URL present → scraping (no LLM needed)
  2. Multi-agent regex (e.g. "scrape X and write Python code") → [scraping, coding]
  3. Keyword sets → single agent
  4. LLM fallback with gateway_model (512-token, fast)

Routing:
  Single agent: direct dispatch to agent_pool.run()
  Multi-agent: sequential chain — result of step N feeds into step N+1's context
"""
from __future__ import annotations

import json
import re
from typing import Any

import structlog

from ..websocket.events import agent_message, emit

log = structlog.get_logger()

# ── Keyword sets ──────────────────────────────────────────────────────────────

_SCRAPE_KW = {
    "scrape", "crawl", "extract from", "get data from", "harga", "price",
    "tokopedia", "shopee", "lazada", "bukalapak", "tiket.com", "traveloka",
    "booking.com", "website data", "airasia", "pegipegi",
}
_CODE_KW = {
    "write code", "write a script", "debug", "fix bug", "implement",
    "generate code", "python script", "javascript", "typescript", "sql query",
    "data analysis code", "analyze with python", "parse with code",
}
_REASONING_KW = {
    "plan", "strategy", "analyze", "analyse", "break down", "decompose",
    "design", "architect", "pros and cons", "compare", "evaluate", "think through",
    "how should i", "what approach", "help me decide", "rencana", "strategi",
}
_RESEARCH_KW = {
    "research", "find info", "look up", "search for", "who is", "what is",
    "tell me about", "wikipedia", "news about", "berita",
}

# Multi-agent patterns: (regex, [agent1, agent2])
_MULTI_PATTERNS: list[tuple[str, list[str]]] = [
    (r"scrape.{0,80}(and|then).{0,80}(write|generat|creat).{0,40}(code|script|python|analyz)", ["scraping", "coding"]),
    (r"(write|generat|creat).{0,40}(code|script|python).{0,80}(and|then).{0,80}scrape", ["scraping", "coding"]),
    (r"scrape.{0,80}(and|then).{0,80}(analyz|process|visualiz)", ["scraping", "coding"]),
]

_ROUTE_PROMPT = """You are a routing gateway. Classify the request and return JSON only.

Agents:
- scraping: browser automation, URLs, prices, data from websites
- coding: code generation, scripts, debugging, data analysis code
- reasoning: planning, analysis, strategy, complex decisions
- coco: chat, teaching, research, documents, product planning

Single agent: {{"agents": ["<name>"]}}
Multi-agent (only if request CLEARLY asks for two distinct operations):
{{"agents": ["<first>", "<second>"]}}

Examples:
"Scrape Tokopedia for prices" → {{"agents": ["scraping"]}}
"Write a Python data analysis script" → {{"agents": ["coding"]}}
"Scrape prices then write code to analyze them" → {{"agents": ["scraping", "coding"]}}
"Plan a scraping strategy for an anti-bot site" → {{"agents": ["reasoning"]}}
"Explain dynamic programming" → {{"agents": ["coco"]}}"""


def _fast_route(goal: str) -> list[str] | None:
    low = goal.lower()

    # Multi-agent patterns first
    for pattern, agents in _MULTI_PATTERNS:
        if re.search(pattern, low):
            log.debug("gateway_multi_fast", agents=agents)
            return agents

    # URL → scraping
    if re.search(r"https?://", goal):
        return ["scraping"]

    # Single-agent keywords
    if any(k in low for k in _SCRAPE_KW):
        return ["scraping"]
    if any(k in low for k in _CODE_KW):
        return ["coding"]
    if any(k in low for k in _REASONING_KW):
        return ["reasoning"]

    return None  # fall through to LLM


async def _llm_route(goal: str) -> list[str]:
    from ..llm.client import LLMClient
    from ..config import config
    try:
        client = LLMClient(model=config.gateway_model)
        resp = await client.chat(
            messages=[{"role": "user", "content": f"Route: {goal[:400]}"}],
            system_prompt=_ROUTE_PROMPT,
            temperature=0.0,
            num_ctx=512,
        )
        raw = client.extract_text(resp)
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            data = json.loads(m.group())
            agents = data.get("agents", [])
            if agents and all(isinstance(a, str) for a in agents):
                log.debug("gateway_llm", agents=agents)
                return agents[:2]  # cap at 2 agents
    except Exception as exc:
        log.warning("gateway_llm_error", error=str(exc))
    return ["coco"]


def _split_goal(goal: str, agents: list[str]) -> list[tuple[str, str]]:
    """
    For multi-agent requests, try to split the goal string into separate sub-goals.
    Returns [(agent, sub_goal), ...].
    """
    if len(agents) == 1:
        return [(agents[0], goal)]

    # Try to split on "and then", "then", "and"
    parts = re.split(r"\b(and then|then|,?\s*and)\b", goal, maxsplit=1, flags=re.IGNORECASE)
    if len(parts) >= 3:
        part1 = parts[0].strip().rstrip(",")
        part2 = "".join(parts[2:]).strip()
    else:
        # Can't split cleanly — give full goal to each, second gets "based on previous result"
        part1 = goal
        part2 = goal

    return [(agents[0], part1), (agents[1], part2)]


async def route(
    task_id: str,
    goal: str,
    agents: list[str],
    **kwargs,
) -> Any:
    from .agent_pool import agent_pool

    # Announce routing
    await emit(task_id, "gateway_route", {
        "agents": agents,
        "is_multi": len(agents) > 1,
    })

    if len(agents) == 1:
        return await agent_pool.run(agents[0], task_id=task_id, goal=goal, **kwargs)

    # Multi-agent: chain results
    sub_goals = _split_goal(goal, agents)
    results: list[Any] = []

    for i, (agent_name, sub_goal) in enumerate(sub_goals):
        if i > 0 and results:
            prev = results[-1]
            prev_text = (
                json.dumps(prev, indent=2) if isinstance(prev, (dict, list))
                else str(prev)
            )
            sub_goal = (
                f"{sub_goal}\n\n"
                f"--- Context from {sub_goals[i-1][0]} agent ---\n"
                f"{prev_text[:3000]}"
            )

        cfg = agent_pool.get(agent_name)
        model_name = cfg.model if cfg else "?"
        await agent_message(
            task_id, "coco",
            f"Step {i+1}/{len(agents)}: **{agent_name}** agent ({model_name})…",
        )

        result = await agent_pool.run(agent_name, task_id=task_id, goal=sub_goal, **kwargs)
        results.append(result)

    return {
        "multi_agent": True,
        "agents": agents,
        "steps": len(agents),
        "results": results,
        "final": results[-1],
    }


async def classify_and_route(task_id: str, goal: str, **kwargs) -> Any:
    """Classify intent then route. Top-level entry point used by orchestrator."""
    agents = _fast_route(goal)
    if agents is None:
        agents = await _llm_route(goal)

    log.info("gateway_decision", task_id=task_id, agents=agents, goal=goal[:80])
    return await route(task_id, goal, agents, **kwargs)
