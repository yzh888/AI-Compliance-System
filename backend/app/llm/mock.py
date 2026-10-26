"""
Offline, deterministic stand-in for a real model.

Each agent registers a small heuristic per task with @mock_handler("task.name"),
next to the prompt it belongs to. The agent code path (prompt -> JSON -> validation)
is identical for mock and real providers, so swapping LLM_PROVIDER changes only the
"brain", never the agent's control flow.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from .client import LLMClient, LLMError

MockHandler = Callable[[dict[str, Any]], dict[str, Any]]
_handlers: dict[str, MockHandler] = {}


def mock_handler(task: str) -> Callable[[MockHandler], MockHandler]:
    def register(fn: MockHandler) -> MockHandler:
        _handlers[task] = fn
        return fn
    return register


class MockLLMClient(LLMClient):
    model_name = "mock-heuristic"

    def __init__(self, latency_s: float = 0.25):
        self.latency_s = latency_s  # small delay so the live progress view is visible

    async def _complete(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
        handler = _handlers.get(task)
        if handler is None:
            raise LLMError(f"no mock handler registered for task '{task}'")
        if self.latency_s:
            await asyncio.sleep(self.latency_s)
        return handler(payload)
