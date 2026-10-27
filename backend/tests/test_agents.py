"""Unit tests for agent rules that do not need the API."""

import asyncio

from app.agents.evidence import quote_in_source
from app.agents.policy import relevance_reason
from app.agents.contract import ContractAgent
from app.llm import LLMClient, LLMError
from app.models.case import BusinessProfile
from app.models.policy import RegulatoryChange
from app.services.store import store


def test_quote_must_appear_in_source():
    assert quote_in_source("pay  the INVOICE", "You must pay the invoice today.")
    assert not quote_in_source("pay within 7 days", "You must pay the invoice today.")
    assert not quote_in_source(None, "anything")


def _profile(**kw):
    base = dict(name="Cafe", industry="hospitality (cafe)", state="NSW", employee_count=6, employs_casuals=True)
    return BusinessProfile(**(base | kw))


def _change(**applies_to):
    return RegulatoryChange(business_id="b", source_id="s", title="t", clause="c", version="v",
                            quotation="q", topic="other", applies_to=applies_to)


def test_relevance_screening_reasons():
    assert relevance_reason(_change(states=["ALL"]), _profile()) is None
    assert "WA" in relevance_reason(_change(states=["WA"]), _profile())
    assert "20" in relevance_reason(_change(min_employees=20), _profile())
    assert "casual" in relevance_reason(_change(requires_casuals=True), _profile(employs_casuals=False))


class BrokenLLM(LLMClient):
    model_name = "broken"

    async def _complete(self, task, system, payload):
        raise LLMError("service unavailable")


def test_contract_review_fails_cleanly_when_llm_is_down():
    store.seed()
    task = asyncio.run(ContractAgent(BrokenLLM()).review("doc_coffee"))
    assert task.status.value == "Failed" and "service unavailable" in task.failure_reason


class LyingLLM(LLMClient):
    """Returns a quotation that is not in the contract (hallucination)."""
    model_name = "lying"

    async def _complete(self, task, system, payload):
        return {"clauses": [{"clause_type": "payment", "status": "PRESENT", "value": "7 days",
                             "quote": "The Customer must pay within 7 days."}]}


def test_failed_policy_assessment_is_retried_next_cycle():
    from app.agents import build_team
    from app.llm import MockLLMClient
    from app.models.policy import ChangeStatus

    store.seed()
    store.changes.clear()
    store.warnings.clear()

    class FlakyLLM(MockLLMClient):
        broken = True

        async def _complete(self, task, system, payload):
            if task == "policy.impact" and self.broken:
                raise LLMError("timeout")
            return await super()._complete(task, system, payload)

    llm = FlakyLLM(latency_s=0)
    team = build_team(llm)
    asyncio.run(team.policy.run_cycle("biz_cafe"))
    sunday = next(c for c in store.changes.values() if "Sunday" in c.title)
    assert sunday.status == ChangeStatus.DETECTED  # failed, kept for retry

    llm.broken = False
    asyncio.run(team.policy.run_cycle("biz_cafe"))
    assert sunday.status == ChangeStatus.WARNING_ISSUED


def test_contract_rejects_unsupported_quotation():
    store.seed()
    task = asyncio.run(ContractAgent(LyingLLM()).review("doc_coffee"))
    assert task.status.value == "Failed" and "unsupported quotation" in task.failure_reason


def test_w01_reports_missing_security_headers():
    from app.agents.cyber import CybersecurityAgent
    from app.models.scan import Observation
    agent = CybersecurityAgent.__new__(CybersecurityAgent)
    obs = Observation(https_reachable=True, certificate_host_match=True, certificate_valid_until="2099-01-01",
                      security_headers={"strict-transport-security": "max-age=31536000"})
    findings, _ = agent._w01_w02(obs)
    hdr = [f for f in findings if f.check == "W01"]
    assert hdr and "Content-Security-Policy" in hdr[0].description and not hdr[0].urgent
    obs.security_headers["content-security-policy"] = "default-src 'self'"
    assert not [f for f in agent._w01_w02(obs)[0] if f.check == "W01"]
    obs.security_headers = None
    assert "W01: security headers could not be observed." in agent._w01_w02(obs)[1]


def test_http_regulatory_feed_parses_rss_and_marks_failures():
    import httpx
    import pytest
    from app.services.regulatory_feed import FileRegulatoryFeed, HttpRegulatoryFeed, SourceUnreachable
    rss = """<?xml version="1.0"?><rss version="2.0"><channel><title>Regulator news</title>
      <item><title>New award variation</title><link>https://example.gov.au/a1</link>
      <guid>a1</guid><pubDate>Mon, 26 Oct 2026 09:00:00 +1100</pubDate>
      <description>&lt;p&gt;Casual employees must be paid 175%.&lt;/p&gt;</description></item></channel></rss>"""

    def handler(request):
        return httpx.Response(200, text=rss) if "ok" in str(request.url) else httpx.Response(503)
    feed = HttpRegulatoryFeed({"fwc": "https://ok.example/rss", "oaic": "https://down.example/rss"},
                              FileRegulatoryFeed(), transport=httpx.MockTransport(handler))
    items = asyncio.run(feed.fetch_updates("fwc", None))
    assert items[0]["id"] == "a1" and items[0]["text"] == "Casual employees must be paid 175%."
    assert items[0]["published"] == "2026-10-26T09:00:00"
    with pytest.raises(SourceUnreachable):
        asyncio.run(feed.fetch_updates("oaic", None))
    assert asyncio.run(feed.fetch_updates("asbfeo", None))  # other sources still use the demo file


def test_change_dedup_ignores_how_the_model_words_the_clause():
    from app.services.store import _norm
    assert _norm("Clause 29.2") == _norm("29.2") == _norm("cl. 29.2")
    assert _norm("s 6D") == _norm("Section 6D")
    assert _norm("29.2") != _norm("29.3")


def test_confidence_words_and_percentages_from_a_real_model():
    import pytest
    from app.agents.evidence import to_confidence
    assert to_confidence("high") == 0.9 and to_confidence("85%") == 0.85 and to_confidence(0.7) == 0.7
    assert to_confidence(None, 0.6) == 0.6 and to_confidence(90) == 0.9
    with pytest.raises(ValueError):
        to_confidence("certain")
