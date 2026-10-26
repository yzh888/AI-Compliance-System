"""Publish/subscribe for AgentEvent, consumed by the frontend over Server-Sent Events."""

from __future__ import annotations

import asyncio
from collections import defaultdict

from ..models.common import AgentEvent


class EventBus:
    def __init__(self) -> None:
        self._history: dict[str, list[AgentEvent]] = defaultdict(list)
        self._subscribers: dict[str, list[asyncio.Queue[AgentEvent]]] = defaultdict(list)

    def publish(self, event: AgentEvent) -> None:
        self._history[event.case_id].append(event)
        for queue in self._subscribers[event.case_id]:
            queue.put_nowait(event)

    def history(self, case_id: str) -> list[AgentEvent]:
        return list(self._history[case_id])

    def subscribe(self, case_id: str) -> asyncio.Queue[AgentEvent]:
        queue: asyncio.Queue[AgentEvent] = asyncio.Queue()
        self._subscribers[case_id].append(queue)
        return queue

    def unsubscribe(self, case_id: str, queue: asyncio.Queue[AgentEvent]) -> None:
        if queue in self._subscribers[case_id]:
            self._subscribers[case_id].remove(queue)


event_bus = EventBus()
