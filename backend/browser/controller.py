from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from playwright.async_api import BrowserContext, Page, async_playwright

from ..config import config
from .stealth import human_delay, random_user_agent, random_viewport

log = structlog.get_logger()


class BrowserController:
    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._context: BrowserContext | None = None
        self.page: Page | None = None
        self._camoufox = None
        self._intercepted: list[dict] = []

    async def start(self) -> None:
        if config.browser_executable_path:
            await self._start_system_browser()
        else:
            await self._start_camoufox()

    async def _start_system_browser(self) -> None:
        """Use the system-installed browser via Playwright directly."""
        self._playwright = await async_playwright().start()
        browser_type = getattr(self._playwright, config.browser_type, self._playwright.chromium)

        self._browser = await browser_type.launch(
            executable_path=config.browser_executable_path,
            headless=config.headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        self._context = await self._browser.new_context(
            user_agent=random_user_agent(),
            viewport=random_viewport(),
            locale="en-US",
            timezone_id="America/New_York",
        )
        self.page = await self._context.new_page()
        self.page.set_default_timeout(30000)
        log.info("browser_started", mode="system", path=config.browser_executable_path, type=config.browser_type)

    async def _start_camoufox(self) -> None:
        """Use Camoufox (anti-bot hardened Firefox fork)."""
        from camoufox.async_api import AsyncCamoufox
        self._camoufox = AsyncCamoufox(
            headless=config.headless,
            humanize=True,
            proxy={"server": config.proxy_url} if config.proxy_url else None,
        )
        self._browser = await self._camoufox.__aenter__()
        self._context = await self._browser.new_context(
            user_agent=random_user_agent(),
            viewport=random_viewport(),
            locale="en-US",
            timezone_id="America/New_York",
        )
        self.page = await self._context.new_page()
        self.page.set_default_timeout(30000)
        log.info("browser_started", mode="camoufox")

    async def stop(self) -> None:
        if self._context:
            await self._context.close()
        if self._browser and config.browser_executable_path:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        if self._camoufox:
            await self._camoufox.__aexit__(None, None, None)
        log.info("browser_stopped")

    async def navigate(self, url: str) -> str:
        await self.page.goto(url, wait_until="domcontentloaded")
        await human_delay(config.min_delay_ms, config.max_delay_ms)
        return f"Navigated to {url}"

    async def get_page_state(self) -> dict:
        title = await self.page.title()
        url = self.page.url
        text = await self.page.evaluate("""() => {
            const els = document.querySelectorAll('h1,h2,h3,p,li,a,td,th,label,button,input,select');
            return Array.from(els)
                .map(e => {
                    const t = (e.innerText || e.value || e.getAttribute('aria-label') || '').trim();
                    const sel = e.tagName.toLowerCase() + (e.id ? '#'+e.id : '') + (e.className ? '.'+e.className.split(' ')[0] : '');
                    return t ? `[${sel}] ${t.slice(0, 100)}` : null;
                })
                .filter(Boolean)
                .slice(0, 300)
                .join('\\n');
        }""")
        return {"url": url, "title": title, "content": text, "intercepted_apis": self._intercepted[-5:]}

    async def screenshot_b64(self) -> str:
        import base64
        data = await self.page.screenshot(type="jpeg", quality=60)
        return base64.b64encode(data).decode()

    def enable_network_interception(self, pattern: str) -> None:
        self._intercepted = []

        async def handle_response(response):
            if pattern in response.url:
                try:
                    body = await response.json()
                    self._intercepted.append({"url": response.url, "data": body})
                except Exception:
                    pass

        self.page.on("response", handle_response)

    def get_intercepted(self) -> list[dict]:
        return list(self._intercepted)


@asynccontextmanager
async def browser_session() -> AsyncGenerator[BrowserController, None]:
    ctrl = BrowserController()
    await ctrl.start()
    try:
        yield ctrl
    finally:
        await ctrl.stop()
