"""
Run the demo scenarios against the REAL model configured in backend/.env and
write a report of what each agent's prompts produced.

Usage (from the backend folder, with the virtual environment):
    python scripts/real_llm_check.py            # writes real_llm_report.json
    python scripts/real_llm_check.py --only policy

The offline mock is the reference: for each scenario the report says which
finding codes the mock produces and which ones the real model produced, every
LLM call that failed or was rejected by validation, and how long calls took.
Use it to tune the *_SYSTEM prompts (SCRUM-46 to SCRUM-50).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.llm import current_trace  # noqa: E402
from app.main import team  # noqa: E402
from app.models.case import AssessmentRequest, CaseStatus  # noqa: E402
from app.services.store import store  # noqa: E402

DONE = {CaseStatus.PENDING_HUMAN_REVIEW, CaseStatus.RELEASED, CaseStatus.PENDING_INFORMATION, CaseStatus.WITHHELD}

# name, request, information to supply if the Manager asks, finding codes the mock produces
SCENARIOS = [
    ("cafe_full_assessment",
     dict(business_id="biz_cafe", document_ids=["doc_coffee"], website="demo://harbourbean"),
     None, {"contract": {"C01", "C02", "C03", "F3"}, "cyber": {"W01", "W02", "W03"}}),
    ("cafe_clean_contract",
     dict(business_id="biz_cafe", document_ids=["doc_cleaning"], include_policy_outcomes=False),
     None, {"contract": set()}),
    ("shop_missing_information",
     dict(business_id="biz_shop", website="demo://koalathreads"),
     {"contact_email": "support@koalathreads.com.au"}, {"cyber": {"W01"}}),
]


def short(value, n=300):
    text = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
    return text if len(text) <= n else text[:n] + "…"


def summarise_calls(calls) -> dict:
    by_task: dict[str, dict] = {}
    for c in calls:
        t = by_task.setdefault(c.task, {"calls": 0, "errors": [], "ms": []})
        t["calls"] += 1
        t["ms"].append(c.duration_ms)
        if c.error:
            t["errors"].append(short(c.error, 400))
    for t in by_task.values():
        ms = t.pop("ms")
        t["avg_ms"] = int(sum(ms) / len(ms)) if ms else 0
    return by_task


async def wait(case_id: str, timeout_s: float = 900) -> bool:
    """True when the case reached a final state, False if it is still running after timeout_s."""
    start = time.time()
    while store.cases[case_id].status not in DONE:
        if time.time() - start > timeout_s:
            return False
        await asyncio.sleep(0.5)
    return True


async def run_case(name, request, info, expected) -> dict:
    case = team.manager.submit(AssessmentRequest(**request))
    finished = await wait(case.case_id)
    if finished and store.cases[case.case_id].status == CaseStatus.PENDING_INFORMATION and info:
        team.manager.provide_information(case.case_id, info, None, None)
        await asyncio.sleep(0.2)
        finished = await wait(case.case_id)
    case = store.cases[case.case_id]
    outcomes = []
    for o in case.outcomes:
        codes = sorted({f.code for f in o.findings})
        exp = expected.get(o.module.value)
        outcomes.append({
            "module": o.module.value, "status": o.status.value, "failure_reason": o.failure_reason,
            "finding_codes": codes,
            "mock_codes": sorted(exp) if exp is not None else None,
            "missing_vs_mock": sorted(exp - set(codes)) if exp is not None else None,
            "extra_vs_mock": sorted(set(codes) - exp) if exp is not None else None,
            "findings": [{"code": f.code, "title": f.title, "confidence": f.confidence,
                          "quote": short(getattr(f, "evidence", None) or "", 160)} for f in o.findings],
        })
    calls = store.llm_traces.get(case.case_id, [])
    return {
        "scenario": name, "status": case.status.value if finished else f"TIMED OUT in {case.status.value}",
        "review_reasons": case.review_reasons,
        "missing_information": case.missing_information,
        "plan": [short(s.model_dump(mode="json"), 200) for s in getattr(case, "plan", []) or []],
        "risk_status": case.risk_assessment.status.value if case.risk_assessment else None,
        "outcomes": outcomes,
        "llm_calls": summarise_calls(calls),
        "failed_calls_detail": [{"task": c.task, "error": short(c.error, 500), "response": short(c.response, 800)}
                                for c in calls if c.error],
    }


async def run_policy() -> dict:
    trace: list = []
    current_trace.set(trace)
    cycle = await team.policy.run_cycle("biz_cafe")
    changes = [c for c in store.changes.values() if c.business_id == "biz_cafe"]
    warnings = [w for w in store.warnings.values() if w.business_id == "biz_cafe"]
    return {
        "scenario": "policy_cycle_cafe",
        "cycle": {"sources_checked": cycle.sources_checked, "unreachable": cycle.unreachable_sources,
                  "new_changes": len(cycle.new_changes), "warnings": len(cycle.warnings),
                  "limitations": cycle.limitations},
        "change_status": dict(Counter(c.status.value for c in changes)),
        "changes": [{"title": c.title, "topic": c.topic, "status": c.status.value,
                     "discard_reason": c.discard_reason} for c in changes],
        "warnings": [{"impact": w.impact, "confidence": w.confidence, "review_recommended": w.review_recommended,
                      "suggestion": short(w.suggestion or "", 200)} for w in warnings],
        "mock_reference": "Mining Award + WHS representatives Discarded; Hospitality Sunday loading -> AFFECTED "
                          "with suggestion; NO_POLICY warnings review_recommended",
        "llm_calls": summarise_calls(trace),
        "failed_calls_detail": [{"task": c.task, "error": short(c.error, 500), "response": short(c.response, 800)}
                                for c in trace if c.error],
    }


def save(report: dict, out: str) -> None:
    Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


async def main(only: str | None, out: str, scenario: str | None = None) -> dict:
    store.seed()
    report = {"provider": settings.llm_provider, "model": settings.llm_model,
              "base_url": settings.llm_base_url, "results": []}
    if only in (None, "policy"):
        print("Running Policy Agent cycle …", flush=True)
        t0 = time.time()
        result = await run_policy()
        result["seconds"] = round(time.time() - t0, 1)
        report["results"].append(result)
        save(report, out)  # keep partial results if a later scenario fails
    if only in (None, "cases"):
        for name, request, info, expected in SCENARIOS:
            if scenario and name != scenario:
                continue
            print(f"Running {name} …", flush=True)
            t0 = time.time()
            result = await run_case(name, request, info, expected)
            result["seconds"] = round(time.time() - t0, 1)
            report["results"].append(result)
            save(report, out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["policy", "cases"])
    parser.add_argument("--scenario", help="run only this case scenario, e.g. cafe_full_assessment")
    parser.add_argument("--out", default=str(BACKEND / "real_llm_report.json"))
    args = parser.parse_args()
    if settings.llm_provider == "mock":
        print("LLM_PROVIDER is 'mock'. Set LLM_PROVIDER=openai and a key in backend/.env first.")
        sys.exit(1)
    started = time.time()
    if args.scenario:
        args.only = "cases"
    rep = asyncio.run(main(args.only, args.out, args.scenario))
    rep["seconds"] = round(time.time() - started, 1)
    Path(args.out).write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    # Keep every run as evidence for docs/evaluation.md (the latest one is also at --out).
    archive = BACKEND.parent / "docs" / "evaluation" / "runs"
    archive.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M")
    name = f"{stamp}-{rep['model']}{'-' + args.scenario if args.scenario else ''}.json".replace("/", "_")
    (archive / name).write_text(json.dumps(rep, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\nModel: {rep['model']}  ({rep['seconds']} s)")
    for r in rep["results"]:
        errors = sum(len(t["errors"]) for t in r["llm_calls"].values())
        calls = sum(t["calls"] for t in r["llm_calls"].values())
        line = (f"- {r['scenario']}: {r.get('status', r.get('change_status'))}, {calls} LLM calls, "
                f"{errors} failed, {r.get('seconds')} s")
        for o in r.get("outcomes", []):
            if o["missing_vs_mock"] or o["extra_vs_mock"] or o["status"] != "completed":
                line += f"\n    {o['module']}: {o['status']} missing={o['missing_vs_mock']} extra={o['extra_vs_mock']}"
        print(line)
    print(f"\nFull report: {args.out}")
