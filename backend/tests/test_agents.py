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
        if task == "contract.check":
            return {"issues": [{"rule": "C03", "issue_type": "INCONSISTENT", "explanation": "7 vs 60 days",
                                "quote": "The Customer must pay within 7 days.", "confidence": 0.9}]}
        if task == "contract.policy_compare":
            return {"mismatches": []}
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
    sunday = next(c for c in store.changes.values() if "Payday Super" in c.title)
    assert sunday.status == ChangeStatus.DETECTED  # failed, kept for retry

    llm.broken = False
    asyncio.run(team.policy.run_cycle("biz_cafe"))
    assert sunday.status == ChangeStatus.WARNING_ISSUED


def test_contract_rejects_unsupported_quotation():
    store.seed()
    task = asyncio.run(ContractAgent(LyingLLM()).review("doc_coffee"))
    # An invented quotation is never shown: the clause becomes UNCERTAIN without a quote and the
    # issue built on it is not reported; both are recorded as limitations.
    payment = next(c for c in task.result.clauses if c.clause_type.value == "payment")
    assert payment.status.value == "UNCERTAIN" and payment.quote is None
    assert task.result.issues == []
    assert any("not verbatim" in n for n in task.result.limitations)
    assert any("not found verbatim" in n for n in task.result.limitations)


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
    assert asyncio.run(feed.fetch_updates("accc", None))  # other sources still use the captured file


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


def test_contract_agent_tolerates_loosely_formatted_model_output():
    """Shapes seen from the course model: '2. TERM', 'high', a non-verbatim quote, a bad item."""
    from app.agents.contract import ContractAgent
    from app.llm import LLMClient
    from app.models.contract import ClauseStatus, TaskStatus

    text = store.documents["doc_coffee"].text if "doc_coffee" in store.documents else None
    if text is None:
        store.seed()
        text = store.documents["doc_coffee"].text

    class Messy(LLMClient):
        model_name = "messy"

        async def _complete(self, task, system, payload):
            if task == "contract.extract":
                out = []
                for t in payload["clause_types"]:
                    if t == "termination":
                        out.append({"clause_type": "Termination", "status": "not found"})
                    elif t == "payment":
                        out.append({"clause_type": "3. PAYMENT", "status": "Present", "value": 30,
                                    "section": 3, "quote": "The Customer must pay each invoice within 30 days of the invoice date."})
                    else:
                        out.append({"clause_type": t, "status": "PRESENT", "quote": "a sentence that is not in the contract"})
                return {"clauses": out}
            if task == "contract.check":
                return {"issues": [
                    {"rule": "C02 - vague timing", "issue_type": "Ambiguous", "explanation": "promptly",
                     "quote": "The Supplier must respond promptly to any quality complaint raised by the Customer.",
                     "related_clauses": ["4. DELIVERY AND SERVICES"], "confidence": "high"},
                    {"rule": "C01", "issue_type": "missing", "explanation": "no termination",
                     "related_clauses": "2. TERM", "confidence": "85%"},
                    {"rule": "C03", "issue_type": "INCONSISTENT", "explanation": "30 vs 60",
                     "quote": "pay within thirty days", "confidence": 0.9},
                    "not an object"]}
            return {"mismatches": []}

    agent = ContractAgent(Messy())
    task = asyncio.run(agent.review("doc_coffee"))
    assert task.status == TaskStatus.COMPLETED, task.failure_reason
    clauses = {c.clause_type.value: c for c in task.result.clauses}
    assert clauses["payment"].status == ClauseStatus.PRESENT and clauses["payment"].value == "30"
    assert clauses["parties"].status == ClauseStatus.UNCERTAIN and clauses["parties"].quote is None
    rules = {i.rule: i for i in task.result.issues}
    assert set(rules) == {"C01", "C02"}                 # C03 had an unsupported quote
    assert rules["C02"].confidence == 0.9 and rules["C01"].related_clauses[0].value == "termination"
    assert any("C03" in n for n in task.result.limitations)


def test_risk_scores_in_batches_and_reads_scale_words():
    from app.agents.risk import RiskAnalysisAgent, _level, _SEVERITY_WORDS
    from app.models.common import Finding, FindingBatch, Module, SourceOutcome, SourceStatus

    assert _level("high", _SEVERITY_WORDS) == 3 and _level("2", _SEVERITY_WORDS) == 2
    assert _level(5, _SEVERITY_WORDS) is None and _level("severe-ish", _SEVERITY_WORDS) is None

    calls = []

    class Wordy(LLMClient):
        model_name = "wordy"

        async def _complete(self, task, system, payload):
            calls.append((task, len(payload.get("findings") or payload.get("risks"))))
            if task == "risk.score":
                return {"scores": [{"finding_id": f["finding_id"], "severity": "high", "ease": "2",
                                    "rationale": "r"} for f in payload["findings"]]}
            return {"actions": [{"finding_id": r["finding_id"], "action": "do it"} for r in payload["risks"]]}

    findings = [Finding(module=Module.CONTRACT, code=f"C0{i % 3 + 1}", title=f"t{i}", description="d",
                        category="contract", confidence=0.9) for i in range(9)]
    batch = FindingBatch(case_id="c", selected_modules=[Module.CONTRACT], outcomes=[SourceOutcome(module=Module.CONTRACT,
                                                              status=SourceStatus.COMPLETED, findings=findings)])
    ra = asyncio.run(RiskAnalysisAgent(Wordy()).assess(batch, _profile()))
    assert ra.status.value == "Completed" and len(ra.ranked_risks) == 9
    assert all(r.severity == 3 and r.ease == 2 and r.action == "do it" for r in ra.ranked_risks)
    assert [n for t, n in calls if t == "risk.score"] == [4, 4, 1]
