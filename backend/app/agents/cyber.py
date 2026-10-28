"""
Cybersecurity Agent — UC-03 Scan web vulnerability and privacy.
Owner: Alex. Features S1, S2. Figures S1-S3.

Flow (Figure S3): Created -> Authorising -> Scanning -> Analysing -> Completed | Failed.
Only non-intrusive observations of websites the owner has verified (NFR S01).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import urlparse

from ..llm import LLMClient, LLMError, mock_handler
from ..models.case import BusinessProfile
from ..models.common import Module
from ..models.scan import ScanFinding, ScanStatus, WebScanResult, WebScanTask
from ..services.store import store
from ..services.web_observer import SECURITY_HEADERS, ObservationError, observe
from .base import AIWorker, WebScanPort
from .evidence import quote_in_source, sentences, to_confidence

# TODO(Alex): tune PRIVACY_SYSTEM with a real model.
PRIVACY_SYSTEM = """You are the Cybersecurity Agent. Compare a website's published privacy notice
with the business's declared data purposes and contact email (check W03).
Return {"missing_purposes": [...declared purposes the notice does not mention...],
"contact_found": bool, "quote": "<verbatim sentence about data purposes or null>",
"contact_quote": "<verbatim sentence with the notice's contact details or null>",
"confidence": 0.0-1.0}."""


class ScanError(Exception):
    pass


class CybersecurityAgent(AIWorker, WebScanPort):
    module = Module.CYBER
    role = "Website security and privacy scanner"
    description = "Checks HTTPS/TLS, tracking consent and the privacy notice of an authorised website (W01-W03)."

    def __init__(self, llm: LLMClient):
        super().__init__(llm)

    async def scan(self, endpoint: str, profile: BusinessProfile, case_id: str | None = None) -> WebScanTask:
        task = WebScanTask(endpoint=endpoint)
        store.scan_tasks[task.task_id] = task
        try:
            self._move(task, ScanStatus.AUTHORISING, case_id, f"Verifying ownership of {endpoint}")
            host = _host(endpoint)
            if host not in profile.authorised_domains:
                raise ScanError(f"authorisation: {host} is not a verified domain of {profile.name}")

            self._move(task, ScanStatus.SCANNING, case_id, "Running non-intrusive TLS and page observations")
            try:
                obs = await observe(endpoint)
            except ObservationError as exc:
                raise ScanError(f"connection: {exc}") from exc

            self._move(task, ScanStatus.ANALYSING, case_id, "Applying checks W01-W03")
            findings, limitations = self._w01_w02(obs)
            w03, w03_limits = await self._w03(obs, profile)
            findings += w03
            limitations += w03_limits

            task.result = WebScanResult(
                endpoint=endpoint, observation=obs, findings=findings, limitations=limitations,
                checked_scope=f"Home page and privacy page of {host}; TLS certificate; W01-W03 only. "
                              "No intrusive testing was performed.")
            for f in findings:
                if f.urgent:
                    self.emit(case_id, "UrgentAlert", f"URGENT: {f.title} — the Manager will require review")
            self._move(task, ScanStatus.COMPLETED, case_id, f"Scan finished with {len(findings)} finding(s)")
        except (ScanError, LLMError) as exc:
            task.failure_reason = str(exc)
            self._move(task, ScanStatus.FAILED, case_id, f"Scan failed: {exc}")
        return task

    def _w01_w02(self, obs) -> tuple[list[ScanFinding], list[str]]:
        findings, limitations = [], []
        # W01 HTTPS and certificate
        expired = obs.certificate_valid_until and date.fromisoformat(obs.certificate_valid_until) < date.today()
        if obs.certificate_host_match is False or expired:
            findings.append(ScanFinding(
                check="W01", urgent=True, confidence=0.95,
                title="HTTPS certificate is invalid",
                description="The certificate does not match the host or has expired, so customer data "
                            "sent to the site may not be protected.",
                evidence=f"host_match={obs.certificate_host_match}, valid_until={obs.certificate_valid_until}"))
        # W01 hardening: HSTS and CSP headers on the home page response
        if obs.security_headers is None:
            limitations.append("W01: security headers could not be observed.")
        else:
            missing = [h for h in SECURITY_HEADERS if h not in obs.security_headers]
            if missing:
                names = {"strict-transport-security": "Strict-Transport-Security (HSTS)",
                         "content-security-policy": "Content-Security-Policy (CSP)"}
                findings.append(ScanFinding(
                    check="W01", confidence=0.9,
                    title="Missing HTTPS security headers",
                    description="The home page response does not send " + " or ".join(names[h] for h in missing)
                                + ". These headers stop browsers from falling back to plain HTTP and limit "
                                  "injected scripts; the web host can usually add them in its settings.",
                    evidence="Headers seen: " + (", ".join(obs.security_headers) or "none of HSTS/CSP")))
        # W02 tracking without consent (stored rule: tracking requires prior consent)
        if obs.tracking_scripts and not obs.consent_banner_present:
            findings.append(ScanFinding(
                check="W02", confidence=0.8,
                title="Tracking runs without a consent banner",
                description=f"The home page loads {', '.join(obs.tracking_scripts)} but shows no cookie "
                            "consent mechanism, which conflicts with the stored consent rule.",
                evidence="Trackers detected: " + ", ".join(obs.tracking_scripts)))
        if obs.consent_banner_present is None:
            limitations.append("W02: consent behaviour could not be observed.")
        return findings, limitations

    async def _w03(self, obs, profile: BusinessProfile) -> tuple[list[ScanFinding], list[str]]:
        if not profile.data_purposes:
            return [], ["W03: no declared data purposes in the profile, so the baseline is unavailable."]
        if not obs.privacy_notice_text:
            return [ScanFinding(check="W03", confidence=0.85, title="No privacy notice found",
                                description="The business declares personal-data purposes but no privacy "
                                            "notice could be found on the website.")], []
        raw = await self.llm.complete_json("cyber.privacy_compare", PRIVACY_SYSTEM, {
            "privacy_notice": obs.privacy_notice_text[:6000],
            "declared_purposes": profile.data_purposes, "contact_email": profile.contact_email})
        for key in ("quote", "contact_quote"):
            if raw.get(key) and not quote_in_source(raw[key], obs.privacy_notice_text):
                raise ScanError("analysis: unsupported quotation from privacy notice")
        findings = []
        if raw.get("missing_purposes"):
            findings.append(ScanFinding(
                check="W03", confidence=to_confidence(raw.get("confidence"), 0.6),
                title="Privacy notice omits declared data purposes",
                description="The notice does not mention: " + ", ".join(raw["missing_purposes"]) + ".",
                evidence=raw.get("quote") or obs.privacy_notice_url))
        if not raw.get("contact_found"):
            findings.append(ScanFinding(
                check="W03", confidence=to_confidence(raw.get("confidence"), 0.6),
                title="Privacy notice has no matching contact details",
                description=f"The declared contact {profile.contact_email} is not in the privacy notice.",
                evidence=raw.get("contact_quote") or obs.privacy_notice_url))
        return findings, []

    def _move(self, task: WebScanTask, status: ScanStatus, case_id: str | None, msg: str) -> None:
        task.status = status
        self.emit(case_id, status.value, msg)


def _host(endpoint: str) -> str:
    if endpoint.startswith("demo://"):
        return endpoint.removeprefix("demo://").split("/")[0]
    return urlparse(endpoint if "://" in endpoint else f"https://{endpoint}").hostname or endpoint


# ---- offline heuristic for LLM_PROVIDER=mock -------------------------------

@mock_handler("cyber.privacy_compare")
def _mock_privacy_compare(payload: dict[str, Any]) -> dict[str, Any]:
    notice = payload["privacy_notice"].lower()
    missing = [p for p in payload["declared_purposes"]
               if not any(word in notice for word in p.lower().split() if len(word) > 4)]
    contact = payload.get("contact_email")
    notice_sentences = sentences(payload["privacy_notice"])
    purpose_quote = next((s for s in notice_sentences if re.search(r"(use|collect)", s, re.I)), None)
    contact_quote = next((s for s in notice_sentences if re.search(r"contact|@", s, re.I)), None)
    return {"missing_purposes": missing, "contact_found": bool(contact and contact.lower() in notice),
            "quote": purpose_quote, "contact_quote": contact_quote, "confidence": 0.7 if missing else 0.85}
