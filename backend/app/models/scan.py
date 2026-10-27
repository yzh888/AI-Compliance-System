"""Cybersecurity Agent data (Figures G1b, S3). Owner: Alex."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import new_id


class ScanStatus(str, Enum):
    """WebScanTask lifecycle (Figure S3)."""
    CREATED = "Created"
    AUTHORISING = "Authorising"
    SCANNING = "Scanning"
    ANALYSING = "Analysing"
    COMPLETED = "Completed"
    FAILED = "Failed"


class Observation(BaseModel):
    """Raw, non-intrusive facts gathered from the website."""
    https_reachable: bool = False
    certificate_host_match: Optional[bool] = None
    certificate_valid_until: Optional[str] = None
    tracking_scripts: list[str] = Field(default_factory=list)
    consent_banner_present: Optional[bool] = None
    privacy_notice_text: Optional[str] = None
    privacy_notice_url: Optional[str] = None
    # Response headers of the home page (lower-case names); None = not observed.
    security_headers: Optional[dict[str, str]] = None


class ScanFinding(BaseModel):
    check: str = Field(..., description="W01, W02 or W03")
    title: str
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    urgent: bool = False
    evidence: Optional[str] = None


class WebScanResult(BaseModel):
    result_id: str = Field(default_factory=lambda: new_id("scan"))
    endpoint: str
    observation: Observation
    findings: list[ScanFinding] = Field(default_factory=list)
    checked_scope: str = ""
    limitations: list[str] = Field(default_factory=list)


class WebScanTask(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("stask"))
    endpoint: str
    status: ScanStatus = ScanStatus.CREATED
    result: Optional[WebScanResult] = None
    failure_reason: Optional[str] = None
