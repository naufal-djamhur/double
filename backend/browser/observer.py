from playwright.async_api import Page


async def get_accessibility_tree(page: Page) -> str:
    """Extract compact accessibility tree — primary page state representation."""
    snapshot = await page.accessibility.snapshot()
    if not snapshot:
        return "(empty page)"
    return _flatten_tree(snapshot, depth=0, max_depth=5)


def _flatten_tree(node: dict, depth: int, max_depth: int) -> str:
    if depth > max_depth:
        return ""
    indent = "  " * depth
    role = node.get("role", "")
    name = node.get("name", "")
    value = node.get("value", "")

    line = f"{indent}[{role}]"
    if name:
        line += f" {name[:80]}"
    if value:
        line += f" = {str(value)[:40]}"

    children = node.get("children", [])
    child_lines = [_flatten_tree(c, depth + 1, max_depth) for c in children]
    child_text = "\n".join(l for l in child_lines if l)

    return f"{line}\n{child_text}" if child_text else line


async def get_page_summary(page: Page) -> str:
    """Compact summary for LLM context (~200-400 tokens)."""
    url = page.url
    title = await page.title()
    tree = await get_accessibility_tree(page)
    # Cap to keep context usage reasonable
    return f"URL: {url}\nTitle: {title}\n\n{tree[:3000]}"


async def detect_obstacles(page: Page) -> dict:
    """Check for captcha, login walls, Cloudflare challenges."""
    text = (await page.content()).lower()
    return {
        "captcha": any(k in text for k in ["captcha", "recaptcha", "hcaptcha", "are you human"]),
        "cloudflare": "just a moment" in text or "cf-browser-verification" in text,
        "login_wall": any(k in text for k in ["sign in to continue", "login required", "please log in"]),
        "rate_limited": any(k in text for k in ["too many requests", "rate limit", "429"]),
    }
