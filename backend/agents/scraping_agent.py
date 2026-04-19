from pathlib import Path
from typing import Any

import structlog

from .base import BaseAgent
from ..browser.controller import BrowserController, browser_session
from ..browser.observer import get_page_summary
from ..models.task import AgentType
from ..pipeline.executor import execute_action
from ..pipeline.extractor import extract_structured, deduplicate
from ..pipeline.paginator import go_next_page, has_more_pages
from ..pipeline.checkpoint import save_checkpoint, load_checkpoint
from ..pipeline.planner import generate_plan
from ..tools.browser_tools import BROWSER_TOOL_SCHEMAS
from ..websocket.events import agent_handoff, agent_message, emit, task_status

log = structlog.get_logger()

_PROMPT = (Path(__file__).parent / "prompts" / "scraper_system.md").read_text(encoding="utf-8")


class ScrapingAgent(BaseAgent):
    agent_type = AgentType.SCRAPING
    system_prompt = _PROMPT

    def __init__(self) -> None:
        from ..config import config
        super().__init__(model=config.agent_scraping_model)

    def _register_tools(self) -> None:
        # Browser tool schemas are registered but execution goes through _execute_browser_action
        for schema in BROWSER_TOOL_SCHEMAS:
            self.tools.register(
                schema["name"],
                schema["description"],
                schema.get("parameters", {"type": "object", "properties": {}}),
                lambda *a, **kw: None,  # placeholder — overridden in run()
            )

    async def run(self, task_id: str, goal: str, start_url: str = "", max_pages: int = 10, **kwargs) -> Any:
        await task_status(task_id, "planning")
        await agent_message(task_id, "scraping", f"Planning scrape: {goal}")

        from ..config import config as cfg
        if cfg.use_browser_use:
            return await self._run_with_browser_use(task_id, goal, start_url)

        return await self._run_legacy(task_id, goal, start_url)

    # ── Browser Use path (primary) ────────────────────────────────────────────

    async def _run_with_browser_use(self, task_id: str, goal: str, start_url: str) -> dict:
        from ..browser.browser_use_wrapper import run_browser_use_task, parse_records_from_result
        from ..pipeline.extractor import extract_structured, deduplicate

        import re as _re

        # ── URL Detection ─────────────────────────────────────────────────────
        # Detect full URLs first, then fall back to known site name patterns so
        # "Tiket.com" / "on tiket" etc. resolve to the correct start URL.
        _KNOWN_SITES = {
            r"tiket\.com": "https://www.tiket.com",
            r"traveloka\.com": "https://www.traveloka.com",
            r"bookcabin\.com": "https://www.bookcabin.com",
            r"airasia\.com": "https://www.airasia.com",
            r"pegipegi\.com": "https://www.pegipegi.com",
            r"nusatrip\.com": "https://www.nusatrip.com",
            r"pegi\s*pegi": "https://www.pegipegi.com",
            r"google\s+flights?": "https://www.google.com/travel/flights",
            r"tokopedia\.com": "https://www.tokopedia.com",
            r"shopee\.co\.id": "https://shopee.co.id",
            r"lazada\.co\.id": "https://www.lazada.co.id",
        }
        if not start_url:
            m = _re.search(r"https?://\S+", goal)
            if m:
                start_url = m.group(0).rstrip(".,;)\"'")
                log.info("url_detected_in_goal", url=start_url)
        if not start_url:
            for pattern, site_url in _KNOWN_SITES.items():
                if _re.search(pattern, goal, _re.IGNORECASE):
                    start_url = site_url
                    log.info("site_name_detected_in_goal", pattern=pattern, url=start_url)
                    break

        # For OTA sites, land on the flight-search page directly, not the homepage
        _FLIGHT_PATHS = {
            "tiket.com": "https://www.tiket.com/pesawat",
            "traveloka.com": "https://www.traveloka.com/en-id/flight",
            "bookcabin.com": "https://www.bookcabin.com/flight",
            "pegipegi.com": "https://www.pegipegi.com/flight",
        }
        _mentions_flight = bool(_re.search(
            r"\b(flight|pesawat|tiket|penerbangan|ticket)\b", goal, _re.IGNORECASE
        ))
        if _mentions_flight and start_url:
            for domain, flight_url in _FLIGHT_PATHS.items():
                if domain in start_url and start_url.rstrip("/") in (
                    f"https://www.{domain}", f"https://{domain}"
                ):
                    start_url = flight_url
                    log.info("flight_url_upgraded", url=start_url)
                    break

        # ── Goal Cleaning ─────────────────────────────────────────────────────
        _cleaned_goal = _re.sub(
            r"^(can you |could you |please |would you )?(find|get|check|search for|look for|tell me)\s+",
            "",
            goal.strip(),
            flags=_re.IGNORECASE,
        ).strip()
        _cleaned_goal = _cleaned_goal[0].upper() + _cleaned_goal[1:] if _cleaned_goal else goal

        # ── Goal Type Detection ───────────────────────────────────────────────
        # Single-product page vs multi-record extraction
        _is_single_product = bool(start_url and _re.search(
            r"(tokopedia\.com|shopee\.|amazon\.|lazada\.|bukalapak\.|blibli\.com)"
            r".*/[^/]{10,}",
            start_url, _re.IGNORECASE,
        ))
        _mentions_price = bool(_re.search(
            r"\b(price|harga|cost|biaya|diskon|discount)\b",
            goal, _re.IGNORECASE,
        ))
        _is_single_product = _is_single_product or (_mentions_price and bool(start_url))

        # ── Phase 1: Reconnaissance ───────────────────────────────────────────
        # Open the real page, capture DOM + screenshot. This gives the LLM
        # grounded knowledge of what's actually on the page.
        recon = {}
        grounded_plan = ""
        all_records = []

        if start_url:
            recon = await self._recon_page(start_url, task_id)
            if recon.get("ok") and recon.get("dom"):
                if recon.get("screenshot"):
                    await emit(task_id, "screenshot_captured", {
                        "image": recon["screenshot"], "iteration": 0,
                    })

                # ── Phase 2: Extract directly from recon DOM ──────────────
                # The recon DOM already contains the page data. Try to extract
                # structured records from it directly — no second browser needed.
                all_records = await self._extract_from_recon_dom(recon, goal, task_id)

                if not all_records:
                    # Build a grounded plan for browser-use as fallback
                    grounded_plan = await self._plan_from_recon(recon, goal, task_id)
                    if grounded_plan:
                        await agent_message(task_id, "scraping",
                            f"Page analysed — action plan ready ({grounded_plan.count(chr(10))+1} steps)")

        # ── Phase 3: Browser-use (only if recon extraction failed) ────────
        bu_result = {}
        if not all_records:
            nav = f"The browser is already at {recon.get('url', start_url)}. " if recon.get("ok") else (
                f"Navigate to {start_url}. " if start_url else ""
            )
            plan_section = (
                f"\n\nGROUNDED ACTION PLAN (follow exactly):\n{grounded_plan}"
                if grounded_plan else ""
            )
            pagination_section = (
                "\n\nPAGINATION:\n"
                "- After extracting data from the current page, check if there are more pages.\n"
                "- Look for 'Next' buttons, page numbers, or 'Load More' buttons.\n"
                "- If results use infinite scroll, scroll down 3 times and wait for new content.\n"
                "- Collect data from ALL available pages until no more results appear.\n"
                "- Merge all records into a single JSON array before calling done()."
            )
            full_goal = (
                f"{nav}{_cleaned_goal}{plan_section}{pagination_section}\n\n"
                "RULES:\n"
                "- Follow the plan step by step using the exact element labels listed.\n"
                "- Extract data as structured JSON and call done() with real values.\n"
                "- Never call done() with navigation messages or empty data.\n"
                "- You control a real browser. Use click/type_text/scroll/extract actions."
            )

            await agent_message(task_id, "scraping", "Handing off to browser agent...")
            await task_status(task_id, "executing")
            bu_result = await run_browser_use_task(task_id, full_goal)
            all_records = parse_records_from_result(bu_result)

            # Try to extract from browser-use's text output
            if not all_records:
                combined_text = bu_result.get("final_result", "")
                for snippet in bu_result.get("extracted_content", []):
                    combined_text += "\n" + snippet
                combined_text = combined_text.strip()
                _is_nav_only = combined_text.startswith("\U0001f517") or len(combined_text) < 100
                if combined_text and not _is_nav_only:
                    await task_status(task_id, "extracting")
                    try:
                        extracted = await extract_structured(combined_text,
                            f"Extract structured data for: {goal}")
                        if isinstance(extracted, list):
                            all_records = [r for r in extracted if isinstance(r, dict)]
                        elif isinstance(extracted, dict):
                            for key in ("records", "items", "data", "results"):
                                if key in extracted and isinstance(extracted[key], list):
                                    all_records = extracted[key]; break
                            else:
                                all_records = [extracted]
                    except Exception as exc:
                        log.warning("bu_text_extract_error", error=str(exc))

        # ── Phase 4: Playwright fallback ──────────────────────────────────
        if not all_records and start_url:
            log.info("fallback_playwright_extract", url=start_url, task_id=task_id)
            all_records = await self._playwright_page_extract(start_url, goal, task_id)

        if len(all_records) > 1:
            all_records = await deduplicate(all_records, list(all_records[0].keys())[:2])

        # ── Done ──────────────────────────────────────────────────────────
        if all_records:
            await agent_message(task_id, "scraping",
                f"Done! Extracted **{len(all_records)}** record(s).")
        else:
            await agent_message(task_id, "scraping",
                "Scraping complete — no records could be extracted from this page.")

        await task_status(task_id, "done", records=len(all_records), tokens=0)
        return {"records": all_records, "token_usage": 0}

    # ── Playwright fallback (real browser, best for anti-bot sites) ────────────

    async def _playwright_page_extract(self, url: str, goal: str, task_id: str) -> list[dict]:
        """Load the page in a real browser (ProactorEventLoop-safe), extract data."""
        from ..pipeline.extractor import extract_structured

        try:
            await agent_message(task_id, "scraping", "Loading page with real browser for extraction...")
            page_data = await self._run_playwright(self._playwright_fetch_inner, url)
        except Exception as exc:
            log.warning("playwright_extract_error", url=url, error=str(exc), task_id=task_id)
            return []

        source_text = page_data.get("next_data") or page_data.get("body_text", "")
        if not source_text or len(source_text) < 50:
            log.warning("playwright_no_content", url=url, task_id=task_id)
            return []

        log.info("playwright_content_ready", length=len(source_text),
                 source="next_data" if page_data.get("next_data") else "body_text", task_id=task_id)

        try:
            extracted = await extract_structured(
                source_text[:20000],
                f"Extract structured product data for: {goal}. "
                "Return a JSON array of records. For product pages include: "
                "product_name, price (as number, no currency symbol), currency, "
                "original_price, discount_percent, seller_name, rating, review_count, "
                "sold_count, stock_status. "
                "For prices in Rupiah (Rp / IDR): strip 'Rp' and dots/commas, return as float. "
                f"Page title: {page_data.get('title', '')}. Final URL: {page_data.get('url', url)}",
            )
            if isinstance(extracted, list):
                return [r for r in extracted if isinstance(r, dict)]
            if isinstance(extracted, dict):
                for key in ("records", "items", "data", "results"):
                    if key in extracted and isinstance(extracted[key], list):
                        return extracted[key]
                return [extracted]
        except Exception as exc:
            log.warning("playwright_extract_llm_error", error=str(exc), task_id=task_id)

        return []

    async def _playwright_fetch_inner(self, url: str) -> dict:
        """Playwright page fetch — runs inside ProactorEventLoop thread."""
        from playwright.async_api import async_playwright
        from ..config import config as cfg

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=cfg.browser_executable_path or None,
                headless=cfg.headless,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
            await page.wait_for_timeout(4000)

            next_data = await page.evaluate(
                "() => { const el = document.getElementById('__NEXT_DATA__'); "
                "return el ? el.textContent : null; }"
            ) or ""
            body_text = await page.evaluate("() => document.body.innerText") or ""
            title = await page.title()
            final_url = page.url
            await browser.close()

        return {
            "next_data": next_data[:20000] if next_data else "",
            "body_text": body_text[:10000] if body_text else "",
            "title": title,
            "url": final_url,
        }


    async def _extract_from_recon_dom(self, recon: dict, goal: str, task_id: str) -> list[dict]:
        """
        Extract structured data directly from the DOM captured during recon.
        This avoids opening a second browser — we already have the page content.
        """
        from ..pipeline.extractor import extract_structured

        dom = recon.get("dom", "").strip()
        if not dom or len(dom) < 30:
            return []

        url = recon.get("url", "")
        title = recon.get("title", "")

        try:
            await agent_message(task_id, "scraping", "Extracting data from page snapshot...")
            extracted = await extract_structured(
                dom,
                f"The text below is a DOM snapshot of a web page (element tags and their visible text).\n"
                f"Page title: {title}\nPage URL: {url}\nUser goal: {goal}\n\n"
                "Extract all relevant data and return a JSON array of records.\n"
                "For product pages: product_name, price (numeric, no currency symbol), "
                "currency (e.g. IDR), original_price, discount_percent, seller_name, rating, stock_status.\n"
                "For prices in Rupiah — strip 'Rp', dots, commas and return as a float.\n"
                "If you can see the price in the DOM, you MUST include it.",
            )
            if isinstance(extracted, list):
                records = [r for r in extracted if isinstance(r, dict)]
            elif isinstance(extracted, dict):
                records = []
                for key in ("records", "items", "data", "results"):
                    if key in extracted and isinstance(extracted[key], list):
                        records = extracted[key]
                        break
                else:
                    records = [extracted]
            else:
                return []

            if records:
                log.info("recon_dom_extract_success", records=len(records), task_id=task_id)
            return records
        except Exception as exc:
            log.warning("recon_dom_extract_error", error=str(exc), task_id=task_id)
            return []

    # ── Windows-safe Playwright runner ────────────────────────────────────────

    async def _run_playwright(self, coro_fn, *args, **kwargs):
        """
        On Windows, uvicorn runs a SelectorEventLoop which raises NotImplementedError
        for asyncio.create_subprocess_exec — the call Playwright makes when launching
        a browser. Fix: run the Playwright coroutine in a daemon thread that owns a
        fresh ProactorEventLoop, then bridge the result back.
        """
        import sys, asyncio, threading
        from typing import Callable, Coroutine

        if sys.platform != "win32":
            return await coro_fn(*args, **kwargs)

        result_box: dict = {}
        err_box: dict = {}
        ready = asyncio.Event()
        main_loop = asyncio.get_running_loop()

        def _thread():
            loop = asyncio.ProactorEventLoop()
            asyncio.set_event_loop(loop)
            try:
                result_box["v"] = loop.run_until_complete(coro_fn(*args, **kwargs))
            except Exception as exc:
                err_box["e"] = exc
            finally:
                loop.close()
                main_loop.call_soon_threadsafe(ready.set)

        threading.Thread(target=_thread, daemon=True, name="playwright-thread").start()
        await ready.wait()
        if "e" in err_box:
            raise err_box["e"]
        return result_box["v"]

    # ── Page Reconnaissance ───────────────────────────────────────────────────

    async def _recon_page(self, url: str, task_id: str) -> dict:
        """
        Navigate to the URL in a real browser, capture DOM snapshot + screenshot.
        Runs in a ProactorEventLoop thread on Windows to avoid SelectorEventLoop errors.
        """
        await agent_message(task_id, "scraping", f"Analysing page layout: {url}")
        try:
            result = await self._run_playwright(self._recon_page_inner, url)
            return result
        except Exception as exc:
            log.warning("recon_failed", url=url, error=str(exc), task_id=task_id)
            return {"ok": False, "url": url, "title": "", "dom": "", "screenshot": ""}

    async def _recon_page_inner(self, url: str) -> dict:
        import asyncio, base64
        from playwright.async_api import async_playwright
        from ..config import config as cfg

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=cfg.browser_executable_path or None,
                headless=cfg.headless,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1440, "height": 900},
            )
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
            await page.wait_for_timeout(3000)

            title = await page.title()
            final_url = page.url
            dom = await page.evaluate("""() => {
                const els = document.querySelectorAll(
                    'h1,h2,h3,p,li,a,td,th,label,button,input,select,span,[data-testid],[aria-label]'
                );
                return Array.from(els)
                    .map(e => {
                        const t = (e.innerText || e.value || e.getAttribute('aria-label') || e.getAttribute('placeholder') || '').trim();
                        const tag = e.tagName.toLowerCase();
                        const label = e.getAttribute('data-testid') || e.getAttribute('aria-label') || e.id || '';
                        return t ? `[${tag}${label ? '#' + label : ''}] ${t.slice(0, 120)}` : null;
                    })
                    .filter(Boolean)
                    .slice(0, 400)
                    .join('\\n');
            }""")
            shot = await page.screenshot(type="jpeg", quality=60)
            screenshot_b64 = base64.b64encode(shot).decode()
            await browser.close()

        return {
            "ok": True,
            "url": final_url,
            "title": title,
            "dom": dom,
            "screenshot": screenshot_b64,
        }

    async def _plan_from_recon(self, recon: dict, goal: str, task_id: str) -> str:
        """
        Send the real DOM snapshot to the LLM and ask it to generate a
        grounded, step-by-step action plan using only elements that actually
        exist on the page. Returns the plan as plain text.
        """
        dom = recon.get("dom", "")[:5000]
        url = recon.get("url", "")
        title = recon.get("title", "")

        if not dom:
            return ""

        prompt = (
            f"You are planning browser automation steps for a real web page.\n\n"
            f"Page URL: {url}\n"
            f"Page Title: {title}\n"
            f"User Goal: {goal}\n\n"
            f"Visible DOM elements (labels, buttons, inputs, links):\n{dom}\n\n"
            "Write a numbered step-by-step action plan to accomplish the goal.\n"
            "Rules:\n"
            "- Reference ONLY element labels/text that appear in the DOM above.\n"
            "- Be concrete: 'Click the button labeled X', 'Type Y into the field labeled Z'.\n"
            "- Include waits where needed: 'Wait for dropdown to appear', 'Wait for results to load'.\n"
            "- End with: 'Extract [specific fields] and call done() with the JSON data'.\n"
            "Return ONLY the numbered steps, no preamble."
        )

        try:
            from ..pipeline.extractor import strip_thinking
            response = await self.llm.chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=(
                    "You are a browser automation planner. "
                    "Generate precise, grounded steps using ONLY elements visible in the provided DOM. "
                    "Never reference elements that are not in the DOM snapshot."
                ),
                temperature=0.0,
            )
            plan = strip_thinking(self.llm.extract_text(response))
            log.info("recon_plan_generated", steps=plan.count("\n") + 1, task_id=task_id)
            return plan
        except Exception as exc:
            log.warning("recon_plan_error", error=str(exc), task_id=task_id)
            return ""

    # ── Legacy ReAct loop path ────────────────────────────────────────────────

    async def _run_legacy(self, task_id: str, goal: str, start_url: str) -> dict:
        # Check for resumable checkpoint
        checkpoint = await load_checkpoint(task_id)
        all_records: list[dict] = checkpoint.get("records", []) if checkpoint else []

        plan = await generate_plan(goal, start_url or "")
        await emit(task_id, "agent_thinking", {"thought": f"Plan: {plan}", "task_id": task_id})

        async with browser_session() as ctrl:
            await task_status(task_id, "executing")

            if start_url:
                await ctrl.navigate(start_url)

            total_tokens = 0
            messages: list[dict] = [{"role": "user", "content": f"Goal: {goal}\nStart URL: {start_url}"}]

            for iteration in range(self.config_max_iter()):
                # Observe
                page_state = await ctrl.get_page_state()
                summary = (
                    f"URL: {page_state['url']}\nTitle: {page_state['title']}\n"
                    f"Content:\n{page_state['content'][:2000]}"
                )
                if page_state.get("intercepted_apis"):
                    summary += f"\n\nIntercepted APIs: {page_state['intercepted_apis']}"

                await emit(task_id, "agent_observation", {"observation": summary, "iteration": iteration + 1})

                if iteration % 3 == 0:
                    b64 = await ctrl.screenshot_b64()
                    await emit(task_id, "screenshot_captured", {"image": b64, "iteration": iteration + 1})

                messages.append({"role": "user", "content": f"Current page state:\n{summary}"})

                response = await self.llm.chat(
                    messages=messages,
                    system_prompt=self.system_prompt,
                    tools=self.tools.schemas(),
                )
                total_tokens += self.llm.token_usage(response)
                thought = self.llm.extract_text(response)
                tool_calls = self.llm.extract_tool_calls(response)

                if thought:
                    await emit(task_id, "agent_thinking", {"thought": thought, "iteration": iteration + 1})

                if not tool_calls:
                    await agent_message(task_id, "scraping", thought or "Done.")
                    break

                tc = tool_calls[0]
                tool_name = tc["tool"]
                params = tc.get("parameters", {})

                await emit(task_id, "agent_action", {"action": {"tool": tool_name, "parameters": params}, "iteration": iteration + 1})
                await self._persist_step_simple(task_id, iteration + 1, thought, tool_name, params)

                if tool_name == "done":
                    result = params.get("result", all_records)
                    if isinstance(result, list):
                        all_records.extend(result)
                    else:
                        all_records.append({"result": result})
                    break

                success, result, error = await execute_action(ctrl, tool_name, params, task_id)

                obs_text = str(result) if success else f"Error: {error}"
                messages.append({
                    "role": "assistant",
                    "content": thought or "",
                    "tool_calls": [{"id": f"c{iteration}", "type": "function", "function": {
                        "name": tool_name, "arguments": str(params)
                    }}],
                })
                messages.append({"role": "tool", "tool_call_id": f"c{iteration}", "content": obs_text})

                if tool_name == "extract" and success and isinstance(result, dict):
                    records = result.get("records") or result.get("items") or result.get("data") or [result]
                    if isinstance(records, list):
                        all_records.extend(records)
                    await task_status(task_id, "extracting", count=len(all_records))

                await save_checkpoint(task_id, {"records": all_records, "page": iteration})

            all_records = await deduplicate(all_records, list(all_records[0].keys())[:2]) if all_records else []
            if all_records:
                await agent_message(task_id, "scraping",
                    f"Done! Extracted **{len(all_records)}** record(s).")
            else:
                await agent_message(task_id, "scraping",
                    "Scraping complete — no records could be extracted.")

        await task_status(task_id, "done", records=len(all_records), tokens=total_tokens)
        return {"records": all_records, "token_usage": total_tokens}

    def config_max_iter(self) -> int:
        from ..config import config
        return config.max_iterations

    async def _persist_step_simple(self, task_id: str, iteration: int, thought: str, tool: str, params: dict) -> None:
        from ..database import AsyncSessionLocal
        from ..models.task import AgentStep
        async with AsyncSessionLocal() as db:
            step = AgentStep(
                task_id=task_id,
                iteration=iteration,
                thought=thought,
                action={"tool": tool, "parameters": params},
            )
            db.add(step)
            await db.commit()
