"""Risk Analysis Agent data (Figures G1b, R3). Owner: Sharon."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import new_id


class AssessmentStatus(str, Enum):
    """RiskAssessment lifecycle (Figure R3)."""
    VALIDATING = "Validating"
    SCORING = "Scoring"
    RECOMMENDING = "Recommending"
    COMPLETED = "Completed"
    FAILED = "Failed"


class RankedRisk(BaseModel):
    rank: int
    finding_id: str
    title: str
    severity: int = Field(..., ge=1, le=3, description="1 limited, 2 material, 3 high impact")
    ease: int = Field(..., ge=1, le=3, description="1 substantial, 2 moderate, 3 straightforward")
    rationale: str
    action: Optional[str] = None
    equal_priority_with: list[str] = Field(default_factory=list)


class RiskAssessment(BaseModel):
    assessment_id: str = Field(default_factory=lambda: new_id("risk"))
    batch_id: str
    status: AssessmentStatus = AssessmentStatus.VALIDATING
    ranked_risks: list[RankedRisk] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    failure_reason: Optional[str] = None
