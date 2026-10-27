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
                 disable_thinking: bool = False, max_tokens: int = 0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout_s = timeout_s
        self.disable_thinking = disable_thinking
        self.max_tokens = max_tokens

    async def _complete(self, task: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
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
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            for attempt in range(MAX_RETRIES + 1):
                resp = await client.post(f"{self.base_url}/chat/completions", json=body,
                                         headers={"Authorization": f"Bearer {self.api_key}"})
                # Free tiers (e.g. Groq) rate-limit bursts; parallel agents can hit that.
                if resp.status_code == 400 and "response_format" in body and "response_format" in resp.text:
                    body.pop("response_format")  # some providers do not support JSON mode; the prompt still asks for JSON
                    continue
                if resp.status_code not in RETRY_STATUS or attempt == MAX_RETRIES:
                    break
                await asyncio.sleep(_retry_delay(resp, attempt))
        if resp.status_code != 200:
            raise LLMError(f"{task}: provider returned HTTP {resp.status_code}: {resp.text[:200]}")
        content = resp.json()["choices"][0]["message"]["content"] or ""
        return _parse_json(content, task)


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
