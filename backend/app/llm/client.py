"""
Shared LLMClient interface (Stage 1, Figure G1a).

Agents never call a model SDK directly. They call
    await llm.complete_json(task="contract.extract", system=..., payload={...})
and always validate the returned JSON themselves (quotes must exist in the
source text, fields must have the right shape). Every call is recorded in a
trace so the demo can show what the model was asked and what it answered.
"""

from __future__ import annotations

import contextvars
import json
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class LLMError(Exception):
    """The AI service failed or returned something unusable."""


class LLMCall(BaseModel):
    task: str
    model: str
    system: str
    payload: dict[str, Any]
    response: dict[str, Any] | None = None
    error: str | None = None
    duration_ms: int = 0
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# Calls made while handling a case are collected under that case's id.
current_trace: contextvars.ContextVar[list[LLMCall] | None] = contextvars.ContextVar(
    "current_trace", default=None)


class LLMClient(ABC):
    model_name: str = "unknown"

    async def complete_json(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
        call = LLMCall(task=task, model=self.model_name, system=system, payload=payload)
        started = time.perf_counter()
        try:
            call.response = await self._complete(task, system, payload)
            if not isinstance(call.response, dict):
                raise LLMError(f"{task}: expected a JSON object")
            return call.response
        except LLMError as exc:
            call.error = str(exc)
            raise
        except Exception as exc:  # network errors, bad JSON, provider errors
            call.error = f"{type(exc).__name__}: {exc}"
            raise LLMError(call.error) from exc
        finally:
            call.duration_ms = int((time.perf_counter() - started) * 1000)
            trace = current_trace.get()
            if trace is not None:
                trace.append(call)

    @abstractmethod
    async def _complete(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
        ...


def build_user_message(payload: dict[str, Any]) -> str:
    return "Input (JSON):\n" + json.dumps(payload, ensure_ascii=False, default=str, indent=2) + \
        "\n\nReply with one JSON object only, no prose."
