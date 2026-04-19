from playwright.async_api import Page

from .fingerprint import generate_profile
from .http_client import apply_url_overrides, fingerprinted_get


class NetworkInterceptor:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.captured: list[dict] = []
        # One profile per interceptor — all replay requests share the same identity
        self._profile = generate_profile()

    def start(self, pattern: str = "") -> None:
        self._pattern = pattern

        async def _on_response(response):
            if self._pattern and self._pattern not in response.url:
                return
            ct = response.headers.get("content-type", "")
            if "json" not in ct:
                return
            try:
                body = await response.json()
                self.captured.append({
                    "url": response.url,
                    "status": response.status,
                    "data": body,
                })
            except Exception:
                pass

        self.page.on("response", _on_response)

    def get_captured(self) -> list[dict]:
        return list(self.captured)

    def clear(self) -> None:
        self.captured.clear()

    async def replay(self, captured_url: str, overrides: dict | None = None) -> dict | None:
        """Re-fetch a captured API URL with fingerprinted TLS/JA3 and matching headers."""
        url = apply_url_overrides(captured_url, overrides or {})
        cookies = {c["name"]: c["value"] for c in await self.page.context.cookies()}
        return await fingerprinted_get(url, profile=self._profile, cookies=cookies)
