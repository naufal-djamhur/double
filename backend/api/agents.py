from fastapi import APIRouter
from ..config import config
from ..llm.vram_manager import get_vram_usage

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("")
async def list_agents():
    return [
        {"id": "pm", "name": "PM Agent", "description": "Product planning and requirements"},
        {"id": "coding", "name": "Coding Agent", "description": "Code generation and execution"},
        {"id": "scraping", "name": "Scraping Agent", "description": "Autonomous web scraping"},
    ]


@router.get("/status")
async def agent_status():
    vram = get_vram_usage()
    return {
        "model": config.ollama_model,
        "ollama_url": config.ollama_base_url,
        "vram": vram,
    }


@router.post("/config")
async def update_config(data: dict):
    # Runtime config updates (MVP: just return current)
    return {"ok": True, "config": {
        "model": config.ollama_model,
        "num_ctx": config.ollama_num_ctx,
        "headless": config.headless,
    }}
