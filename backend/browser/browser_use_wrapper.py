"""
browser_use wrapper with:
  - BrowserForge fingerprinting (headers, navigator overrides, TLS via Chrome binary)
  - Chrome profile reuse (user_data_dir or CDP connection)
  - Windows ProactorEventLoop workaround

Root cause of Windows error:
  uvicorn creates a SelectorEventLoop; SelectorEventLoop raises NotImplementedError
  for asyncio.create_subprocess_exec which browser_use's LocalBrowserWatchdog calls
  to launch Chrome.

Fix:
  On Windows, run the entire browser_use agent inside a daemon thread that owns a
  fresh ProactorEventLoop.  WebSocket events are bridged back to the uvicorn loop
  via asyncio.run_coroutine_threadsafe.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from typing import Any, Callable

import structlog

from ..config import config
from ..websocket.events import emit

log = structlog.get_logger()


# ── Event bridge ──────────────────────────────────────────────────────────────

def _bridge(main_loop: asyncio.AbstractEventLoop, task_id: str, event: str, data: dict) -> None:
    """Schedule an emit coroutine on main_loop from any thread — fire-and-forget."""
    if main_loop.is_running():
        asyncio.run_coroutine_threadsafe(emit(task_id, event, data), main_loop)


# ── Core agent execution ──────────────────────────────────────────────────────

async def _run_agent(
    task_id: str,
    goal: str,
    do_emit: Callable[[str, str, dict], None],
) -> dict[str, Any]:
    """
    Run the browser_use Agent.
    do_emit(task_id, event, data) is synchronous (fire-and-forget) so it works
    whether we're inside a ProactorEventLoop thread or the main uvicorn loop.
    """
    try:
        from browser_use import Agent
        from browser_use.browser.profile import BrowserProfile
        from langchain_ollama import ChatOllama
        from pydantic import ConfigDict as _CD
    except ImportError as exc:
        raise RuntimeError(
            "browser-use or langchain-ollama not installed.\n"
            "Run: pip install browser-use langchain-ollama\n"
            f"Original error: {exc}"
        ) from exc

    # ── BrowserForge fingerprint ───────────────────────────────────────────────
    from .fingerprint import generate_profile as _gen_fp
    fp = _gen_fp()
    log.info(
        "browser_use_fingerprint",
        ua=fp.user_agent[:80],
        viewport=fp.viewport,
        tls_impersonate=fp.curl_impersonate,
        task_id=task_id,
    )

    # Headers Chrome manages itself — don't override these via CDP
    _CHROME_OWNS = {
        "user-agent", "host", "content-length", "connection",
        "transfer-encoding", "upgrade-insecure-requests",
    }
    extra_headers = {
        k: v for k, v in fp.headers.items()
        if k.lower() not in _CHROME_OWNS
    }

    # ── LLM ───────────────────────────────────────────────────────────────────
    # browser-use telemetry reads .model_name; ChatOllama exposes .model instead.
    class _OllamaLLM(ChatOllama):
        model_config = _CD(extra="allow")
        provider: str = "ollama"  # type: ignore[assignment]

        @property
        def model_name(self) -> str:
            return self.model

    llm = _OllamaLLM(
        model=config.ollama_model,
        base_url=config.ollama_base_url,
        num_ctx=config.ollama_num_ctx,
        # Do NOT set format="json" here — browser_use calls with_structured_output()
        # internally, which already controls JSON formatting. Setting format="json"
        # on the base model AND on top of with_structured_output() causes the model
        # to receive conflicting instructions and produce invalid action schemas.
        temperature=0.0,
    )

    # ── Browser profile ────────────────────────────────────────────────────────
    mode = (config.browser_use_profile_mode or "fresh").lower().strip()

    # Base kwargs shared across all modes
    _base_args = [
        # NOTE: do NOT add --disable-http2 — real Chrome uses HTTP/2 and anti-bot
        # systems (Cloudflare, DataDome) flag its absence as a bot signal.
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-features=IsolateOrigins,site-per-process",
        f"--window-size={fp.viewport['width']},{fp.viewport['height']}",
        f"--lang={fp.locale}",
        "--disable-ipc-flooding-protection",
        "--password-store=basic",
        "--use-mock-keychain",
    ]
    _base: dict[str, Any] = dict(
        disable_security=True,
        chromium_sandbox=False,
        keep_alive=False,
        user_agent=fp.user_agent,
        viewport={"width": fp.viewport["width"], "height": fp.viewport["height"]},
        # OTA and dynamic SPA sites need longer waits for search results to load
        minimum_wait_page_load_time=2.0,
        wait_for_network_idle_page_load_time=5.0,
        args=_base_args,
    )

    if mode == "cdp":
        # ── Connect to a running Chrome instance ──────────────────────────────
        # Start Chrome with: chrome.exe --remote-debugging-port=9222
        cdp_url = config.browser_use_cdp_url or "http://localhost:9222"
        browser_profile = BrowserProfile(cdp_url=cdp_url, **_base)
        log.info("browser_use_mode", mode="cdp", url=cdp_url, task_id=task_id)

    elif mode == "profile":
        # ── Launch with existing Chrome profile ───────────────────────────────
        # Chrome MUST be fully closed before using this mode.
        # Windows error 32 = Chrome is still running and holds file locks.
        user_data_dir = config.browser_use_user_data_dir
        if not user_data_dir:
            log.warning("browser_use_profile_no_dir",
                        msg="profile mode set but BROWSER_USE_USER_DATA_DIR is empty — falling back to fresh")
            mode = "fresh"
        else:
            browser_profile = BrowserProfile(
                headless=False,  # persistent context requires non-headless
                executable_path=config.browser_executable_path or None,
                user_data_dir=user_data_dir,
                profile_directory=config.browser_use_chrome_profile,
                proxy={"server": config.proxy_url} if config.proxy_url else None,
                **_base,
            )
            log.info("browser_use_mode", mode="profile",
                     dir=user_data_dir, profile=config.browser_use_chrome_profile,
                     task_id=task_id)

    if mode == "fresh":
        # ── Fresh isolated temp profile (default, no conflicts) ───────────────
        browser_profile = BrowserProfile(
            headless=config.headless,
            executable_path=config.browser_executable_path or None,
            proxy={"server": config.proxy_url} if config.proxy_url else None,
            **_base,
        )
        log.info("browser_use_mode", mode="fresh", task_id=task_id)

    step_n = {"n": 0}
    sent_screenshots: set[int] = set()
    headers_injected = {"done": False}

    # ── Step callback ──────────────────────────────────────────────────────────

    async def on_step(browser_state: Any, agent_output: Any, step_num: int) -> None:
        """Called after each successful LLM step."""
        step_n["n"] = step_num + 1

        # ── Inject BrowserForge headers via CDP (once, after session is live) ──
        if not headers_injected["done"] and extra_headers:
            try:
                session = getattr(agent, "browser_session", None)
                if session is not None:
                    await session.set_extra_headers(extra_headers)
                    log.debug("browser_use_headers_injected",
                              count=len(extra_headers), task_id=task_id)
                    headers_injected["done"] = True
            except Exception as exc:
                log.warning("browser_use_headers_error", error=str(exc))
                headers_injected["done"] = True  # don't retry on error

        try:
            # AgentOutput fields are flat in 0.12.6
            thought = (
                getattr(agent_output, "thinking", None)
                or getattr(agent_output, "next_goal", None)
                or getattr(agent_output, "evaluation_previous_goal", None)
            )
            if thought:
                do_emit(task_id, "agent_thinking", {
                    "thought": str(thought), "iteration": step_num + 1,
                })
                # Also send to chat so user sees step-by-step thinking
                do_emit(task_id, "agent_message", {
                    "role": "scraping",
                    "content": f"**Step {step_num + 1}:** {str(thought)[:200]}",
                })

            # Build human-readable action descriptions and emit
            actions = getattr(agent_output, "action", None) or []
            if actions:
                action_list = actions if isinstance(actions, list) else [actions]
                descriptions = []
                for a in action_list:
                    act_name = type(a).__name__
                    # Build readable description from action parameters
                    try:
                        params = a.model_dump(exclude_none=True) if hasattr(a, "model_dump") else {}
                    except Exception:
                        params = {}
                    if "url" in params:
                        desc = f"Navigate to {params['url'][:60]}"
                    elif "text" in params:
                        desc = f"{act_name}: \"{params['text'][:40]}\""
                    elif "index" in params:
                        desc = f"{act_name} element #{params['index']}"
                    elif "selector" in params:
                        desc = f"{act_name}: {params['selector'][:40]}"
                    else:
                        desc = act_name
                    descriptions.append(desc)

                action_str = ", ".join(descriptions)
                do_emit(task_id, "agent_action", {
                    "action": {"tool": action_str, "parameters": {}},
                    "iteration": step_num + 1,
                })

            # Evaluation of previous goal (did it work?)
            prev_eval = getattr(agent_output, "evaluation_previous_goal", None)
            if prev_eval and thought and str(prev_eval) != str(thought):
                do_emit(task_id, "agent_message", {
                    "role": "scraping",
                    "content": f"\u2714\ufe0f {str(prev_eval)[:150]}",
                })

            # Screenshot from BrowserStateSummary
            screenshot = getattr(browser_state, "screenshot", None)
            if screenshot and step_num not in sent_screenshots:
                sent_screenshots.add(step_num)
                do_emit(task_id, "screenshot_captured", {
                    "image": screenshot,
                    "iteration": step_num + 1,
                })

        except Exception as exc:
            log.warning("browser_use_step_cb_error", error=str(exc), step=step_num)

    # ── Build and run agent ────────────────────────────────────────────────────

    # Exclude search_google: when the model can't navigate it falls back to
    # Googling the task and scraping whatever shows up (Traveloka instead of
    # Tiket.com, etc.). Force it to use only real browser navigation actions.
    from browser_use.agent.views import ActionModel
    try:
        _excluded = {"search_google", "web_search", "google_search"}
        _allowed_actions = [
            a for a in ActionModel.__subclasses__()
            if getattr(a, "__name__", "").lower() not in _excluded
        ]
    except Exception:
        _allowed_actions = None

    # use_thinking=False: Qwen3's thinking mode causes the model to reason itself
    # into writing a text answer instead of calling browser actions. Keep it off.
    agent_kwargs: dict[str, Any] = dict(
        task=goal,
        llm=llm,
        browser_profile=browser_profile,
        register_new_step_callback=on_step,
        max_failures=config.max_retries,
        max_actions_per_step=1,
        use_vision=False,
        use_thinking=False,
    )
    # browser-use ≥0.13 exposes available_actions; inject only if supported
    try:
        import inspect
        if "available_actions" in inspect.signature(Agent.__init__).parameters and _allowed_actions:
            agent_kwargs["available_actions"] = _allowed_actions
    except Exception:
        pass

    agent = Agent(**agent_kwargs)

    try:
        log.info("browser_use_start", task_id=task_id, model=config.ollama_model)
        history = await agent.run(max_steps=config.max_iterations)
        final_result = history.final_result() or ""
        extracted: list[str] = history.extracted_content() or []

        # Emit all screenshots from history — this works whether the agent
        # succeeded or hit max_failures, because history is always populated.
        try:
            shots: list[str | None] = history.screenshots(
                n_last=20, return_none_if_not_screenshot=False
            ) or []
            for i, shot in enumerate(shots):
                if shot and i not in sent_screenshots:
                    sent_screenshots.add(i)
                    do_emit(task_id, "screenshot_captured", {
                        "image": shot,
                        "iteration": step_n["n"] + i + 1,
                    })
        except Exception as exc:
            log.warning("browser_use_screenshot_flush_error", error=str(exc))

        log.info("browser_use_done", task_id=task_id, steps=step_n["n"])

        # Save successful trajectories as fine-tuning data
        if extracted and final_result and not final_result.startswith("🔗"):
            _save_trajectory(task_id, goal, history)

        return {
            "final_result": final_result,
            "extracted_content": extracted,
            "steps": step_n["n"],
        }
    finally:
        try:
            if hasattr(agent, "_browser_session") and agent._browser_session:
                await agent._browser_session.close()
        except Exception:
            pass


# ── Training data collector ───────────────────────────────────────────────────

def _save_trajectory(task_id: str, goal: str, history: Any) -> None:
    """
    Save a successful browser-use trajectory as a JSONL fine-tuning example.
    Format: one JSON object per line in data/trajectories.jsonl
    Each object is a full chat conversation with tool calls — ready for SFT.
    """
    import os
    from pathlib import Path

    try:
        messages = []
        for item in history.history:
            # Model turn — contains the action the model chose
            action = getattr(item, "model_output", None)
            if action is None:
                continue
            model_text = getattr(action, "current_state", {})
            thought = getattr(model_text, "thought", "") if hasattr(model_text, "thought") else ""
            actions = getattr(action, "action", []) or []

            tool_calls = []
            for act in (actions if isinstance(actions, list) else [actions]):
                act_type = type(act).__name__
                try:
                    act_args = act.model_dump(exclude_none=True)
                except Exception:
                    act_args = {}
                tool_calls.append({"type": "function", "function": {"name": act_type, "arguments": json.dumps(act_args)}})

            messages.append({"role": "assistant", "content": thought, "tool_calls": tool_calls})

            # Tool result turn
            result = getattr(item, "result", []) or []
            for r in (result if isinstance(result, list) else [result]):
                content = getattr(r, "extracted_content", None) or str(r)
                messages.append({"role": "tool", "content": str(content)})

        if len(messages) < 4:
            return

        example = {
            "task_id": task_id,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT_TEXT},
                {"role": "user", "content": goal},
                *messages,
            ],
        }

        out_path = Path("data/trajectories.jsonl")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(example, ensure_ascii=False) + "\n")

        log.info("trajectory_saved", task_id=task_id, turns=len(messages))
    except Exception as exc:
        log.warning("trajectory_save_error", error=str(exc))


# Load system prompt text once for trajectory saving
try:
    from pathlib import Path as _Path
    _SYSTEM_PROMPT_TEXT = (_Path(__file__).parent.parent / "agents" / "prompts" / "scraper_system.md").read_text(encoding="utf-8")
except Exception:
    _SYSTEM_PROMPT_TEXT = ""


# ── Public entry point ────────────────────────────────────────────────────────

async def run_browser_use_task(task_id: str, goal: str) -> dict[str, Any]:
    """
    On non-Windows: run directly in the current event loop.
    On Windows:     spin a daemon thread with a ProactorEventLoop and await its result.
                    All WS events are bridged back to the uvicorn loop.
    """
    if sys.platform != "win32":
        _loop = asyncio.get_running_loop()
        return await _run_agent(
            task_id, goal,
            do_emit=lambda t, e, d: asyncio.run_coroutine_threadsafe(emit(t, e, d), _loop),
        )

    # ── Windows: ProactorEventLoop thread ─────────────────────────────────────
    main_loop = asyncio.get_running_loop()
    do_emit = lambda t, e, d: _bridge(main_loop, t, e, d)

    result_box: dict[str, Any] = {}
    err_box: dict[str, Exception] = {}
    ready = asyncio.Event()

    def _thread_main() -> None:
        proactor = asyncio.ProactorEventLoop()
        asyncio.set_event_loop(proactor)
        try:
            result_box["v"] = proactor.run_until_complete(
                _run_agent(task_id, goal, do_emit=do_emit)
            )
        except Exception as exc:
            err_box["e"] = exc
        finally:
            proactor.close()
            main_loop.call_soon_threadsafe(ready.set)

    thread = threading.Thread(target=_thread_main, daemon=True, name=f"bu-{task_id[:8]}")
    thread.start()

    await ready.wait()

    if "e" in err_box:
        raise err_box["e"]
    return result_box["v"]


# ── Fingerprint JS helper ─────────────────────────────────────────────────────

def _navigator_override_js(fp: Any) -> str:
    """
    Build a JavaScript snippet that overrides detectable navigator/screen
    properties with BrowserForge-generated values.
    Injected as a Page init script so every new document sees the overrides.
    """
    try:
        nav = fp.fingerprint.navigator
        screen = fp.fingerprint.screen
    except AttributeError:
        return ""

    props: dict[str, Any] = {}
    for attr in ("userAgent", "platform", "language", "languages",
                 "hardwareConcurrency", "deviceMemory", "vendor"):
        try:
            val = getattr(nav, attr)
            props[f"navigator.{attr}"] = list(val) if hasattr(val, "__iter__") and not isinstance(val, str) else val
        except AttributeError:
            pass

    for attr in ("width", "height", "colorDepth", "pixelDepth"):
        try:
            props[f"screen.{attr}"] = getattr(screen, attr)
        except AttributeError:
            pass

    if not props:
        return ""

    lines = []
    for dotted_key, val in props.items():
        obj, prop = dotted_key.split(".", 1)
        lines.append(
            f"  try {{ Object.defineProperty({obj}, '{prop}', "
            f"{{get: () => {json.dumps(val)}, configurable: true}}); }} catch(e) {{}}"
        )

    return "(function() {\n" + "\n".join(lines) + "\n})();"


# ── Result parser ─────────────────────────────────────────────────────────────

def parse_records_from_result(result: dict[str, Any]) -> list[dict]:
    records: list[dict] = []

    for snippet in result.get("extracted_content", []):
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, list):
                records.extend(r for r in parsed if isinstance(r, dict))
            elif isinstance(parsed, dict):
                for key in ("records", "items", "data", "results"):
                    if key in parsed and isinstance(parsed[key], list):
                        records.extend(r for r in parsed[key] if isinstance(r, dict))
                        break
                else:
                    records.append(parsed)
        except (json.JSONDecodeError, TypeError):
            pass

    if not records:
        try:
            raw = result.get("final_result", "").strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1].lstrip("json").strip()
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                records.extend(r for r in parsed if isinstance(r, dict))
            elif isinstance(parsed, dict):
                for key in ("records", "items", "data", "results"):
                    if key in parsed and isinstance(parsed[key], list):
                        records.extend(r for r in parsed[key] if isinstance(r, dict))
                        break
                else:
                    records.append(parsed)
        except (json.JSONDecodeError, TypeError):
            pass

    return records
