"""The OpenAI-compatible client against the failure modes seen on the course model (docs/evaluation.md)."""

import asyncio
import json

import httpx
import pytest

from app.llm import LLMError
from app.llm.openai_compat import OpenAICompatClient


def reply(content, status=200, finish="stop"):
    if status != 200:
        return httpx.Response(status, headers={"retry-after": "0"}, text='{"error": "upstream"}')
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": content}}]})


def client_with(responses, seen, **kw):
    queue = list(responses)

    def handler(request):
        seen.append(json.loads(request.content))
        return queue.pop(0)
    return OpenAICompatClient("http://model.test/v1", "key", "campus-qwen",
                              transport=httpx.MockTransport(handler), **kw)


def run(client):
    return asyncio.run(client.complete_json("t", "system", {"x": 1}))


def test_gateway_errors_are_retried():
    seen = []
    assert run(client_with([reply("", 502), reply("", 503), reply('{"ok": true}')], seen)) == {"ok": True}
    assert len(seen) == 3


def test_client_errors_are_not_retried():
    seen = []
    with pytest.raises(LLMError, match="HTTP 401"):
        run(client_with([reply("", 401)], seen))
    assert len(seen) == 1


def test_prose_answer_is_asked_again_once():
    seen = []
    out = run(client_with([reply("Here are the clauses you asked for."), reply('```json\n{"ok": 1}\n```')], seen))
    assert out == {"ok": 1}
    assert len(seen[1]["messages"]) == 4 and "not a single valid JSON" in seen[1]["messages"][3]["content"]


def test_second_bad_answer_reports_the_reason():
    seen = []
    with pytest.raises(LLMError, match="finish_reason=length"):
        run(client_with([reply("", finish="length"), reply("still prose", finish="length")], seen))


def test_provider_without_json_mode_gets_plain_request():
    seen = []
    bad = httpx.Response(400, text="response_format is not supported")
    assert run(client_with([bad, reply('{"ok": true}')], seen)) == {"ok": True}
    assert "response_format" in seen[0] and "response_format" not in seen[1]


def test_reasoning_switch_and_output_cap_are_sent():
    seen = []
    run(client_with([reply('{"ok": true}')], seen, disable_thinking=True, max_tokens=4096))
    assert seen[0]["messages"][1]["content"].endswith("/no_think")
    assert seen[0]["max_tokens"] == 4096
    assert set(seen[0]) <= {"model", "temperature", "response_format", "messages", "max_tokens"}  # proxy forbids extras
