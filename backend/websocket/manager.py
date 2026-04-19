import asyncio
from collections import defaultdict

from fastapi import WebSocket
import structlog

log = structlog.get_logger()


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []
        self._task_subs: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)
        log.info("ws_connected", total=len(self._connections))

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws) if hasattr(self._connections, "discard") else None
        if ws in self._connections:
            self._connections.remove(ws)
        for subs in self._task_subs.values():
            if ws in subs:
                subs.remove(ws)

    async def broadcast(self, message: dict) -> None:
        dead = []
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def send_to_task(self, task_id: str, message: dict) -> None:
        """Broadcast to all connections (for MVP, all share one room)."""
        await self.broadcast({**message, "task_id": task_id})


manager = ConnectionManager()
