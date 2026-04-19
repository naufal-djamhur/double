from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    ollama_num_ctx: int = 8192
    ollama_num_parallel: int = 1
    # Set False to disable Qwen3 chain-of-thought thinking (faster, less VRAM)
    ollama_think: bool = False

    # Database
    db_url: str = "sqlite+aiosqlite:///./data/agent.db"

    # Agent behavior
    max_iterations: int = 50
    max_retries: int = 3

    # Browser
    headless: bool = True
    min_delay_ms: int = 800
    max_delay_ms: int = 3000
    # Path to your system browser executable — when set, skips Camoufox and uses
    # Playwright directly with this binary (chromium/chrome/edge/firefox).
    # Example: C:\Program Files\Google\Chrome\Application\chrome.exe
    browser_executable_path: str | None = None
    # "chromium" | "firefox" | "webkit" — only used when browser_executable_path is set
    browser_type: str = "chromium"

    # Browser Use (browser-use library)
    use_browser_use: bool = False

    # Browser Use profile mode:
    #   "fresh"   — isolated temp profile, no conflicts, works anytime (default)
    #   "profile" — your real Chrome profile; Chrome MUST be closed before running
    #   "cdp"     — connect to a running Chrome via CDP (start Chrome with
    #               --remote-debugging-port=9222 first)
    browser_use_profile_mode: str = "fresh"

    # Used when profile_mode = "profile"
    browser_use_user_data_dir: str | None = None   # e.g. C:\Users\You\AppData\Local\Google\Chrome\User Data
    browser_use_chrome_profile: str = "Default"    # sub-folder name: Default, Profile 1, …

    # Used when profile_mode = "cdp"
    browser_use_cdp_url: str = "http://localhost:9222"

    # Anti-bot
    proxy_url: str | None = None
    respect_robots_txt: bool = False

    # Multi-agent model assignments (override in .env)
    # NOTE: deepseek-coder-v2:16b (10GB) and qwen3.6 (23GB) exceed 8GB VRAM.
    # Defaults are sized to fit. Pull models first: ollama pull <model>
    gateway_model: str = "qwen3:4b"               # lightweight router — fast classify only
    agent_coco_model: str = "qwen3:8b"            # chat, teaching, research, PM
    agent_scraping_model: str = "qwen3:4b"        # was: qwen3.6:7b (too large for 8GB)
    agent_coding_model: str = "qwen2.5-coder:7b"  # was: deepseek-coder-v2:16b (too large)
    agent_reasoning_model: str = "mistral:7b"     # planning / analysis

    # VRAM budgets in MB (used for pre-check logging only)
    agent_scraping_vram_mb: int = 3000
    agent_coding_vram_mb: int = 5000
    agent_reasoning_vram_mb: int = 4500

    # App
    backend_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    @property
    def ollama_v1_url(self) -> str:
        return f"{self.ollama_base_url}/v1"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]


@lru_cache
def get_config() -> Config:
    return Config()


config = get_config()
