"""
Fingerprinted async HTTP client.

Uses curl_cffi to send requests with a real browser's TLS/JA3 fingerprint
and browserforge-generated headers, so HTTP-level requests look indistinguishable
from the matching browser.
"""
from __future__ import annotations

import re
from typing import Any

from curl_cffi.requests import AsyncSession

from .fingerprint import BrowserProfile, generate_profile


async def fingerprinted_get(
    url: str,
    *,
    profile: BrowserProfile | None = None,
    cookies: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 15,
) -> Any:
    """
    GET *url* with a real-browser TLS fingerprint + matching HTTP headers.
    Returns parsed JSON.  Raises on non-2xx.

    Pass a *profile* to keep the same identity across multiple requests
    (same session → same TLS fingerprint + same UA).
    """
    if profile is None:
        profile = generate_profile()

    # Build a header dict that looks right for the chosen browser.
    # Start from the full browserforge set, then ensure mandatory ones are present.
    send_headers: dict[str, str] = {
        "user-agent": profile.user_agent,
        "accept": profile.headers.get(
            "accept", "application/json, text/html, */*;q=0.8"
        ),
        "accept-language": profile.headers.get("accept-language", "en-US,en;q=0.9"),
        "accept-encoding": "gzip, deflate, br, zstd",
        "cache-control": "no-cache",
        "pragma": "no-cache",
    }

    # Include browser-specific hint headers when present (Chrome/Edge)
    for key in (
        "sec-ch-ua",
        "sec-ch-ua-mobile",
        "sec-ch-ua-platform",
        "sec-fetch-dest",
        "sec-fetch-mode",
        "sec-fetch-site",
        "sec-fetch-user",
        "upgrade-insecure-requests",
    ):
        if key in profile.headers:
            send_headers[key] = profile.headers[key]

    async with AsyncSession(impersonate=profile.curl_impersonate) as session:
        resp = await session.get(
            url,
            headers=send_headers,
            cookies=cookies or {},
            params=params,
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()


async def fingerprinted_post(
    url: str,
    *,
    json: Any = None,
    data: Any = None,
    profile: BrowserProfile | None = None,
    cookies: dict[str, str] | None = None,
    timeout: int = 15,
) -> Any:
    """POST variant — same TLS/header spoofing, returns parsed JSON."""
    if profile is None:
        profile = generate_profile()

    send_headers: dict[str, str] = {
        "user-agent": profile.user_agent,
        "accept": profile.headers.get("accept", "application/json, */*;q=0.8"),
        "accept-language": profile.headers.get("accept-language", "en-US,en;q=0.9"),
        "accept-encoding": "gzip, deflate, br, zstd",
        "content-type": "application/json",
        "origin": "",  # filled by caller or left empty
        "cache-control": "no-cache",
    }
    for key in ("sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-platform",
                "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site"):
        if key in profile.headers:
            send_headers[key] = profile.headers[key]

    async with AsyncSession(impersonate=profile.curl_impersonate) as session:
        resp = await session.post(
            url,
            headers=send_headers,
            json=json,
            data=data,
            cookies=cookies or {},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()


async def fingerprinted_get_html(
    url: str,
    *,
    profile: BrowserProfile | None = None,
    timeout: int = 20,
) -> str:
    """GET *url* following redirects, returns response HTML as text."""
    if profile is None:
        profile = generate_profile()

    send_headers: dict[str, str] = {
        "user-agent": profile.user_agent,
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "accept-language": profile.headers.get("accept-language", "en-US,en;q=0.9"),
        "accept-encoding": "gzip, deflate, br, zstd",
        "cache-control": "no-cache",
    }
    for key in ("sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-platform",
                "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site", "sec-fetch-user"):
        if key in profile.headers:
            send_headers[key] = profile.headers[key]

    async with AsyncSession(impersonate=profile.curl_impersonate) as session:
        resp = await session.get(url, headers=send_headers, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        return resp.text


def apply_url_overrides(url: str, overrides: dict[str, Any]) -> str:
    """Replace query-string parameter values in *url* using *overrides*."""
    for key, value in overrides.items():
        url = re.sub(
            rf"([?&]{re.escape(key)}=)[^&]*",
            rf"\g<1>{value}",
            url,
        )
    return url
