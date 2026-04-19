"""
Browser profile generation using browserforge.
Produces consistent (UA, HTTP headers, viewport, TLS impersonation target) tuples
so every layer of the stack speaks with one voice.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from browserforge.fingerprints import FingerprintGenerator, Screen
from browserforge.headers import HeaderGenerator

# ---------------------------------------------------------------------------
# Singletons — build bayesian nets once at import time
# ---------------------------------------------------------------------------

_header_gen = HeaderGenerator(
    browser=("chrome", "firefox", "edge"),
    os=("windows", "macos", "linux"),
    device="desktop",
    locale=("en-US", "en-GB"),
    http_version=2,
)

_fp_gen = FingerprintGenerator(
    screen=Screen(min_width=1280, max_width=1920, min_height=720, max_height=1080),
    browser=("chrome", "firefox", "edge"),
    os=("windows", "macos", "linux"),
    device="desktop",
)

# ---------------------------------------------------------------------------
# curl_cffi impersonation catalog
# ---------------------------------------------------------------------------

_CHROME_TARGETS = ["chrome131", "chrome124", "chrome123", "chrome120", "chrome119"]
_EDGE_TARGETS = ["edge101"]
_SAFARI_TARGETS = ["safari17_0", "safari18_0"]
_FIREFOX_TARGETS = ["firefox133"]

_TIMEZONES = [
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
    "America/Denver",
    "Europe/London",
    "Europe/Paris",
    "Europe/Berlin",
]
_LOCALES = ["en-US", "en-GB", "en-CA", "en-AU"]


# ---------------------------------------------------------------------------
# Profile dataclass
# ---------------------------------------------------------------------------

@dataclass
class BrowserProfile:
    user_agent: str
    # Lowercase header dict (all browserforge sec-ch-ua, accept, etc.)
    headers: dict[str, str]
    viewport: dict[str, int]
    # curl_cffi impersonate string — matches TLS/JA3 to the UA
    curl_impersonate: str
    locale: str
    timezone: str
    platform: str
    # Raw fingerprint object (useful for JS injection later)
    fingerprint: object = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ua_to_impersonate(ua: str) -> str:
    """Pick the curl_cffi impersonation that best matches a User-Agent string."""
    low = ua.lower()
    if "edg/" in low or "edge/" in low:
        return random.choice(_EDGE_TARGETS)
    if "firefox/" in low:
        return random.choice(_FIREFOX_TARGETS)
    if "safari/" in low and "chrome" not in low:
        return random.choice(_SAFARI_TARGETS)
    # Chrome — try to find exact major version first
    m = re.search(r"chrome/(\d+)", low)
    if m:
        major = int(m.group(1))
        for target in _CHROME_TARGETS:
            tver = int(target.replace("chrome", ""))
            if abs(major - tver) <= 2:
                return target
    return random.choice(_CHROME_TARGETS)


def _ua_to_platform(ua: str) -> str:
    low = ua.lower()
    if "windows" in low:
        return "Win32"
    if "macintosh" in low or "mac os x" in low:
        return "MacIntel"
    return "Linux x86_64"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_profile() -> BrowserProfile:
    """
    Generate a single coherent browser profile:
      - browserforge headers (incl. Sec-CH-UA, Accept-Language, etc.)
      - viewport derived from fingerprint screen resolution
      - curl_cffi impersonation target that matches the UA
    """
    fingerprint = _fp_gen.generate()
    headers: dict[str, str] = _header_gen.generate()

    # browserforge may return mixed-case keys — normalise to lowercase
    headers = {k.lower(): v for k, v in headers.items()}

    ua = headers.get("user-agent", "")
    if not ua:
        # Fallback: pull from fingerprint navigator if headers are missing it
        try:
            ua = fingerprint.navigator.userAgent
            headers["user-agent"] = ua
        except AttributeError:
            ua = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
            headers["user-agent"] = ua

    screen = fingerprint.screen
    viewport = {
        "width": max(800, screen.width + random.randint(-20, 20)),
        "height": max(600, screen.height + random.randint(-10, 10)),
    }

    return BrowserProfile(
        user_agent=ua,
        headers=headers,
        viewport=viewport,
        curl_impersonate=_ua_to_impersonate(ua),
        locale=random.choice(_LOCALES),
        timezone=random.choice(_TIMEZONES),
        platform=_ua_to_platform(ua),
        fingerprint=fingerprint,
    )
