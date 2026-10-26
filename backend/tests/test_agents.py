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
