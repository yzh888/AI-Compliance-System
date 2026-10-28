"""
Shared data classes used by every agent (Stage 1, Figure G1b).

The Compliance Manager normalises each specialist's raw outcome into a
SourceOutcome holding Finding records. If you need a new field, add it here
first and tell the group so every agent and the frontend stay in sync.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:8]}"


def now() -> datetime:
    return datetime.now(timezone.utc)


class Module(str, Enum):
    """The five agent modules from the Stage 1 contribution table."""
    MANAGER = "manager"
    CONTRACT = "contract"
    CYBER = "cyber"
    POLICY = "policy"
    RISK = "risk"


class SourceStatus(str, Enum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class Evidence(BaseModel):
    """Where a finding comes from, so the owner can check it (NFR M02 / T01 / P01)."""
    source: str = Field(..., description="Document filename, regulation, URL or policy section")
    quote: Optional[str] = Field(None, description="Exact excerpt; must appear in the source text")
    reference: Optional[str] = Field(None, description="Section, clause number or link")
    url: Optional[str] = Field(None, description="Page of the source, e.g. the regulator publication")


class Finding(BaseModel):
    """One supported issue raised by a specialist module."""
    finding_id: str = Field(default_factory=lambda: new_id("f"))
    module: Module
    code: str = Field(..., description="Rule or issue code, e.g. C01, W02, AFFECTED")
    title: str
    description: str
    category: str = Field(..., description="e.g. 'contract', 'privacy', 'employment', 'security'")
    confidence: float = Field(..., ge=0.0, le=1.0)
    urgent: bool = False
    legally_sensitive: bool = False
    suggestion: Optional[str] = None
    evidence: list[Evidence] = Field(default_factory=list)
    checked_scope: Optional[str] = Field(
        None, description="Required when the finding reports an absence (shared rule)")


class SourceOutcome(BaseModel):
    """A specialist's result after the Manager has normalised it."""
    module: Module
    status: SourceStatus
    findings: list[Finding] = Field(default_factory=list)
    checked_scope: str = ""
    limitations: list[str] = Field(default_factory=list)
    failure_reason: Optional[str] = None
    raw_result_ref: Optional[str] = Field(None, description="ID of the module's own result object")


class FindingBatch(BaseModel):
    """What the Manager forwards to the Risk Analysis Agent (UC-01 step 5)."""
    batch_id: str = Field(default_factory=lambda: new_id("batch"))
    case_id: str
    selected_modules: list[Module]
    outcomes: list[SourceOutcome]


class AgentEvent(BaseModel):
    """Live progress message streamed to the frontend over Server-Sent Events."""
    case_id: str
    module: Module
    stage: str = Field(..., description="Short state name, e.g. 'Extracting', 'Completed'")
    message: str
    timestamp: datetime = Field(default_factory=now)
