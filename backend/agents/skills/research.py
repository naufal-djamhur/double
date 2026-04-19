"""Research skill: DuckDuckGo search + content extraction + LLM synthesis."""
from __future__ import annotations

import asyncio
from typing import Any

import httpx
import structlog

from ...llm.client import LLMClient
from ...config import config as _cfg
llm = LLMClient(model=_cfg.agent_coco_model)
from ...websocket.events import agent_message, emit

log = structlog.get_logger()

_SYNTH_PROMPT = """You are a Research Agent. Your job: answer the user's question using the provided sources.

- Lead with the direct answer. No preamble.
- 3-5 bullet points for factual topics. Only go longer if the depth is genuinely needed.
- Cite non-obvious facts as [Source Name](url).
- If sources conflict: "Sources disagree: X says …, Y says …"
- If no sources available: answer from training knowledge, say so briefly.
- Never end with "I hope this helps" or similar filler."""


async def _fetch_content(url: str) -> str:
    """Extract readable text from a URL using trafilatura with httpx fallback."""
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:
            resp = await client.get(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            html = resp.text
        try:
            import trafilatura
            text = trafilatura.extract(html, include_comments=False, include_tables=True)
            return text or ""
        except ImportError:
            pass
        # Fallback: strip HTML tags crudely
        import re
        return re.sub(r"<[^>]+>", " ", html)[:3000]
    except Exception as exc:
        log.warning("research_fetch_error", url=url, error=str(exc))
        return ""


async def run_research(task_id: str, topic: str) -> dict[str, Any]:
    """Search the web, extract content, synthesize a report."""
    await agent_message(task_id, "coco", f"Researching **{topic}**…")
    await emit(task_id, "task_status_changed", {"status": "executing"})

    # ── Step 1: Search ────────────────────────────────────────────────────────
    results: list[dict] = []
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(topic, max_results=6))
        await emit(task_id, "agent_thinking", {
            "thought": f"Found {len(results)} search results for '{topic}'",
            "iteration": 1,
        })
    except Exception as exc:
        log.warning("research_search_error", error=str(exc))
        await agent_message(task_id, "coco", f"Search unavailable ({exc}), answering from knowledge.")

    # ── Step 2: Extract content from top URLs ─────────────────────────────────
    sources: list[dict] = []
    extract_tasks = []
    for r in results[:4]:
        url = r.get("href", "")
        if url:
            extract_tasks.append((r, _fetch_content(url)))

    for r, coro in extract_tasks:
        content = await coro
        snippet = content[:2500] if content else r.get("body", "")[:800]
        if snippet:
            sources.append({
                "title": r.get("title", url),
                "url": r.get("href", ""),
                "snippet": snippet,
            })
            await emit(task_id, "agent_thinking", {
                "thought": f"Extracted content from: {r.get('title', '')[:60]}",
                "iteration": len(sources) + 1,
            })

    # ── Step 3: Synthesize ────────────────────────────────────────────────────
    await agent_message(task_id, "coco", f"Synthesizing findings from {len(sources)} sources…")
    await emit(task_id, "task_status_changed", {"status": "extracting"})

    context = "\n\n".join(
        f"**Source: {s['title']}**\nURL: {s['url']}\n{s['snippet']}"
        for s in sources
    ) if sources else f"No web sources available. Answer from training knowledge about: {topic}"

    user_msg = f"Research topic: {topic}\n\nSources:\n{context}"

    full_text = ""
    async for token in llm.chat_stream(
        messages=[{"role": "user", "content": user_msg}],
        system_prompt=_SYNTH_PROMPT,
    ):
        full_text += token
        await emit(task_id, "agent_stream_token", {"role": "researcher", "token": token})

    await emit(task_id, "agent_stream_done", {"role": "researcher", "content": full_text})

    return {
        "report": full_text,
        "sources": [{"title": s["title"], "url": s["url"]} for s in sources],
    }
