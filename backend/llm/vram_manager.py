import asyncio
import subprocess
import structlog

log = structlog.get_logger()

# Single semaphore — only one LLM call at a time to respect 8GB VRAM
_llm_semaphore = asyncio.Semaphore(1)


def get_semaphore() -> asyncio.Semaphore:
    return _llm_semaphore


def get_vram_usage() -> dict:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.free,memory.total", "--format=csv,noheader,nounits"],
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        used, free, total = [int(x.strip()) for x in out.split(",")]
        return {"used_mb": used, "free_mb": free, "total_mb": total}
    except Exception:
        return {"used_mb": 0, "free_mb": 0, "total_mb": 0}


async def check_model_fits(model: str, required_mb: int = 5000) -> bool:
    info = get_vram_usage()
    if info["total_mb"] == 0:
        return True  # no GPU info — proceed anyway
    fits = info["free_mb"] >= required_mb
    if not fits:
        log.warning("vram_tight", free_mb=info["free_mb"], required_mb=required_mb)
    return fits


async def unload_model(base_url: str, model: str) -> None:
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{base_url}/api/generate",
                json={"model": model, "keep_alive": 0},
                timeout=10,
            )
        log.info("model_unloaded", model=model)
    except Exception as exc:
        log.warning("model_unload_failed", error=str(exc))
