from __future__ import annotations

import asyncio
from collections import defaultdict

from fastapi import WebSocket

from backend.core.logging_config import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, list[WebSocket]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def connect(self, task_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[task_id].append(websocket)
        logger.info("ws_connected", task_id=task_id)

    async def disconnect(self, task_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(task_id, [])
            if websocket in conns:
                conns.remove(websocket)
        logger.info("ws_disconnected", task_id=task_id)

    async def broadcast(self, task_id: str, payload: dict) -> None:
        conns = list(self._connections.get(task_id, []))
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(task_id, ws)

    async def send_event(self, task_id: str, event_type: str, data: dict) -> None:
        await self.broadcast(task_id, {"event": event_type, "data": data})


manager = ConnectionManager()
