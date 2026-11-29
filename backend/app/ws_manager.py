"""Per-consultation WebSocket connections for live transcript pushes."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, consultation_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[consultation_id].add(websocket)

    def disconnect(self, consultation_id: int, websocket: WebSocket) -> None:
        self._connections[consultation_id].discard(websocket)
        if not self._connections[consultation_id]:
            self._connections.pop(consultation_id, None)

    async def broadcast(self, consultation_id: int, payload: dict[str, Any]) -> None:
        for websocket in list(self._connections.get(consultation_id, ())):
            try:
                await websocket.send_json(payload)
            except Exception:
                self.disconnect(consultation_id, websocket)


manager = ConnectionManager()
