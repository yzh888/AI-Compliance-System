"""Regression tests for evidence provenance and reassessment state."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agents.manager import ComplianceManagerAgent
from app.agents.contract import ContractAgent
from app.llm import MockLLMClient
from app.models.case import AssessmentCase, AssessmentRequest, CaseStatus, PlanStep
from app.models.common import Module
from app.models.contract import ContractIssue, ContractReviewTask, IssueType, ReviewResult, TaskStatus
from app.models.policy import RegulatoryChange
from app.services.store import store


def test_f3_keeps_regulator_source_through_manager():
    store.seed()
    rule = RegulatoryChange(business_id='biz_cafe', source_id='accc', title='Unfair terms',
                            clause='s.23', version='1', quotation='Unfair terms are prohibited.',
                            topic='unfair contract terms', url='https://example.gov.au/unfair-terms')
    quote = 'The supplier may change prices.'
    llm = SimpleNamespace(complete_json=AsyncMock(return_value={'mismatches': [{
        'contract_quote': quote, 'rule_quote': rule.quotation,
        'rule_ref': 'Unfair terms s.23', 'explanation': 'One-sided price change', 'confidence': 0.9}]}))
    agent = ContractAgent(llm, SimpleNamespace(get_applicable_rules=lambda *args: [rule]))
    issues, limitation = asyncio.run(agent._compare_with_policy(quote, [], 'biz_cafe'))
    assert limitation is None and len(issues) == 1
    # Verify the metadata survives the serialised specialist response too.
    task = ContractReviewTask(document_id='doc_coffee', status=TaskStatus.COMPLETED,
                              result=ReviewResult(document_id='doc_coffee', issues=issues))
    task = ContractReviewTask.model_validate_json(task.model_dump_json())
    manager = ComplianceManagerAgent(MockLLMClient(latency_s=0))
    manager.contract = SimpleNamespace(review=AsyncMock(return_value=task))
    outcome = asyncio.run(manager._contract_outcome('doc_coffee', 'test'))
    contract, regulatory = outcome.findings[0].evidence
    assert contract.source == store.documents['doc_coffee'].filename and contract.quote == quote
    assert regulatory.source == store.sources['accc'].name
    assert regulatory.quote == rule.quotation and regulatory.reference == 's.23'
    assert regulatory.url == rule.url


@pytest.mark.parametrize('field,value', [('rule_quote', 'Invented regulation.'), ('rule_ref', 'Unknown rule')])
def test_f3_does_not_attach_unverified_regulatory_evidence(field, value):
    rule = RegulatoryChange(business_id='b', source_id='accc', title='Rule', clause='1',
                            version='1', quotation='Actual text.', topic='unfair contract terms')
    mismatch = dict(contract_quote='Contract text.', rule_quote='Actual text.',
                    rule_ref='Rule 1', explanation='Issue', confidence=0.9)
    mismatch[field] = value
    llm = SimpleNamespace(complete_json=AsyncMock(return_value={'mismatches': [mismatch]}))
    agent = ContractAgent(llm, SimpleNamespace(get_applicable_rules=lambda *args: [rule]))
    issues, limitation = asyncio.run(agent._compare_with_policy('Contract text.', [], 'b'))
    assert issues == [] and 'could not be verified' in limitation


def test_c03_second_contract_quote_keeps_contract_source():
    store.seed()
    issue = ContractIssue(rule='C03', issue_type=IssueType.INCONSISTENT, explanation='Different terms',
                          confidence=0.9, quote='30 days', extra_quotes=['60 days'])
    task = ContractReviewTask(document_id='doc_coffee', status=TaskStatus.COMPLETED,
                              result=ReviewResult(document_id='doc_coffee', issues=[issue]))
    manager = ComplianceManagerAgent(MockLLMClient(latency_s=0))
    manager.contract = SimpleNamespace(review=AsyncMock(return_value=task))
    evidence = asyncio.run(manager._contract_outcome('doc_coffee', 'test')).findings[0].evidence
    assert [e.quote for e in evidence] == ['30 days', '60 days']
    assert all(e.source == store.documents['doc_coffee'].filename for e in evidence)


@pytest.mark.parametrize('missing', [True, False])
def test_reassessment_clears_old_plan_and_briefing(missing):
    store.seed()
    manager = ComplianceManagerAgent(MockLLMClient(latency_s=0))
    case = AssessmentCase(request=AssessmentRequest(business_id='biz_cafe', include_policy_outcomes=False,
                                                    document_ids=[] if missing else ['doc_coffee']),
                          briefing='OLD briefing', plan=[PlanStep(module=Module.CYBER, reason='OLD plan')])
    if missing:
        asyncio.run(manager.assess(case))
        assert case.status == CaseStatus.PENDING_INFORMATION
    else:
        manager._plan = AsyncMock(side_effect=RuntimeError('planning failed'))
        asyncio.run(manager._run(case))
        assert case.status == CaseStatus.PENDING_HUMAN_REVIEW
    assert case.plan == [] and case.briefing is None
