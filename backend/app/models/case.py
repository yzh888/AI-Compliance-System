"""Compliance Manager data: business profile, assessment case and review (UC-01, Figure M3)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import Finding, Module, SourceOutcome, new_id, now
from .risk import RiskAssessment


class BusinessProfile(BaseModel):
    """The digital compliance profile the Manager keeps for each business."""
    business_id: str = Field(default_factory=lambda: new_id("biz"))
    name: str
    industry: str = Field(..., description="e.g. 'cafe', 'online retail'")
    state: str = Field(..., description="Australian state or territory, e.g. 'NSW'")
    employee_count: int = Field(..., ge=0)
    employs_casuals: bool = False
    holds_personal_data: bool = False
    data_purposes: list[str] = Field(default_factory=list,
                                     description="Declared purposes for collecting personal data")
    contact_email: Optional[str] = None
    authorised_domains: list[str] = Field(
        default_factory=list, description="Websites the owner has verified they own (NFR S01)")


class Document(BaseModel):
    """A stored document, already converted to plain text by the ingestion service."""
    document_id: str = Field(default_factory=lambda: new_id("doc"))
    business_id: str
    filename: str
    doc_type: str = Field("contract", description="'contract' or 'policy'")
    text: str
    uploaded_at: datetime = Field(default_factory=now)


class CaseStatus(str, Enum):
    """AssessmentCase lifecycle (Figure M3)."""
    PENDING_INFORMATION = "PendingInformation"
    ASSESSING = "Assessing"
    PENDING_HUMAN_REVIEW = "PendingHumanReview"
    RELEASED = "Released"
    WITHHELD = "Withheld"


class ReviewDecisionType(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    MORE_INFORMATION = "more_information"


class AssessmentRequest(BaseModel):
    """What the Business Owner submits (UC-01 step 1)."""
    business_id: str
    question: str = "Please check my business for compliance risks."
    document_ids: list[str] = Field(default_factory=list)
    website: Optional[str] = None
    include_policy_outcomes: bool = True
    briefing_enabled: bool = Field(True, description="Optional feature A3")


class PlanStep(BaseModel):
    """One module the Manager decided to run, with the reason shown in the demo."""
    module: Module
    reason: str
    target: Optional[str] = None


class ReviewDecision(BaseModel):
    decision: ReviewDecisionType
    reviewer: str = "Human Compliance Professional"
    comment: str = ""
    decided_at: datetime = Field(default_factory=now)


class AssessmentCase(BaseModel):
    case_id: str = Field(default_factory=lambda: new_id("case"))
    request: AssessmentRequest
    status: CaseStatus = CaseStatus.ASSESSING
    missing_information: list[str] = Field(default_factory=list)
    plan: list[PlanStep] = Field(default_factory=list)
    outcomes: list[SourceOutcome] = Field(default_factory=list)
    risk_assessment: Optional[RiskAssessment] = None
    review_reasons: list[str] = Field(default_factory=list)
    briefing: Optional[str] = None
    decisions: list[ReviewDecision] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)

    @property
    def findings(self) -> list[Finding]:
        return [f for o in self.outcomes for f in o.findings]
