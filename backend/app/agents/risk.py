"""
Risk Analysis Agent — UC-05 Aggregate risks and prioritise remediation.
Owner: Sharon. Features R1, R2, optional R3 (PDF export, in api/routes). Figures R1-R3.

Flow (Figure R3): Validating -> Scoring -> Recommending -> Completed | Failed.
Severity 1 limited / 2 material / 3 high impact; ease 1 substantial / 2 moderate / 3 straightforward.
"""

from __future__ import annotations

import asyncio
from typing import Any

from ..config import settings
from ..llm import LLMClient, LLMError, mock_handler
from ..models.case import BusinessProfile
from ..models.common import FindingBatch, Module, SourceStatus
from ..models.risk import AssessmentStatus, RankedRisk, RiskAssessment
from ..services.store import store
from .base import AIWorker, RiskAssessmentPort

SCORE_SYSTEM = """You are the Risk Analysis Agent for a small business. Score each finding with
severity (1 limited impact, 2 material impact, 3 high impact) and ease of remediation
(1 substantial effort, 2 moderate effort, 3 straightforward change), with a one-sentence business
rationale that refers to the business profile. Return {"scores": [{finding_id, severity, ease, rationale}]}.
These are prioritisation scores, not legal determinations."""

ACTION_SYSTEM = """You are the Risk Analysis Agent. For each ranked risk propose one concrete,
plain-language remediation action the owner can take this month, based only on the finding and
its evidence. Return {"actions": [{finding_id, action}]}. Do not add findings that were not given."""


class RiskError(Exception):
    pass


class RiskAnalysisAgent(AIWorker, RiskAssessmentPort):
    module = Module.RISK
    role = "Risk prioritiser"
    description = "Ranks supported findings by severity and ease, proposes actions and discloses coverage gaps."

    def __init__(self, llm: LLMClient):
        super().__init__(llm)

    async def assess(self, batch: FindingBatch, profile: BusinessProfile,
                     case_id: str | None = None) -> RiskAssessment:
        ra = RiskAssessment(batch_id=batch.batch_id)
        store.risk_assessments[ra.assessment_id] = ra
        try:
            self._move(ra, AssessmentStatus.VALIDATING, case_id, f"Validating {len(batch.outcomes)} source outcome(s)")
            completed = [o for o in batch.outcomes if o.status != SourceStatus.FAILED]
            for o in batch.outcomes:
                if o.status == SourceStatus.FAILED:
                    ra.limitations.append(f"{o.module.value} failed: {o.failure_reason}. Not treated as compliant.")
                elif o.status == SourceStatus.PARTIAL:
                    ra.limitations.append(f"{o.module.value} completed only partly.")
                ra.limitations += [f"{o.module.value}: {lim}" for lim in o.limitations]
            if not completed:  # A1
                ra.review_reasons.append("No selected source completed.")
                raise RiskError("no completed source outcome to assess")

            findings = [f for o in completed for f in o.findings]
            if not findings:  # A2: valid empty result, not a compliance certificate
                ra.limitations.append("No supported findings in the checked scope; this is not a compliance certificate.")
                self._move(ra, AssessmentStatus.COMPLETED, case_id, "No risks to rank in the checked scope")
                return ra

            self._move(ra, AssessmentStatus.SCORING, case_id, f"Scoring {len(findings)} finding(s)")
            scores = await self._score(findings, profile)
            order = {f.finding_id: i for i, f in enumerate(findings)}
            ranked = sorted(findings, key=lambda f: (-scores[f.finding_id]["severity"],
                                                     -scores[f.finding_id]["ease"], order[f.finding_id]))
            for rank, f in enumerate(ranked, start=1):
                s = scores[f.finding_id]
                ra.ranked_risks.append(RankedRisk(rank=rank, finding_id=f.finding_id, title=f.title,
                                                  severity=s["severity"], ease=s["ease"], rationale=s["rationale"]))
            for r in ra.ranked_risks:  # disclose equal priorities (NFR R01)
                r.equal_priority_with = [o.finding_id for o in ra.ranked_risks
                                         if o is not r and (o.severity, o.ease) == (r.severity, r.ease)]

            self._move(ra, AssessmentStatus.RECOMMENDING, case_id, "Drafting remediation actions")
            actions = await self._actions(ranked, profile)
            for r in ra.ranked_risks:
                r.action = actions.get(r.finding_id)

            low = [f.title for f in findings if f.confidence < settings.review_confidence_threshold]
            if low:
                ra.review_reasons.append(f"Low confidence: {', '.join(low)}")
            if len(completed) < len(batch.outcomes):
                ra.review_reasons.append("Incomplete coverage of the selected sources.")
            self._move(ra, AssessmentStatus.COMPLETED, case_id,
                       f"Ranked {len(ra.ranked_risks)} risk(s); top: {ra.ranked_risks[0].title}")
        except (RiskError, LLMError) as exc:  # A3: no invented recommendation is returned
            ra.ranked_risks = []
            ra.failure_reason = str(exc)
            self._move(ra, AssessmentStatus.FAILED, case_id, f"Assessment failed: {exc}")
        return ra

    # Scoring every finding in one reply was slow enough on the course model for its proxy to
    # return 502; a few findings per call keeps each reply short.
    BATCH = 4

    async def _score(self, findings, profile: BusinessProfile) -> dict[str, dict[str, Any]]:
        business = profile.model_dump(include={"name", "industry", "state", "employee_count"})
        scores: dict[str, dict[str, Any]] = {}
        replies = await asyncio.gather(*[  # batches are independent: send them in parallel
            self.llm.complete_json("risk.score", SCORE_SYSTEM, {
                "business": business,
                "findings": [f.model_dump(mode="json", include={"finding_id", "module", "code", "title",
                                                                "description", "category", "urgent"})
                             for f in findings[i:i + self.BATCH]]})
            for i in range(0, len(findings), self.BATCH)])
        for raw in replies:
            for s in raw.get("scores", []) if isinstance(raw.get("scores"), list) else []:
                if isinstance(s, dict) and s.get("finding_id"):
                    scores[s["finding_id"]] = {**s, "severity": _level(s.get("severity"), _SEVERITY_WORDS),
                                               "ease": _level(s.get("ease"), _EASE_WORDS),
                                               "rationale": str(s.get("rationale") or "")}
        for f in findings:
            s = scores.get(f.finding_id)
            if not s or s["severity"] is None or s["ease"] is None:
                raise RiskError(f"invalid or missing score for finding {f.finding_id}")
        return scores

    async def _actions(self, ranked, profile: BusinessProfile) -> dict[str, str]:
        valid_ids = {f.finding_id for f in ranked}
        actions: dict[str, str] = {}
        replies = await asyncio.gather(*[
            self.llm.complete_json("risk.actions", ACTION_SYSTEM, {
                "business": profile.name,
                "risks": [f.model_dump(mode="json", include={"finding_id", "title", "description", "suggestion",
                                                             "evidence"}) for f in ranked[i:i + self.BATCH]]})
            for i in range(0, len(ranked), self.BATCH)])
        for raw in replies:
            for a in raw.get("actions", []) if isinstance(raw.get("actions"), list) else []:
                if not isinstance(a, dict) or not a.get("action"):
                    continue
                if a.get("finding_id") not in valid_ids:
                    raise RiskError("model proposed an action for a finding that was not supplied")
                actions[a["finding_id"]] = str(a["action"])
        return actions

    def _move(self, ra: RiskAssessment, status: AssessmentStatus, case_id: str | None, msg: str) -> None:
        ra.status = status
        self.emit(case_id, status.value, msg)


_SEVERITY_WORDS = {"high": 3, "high impact": 3, "material": 2, "medium": 2, "moderate": 2,
                   "limited": 1, "low": 1}
_EASE_WORDS = {"straightforward": 3, "easy": 3, "moderate": 2, "medium": 2, "substantial": 1, "hard": 1,
               "difficult": 1}


def _level(value: Any, words: dict[str, int]) -> int | None:
    """1-3 from a number, a numeric string ('2') or a scale word ('high'); None if not on the scale."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in words:
            return words[text]
        value = text.split()[0] if text else text
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number in (1, 2, 3) else None


# ---- offline heuristics for LLM_PROVIDER=mock ------------------------------

_SCALE = {  # code -> (severity, ease, rationale)
    "W01": (3, 2, "Customer data may be exposed in transit; fixing needs the web host to reissue the certificate."),
    "C01": (2, 3, "Missing termination terms create material commercial uncertainty that a focused clarification can address."),
    "C03": (2, 3, "Conflicting payment deadlines risk disputes with the supplier; one sentence fixes precedence."),
    "C02": (1, 3, "Vague timing has limited impact but is easy to define."),
    "AFFECTED": (3, 2, "Paying staff below the new rate is a direct breach with back-pay exposure."),
    "NO_POLICY": (2, 2, "No internal policy covers this rule, so staff have no guidance."),
    "W02": (2, 3, "Tracking without consent can breach privacy expectations; a consent banner is quick to add."),
    "W03": (2, 3, "An incomplete privacy notice is a material transparency gap that is easy to update."),
    "F3": (2, 2, "A one-sided term may be unfair under the current rules and needs renegotiation with the supplier."),
}


@mock_handler("risk.score")
def _mock_score(payload: dict[str, Any]) -> dict[str, Any]:
    scores = []
    for f in payload["findings"]:
        sev, ease, why = _SCALE.get(f["code"], (2, 2, "Material issue with moderate remediation effort."))
        if f["code"] == "W01" and not f.get("urgent") and "header" in f["title"].lower():
            sev, ease, why = 1, 3, "Missing security headers are a hardening gap that the web host can close quickly."
        if f["code"] == "AFFECTED" and f["category"] != "casual pay":
            why = f"An internal policy is out of date with a new {f['category']} rule and must be revised."
        if f.get("urgent"):
            sev = 3
        scores.append({"finding_id": f["finding_id"], "severity": sev, "ease": ease,
                       "rationale": f"{why} ({payload['business']['name']}, {payload['business']['state']})"})
    return {"scores": scores}


@mock_handler("risk.actions")
def _mock_actions(payload: dict[str, Any]) -> dict[str, Any]:
    return {"actions": [{"finding_id": r["finding_id"],
                         "action": r.get("suggestion") or f"Address '{r['title']}': {r['description']}"}
                        for r in payload["risks"]]}
