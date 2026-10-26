"""LLMClient for any OpenAI-compatible chat API (OpenAI, Groq, DeepSeek, local Ollama)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .client import LLMClient, LLMError, build_user_message


class OpenAICompatClient(LLMClient):
    def __init__(self, base_url: str, api_key: str, model: str, timeout_s: float = 60):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model
        self.timeout_s = timeout_s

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
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", json=body,
                                     headers={"Authorization": f"Bearer {self.api_key}"})
        if resp.status_code != 200:
            raise LLMError(f"{task}: provider returned HTTP {resp.status_code}: {resp.text[:200]}")
        content = resp.json()["choices"][0]["message"]["content"] or ""
        return _parse_json(content, task)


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
