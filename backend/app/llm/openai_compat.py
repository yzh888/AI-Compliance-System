"""LLMClient for any OpenAI-compatible chat API (OpenAI, Groq, DeepSeek, local Ollama)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from .client import LLMClient, LLMError, build_user_message


class OpenAICompatClient(LLMClient):
    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 60,
                 disable_thinking: bool = False, max_tokens: int = 0, max_concurrency: int = 4,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout_s = timeout_s
        self.disable_thinking = disable_thinking
        self.max_tokens = max_tokens
        self.transport = transport  # tests inject a mock transport
        self._slots = asyncio.Semaphore(max(1, max_concurrency))  # cap on parallel requests

    async def _complete(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with self._slots:
            return await self._complete_one(task, system, payload)

    async def _complete_one(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": build_user_message(payload)},
            ],
        }
        if self.disable_thinking:
            # Qwen3 "soft switch": the course proxy rejects extra request fields such as
            # chat_template_kwargs, so the switch goes in the message itself.
            body["messages"][1]["content"] += "\n/no_think"
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        async with httpx.AsyncClient(timeout=self.timeout_s, transport=self.transport) as client:
            for json_attempt in range(2):
                resp = await self._post(client, body)
                if resp.status_code != 200:
                    raise LLMError(f"{task}: provider returned HTTP {resp.status_code}: {resp.text[:200]}")
                choice = resp.json()["choices"][0]
                content = choice["message"].get("content") or ""
                try:
                    return _parse_json(content, task)
                except LLMError:
                    if json_attempt == 1:
                        reasoning = choice["message"].get("reasoning") or choice["message"].get("reasoning_content") or ""
                        raise LLMError(f"{task}: no valid JSON after a retry (finish_reason="
                                       f"{choice.get('finish_reason')}, {len(content)} chars of answer, "
                                       f"{len(reasoning)} chars of reasoning): {content[:150]!r}")
                    # Models occasionally answer in prose or run out of tokens; ask once more.
                    body["messages"] = body["messages"][:2] + [
                        {"role": "assistant", "content": content[:2000] or "(empty)"},
                        {"role": "user", "content": "That was not a single valid JSON object. Reply again with "
                                                    "one complete JSON object only, no prose."
                                                    + ("\n/no_think" if self.disable_thinking else "")}]
        raise LLMError(f"{task}: unreachable")

    async def _post(self, client: httpx.AsyncClient, body: dict[str, Any]) -> httpx.Response:
        for attempt in range(MAX_RETRIES + 1):
            resp = await client.post(f"{self.base_url}/chat/completions", json=body,
                                     headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code == 400 and "response_format" in body and "response_format" in resp.text:
                body.pop("response_format")  # some providers do not support JSON mode; the prompt still asks for JSON
                continue
            # Free tiers and shared course servers rate-limit or time out under load; back off and retry.
            if resp.status_code not in RETRY_STATUS or attempt == MAX_RETRIES:
                break
            await asyncio.sleep(_retry_delay(resp, attempt))
        return resp


MAX_RETRIES = 3
RETRY_STATUS = {429, 500, 502, 503, 504}


def _retry_delay(resp: httpx.Response, attempt: int) -> float:
    try:
        return min(float(resp.headers.get("retry-after", "")), 20.0)
    except ValueError:
        return 2.0 * (attempt + 1)


def _parse_json(content: str, task: str) -> dict[str, Any]:
    text = content.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError(f"{task}: model reply contained no JSON object")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError(f"{task}: invalid JSON from model ({exc})") from exc
