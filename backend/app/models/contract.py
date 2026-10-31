"""Contract Agent data (Figures T4, T5). Owner: XINYU MAO."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import Evidence, new_id


class ClauseType(str, Enum):
    PARTIES = "parties"
    PAYMENT = "payment"
    TERM = "term"
    TERMINATION = "termination"
    CONFIDENTIALITY = "confidentiality"
    OBLIGATIONS = "obligations"


class ClauseStatus(str, Enum):
    PRESENT = "PRESENT"
    NOT_FOUND = "NOT_FOUND"
    UNCERTAIN = "UNCERTAIN"


class IssueType(str, Enum):
    MISSING = "MISSING"            # C01
    AMBIGUOUS = "AMBIGUOUS"        # C02
    INCONSISTENT = "INCONSISTENT"  # C03
    POLICY_MISMATCH = "POLICY_MISMATCH"  # optional F3


class TaskStatus(str, Enum):
    """ContractReviewTask lifecycle (Figure T3)."""
    PENDING = "Pending"
    VALIDATING = "Validating"
    EXTRACTING = "Extracting"
    CHECKING = "Checking"
    COMPLETED = "Completed"
    FAILED = "Failed"


class EvidenceRecord(BaseModel):
    section: Optional[str] = None
    quote: Optional[str] = None


class ContractClause(EvidenceRecord):
    clause_type: ClauseType
    status: ClauseStatus
    value: Optional[str] = None


class ContractIssue(EvidenceRecord):
    issue_id: str = Field(default_factory=lambda: new_id("issue"))
    rule: str = Field(..., description="C01, C02, C03 or F3")
    issue_type: IssueType
    explanation: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    related_clauses: list[ClauseType] = Field(default_factory=list)
    regulatory_evidence: list[Evidence] = Field(default_factory=list)
    extra_quotes: list[str] = Field(default_factory=list,
                                    description="Second clause for INCONSISTENT issues")


class ReviewResult(BaseModel):
    result_id: str = Field(default_factory=lambda: new_id("rev"))
    document_id: str
    clauses: list[ContractClause] = Field(default_factory=list)
    issues: list[ContractIssue] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ContractReviewTask(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("ctask"))
    document_id: str
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[ReviewResult] = None
    failure_reason: Optional[str] = None
