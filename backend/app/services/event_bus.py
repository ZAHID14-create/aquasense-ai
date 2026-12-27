"""Modular event bus for notifying connected clients when validated data changes."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List


class DataEventBus:
    """In-process pub/sub event bus supporting Server-Sent Events (SSE)."""

    def __init__(self) -> None:
        self._subscribers: List[asyncio.Queue] = []

    async def publish(self, event_type: str, payload: Dict[str, Any]) -> None:
        event = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        }
        dead_queues: List[asyncio.Queue] = []
        for q in self._subscribers:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                dead_queues.append(q)
        for q in dead_queues:
            if q in self._subscribers:
                self._subscribers.remove(q)

    async def subscribe(self) -> AsyncGenerator[str, None]:
        queue: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._subscribers.append(queue)
        try:
            # Send initial connected event
            yield f"event: connected\ndata: {json.dumps({'status': 'subscribed'})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            if queue in self._subscribers:
                self._subscribers.remove(queue)
