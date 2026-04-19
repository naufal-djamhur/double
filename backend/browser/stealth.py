import asyncio
import random

from .fingerprint import BrowserProfile, generate_profile


def fresh_browser_profile() -> BrowserProfile:
    """Generate a new coherent browser profile (UA + headers + viewport + TLS target)."""
    return generate_profile()


def random_user_agent() -> str:
    return generate_profile().user_agent


def random_viewport() -> dict:
    return generate_profile().viewport


async def human_delay(min_ms: int = 800, max_ms: int = 3000) -> None:
    """Gaussian-distributed delay centered between min and max."""
    mean = (min_ms + max_ms) / 2
    sigma = (max_ms - min_ms) / 6
    delay_ms = max(min_ms, min(max_ms, random.gauss(mean, sigma)))
    await asyncio.sleep(delay_ms / 1000)


async def short_delay() -> None:
    await human_delay(100, 400)


async def simulate_mouse_move(page, target_x: int, target_y: int) -> None:
    """Move mouse along a bezier curve to look human."""
    try:
        curr = await page.evaluate("() => ({x: window.mouseX || 100, y: window.mouseY || 100})")
        x0, y0 = curr.get("x", 100), curr.get("y", 100)

        cx = x0 + random.randint(-100, 100)
        cy = y0 + random.randint(-100, 100)

        steps = random.randint(8, 15)
        for i in range(steps + 1):
            t = i / steps
            x = int((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * target_x)
            y = int((1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * target_y)
            await page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.01, 0.03))
    except Exception:
        pass
