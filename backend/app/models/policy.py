"""Policy Agent data (Figures P4, P5, P3). Owner: ZIHAO YAN."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import new_id, now


class SourceState(str, Enum):
    ACTIVE = "Active"
    UNREACHABLE = "Unreachable"
    SUSPENDED = "Suspended"  # after three consecutive failures (UC P01 failure result)


class RegulatorySource(BaseModel):
    source_id: str
    name: str
    url: str
    jurisdiction: str = Field(..., description="'Cth' or a state code such as 'NSW'")
    state: SourceState = SourceState.ACTIVE
    consecutive_failures: int = 0
    last_checked: Optional[datetime] = None


class ChangeStatus(str, Enum):
    """RegulatoryChange lifecycle (Figure P3)."""
    DETECTED = "Detected"
    DISCARDED = "Discarded"
    ASSESSING = "Assessing"
    WARNING_ISSUED = "WarningIssued"
    UP_TO_DATE = "UpToDate"


class RegulatoryChange(BaseModel):
    change_id: str = Field(default_factory=lambda: new_id("chg"))
    business_id: str = Field(..., description="Changes are screened per business profile")
    source_id: str
    title: str
    clause: str
    version: str
    effective_date: Optional[date] = None
    quotation: str
    topic: str = Field(..., description="e.g. 'casual pay', 'privacy', 'consumer law'")
    applies_to: dict = Field(default_factory=dict,
                             description="Applicability conditions extracted by the LLM")
    status: ChangeStatus = ChangeStatus.DETECTED
    discard_reason: Optional[str] = None
    url: Optional[str] = Field(None, description="Page of the regulator publication this change came from")
    detected_at: datetime = Field(default_factory=now)


class Impact(str, Enum):
    AFFECTED = "AFFECTED"
    NO_POLICY = "NO_POLICY"
    UP_TO_DATE = "UP_TO_DATE"


class Citation(BaseModel):
    source: str
    reference: str
    quote: str
    url: Optional[str] = None
    retrieved_at: datetime = Field(default_factory=now)


class PolicyWarning(BaseModel):
    warning_id: str = Field(default_factory=lambda: new_id("w"))
    business_id: str
    change_id: str
    impact: Impact
    action: str
    deadline: Optional[date] = None
    confidence: float = Field(..., ge=0.0, le=1.0)
    citations: list[Citation] = Field(default_factory=list)
    suggestion: Optional[str] = Field(None, description="Optional P4, only when confidence >= t")
    review_recommended: bool = False
    limitations: list[str] = Field(default_factory=list)


class MonitoringCycle(BaseModel):
    cycle_id: str = Field(default_factory=lambda: new_id("cycle"))
    business_id: str
    started_at: datetime = Field(default_factory=now)
    finished_at: Optional[datetime] = None
    sources_checked: list[str] = Field(default_factory=list)
    unreachable_sources: list[str] = Field(default_factory=list)
    new_changes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
