"""
Contract Agent — UC T01 Extract contract clauses, UC T02 Check contract issues.
Owner: XINYU MAO. Features F1, F2, optional F3. Figures T1-T6.

Flow (Figure T2): review(documentId) -> Validating -> Extracting (UC T01)
-> Checking (C01-C03, optional F3) -> Completed | Failed.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from ..config import settings
from ..llm import LLMClient, LLMError, mock_handler
from ..models.common import Evidence, Module
from ..models.contract import (ClauseStatus, ClauseType, ContractClause, ContractIssue,
                               ContractReviewTask, IssueType, ReviewResult, TaskStatus)
from ..services.store import store
from .base import AIWorker, ContractReviewPort, PolicyMonitorPort
from .evidence import quote_in_source, sentences, split_sections, to_confidence

CHECKLIST = {
    "C01": "MISSING: the document has no termination clause. Record the checked scope.",
    "C02": "AMBIGUOUS: an obligation uses vague timing such as 'promptly' with no defined time or condition.",
    "C03": "INCONSISTENT: the same trigger (e.g. an invoice) has different deadlines with no stated precedence.",
}

# TODO(Xinyu): tune EXTRACT_SYSTEM and CHECK_SYSTEM with a real model on both demo contracts.
EXTRACT_SYSTEM = """You are the Contract Agent of a small-business compliance system.
Extract ONLY the clause types listed in "clause_types" from the supplier contract. For each listed
type return {clause_type, status, value, section, quote}; keep value short (under 20 words).
status is PRESENT (clearly stated), NOT_FOUND (absent; value and quote must be null) or
UNCERTAIN (wording unclear; keep the quote). quote MUST be copied verbatim from the text.
Never invent a value. Return {"clauses": [...]}."""

CHECK_SYSTEM = """You are the Contract Agent. Check the extracted clauses and the full text against
this checklist and return {"issues": [{rule, issue_type, explanation, section, quote, extra_quotes,
confidence, related_clauses}]}. issue_type is MISSING, AMBIGUOUS or INCONSISTENT. confidence is a
number from 0.0 to 1.0 (not a word). Every quote MUST be
verbatim from the text. Only report issues the text supports. Checklist: """

F3_TOPIC = "unfair contract terms"  # the regulatory topic a supplier contract is compared with (F3)

POLICY_SYSTEM = """You are the Contract Agent. Compare the contract clauses with the applicable
regulatory rules. Return {"mismatches": [{rule_ref, explanation, contract_quote, rule_quote,
confidence}]} for clauses that conflict with a rule. Quotes MUST be verbatim."""


class ContractError(Exception):
    pass


class ContractAgent(AIWorker, ContractReviewPort):
    module = Module.CONTRACT
    role = "Contract reviewer"
    description = "Extracts key clauses from supplier contracts and checks them against C01-C03."

    def __init__(self, llm: LLMClient, policy_port: PolicyMonitorPort | None = None):
        super().__init__(llm)
        self.policy_port = policy_port

    async def review(self, document_id: str, case_id: str | None = None) -> ContractReviewTask:
        task = ContractReviewTask(document_id=document_id)
        store.contract_tasks[task.task_id] = task
        try:
            self._move(task, TaskStatus.VALIDATING, case_id, f"Retrieving document {document_id}")
            doc = store.documents.get(document_id)
            if doc is None:
                raise ContractError("input: document not found")
            if not doc.text or len(doc.text.strip()) < 50:
                raise ContractError("input: document text is missing or unreadable")

            self._move(task, TaskStatus.EXTRACTING, case_id, f"Extracting clauses from {doc.filename}")
            notes: list[str] = []
            clauses = await self.extract(doc.text, notes)

            self._move(task, TaskStatus.CHECKING, case_id, "Checking clauses against C01-C03")
            # C01-C03 and the optional F3 comparison both only need the clauses: run them together.
            compare = settings.contract_policy_compare_enabled and self.policy_port
            check_job = self._check(doc.text, clauses, notes)
            if compare:
                issues, (mismatches, note) = await asyncio.gather(
                    check_job, self._compare_with_policy(doc.text, clauses, doc.business_id))
            else:
                issues, mismatches, note = await check_job, [], "F3 policy comparison was not performed."
            issues += mismatches
            limitations = [f"Checked the whole text of {doc.filename} ({len(doc.text.split())} words) "
                           "against C01-C03 only; this is not legal advice.", *notes]
            if note:
                limitations.append(note)

            task.result = ReviewResult(document_id=document_id, clauses=clauses, issues=issues,
                                       limitations=limitations)
            self._move(task, TaskStatus.COMPLETED, case_id,
                       f"{len(clauses)} clauses checked, {len(issues)} issue(s) found")
        except (ContractError, LLMError) as exc:
            task.failure_reason = str(exc)
            self._move(task, TaskStatus.FAILED, case_id, f"Review failed: {exc}")
        return task

    # ---- UC T01 --------------------------------------------------------
    # Asking for all six clause types in one reply produced long, slow generations that the
    # course model's proxy cut off (502); two types per call keeps every reply short.
    EXTRACT_BATCHES = [(ClauseType.PARTIES, ClauseType.PAYMENT), (ClauseType.TERM, ClauseType.TERMINATION),
                       (ClauseType.CONFIDENTIALITY, ClauseType.OBLIGATIONS)]

    async def extract(self, text: str, notes: list[str] | None = None) -> list[ContractClause]:
        notes = notes if notes is not None else []
        clauses: list[ContractClause] = []
        # The three batches are independent, so they are sent in parallel (results kept in order).
        replies = await asyncio.gather(*[
            self.llm.complete_json("contract.extract", EXTRACT_SYSTEM,
                                   {"clause_types": [ct.value for ct in batch], "text": text})
            for batch in self.EXTRACT_BATCHES])
        for batch, raw in zip(self.EXTRACT_BATCHES, replies):
            wanted = [ct.value for ct in batch]
            items = raw.get("clauses")
            if not isinstance(items, list):
                raise ContractError("extraction: model output has no 'clauses' list")
            for item in items:
                clause = _clause_from_model(item)
                if clause is not None and clause.clause_type.value in wanted:
                    clauses.append(clause)
        by_type: dict[ClauseType, ContractClause] = {}
        for c in clauses:
            by_type.setdefault(c.clause_type, c)
        for ct in ClauseType:  # every clause type gets a record, absent ones as NOT_FOUND
            by_type.setdefault(ct, ContractClause(clause_type=ct, status=ClauseStatus.NOT_FOUND))
        for c in by_type.values():
            if c.status == ClauseStatus.NOT_FOUND:
                c.value = c.quote = None
            elif not quote_in_source(c.quote, text):
                # Never show a quotation the document does not contain; keep the clause as uncertain.
                notes.append(f"{c.clause_type.value}: the model's quotation was not verbatim, so it is shown as uncertain.")
                c.status, c.quote = ClauseStatus.UNCERTAIN, None
        return [by_type[ct] for ct in ClauseType]

    # ---- UC T02 step 4 -------------------------------------------------
    async def _check(self, text: str, clauses: list[ContractClause],
                     notes: list[str] | None = None) -> list[ContractIssue]:
        notes = notes if notes is not None else []
        payload = {"text": text, "checklist": CHECKLIST,
                   "clauses": [c.model_dump(mode="json") for c in clauses]}
        raw = await self.llm.complete_json("contract.check", CHECK_SYSTEM + str(CHECKLIST), payload)
        items = raw.get("issues")
        if not isinstance(items, list):
            raise ContractError("analysis: model output has no 'issues' list")
        issues = []
        for item in items:
            issue = _issue_from_model(item)
            if issue is None:
                notes.append(f"An issue returned by the model had unusable fields and was ignored: {str(item)[:120]}")
                continue
            if issue.issue_type != IssueType.MISSING and not all(
                    quote_in_source(q, text) for q in [issue.quote, *issue.extra_quotes]):
                # Only supported findings are reported (shared rule); drop this one and say so.
                notes.append(f"{issue.rule}: the model's quotation was not found verbatim in the contract; "
                             "the issue was not reported.")
                continue
            issues.append(issue)
        return issues

    # ---- optional F3 ---------------------------------------------------
    async def _compare_with_policy(self, text: str, clauses: list[ContractClause],
                                   business_id: str) -> tuple[list[ContractIssue], str | None]:
        rules = self.policy_port.get_applicable_rules(F3_TOPIC, business_id)
        if not rules:
            return [], "F3: no applicable policy rules were available, comparison not performed."
        payload = {"clauses": [c.model_dump(mode="json") for c in clauses], "text": text,
                   "rules": [{"ref": f"{r.title} {r.clause}", "quotation": r.quotation} for r in rules]}
        try:
            raw = await self.llm.complete_json("contract.policy_compare", POLICY_SYSTEM, payload)
            issues = []
            for m in raw.get("mismatches", []):
                if not quote_in_source(m["contract_quote"], text):
                    continue
                matched_rule = next((r for r in rules
                                     if f"{r.title} {r.clause}" == m["rule_ref"]
                                     and quote_in_source(m["rule_quote"], r.quotation)), None)
                if matched_rule is None:
                    return [], "F3: regulatory quotation or reference could not be verified; comparison omitted."
                source = store.sources.get(matched_rule.source_id)
                citation = Evidence(source=source.name if source else matched_rule.title,
                                    quote=m["rule_quote"], reference=matched_rule.clause,
                                    url=matched_rule.url or (source.url if source else None))
                issues.append(ContractIssue(rule="F3", issue_type=IssueType.POLICY_MISMATCH,
                                            explanation=f"{m['explanation']} (rule: {m['rule_ref']})",
                                            quote=m["contract_quote"], regulatory_evidence=[citation],
                                            confidence=to_confidence(m.get("confidence")), related_clauses=[ClauseType.PAYMENT]))
            return issues, None
        except (LLMError, KeyError, ValueError) as exc:
            return [], f"F3 comparison failed and was skipped ({exc})."

    def _move(self, task: ContractReviewTask, status: TaskStatus, case_id: str | None, msg: str) -> None:
        task.status = status
        self.emit(case_id, status.value, msg)


# ---- tolerant reading of model output --------------------------------------
# A real model words fields loosely ('2. TERM', 'Missing', 'high'). Map what can be mapped
# unambiguously; anything else is dropped and recorded as a limitation, never guessed.

_TYPE_ORDER = sorted(ClauseType, key=lambda t: -len(t.value))  # 'termination' before 'term'
_STATUS_WORDS = {"present": ClauseStatus.PRESENT, "found": ClauseStatus.PRESENT,
                 "not_found": ClauseStatus.NOT_FOUND, "not found": ClauseStatus.NOT_FOUND,
                 "absent": ClauseStatus.NOT_FOUND, "missing": ClauseStatus.NOT_FOUND,
                 "uncertain": ClauseStatus.UNCERTAIN, "unclear": ClauseStatus.UNCERTAIN}
_RULE_TYPE = {"C01": IssueType.MISSING, "C02": IssueType.AMBIGUOUS, "C03": IssueType.INCONSISTENT}


def _clause_type(value: Any) -> ClauseType | None:
    text = str(value or "").lower()
    if "confidential" in text:
        return ClauseType.CONFIDENTIALITY
    if "obligation" in text or "deliver" in text or "service" in text:
        return ClauseType.OBLIGATIONS
    if "party" in text or "parties" in text:
        return ClauseType.PARTIES
    if "invoice" in text:
        return ClauseType.PAYMENT
    return next((t for t in _TYPE_ORDER if t.value in text), None)


def _text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return value if isinstance(value, str) else str(value)


def _clause_from_model(item: Any) -> ContractClause | None:
    if not isinstance(item, dict):
        return None
    ctype = _clause_type(item.get("clause_type"))
    status = _STATUS_WORDS.get(str(item.get("status", "")).strip().lower().replace("-", "_"))
    if ctype is None or status is None:
        return None
    return ContractClause(clause_type=ctype, status=status, value=_text(item.get("value")),
                          section=_text(item.get("section")), quote=_text(item.get("quote")))


def _related(rule: str, item: dict, related: Any) -> list[ClauseType]:
    types = list(dict.fromkeys(t for t in map(_clause_type, [related] if isinstance(related, str) else related) if t))
    # C01 is about a missing termination clause even when the model points at the TERM section.
    if rule == "C01" and "terminat" in str(item.get("explanation", "")).lower():
        types = [ClauseType.TERMINATION] + [t for t in types if t != ClauseType.TERMINATION]
    return types


def _issue_from_model(item: Any) -> ContractIssue | None:
    if not isinstance(item, dict):
        return None
    match = re.search(r"\b(C0[1-3])\b", str(item.get("rule", "")).upper())
    if not match:
        return None
    rule = match.group(1)
    word = str(item.get("issue_type", "")).upper()
    issue_type = next((t for t in IssueType if t.value in word), None) or _RULE_TYPE[rule]
    extra = item.get("extra_quotes") or []
    related = item.get("related_clauses") or []
    try:
        return ContractIssue(
            rule=rule, issue_type=issue_type,
            explanation=_text(item.get("explanation")) or _text(item.get("description")) or rule,
            section=_text(item.get("section")), quote=_text(item.get("quote")),
            extra_quotes=[q for q in ([extra] if isinstance(extra, str) else extra) if isinstance(q, str) and q],
            related_clauses=_related(rule, item, related),
            confidence=to_confidence(item.get("confidence"), 0.7))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Offline heuristics used when LLM_PROVIDER=mock. Replace or extend freely;
# the agent above validates whatever comes back exactly as it would for a real model.
# ---------------------------------------------------------------------------

_CLAUSE_KEYWORDS = {
    "parties": r"parties|between",
    "payment": r"payment|invoice|fees",
    "term": r"\bterm\b|duration|commence",
    "termination": r"terminat",
    "confidentiality": r"confidential",
    "obligations": r"obligation|responsibilit|services",
}
_VAGUE = r"\b(promptly|as soon as (?:possible|practicable)|within a reasonable time|from time to time)\b"


def _body_sentences(text: str) -> list[tuple[str, str]]:
    """(section label, sentence) pairs, so quotes never include a heading."""
    return [(f"s.{n} {h.title()}", sent) for n, h, body in split_sections(text) for sent in sentences(body)]


@mock_handler("contract.extract")
def _mock_extract(payload: dict[str, Any]) -> dict[str, Any]:
    clauses = []
    wanted = payload.get("clause_types") or list(_CLAUSE_KEYWORDS)
    for ctype, pattern in _CLAUSE_KEYWORDS.items():
        if ctype not in wanted:
            continue
        section = next((s for s in split_sections(payload["text"]) if re.search(pattern, s[1], re.I)), None)
        if section is None:
            clauses.append({"clause_type": ctype, "status": "NOT_FOUND"})
            continue
        quote = sentences(section[2])[0]
        value = quote
        if ctype == "payment" and (m := re.search(r"(\d+)\s+days", quote)):
            value = f"{m.group(1)} days"
        status = "UNCERTAIN" if re.search(_VAGUE, section[2], re.I) else "PRESENT"
        clauses.append({"clause_type": ctype, "status": status, "value": value[:120],
                        "section": f"s.{section[0]} {section[1].title()}", "quote": quote})
    return {"clauses": clauses}


@mock_handler("contract.check")
def _mock_check(payload: dict[str, Any]) -> dict[str, Any]:
    text, issues = payload["text"], []
    clauses = {c["clause_type"]: c for c in payload["clauses"]}
    if clauses.get("termination", {}).get("status") == "NOT_FOUND":
        issues.append({"rule": "C01", "issue_type": "MISSING", "confidence": 0.93,
                       "explanation": "No termination clause was found in the supplied document.",
                       "related_clauses": ["termination"]})
    for sec, s in _body_sentences(text):
        if re.search(_VAGUE, s, re.I) and not re.search(r"\d+\s+(hours|days)", s):
            issues.append({"rule": "C02", "issue_type": "AMBIGUOUS", "confidence": 0.72, "quote": s, "section": sec,
                           "explanation": "The obligation uses vague timing without a defined time or condition.",
                           "related_clauses": ["obligations"]})
    invoice_deadlines = [(s, m.group(1), sec) for sec, s in _body_sentences(text)
                         if re.search(r"invoice", s, re.I) and (m := re.search(r"(\d+)\s+days", s))]
    if len({d for _, d, _ in invoice_deadlines}) > 1:
        (s1, d1, sec1), (s2, d2, sec2) = invoice_deadlines[0], next(
            x for x in invoice_deadlines if x[1] != invoice_deadlines[0][1])
        issues.append({"rule": "C03", "issue_type": "INCONSISTENT", "confidence": 0.81, "quote": s1,
                       "section": f"{sec1} / {sec2}",
                       "extra_quotes": [s2], "related_clauses": ["payment"],
                       "explanation": f"The invoice trigger has both {d1}-day and {d2}-day deadlines "
                                      "with no stated precedence."})
    return {"issues": issues}


@mock_handler("contract.policy_compare")
def _mock_policy_compare(payload: dict[str, Any]) -> dict[str, Any]:
    mismatches = []
    for rule in payload["rules"]:
        rule_quote = next((s for s in sentences(rule["quotation"]) if re.search(r"change the terms", s)),
                          rule["quotation"])
        for _, s in _body_sentences(payload["text"]):
            if re.search(r"\bmay (change|vary|increase)\b.*\b(price|fees?|terms)\b", s, re.I):
                mismatches.append({"rule_ref": rule["ref"], "contract_quote": s, "rule_quote": rule_quote,
                                   "confidence": 0.74,
                                   "explanation": "Only the supplier can change the price, and the customer has no "
                                                  "matching right to exit; this is the kind of one-sided term the "
                                                  "unfair contract terms rule targets."})
                break
    return {"mismatches": mismatches}
