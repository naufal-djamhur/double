import sys
import asyncio

# Windows: SelectorEventLoop (uvicorn default) cannot spawn subprocesses.
# browser_use's LocalBrowserWatchdog calls asyncio.create_subprocess_exec to
# launch Chrome, which raises NotImplementedError on SelectorEventLoop.
# ProactorEventLoop supports subprocesses and must be set before the loop starts.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import config
from .database import init_db
from .api import chat, tasks, agents, ws, build, upload, memory

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ]
)

log = structlog.get_logger()

app = FastAPI(title="Multi AI Agent System", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(agents.router, prefix="/api")
app.include_router(build.router, prefix="/api")
app.include_router(upload.router, prefix="/api")
app.include_router(memory.router, prefix="/api")
app.include_router(ws.router)


@app.on_event("startup")
async def startup():
    import os
    os.makedirs("data", exist_ok=True)
    await init_db()
    log.info("startup_complete", model=config.ollama_model, url=config.ollama_base_url)


@app.get("/health")
async def health():
    return {"status": "ok", "model": config.ollama_model}
