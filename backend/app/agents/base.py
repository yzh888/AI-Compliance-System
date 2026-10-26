"""
AIWorker role base and the ports the Manager uses to reach each specialist (Figure G1a).

The Manager depends only on these ports, so any agent that realises a port can
play its role in the ComplianceAssessment collaboration (Figure G3).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..llm import LLMClient
from ..models.case import BusinessProfile
from ..models.common import AgentEvent, FindingBatch, Module
from ..models.contract import ContractReviewTask
from ..models.policy import MonitoringCycle, PolicyWarning, RegulatoryChange
from ..models.risk import RiskAssessment
from ..models.scan import WebScanTask
from ..services.events import event_bus


class AIWorker(ABC):
    """Role metadata shared by all five agents; no business operations are inherited."""
    module: Module
    role: str
    description: str

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def emit(self, case_id: str | None, stage: str, message: str) -> None:
        if case_id:
            event_bus.publish(AgentEvent(case_id=case_id, module=self.module, stage=stage, message=message))

    def info(self) -> dict[str, Any]:
        return {"module": self.module.value, "role": self.role, "description": self.description,
                "model": self.llm.model_name}


class ProfileProvider(ABC):
    @abstractmethod
    def get_profile(self, business_id: str) -> BusinessProfile: ...


class ContractReviewPort(ABC):
    @abstractmethod
    async def review(self, document_id: str, case_id: str | None = None) -> ContractReviewTask: ...


class WebScanPort(ABC):
    @abstractmethod
    async def scan(self, endpoint: str, profile: BusinessProfile, case_id: str | None = None) -> WebScanTask: ...


class PolicyMonitorPort(ABC):
    @abstractmethod
    async def run_cycle(self, business_id: str) -> MonitoringCycle: ...

    @abstractmethod
    def get_warnings(self, business_id: str) -> list[PolicyWarning]: ...

    @abstractmethod
    def get_applicable_rules(self, topic: str, business_id: str) -> list[RegulatoryChange]: ...


class RiskAssessmentPort(ABC):
    @abstractmethod
    async def assess(self, batch: FindingBatch, profile: BusinessProfile,
                     case_id: str | None = None) -> RiskAssessment: ...

