import re
from playwright.async_api import Page
from ..browser.stealth import human_delay


NEXT_SELECTORS = [
    "[aria-label='Next page']",
    "[aria-label='next']",
    "a[rel='next']",
    ".pagination .next",
    "button:has-text('Next')",
    "a:has-text('Next')",
    "[data-testid='next-page']",
    ".next-page",
    "li.next a",
]


async def find_next_button(page: Page):
    for sel in NEXT_SELECTORS:
        try:
            el = page.locator(sel).first
            if await el.is_visible(timeout=1000):
                return el
        except Exception:
            continue
    return None


async def has_more_pages(page: Page) -> bool:
    btn = await find_next_button(page)
    if btn:
        return True
    # Check for infinite scroll: page height grows
    return False


async def go_next_page(page: Page) -> bool:
    btn = await find_next_button(page)
    if btn:
        await btn.click()
        await page.wait_for_load_state("domcontentloaded")
        await human_delay(1000, 2500)
        return True

    # Try URL-based pagination
    url = page.url
    match = re.search(r"[?&](page|p|offset)=(\d+)", url)
    if match:
        param = match.group(1)
        current = int(match.group(2))
        new_url = re.sub(rf"({param}=)\d+", rf"\g<1>{current + 1}", url)
        await page.goto(new_url, wait_until="domcontentloaded")
        await human_delay(1000, 2000)
        return True

    return False
