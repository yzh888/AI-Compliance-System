"""
Compliance Manager Agent — UC-01 Coordinate compliance assessment.
Owner: Yusi Wang. Features A1, A2, optional A3. Figures M1-M3, G2, G3.

AssessmentCase lifecycle (Figure M3):
PendingInformation <-> Assessing -> Released | PendingHumanReview -> Released | Withheld | PendingInformation
"""

from __future__ import annotations

import asyncio
from typing import Any

from ..config import settings
from ..llm import LLMClient, LLMError, current_trace, mock_handler
from ..models.case import (AssessmentCase, AssessmentRequest, BusinessProfile, CaseStatus, PlanStep,
                           ReviewDecision, ReviewDecisionType)
from ..models.common import Evidence, Finding, FindingBatch, Module, SourceOutcome, SourceStatus, now
from ..models.contract import ContractReviewTask, IssueType, TaskStatus
from ..models.policy import ChangeStatus, Impact
from ..models.scan import ScanStatus, WebScanTask
from ..services.store import store
from .base import AIWorker, ContractReviewPort, PolicyMonitorPort, ProfileProvider, RiskAssessmentPort, WebScanPort

# TODO(Yusi): tune PLAN_SYSTEM and BRIEFING_SYSTEM with a real model (see docs/team-guide.md).
PLAN_SYSTEM = """You are the Compliance Manager of an AI compliance team for a small business.
Specialists: contract (reviews supplier contracts), cyber (scans an authorised website for TLS,
consent and privacy-notice issues), policy (regulatory changes relevant to the business).
Decide which specialists to run for this request and give a one-sentence reason for each,
referring to the business profile and the owner's question. Only select contract if documents are
supplied and cyber if a website is supplied. Return {"steps": [{module, reason}]}."""

BRIEFING_SYSTEM = """You are the Compliance Manager. Write a concise briefing (max 150 words) for a
human compliance professional: business context, key findings, risk outcome, limitations and why
review is needed. Cite finding codes. Return {"briefing": "..."}."""


class ComplianceManagerAgent(AIWorker, ProfileProvider):
    module = Module.MANAGER
    role = "Compliance Manager"
    description = "Verifies information, plans and dispatches specialists, consolidates results and " \
                  "controls human review and release."

    def __init__(self, llm: LLMClient):
        super().__init__(llm)
        # Ports are wired after construction because the Policy Agent needs this agent as ProfileProvider.
        self.contract: ContractReviewPort | None = None
        self.cyber: WebScanPort | None = None
        self.policy: PolicyMonitorPort | None = None
        self.risk: RiskAssessmentPort | None = None
        self._tasks: set[asyncio.Task] = set()

    def get_profile(self, business_id: str) -> BusinessProfile:
        profile = store.profiles.get(business_id)
        if profile is None:
            raise KeyError(f"unknown business {business_id}")
        return profile

    # ---- UC-01 entry points --------------------------------------------
    def submit(self, request: AssessmentRequest) -> AssessmentCase:
        case = AssessmentCase(request=request)
        store.cases[case.case_id] = case
        store.llm_traces[case.case_id] = []
        self._start(case)
        return case

    def provide_information(self, case_id: str, profile_updates: dict[str, Any],
                            document_ids: list[str] | None, website: str | None) -> AssessmentCase:
        case = store.cases[case_id]
        if case.status != CaseStatus.PENDING_INFORMATION:
            raise ValueError("case is not waiting for information")
        profile = self.get_profile(case.request.business_id)
        for key, value in profile_updates.items():
            if key in BusinessProfile.model_fields and key != "business_id":
                setattr(profile, key, value)
        if document_ids is not None:
            case.request.document_ids = document_ids
        if website is not None:
            case.request.website = website or None
        self._start(case)  # resumes from step 2
        return case

    def record_review(self, case_id: str, decision: ReviewDecision) -> AssessmentCase:
        case = store.cases[case_id]
        if case.status != CaseStatus.PENDING_HUMAN_REVIEW:
            raise ValueError("case is not waiting for human review")
        case.decisions.append(decision)
        case.status = {ReviewDecisionType.APPROVE: CaseStatus.RELEASED,
                       ReviewDecisionType.REJECT: CaseStatus.WITHHELD,
                       ReviewDecisionType.MORE_INFORMATION: CaseStatus.PENDING_INFORMATION}[decision.decision]
        if decision.decision == ReviewDecisionType.MORE_INFORMATION:
            case.missing_information = [decision.comment or "The reviewer requested more information."]
        case.updated_at = now()
        self.emit(case_id, case.status.value, f"Reviewer decision: {decision.decision.value}. {decision.comment}".strip())
        return case

    def _start(self, case: AssessmentCase) -> None:
        task = asyncio.create_task(self._run(case))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(self, case: AssessmentCase) -> None:
        current_trace.set(store.llm_traces.setdefault(case.case_id, []))
        try:
            await self.assess(case)
        except Exception as exc:  # never leave a case stuck in Assessing
            case.status = CaseStatus.PENDING_HUMAN_REVIEW
            case.review_reasons = [f"Coordination error: {exc}"]
            self.emit(case.case_id, "Error", f"Coordination error, escalated for review: {exc}")
        case.updated_at = now()

    async def assess(self, case: AssessmentCase) -> AssessmentCase:
        req, cid = case.request, case.case_id
        case.status, case.outcomes, case.risk_assessment, case.review_reasons = CaseStatus.ASSESSING, [], None, []

        case.plan, case.briefing = [], None

        # Step 2 / A1: completeness check
        self.emit(cid, "Verifying", "Checking business information and documents")
        profile = self.get_profile(req.business_id)
        case.missing_information = self._missing_information(req, profile)
        if case.missing_information:
            case.status = CaseStatus.PENDING_INFORMATION
            self.emit(cid, case.status.value, "Missing: " + "; ".join(case.missing_information))
            return case

        # Step 3: plan which specialists to run
        case.plan = await self._plan(req, profile)
        for step in case.plan:
            self.emit(cid, "Planned", f"{step.module.value}: {step.reason}")

        # Step 4: the website scan does not depend on anything, so it starts at once; the
        # Contract Agent waits for the Policy outcome because its F3 check uses the policy rules.
        modules = {s.module for s in case.plan}

        async def policy_then_contracts() -> list[SourceOutcome]:
            first = [await self._policy_outcome(profile, cid)] if Module.POLICY in modules else []
            docs = req.document_ids if Module.CONTRACT in modules else []
            return first + list(await asyncio.gather(*[self._contract_outcome(d, cid) for d in docs]))

        async def cyber() -> list[SourceOutcome]:
            return [await self._cyber_outcome(req.website, profile, cid)] if Module.CYBER in modules else []

        left, right = await asyncio.gather(policy_then_contracts(), cyber())
        case.outcomes = left + right

        # Step 5-6: consolidate into a FindingBatch and ask for a risk assessment
        batch = FindingBatch(case_id=cid, selected_modules=[s.module for s in case.plan], outcomes=case.outcomes)
        self.emit(cid, "Consolidating", f"{len(case.findings)} finding(s) from {len(case.outcomes)} source(s) "
                                        "sent to Risk Analysis")
        case.risk_assessment = await self.risk.assess(batch, profile, cid)

        # Step 7: does this case need a human?
        case.review_reasons = self._review_reasons(case)
        if case.review_reasons:
            if req.briefing_enabled:
                case.briefing = await self._briefing(case, profile)
            case.status = CaseStatus.PENDING_HUMAN_REVIEW
            self.emit(cid, case.status.value, "Escalated: " + "; ".join(case.review_reasons))
        else:
            case.status = CaseStatus.RELEASED  # Step 8
            self.emit(cid, case.status.value, "No review required; results released to the owner")
        return case

    # ---- A1 ------------------------------------------------------------
    def _missing_information(self, req: AssessmentRequest, profile: BusinessProfile) -> list[str]:
        missing = []
        if not (req.document_ids or req.website or req.include_policy_outcomes):
            missing.append("Select at least one contract, a website or policy monitoring.")
        for doc_id in req.document_ids:
            doc = store.documents.get(doc_id)
            if doc is None or doc.business_id != profile.business_id:
                missing.append(f"Document {doc_id} was not found for this business.")
        if profile.holds_personal_data and not profile.data_purposes:
            missing.append("Declare why the business collects personal data (data purposes).")
        if req.website and not profile.contact_email:
            missing.append("Add a privacy contact email to the business profile.")
        return missing

    # ---- step 3 --------------------------------------------------------
    async def _plan(self, req: AssessmentRequest, profile: BusinessProfile) -> list[PlanStep]:
        payload = {"question": req.question, "business": profile.model_dump(mode="json"),
                   "documents": [store.documents[d].filename for d in req.document_ids],
                   "website": req.website, "policy_monitoring": req.include_policy_outcomes}
        allowed = {Module.CONTRACT: bool(req.document_ids), Module.CYBER: bool(req.website),
                   Module.POLICY: req.include_policy_outcomes}
        try:
            raw = await self.llm.complete_json("manager.plan", PLAN_SYSTEM, payload)
            steps = [PlanStep(**s) for s in raw["steps"]]
            steps = [s for s in steps if allowed.get(s.module)]  # the model cannot select unsupplied inputs
        except (LLMError, KeyError, TypeError, ValueError):
            steps = []
        chosen = {s.module for s in steps}
        for module, ok in allowed.items():  # rule-based safety net: never skip a supplied input
            if ok and module not in chosen:
                steps.append(PlanStep(module=module, reason="Selected because the owner supplied this input."))
        for s in steps:
            s.target = {Module.CONTRACT: ", ".join(payload["documents"]), Module.CYBER: req.website}.get(s.module)
        return steps

    # ---- step 4: normalise raw specialist results ----------------------
    async def _contract_outcome(self, document_id: str, cid: str) -> SourceOutcome:
        task: ContractReviewTask = await self.contract.review(document_id, cid)
        doc = store.documents.get(document_id)
        name = doc.filename if doc else document_id
        if task.status != TaskStatus.COMPLETED:
            return SourceOutcome(module=Module.CONTRACT, status=SourceStatus.FAILED,
                                 failure_reason=task.failure_reason, raw_result_ref=task.task_id)
        r = task.result
        findings = []
        for i in r.issues:
            quotes = [q for q in [i.quote, *i.extra_quotes] if q]
            findings.append(Finding(
                module=Module.CONTRACT, code=i.rule, confidence=i.confidence,
                category="unfair contract terms" if i.issue_type == IssueType.POLICY_MISMATCH else "contract",
                title=(f"Possible unfair contract term: {', '.join(c.value for c in i.related_clauses) or 'clause'}"
                       if i.issue_type == IssueType.POLICY_MISMATCH else
                       f"{i.issue_type.value.replace('_', ' ').title()}: {', '.join(c.value for c in i.related_clauses) or 'clause'}"),
                description=i.explanation,
                evidence=[Evidence(source=name, quote=q, reference=i.section) for q in quotes]
                         + i.regulatory_evidence,
                checked_scope=f"Whole text of {name}" if i.issue_type == IssueType.MISSING else None))
        return SourceOutcome(module=Module.CONTRACT, status=SourceStatus.COMPLETED, findings=findings,
                             checked_scope=f"{name}: 6 clause types, rules C01-C03",
                             limitations=r.limitations, raw_result_ref=task.task_id)

    async def _cyber_outcome(self, endpoint: str, profile: BusinessProfile, cid: str) -> SourceOutcome:
        task: WebScanTask = await self.cyber.scan(endpoint, profile, cid)
        if task.status != ScanStatus.COMPLETED:
            return SourceOutcome(module=Module.CYBER, status=SourceStatus.FAILED,
                                 failure_reason=task.failure_reason, raw_result_ref=task.task_id)
        r = task.result
        findings = [Finding(module=Module.CYBER, code=f.check, title=f.title, description=f.description,
                            category="security" if f.check == "W01" else "privacy", confidence=f.confidence,
                            urgent=f.urgent, evidence=[Evidence(source=endpoint, quote=f.evidence)])
                    for f in r.findings]
        return SourceOutcome(module=Module.CYBER, status=SourceStatus.COMPLETED, findings=findings,
                             checked_scope=r.checked_scope, limitations=r.limitations, raw_result_ref=task.task_id)

    async def _policy_outcome(self, profile: BusinessProfile, cid: str) -> SourceOutcome:
        cycle = await self.policy.run_cycle(profile.business_id, cid)
        findings = []
        for w in self.policy.get_warnings(profile.business_id):
            change = store.changes[w.change_id]
            findings.append(Finding(
                module=Module.POLICY, code=w.impact.value, category=change.topic, confidence=w.confidence,
                legally_sensitive=change.topic in ("casual pay", "superannuation", "contact outside hours", "privacy")
                and w.impact == Impact.AFFECTED,
                title=f"{change.title} ({w.impact.value.replace('_', ' ').lower()})",
                description=w.action + (f" Deadline: {w.deadline}." if w.deadline else ""),
                suggestion=w.suggestion,
                evidence=[Evidence(source=c.source, quote=c.quote, reference=c.reference, url=c.url)
                          for c in w.citations],
                checked_scope="; ".join(w.limitations) or None))
        status = SourceStatus.PARTIAL if cycle.unreachable_sources else SourceStatus.COMPLETED
        if not cycle.sources_checked:
            status = SourceStatus.FAILED
        return SourceOutcome(module=Module.POLICY, status=status, findings=findings,
                             checked_scope=f"{len(cycle.sources_checked)} regulatory source(s) for {profile.state}",
                             limitations=cycle.limitations, raw_result_ref=cycle.cycle_id,
                             failure_reason="all regulatory sources unreachable" if status == SourceStatus.FAILED else None)

    # ---- step 7 / 7a ---------------------------------------------------
    def _review_reasons(self, case: AssessmentCase) -> list[str]:
        reasons = []
        ra = case.risk_assessment
        if ra is None or ra.failure_reason:
            reasons.append("Automated risk assessment failed.")
        for o in case.outcomes:
            if o.status == SourceStatus.FAILED:
                reasons.append(f"{o.module.value} check failed: {o.failure_reason}")
            elif o.status == SourceStatus.PARTIAL:
                reasons.append(f"Incomplete coverage from {o.module.value}.")
        f = case.findings
        if any(x.urgent for x in f):
            reasons.append("Urgent finding.")
        if any(x.legally_sensitive for x in f):
            reasons.append("Legally sensitive finding.")
        if ra and any(r.severity == 3 for r in ra.ranked_risks):
            reasons.append("High-impact risk.")
        if any(x.confidence < settings.review_confidence_threshold for x in f):
            reasons.append(f"Finding below confidence {settings.review_confidence_threshold}.")
        reasons += self._conflicts(case)
        return list(dict.fromkeys(reasons))

    def _conflicts(self, case: AssessmentCase) -> list[str]:
        """UC-01 7a: specialists disagree, e.g. Policy says a policy is up to date but another agent found an issue."""
        up_to_date = {c.topic: c for c in store.changes.values()
                      if c.business_id == case.request.business_id and c.status == ChangeStatus.UP_TO_DATE}
        conflicts = []
        for f in case.findings:
            change = up_to_date.get(f.category)
            if f.module != Module.POLICY and change:
                conflicts.append(f"Conflicting results on {f.category}: Policy Agent rates the internal policy "
                                 f"up to date with {change.title}, but {f.module.value} raised '{f.title}'.")
        return conflicts

    async def _briefing(self, case: AssessmentCase, profile: BusinessProfile) -> str | None:
        try:
            raw = await self.llm.complete_json("manager.briefing", BRIEFING_SYSTEM, {
                "business": profile.model_dump(include={"name", "industry", "state", "employee_count"}),
                "findings": [x.model_dump(include={"code", "title", "confidence"}) for x in case.findings],
                "ranked_risks": [r.model_dump(include={"rank", "title", "severity", "ease"})
                                 for r in (case.risk_assessment.ranked_risks if case.risk_assessment else [])],
                "review_reasons": case.review_reasons})
            return raw["briefing"]
        except (LLMError, KeyError):
            return None  # A3 disabled/failed: the reviewer gets the underlying outcomes only


# ---- offline heuristics for LLM_PROVIDER=mock ------------------------------

@mock_handler("manager.plan")
def _mock_plan(payload: dict[str, Any]) -> dict[str, Any]:
    b, steps = payload["business"], []
    if payload["documents"]:
        steps.append({"module": "contract", "reason": f"{len(payload['documents'])} supplier contract(s) supplied; "
                                                      "check key clauses before signing or renewing."})
    if payload["website"]:
        steps.append({"module": "cyber", "reason": f"{b['name']} collects customer data online, so its website's "
                                                   "TLS, consent and privacy notice need checking."})
    if payload["policy_monitoring"]:
        extra = " with casual staff" if b.get("employs_casuals") else ""
        steps.append({"module": "policy", "reason": f"A {b['industry']} in {b['state']}{extra} is affected by "
                                                    "award and privacy changes; include recent regulatory warnings."})
    return {"steps": steps}


@mock_handler("manager.briefing")
def _mock_briefing(payload: dict[str, Any]) -> dict[str, Any]:
    b = payload["business"]
    top = "; ".join(f"#{r['rank']} {r['title']} (sev {r['severity']}, ease {r['ease']})"
                    for r in payload["ranked_risks"][:3]) or "none ranked"
    return {"briefing": f"{b['name']} is a {b['employee_count']}-person {b['industry']} in {b['state']}. "
                        f"{len(payload['findings'])} finding(s) were raised. Top risks: {top}. "
                        f"Review needed because: {' '.join(payload['review_reasons'])}"}
