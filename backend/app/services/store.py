"""
In-memory repository for the prototype, seeded from backend/data on start-up.

Everything goes through this one class, so swapping it for SQLite/PostgreSQL later
only touches this file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..config import DATA_DIR
from ..llm import LLMCall
from ..models.case import AssessmentCase, BusinessProfile, Document
from ..models.contract import ContractReviewTask
from ..models.policy import MonitoringCycle, PolicyWarning, RegulatoryChange, RegulatorySource
from ..models.risk import RiskAssessment
from ..models.scan import WebScanTask


class Store:
    def __init__(self) -> None:
        self.profiles: dict[str, BusinessProfile] = {}
        self.documents: dict[str, Document] = {}
        self.cases: dict[str, AssessmentCase] = {}
        self.contract_tasks: dict[str, ContractReviewTask] = {}
        self.scan_tasks: dict[str, WebScanTask] = {}
        self.risk_assessments: dict[str, RiskAssessment] = {}
        self.sources: dict[str, RegulatorySource] = {}
        self.changes: dict[str, RegulatoryChange] = {}
        self.warnings: dict[str, PolicyWarning] = {}
        self.cycles: dict[str, MonitoringCycle] = {}
        # (business_id, source_id, bulletin_id) already extracted, so later cycles skip them
        self.processed_bulletins: set[tuple[str, str, str]] = set()
        self.bulletin_extracts: dict[tuple[str, str], list] = {}  # (source, bulletin) -> model's changes
        self.llm_traces: dict[str, list[LLMCall]] = {}
        self.notifications: list[dict] = []

    # ---- seeding -------------------------------------------------------
    def seed(self, data_dir: Path = DATA_DIR) -> None:
        for p in json.loads((data_dir / "profiles.json").read_text(encoding="utf-8")):
            profile = BusinessProfile(**p)
            self.profiles[profile.business_id] = profile
        for d in json.loads((data_dir / "documents.json").read_text(encoding="utf-8")):
            text = (data_dir / "documents" / d.pop("file")).read_text(encoding="utf-8")
            doc = Document(text=text, **d)
            self.documents[doc.document_id] = doc
        for s in json.loads((data_dir / "regulatory_sources.json").read_text(encoding="utf-8")):
            source = RegulatorySource(**s)
            self.sources[source.source_id] = source

    # ---- queries used by several agents -------------------------------
    def documents_for(self, business_id: str, doc_type: str | None = None) -> list[Document]:
        return [d for d in self.documents.values()
                if d.business_id == business_id and (doc_type is None or d.doc_type == doc_type)]

    def warnings_for(self, business_id: str) -> list[PolicyWarning]:
        return [w for w in self.warnings.values() if w.business_id == business_id]

    def notify(self, level: str, title: str, message: str) -> None:
        """Operator notifications shown in the UI (e.g. a regulatory source was suspended)."""
        from ..models.common import new_id, now
        self.notifications.insert(0, {"id": new_id("n"), "level": level, "title": title,
                                      "message": message, "at": now().isoformat(), "read": False})

    def find_change(self, business_id: str, source_id: str, clause: str,
                    version: str) -> RegulatoryChange | None:
        key = (business_id, source_id, _norm(clause), _norm(version))
        for c in self.changes.values():
            if (c.business_id, c.source_id, _norm(c.clause), _norm(c.version)) == key:
                return c
        return None


store = Store()


def _norm(value: str | None) -> str:
    """'Clause 29.2' and '29.2' are the same clause: a real model words them differently each time."""
    text = re.sub(r"\b(clause|section|s|cl)\b\.?", " ", (value or "").lower())
    return re.sub(r"[^a-z0-9.]+", "", text)
