"""
Policy Agent — UC P01 Monitor relevant regulatory changes, UC P02 Assess internal policy impact.
Owner: ZIHAO YAN. Features P1-P3, optional P4. Figures P1-P5.

RegulatoryChange lifecycle (Figure P3):
Detected -> Discarded | Assessing -> WarningIssued | UpToDate (failed assessment -> Detected).
"""

from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from datetime import date, datetime
from typing import Any

from ..config import settings
from ..llm import LLMClient, LLMError, mock_handler
from ..models.case import BusinessProfile
from ..models.common import Module, now
from ..models.policy import (ChangeStatus, Citation, Impact, MonitoringCycle, PolicyWarning,
                             RegulatoryChange, RegulatorySource, SourceState)
from ..services.regulatory_feed import RegulatoryFeed, SourceUnreachable
from ..services.store import store
from .base import AIWorker, PolicyMonitorPort, ProfileProvider
from .evidence import quote_in_source, sentences, split_sections, to_confidence

MAX_FAILURES = 3

TOPIC_KEYWORDS = {  # most specific first: the first topic whose keyword appears wins
    "unfair contract terms": ["unfair contract", "standard form contract", "change the terms", "price changes"],
    "superannuation": ["superannuation", "super contributions"],
    "contact outside hours": ["right to disconnect", "outside their working hours", "outside their rostered",
                              "contact outside", "reply to messages"],
    "casual pay": ["casual", "sunday", "penalty", "loading", "roster", "pay rate"],
    "privacy": ["privacy", "personal information", "personal data", "customer data", "automated"],
    "consumer law": ["gift card", "refund", "consumer guarantee", "total price", "delivery fee", "price"],
    "payment terms": ["payment", "invoice", "supplier"],
    "workplace safety": ["safety", "hazard", "incident"],
}

EXTRACT_SYSTEM = """You are the Policy Agent of a small-business compliance system. From one official
regulatory bulletin, extract each new or amended rule as {title, clause, version, effective_date
(YYYY-MM-DD or null), quotation (verbatim sentence from the bulletin), topic (one of: unfair contract terms,
superannuation, contact outside hours, casual pay, privacy, consumer law, payment terms, workplace safety,
other), applies_to: {states: [...] or ["ALL"],
industries: [...] or ["ALL"], min_employees: int or null, requires_casuals: bool,
requires_personal_data: bool}}. Return {"changes": [...]}. Never invent a clause or date."""

IMPACT_SYSTEM = """You are the Policy Agent. Compare a regulatory change with the business's internal
policy sections. Return {impact: AFFECTED | NO_POLICY | UP_TO_DATE, matched_section: "<number> or null",
policy_quote: "<verbatim excerpt from the matched section or null>", action: "<what must change>",
deadline: "YYYY-MM-DD or null", confidence: 0.0-1.0}. If no section covers the topic use NO_POLICY and
leave policy_quote null; never invent a policy quotation."""

SUGGEST_SYSTEM = """You are the Policy Agent. Write a short plain-language suggested policy update for a
non-lawyer small-business owner, based only on the change and the matched policy text. Return
{"suggestion": "..."}."""


class PolicyError(Exception):
    pass


class PolicyAgent(AIWorker, PolicyMonitorPort):
    module = Module.POLICY
    role = "Regulatory change monitor"
    description = "Polls official sources daily, keeps only changes relevant to the business and warns " \
                  "which internal policy is affected."

    def __init__(self, llm: LLMClient, feed: RegulatoryFeed, profiles: ProfileProvider):
        super().__init__(llm)
        self.feed = feed
        self.profiles = profiles
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._inflight: dict[tuple[str, str], asyncio.Task] = {}  # bulletin extractions in progress

    # ---- UC P01 --------------------------------------------------------
    async def run_cycle(self, business_id: str, case_id: str | None = None) -> MonitoringCycle:
        # One cycle per business at a time, so the Scheduler and a case never interleave.
        async with self._locks[business_id]:
            return await self._run_cycle(business_id, case_id)

    async def _run_cycle(self, business_id: str, case_id: str | None) -> MonitoringCycle:
        profile = self.profiles.get_profile(business_id)
        cycle = MonitoringCycle(business_id=business_id)
        store.cycles[cycle.cycle_id] = cycle
        self.emit(case_id, "CycleStarted", f"Monitoring cycle for {profile.name}")

        # UC P02 A2: assessments that failed last cycle went back to Detected; retry them first.
        retry = [c for c in store.changes.values()
                 if c.business_id == business_id and c.status == ChangeStatus.DETECTED]
        for change in retry:
            self.emit(case_id, "Retrying", f"{change.title}: assessment failed last cycle")
        await asyncio.gather(*[self._screen_and_assess(c, profile, cycle, case_id) for c in retry])

        pending: list[tuple[RegulatorySource, dict]] = []
        for source in self._sources_for(profile):
            try:
                bulletins = await self.feed.fetch_updates(source.source_id, None)
            except SourceUnreachable as exc:
                self._mark_unreachable(source, cycle, str(exc))
                self.emit(case_id, source.state.value, f"{source.name}: {exc}")
                continue
            source.state, source.consecutive_failures, source.last_checked = SourceState.ACTIVE, 0, now()
            cycle.sources_checked.append(source.source_id)
            # Bulletins extracted in an earlier cycle are skipped; their changes are already recorded.
            pending += [(source, b) for b in bulletins
                        if (business_id, source.source_id, str(b.get("id"))) not in store.processed_bulletins]

        # Every bulletin is read independently, so the extractions run in parallel; the results
        # are then recorded in feed order so de-duplication stays deterministic.
        if pending:
            self.emit(case_id, "Extracting", f"Reading {len(pending)} new publication(s)")
        extracted = await asyncio.gather(*[self._extract(s, b, business_id, cycle) for s, b in pending])
        fresh: list[RegulatoryChange] = []
        for (source, bulletin), changes in zip(pending, extracted):
            if changes is None:
                continue  # extraction failed: try this bulletin again next cycle
            store.processed_bulletins.add((business_id, source.source_id, str(bulletin.get("id"))))
            for change in changes:
                if store.find_change(business_id, change.source_id, change.clause, change.version):
                    continue  # de-duplicated by source, clause and version
                store.changes[change.change_id] = change
                cycle.new_changes.append(change.change_id)
                fresh.append(change)
        await asyncio.gather(*[self._screen_and_assess(c, profile, cycle, case_id) for c in fresh])

        cycle.finished_at = now()
        active = len(store.warnings_for(business_id))
        if cycle.new_changes or cycle.unreachable_sources:
            summary = (f"{len(cycle.new_changes)} new change(s), {len(cycle.warnings)} new warning(s), "
                       f"{len(cycle.unreachable_sources)} unreachable source(s)")
        else:  # e.g. a case started after the daily cycle had already read every publication
            summary = (f"No new publications since the last cycle ({len(cycle.sources_checked)} source(s) checked)")
        self.emit(case_id, "CycleCompleted", f"{summary}; {active} active warning(s) for {profile.name}")
        return cycle

    def _sources_for(self, profile: BusinessProfile) -> list[RegulatorySource]:
        return [s for s in store.sources.values()
                if s.jurisdiction in ("Cth", profile.state) and s.state != SourceState.SUSPENDED]

    def _mark_unreachable(self, source: RegulatorySource, cycle: MonitoringCycle, reason: str) -> None:
        source.consecutive_failures += 1
        source.state = SourceState.SUSPENDED if source.consecutive_failures >= MAX_FAILURES else SourceState.UNREACHABLE
        cycle.unreachable_sources.append(source.source_id)
        if source.state == SourceState.SUSPENDED:
            store.notify("error", f"{source.name} suspended",
                         f"Unreachable for {source.consecutive_failures} consecutive cycles ({reason}). "
                         "Check the source URL, then re-enable it on the Policy monitor page.")
        cycle.limitations.append(f"{source.name} unreachable ({reason}); "
                                 f"{'suspended, operator notified' if source.state == SourceState.SUSPENDED else 'retry next cycle'}.")

    async def _extract(self, source: RegulatorySource, bulletin: dict, business_id: str,
                       cycle: MonitoringCycle) -> list[RegulatoryChange] | None:
        key = (source.source_id, str(bulletin.get("id")))
        try:
            candidates = await self._extract_raw(key, source, bulletin)
        except (LLMError, KeyError, TypeError) as exc:
            cycle.limitations.append(f"{bulletin.get('id')}: extraction failed ({exc}); no change recorded.")
            return None
        changes = []
        for c in candidates:
            if not isinstance(c, dict) or not quote_in_source(c.get("quotation"), bulletin["text"]):
                cycle.limitations.append(f"{bulletin.get('id')}: quotation did not match the source; ignored.")
                continue
            try:
                changes.append(_change_from_model(c, business_id, source, bulletin))
            except (TypeError, ValueError) as exc:
                cycle.limitations.append(f"{bulletin.get('id')}: invalid change fields ({exc}).")
        return changes

    async def _extract_raw(self, key: tuple[str, str], source: RegulatorySource, bulletin: dict) -> list:
        """What a bulletin says does not depend on the business, so each bulletin is sent to the
        model once and the answer is shared by every business (and by concurrent cycles)."""
        if key in store.bulletin_extracts:
            return store.bulletin_extracts[key]
        task = self._inflight.get(key)
        if task is None:
            task = asyncio.ensure_future(self._call_extract(key, source, bulletin))
            self._inflight[key] = task
            task.add_done_callback(lambda _t, k=key: self._inflight.pop(k, None))
        return await task

    async def _call_extract(self, key: tuple[str, str], source: RegulatorySource, bulletin: dict) -> list:
        raw = await self.llm.complete_json("policy.extract_changes", EXTRACT_SYSTEM,
                                           {"source": source.name, "bulletin": bulletin})
        candidates = raw["changes"]
        if not isinstance(candidates, list):
            raise TypeError("model output has no 'changes' list")
        store.bulletin_extracts[key] = candidates
        return candidates

    async def _screen_and_assess(self, change: RegulatoryChange, profile: BusinessProfile,
                                 cycle: MonitoringCycle, case_id: str | None) -> None:
        reason = relevance_reason(change, profile)
        if reason:
            change.status, change.discard_reason = ChangeStatus.DISCARDED, reason
            self.emit(case_id, "Discarded", f"{change.title}: {reason}")
            return
        self.emit(case_id, "Relevant", f"{change.title} applies to {profile.name}")
        warning = await self.assess_impact(change, profile, case_id)
        if warning:
            cycle.warnings.append(warning.warning_id)

    # ---- UC P02 --------------------------------------------------------
    async def assess_impact(self, change: RegulatoryChange, profile: BusinessProfile,
                            case_id: str | None = None) -> PolicyWarning | None:
        change.status = ChangeStatus.ASSESSING
        sections = find_sections(change.topic, profile.business_id)
        try:
            raw = await self.llm.complete_json("policy.impact", IMPACT_SYSTEM, {
                "change": change.model_dump(mode="json", include={"title", "clause", "quotation",
                                                                  "effective_date", "topic"}),
                "sections": sections})
            impact = Impact(raw["impact"])
            confidence = to_confidence(raw["confidence"])
            matched = next((s for s in sections if s["section"] == str(raw.get("matched_section"))), None)
            if impact != Impact.NO_POLICY and (matched is None or not quote_in_source(raw.get("policy_quote"), matched["text"])):
                raise PolicyError("unsupported policy quotation")
        except (LLMError, PolicyError, KeyError, ValueError) as exc:
            change.status = ChangeStatus.DETECTED  # A2: retried next cycle, no unsupported warning
            self.emit(case_id, "AssessmentFailed", f"{change.title}: {exc}")
            return None

        if impact == Impact.UP_TO_DATE:  # A3
            change.status = ChangeStatus.UP_TO_DATE
            self.emit(case_id, "UpToDate", f"{change.title}: policy s.{matched['section']} already complies")
            return None

        source = store.sources[change.source_id]
        citations = [Citation(source=source.name, reference=change.clause, quote=change.quotation, url=change.url or source.url)]
        if matched:
            citations.append(Citation(source=matched["filename"], reference=f"s.{matched['section']} {matched['heading']}",
                                      quote=raw["policy_quote"]))
        warning = PolicyWarning(
            business_id=profile.business_id, change_id=change.change_id, impact=impact,
            action=raw.get("action") or "Review the policy against the change.",
            deadline=_date(raw.get("deadline")) or change.effective_date,
            confidence=confidence, citations=citations)
        if impact == Impact.NO_POLICY:
            warning.limitations.append(f"Checked {len(store.documents_for(profile.business_id, 'policy'))} "
                                       f"internal policy document(s); no section covers '{change.topic}'.")

        # P4: plain-language suggestion only when enabled and confidence >= t
        if settings.policy_suggestions_enabled and confidence >= settings.policy_suggestion_threshold:
            try:
                s = await self.llm.complete_json("policy.suggest", SUGGEST_SYSTEM, {
                    "change": change.quotation, "policy": raw.get("policy_quote"), "action": warning.action})
                warning.suggestion = s["suggestion"]
            except (LLMError, KeyError) as exc:  # A4
                warning.review_recommended = True
                warning.limitations.append(f"Suggestion generation failed ({exc}).")
        else:
            warning.review_recommended = True

        store.warnings[warning.warning_id] = warning
        change.status = ChangeStatus.WARNING_ISSUED
        self.emit(case_id, "WarningIssued",
                  f"{impact.value}: {change.title} (confidence {confidence:.2f}"
                  f"{', review recommended' if warning.review_recommended else ''})")
        return warning

    # ---- port operations used by the Manager and the Contract Agent ----
    def get_warnings(self, business_id: str) -> list[PolicyWarning]:
        return store.warnings_for(business_id)

    def get_applicable_rules(self, topic: str, business_id: str) -> list[RegulatoryChange]:
        return [c for c in store.changes.values()
                if c.business_id == business_id and c.topic == topic
                and c.status in (ChangeStatus.WARNING_ISSUED, ChangeStatus.UP_TO_DATE)]


def _change_from_model(c: dict, business_id: str, source: RegulatorySource, bulletin: dict) -> RegulatoryChange:
    """Tolerant reading of one extracted change. Real regulator pages rarely number their rules,
    so a missing clause becomes 'general' instead of discarding the whole change."""
    topic = str(c.get("topic") or "").strip().lower()
    if topic not in TOPIC_KEYWORDS:
        text = f"{c.get('title', '')} {c.get('quotation', '')} {bulletin.get('title', '')}".lower()
        topic = next((t for t, kws in TOPIC_KEYWORDS.items() if any(k in text for k in kws)), topic or "other")
    applies = dict(c.get("applies_to")) if isinstance(c.get("applies_to"), dict) else {}
    for k in ("states", "industries"):
        value = applies.get(k)
        applies[k] = [str(v) for v in value] if isinstance(value, list) and value else \
            [value] if isinstance(value, str) and value else ["ALL"]
    try:
        applies["min_employees"] = int(applies["min_employees"]) if applies.get("min_employees") else None
    except (TypeError, ValueError):
        applies["min_employees"] = None
    return RegulatoryChange(
        business_id=business_id, source_id=source.source_id, url=bulletin.get("url"),
        title=str(c.get("title") or bulletin.get("title") or "Regulatory update"),
        clause=str(c.get("clause") or "general"), version=str(c.get("version") or bulletin["id"]),
        effective_date=_date(str(c["effective_date"])) if c.get("effective_date") else None,
        quotation=c["quotation"], topic=topic, applies_to=applies)


def relevance_reason(change: RegulatoryChange, profile: BusinessProfile) -> str | None:
    """P2 relevance screening. Returns the discard reason, or None when the change is relevant."""
    a = change.applies_to
    states = [s.upper() for s in a.get("states") or ["ALL"]]
    if "ALL" not in states and profile.state.upper() not in states:
        return f"applies only in {', '.join(states)}, business is in {profile.state}"
    industries = [i.lower() for i in a.get("industries") or ["all"]]
    if "all" not in industries and not any(i in profile.industry.lower() or profile.industry.lower() in i
                                           for i in industries):
        return f"applies to {', '.join(industries)}, business is '{profile.industry}'"
    if a.get("min_employees") and profile.employee_count < a["min_employees"]:
        return f"applies from {a['min_employees']} employees, business has {profile.employee_count}"
    if a.get("requires_casuals") and not profile.employs_casuals:
        return "applies to casual employees, business has none"
    if a.get("requires_personal_data") and not profile.holds_personal_data:
        return "applies to personal data holders, business holds none"
    return None


def find_sections(topic: str, business_id: str) -> list[dict[str, str]]:
    """PolicyStore.findSections(topic): internal policy sections that mention the topic."""
    keywords = TOPIC_KEYWORDS.get(topic, [topic])
    found = []
    for doc in store.documents_for(business_id, "policy"):
        for number, heading, body in split_sections(doc.text):
            if any(k in f"{heading} {body}".lower() for k in keywords):
                found.append({"filename": doc.filename, "section": number, "heading": heading.title(),
                              "text": body})
    return found


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


# ---- offline heuristics for LLM_PROVIDER=mock ------------------------------

_STATES = ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"]


@mock_handler("policy.extract_changes")
def _mock_extract(payload: dict[str, Any]) -> dict[str, Any]:
    b = payload["bulletin"]
    text = b["text"]
    clause = re.search(r"(?:clause|cl\.|section|s\.)\s*([\d.]+[A-Z]?)", text, re.I)
    effective = re.search(r"(?i:effective (?:from |on )?|from |came into effect on |on or after )(\d{1,2} [A-Z]\w+ \d{4})", text)
    quotation = next((s for s in sentences(text) if re.search(r"\b(must|will|is increased|are required)\b", s)),
                     sentences(text)[0])
    lowered = text.lower()
    topic = next((t for t, kws in TOPIC_KEYWORDS.items() if any(k in lowered for k in kws)), "other")
    states = [s for s in _STATES if re.search(rf"\b{s}\b", text)] or ["ALL"]
    industries = (["banking", "telecommunications", "digital platforms"] if "banks" in lowered
                  else ["hospitality"] if "hospitality" in lowered else ["ALL"])
    min_emp = re.search(r"(\d+) or more employees", text)
    return {"changes": [{
        "title": b["title"], "clause": f"cl. {clause.group(1)}" if clause else "general",
        "version": b["id"], "quotation": quotation, "topic": topic,
        "effective_date": datetime.strptime(effective.group(1), "%d %B %Y").date().isoformat() if effective else None,
        "applies_to": {"states": states, "industries": industries,
                       "min_employees": int(min_emp.group(1)) if min_emp else None,
                       "requires_casuals": "casual" in lowered,
                       "requires_personal_data": "personal information" in lowered},
    }]}


@mock_handler("policy.impact")
def _mock_impact(payload: dict[str, Any]) -> dict[str, Any]:
    change, sections = payload["change"], payload["sections"]
    if not sections:
        return {"impact": "NO_POLICY", "matched_section": None, "policy_quote": None, "confidence": 0.7,
                "deadline": change.get("effective_date"),
                "action": f"Create an internal policy covering {change['topic']} ({change['clause']})."}
    new_values = set(re.findall(r"\d+%|\$\d+(?:\.\d+)?|\d+ days", change["quotation"]))
    def stems(text: str) -> set[str]:  # crude stemming: 'prices'/'price', 'decide'/'decision' share a prefix
        return {w[:5] for w in re.findall(r"[a-z]{5,}", text.lower())}
    words = stems(f"{change['title']} {change['quotation']}")
    best = max(sections, key=lambda s: len(words & stems(f"{s['heading']} {s['text']}")))
    old_values = set(re.findall(r"\d+%|\$\d+(?:\.\d+)?|\d+ days", best["text"]))
    quote = next((s for s in sentences(best["text"]) if old_values and any(v in s for v in old_values)),
                 sentences(best["text"])[0])
    if new_values and new_values <= old_values:
        return {"impact": "UP_TO_DATE", "matched_section": best["section"], "policy_quote": quote,
                "confidence": 0.82, "action": "No change needed.", "deadline": None}
    return {"impact": "AFFECTED", "matched_section": best["section"], "policy_quote": quote, "confidence": 0.86,
            "deadline": change.get("effective_date"),
            "action": f"Update s.{best['section']} {best['heading']} to reflect {', '.join(sorted(new_values)) or 'the change'} "
                      f"from {change['clause']}."}


@mock_handler("policy.suggest")
def _mock_suggest(payload: dict[str, Any]) -> dict[str, Any]:
    return {"suggestion": f"{payload['action']} In plain words: the new rule says \"{payload['change']}\" "
                          "— update the policy wording and tell staff before the effective date."}
