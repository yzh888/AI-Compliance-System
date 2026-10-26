"""Builds the five agents and wires each one to the ports it depends on (Figure G1a)."""

from __future__ import annotations

from dataclasses import dataclass

from ..llm import LLMClient, create_llm_client
from ..services.regulatory_feed import regulatory_feed
from .contract import ContractAgent
from .cyber import CybersecurityAgent
from .manager import ComplianceManagerAgent
from .policy import PolicyAgent
from .risk import RiskAnalysisAgent


@dataclass
class AgentTeam:
    manager: ComplianceManagerAgent
    contract: ContractAgent
    cyber: CybersecurityAgent
    policy: PolicyAgent
    risk: RiskAnalysisAgent

    def all(self):
        return [self.manager, self.contract, self.cyber, self.policy, self.risk]


def build_team(llm: LLMClient | None = None) -> AgentTeam:
    llm = llm or create_llm_client()
    manager = ComplianceManagerAgent(llm)
    policy = PolicyAgent(llm, regulatory_feed, profiles=manager)
    team = AgentTeam(manager=manager, contract=ContractAgent(llm, policy_port=policy),
                     cyber=CybersecurityAgent(llm), policy=policy, risk=RiskAnalysisAgent(llm))
    manager.contract, manager.cyber, manager.policy, manager.risk = team.contract, team.cyber, policy, team.risk
    return team
