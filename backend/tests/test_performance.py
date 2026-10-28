"""Parallel model calls and shared bulletin extraction (docs/evaluation.md, run 12)."""

import asyncio
import json

import httpx

from app.agents import build_team
from app.agents.policy import _change_from_model
from app.llm import MockLLMClient
from app.llm.openai_compat import OpenAICompatClient
from app.models.policy import RegulatorySource
from app.services.store import store


class CountingLLM(MockLLMClient):
    """The offline mock with a delay, recording how many calls were in flight at once."""

    def __init__(self, latency_s=0.05):
        super().__init__(latency_s=latency_s)
        self.active = self.peak = 0
        self.calls: list[str] = []

    async def _complete(self, task, system, payload):
        self.calls.append(task)
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            return await super()._complete(task, system, payload)
        finally:
            self.active -= 1


def _fresh_store():
    store.seed()
    store.changes.clear()
    store.warnings.clear()
    store.processed_bulletins.clear()
    store.bulletin_extracts.clear()


def test_client_never_exceeds_the_concurrency_cap():
    state = {"active": 0, "peak": 0}

    async def handler(request):
        state["active"] += 1
        state["peak"] = max(state["peak"], state["active"])
        await asyncio.sleep(0.02)
        state["active"] -= 1
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
                                                      "message": {"content": '{"ok": true}'}}]})

    client = OpenAICompatClient("http://model.test/v1", "key", "campus-qwen", max_concurrency=3,
                                transport=httpx.MockTransport(handler))

    async def many():
        return await asyncio.gather(*[client.complete_json("t", "s", {"i": i}) for i in range(10)])

    assert asyncio.run(many()) == [{"ok": True}] * 10
    assert state["peak"] == 3


def test_contract_batches_are_sent_in_parallel():
    _fresh_store()
    llm = CountingLLM()
    team = build_team(llm)
    task = asyncio.run(team.contract.review("doc_coffee"))
    assert task.status.value == "Completed"
    assert llm.calls.count("contract.extract") == 3
    assert llm.peak >= 3  # the three extraction batches were in flight together


def test_each_bulletin_is_extracted_once_for_all_businesses():
    _fresh_store()
    llm = CountingLLM(latency_s=0.01)
    team = build_team(llm)

    async def both():
        await asyncio.gather(team.policy.run_cycle("biz_cafe"), team.policy.run_cycle("biz_shop"))

    asyncio.run(both())
    feed = json.loads((store_dir() / "regulatory_feed.json").read_text(encoding="utf-8"))
    bulletins = sum(len(v) for k, v in feed.items() if not k.startswith("_"))
    assert llm.calls.count("policy.extract_changes") == bulletins  # not 2 x bulletins
    assert {c.business_id for c in store.changes.values()} == {"biz_cafe", "biz_shop"}


def store_dir():
    from app.config import DATA_DIR
    return DATA_DIR


def test_real_bulletin_without_clause_number_is_kept():
    # Run 11: real regulator pages have no clause numbers; the model returned clause=None and
    # every such change was rejected. It is now recorded as a 'general' change.
    source = RegulatorySource(source_id="accc", name="ACCC", url="https://www.accc.gov.au", jurisdiction="Cth")
    bulletin = {"id": "accc-uct", "title": "Unfair contract terms", "url": "https://www.accc.gov.au/uct",
                "text": "Businesses must not propose unfair terms."}
    change = _change_from_model({"title": None, "clause": None, "version": None,
                                 "quotation": "Businesses must not propose unfair terms.",
                                 "topic": "Unfair Contract Terms", "effective_date": "not stated",
                                 "applies_to": {"states": "ALL", "industries": None, "min_employees": "100"}},
                                "biz_cafe", source, bulletin)
    assert change.clause == "general" and change.version == "accc-uct"
    assert change.title == "Unfair contract terms" and change.topic == "unfair contract terms"
    assert change.effective_date is None and change.url == "https://www.accc.gov.au/uct"
    assert change.applies_to["states"] == ["ALL"] and change.applies_to["industries"] == ["ALL"]
    assert change.applies_to["min_employees"] == 100
