from typing import Any

import structlog

from ..browser.actions import (
    click, evaluate_js, go_back, hover, press_key,
    scroll, select_option, type_text, wait_for_selector,
)
from ..browser.controller import BrowserController
from ..browser.observer import detect_obstacles, get_page_summary
from ..pipeline.extractor import extract_structured
from ..websocket.events import emit

log = structlog.get_logger()


async def execute_action(
    ctrl: BrowserController,
    tool: str,
    params: dict,
    task_id: str,
) -> tuple[bool, Any, str | None]:
    """Execute a single browser action. Returns (success, result, error)."""
    page = ctrl.page
    try:
        match tool:
            case "navigate":
                result = await ctrl.navigate(params["url"])
            case "click":
                result = await click(page, params["selector"])
            case "type_text":
                result = await type_text(page, params["selector"], params["text"], params.get("clear_first", True))
            case "scroll":
                result = await scroll(page, params.get("direction", "down"), params.get("amount", 500))
            case "wait_for_selector":
                result = await wait_for_selector(page, params["selector"], params.get("timeout", 10000))
            case "hover":
                result = await hover(page, params["selector"])
            case "select_option":
                result = await select_option(page, params["selector"], params["value"])
            case "press_key":
                result = await press_key(page, params["key"])
            case "evaluate_js":
                result = await evaluate_js(page, params["code"])
            case "go_back":
                result = await go_back(page)
            case "get_page_state":
                result = await ctrl.get_page_state()
            case "screenshot":
                b64 = await ctrl.screenshot_b64()
                await emit(task_id, "screenshot_captured", {"image": b64})
                result = b64
            case "intercept_network":
                ctrl.enable_network_interception(params.get("pattern", ""))
                result = "Network interception enabled"
            case "extract":
                summary = await get_page_summary(page)
                result = await extract_structured(
                    summary,
                    params.get("prompt", "Extract all data"),
                    params.get("schema"),
                    task_id=task_id,
                )
                await emit(task_id, "data_extracted", {"data": result})
            case _:
                return False, None, f"Unknown tool: {tool}"

        # After every action, check for obstacles
        obstacles = await detect_obstacles(page)
        if obstacles["captcha"]:
            await emit(task_id, "error_occurred", {"type": "captcha", "message": "CAPTCHA detected — pausing"})
            log.warning("captcha_detected", task_id=task_id)
        if obstacles["cloudflare"]:
            log.warning("cloudflare_detected", task_id=task_id)

        return True, result, None
    except Exception as exc:
        log.warning("action_failed", tool=tool, error=str(exc))
        return False, None, str(exc)
