import structlog
from playwright.async_api import Page

from .stealth import human_delay, short_delay, simulate_mouse_move

log = structlog.get_logger()

SELECTOR_FALLBACKS = [
    lambda s: s,                          # original
    lambda s: f"[data-testid='{s}']",    # data-testid
    lambda s: f"[aria-label='{s}']",     # aria-label
    lambda s: f"text={s}",               # text content
    lambda s: f"xpath=//*[contains(text(),'{s}')]",  # xpath
]


async def _find_element(page: Page, selector: str):
    for make_sel in SELECTOR_FALLBACKS:
        try:
            el = page.locator(make_sel(selector)).first
            await el.wait_for(state="visible", timeout=3000)
            return el
        except Exception:
            continue
    raise ValueError(f"Element not found: {selector}")


async def click(page: Page, selector: str) -> str:
    el = await _find_element(page, selector)
    box = await el.bounding_box()
    if box:
        cx = int(box["x"] + box["width"] / 2)
        cy = int(box["y"] + box["height"] / 2)
        await simulate_mouse_move(page, cx, cy)
    await el.click()
    await short_delay()
    return f"Clicked {selector}"


async def type_text(page: Page, selector: str, text: str, clear_first: bool = True) -> str:
    el = await _find_element(page, selector)
    if clear_first:
        await el.clear()
    for char in text:
        await el.type(char, delay=30 + __import__("random").randint(0, 60))
    await short_delay()
    return f"Typed '{text}' into {selector}"


async def scroll(page: Page, direction: str = "down", amount: int = 500) -> str:
    delta = amount if direction in ("down", "right") else -amount
    axis = "window.scrollBy(0, delta)" if direction in ("up", "down") else "window.scrollBy(delta, 0)"
    await page.evaluate(f"(delta) => {axis}", delta)
    await short_delay()
    return f"Scrolled {direction} {amount}px"


async def wait_for_selector(page: Page, selector: str, timeout: int = 10000) -> str:
    await page.wait_for_selector(selector, timeout=timeout)
    return f"Selector visible: {selector}"


async def hover(page: Page, selector: str) -> str:
    el = await _find_element(page, selector)
    await el.hover()
    await short_delay()
    return f"Hovered over {selector}"


async def select_option(page: Page, selector: str, value: str) -> str:
    await page.select_option(selector, value=value)
    await short_delay()
    return f"Selected '{value}' in {selector}"


async def press_key(page: Page, key: str) -> str:
    await page.keyboard.press(key)
    await short_delay()
    return f"Pressed {key}"


async def evaluate_js(page: Page, code: str):
    result = await page.evaluate(code)
    return result


async def go_back(page: Page) -> str:
    await page.go_back(wait_until="domcontentloaded")
    await human_delay(500, 1500)
    return "Navigated back"
