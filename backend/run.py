"""
Uvicorn launcher that guarantees WindowsProactorEventLoopPolicy is set
before any event loop is created.

Usage:  python -m backend.run
        python backend/run.py
"""
import sys
import asyncio

# Must happen before uvicorn imports anything that touches the event loop.
# SelectorEventLoop (Windows default) raises NotImplementedError for
# asyncio.create_subprocess_exec — needed by browser_use's LocalBrowserWatchdog.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import os
import uvicorn
from dotenv import load_dotenv

# Load .env from the project root (one level above this file)
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_ROOT, ".env"))

port = int(os.getenv("BACKEND_PORT", "8000"))
reload = "--reload" in sys.argv or "-r" in sys.argv

if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=port,
        reload=reload,
        # On Windows, ProactorEventLoop is already set above; keep asyncio loop
        loop="asyncio",
    )
