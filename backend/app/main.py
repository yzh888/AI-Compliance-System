"""FastAPI entry point: REST API, Server-Sent Events and (in Docker) the built React app."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .agents import build_team
from .config import BACKEND_DIR, settings
from .models.case import AssessmentCase, AssessmentRequest, CaseStatus, Document, ReviewDecision
from .models.policy import SourceState
from .services.events import event_bus
from .services.ingestion import UnreadableDocument, extract_text
from .services.regulatory_feed import regulatory_feed
from .services.report import render_report
from .services.report_pdf import render_report_pdf
from .services.scheduler import policy_cycle_loop
from .services.store import store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
team = build_team()


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.seed()
    scheduler = asyncio.create_task(policy_cycle_loop(team.policy, settings.policy_cycle_interval_s))
    yield
    scheduler.cancel()


app = FastAPI(title="AI Small Business Compliance System", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


def _raw_result(ref: str | None) -> dict[str, Any] | None:
    """The specialist's own result object behind a SourceOutcome (contract clauses, scan observation, cycle)."""
    for table in (store.contract_tasks, store.scan_tasks, store.cycles):
        if ref in table:
            return table[ref].model_dump(mode="json")
    return None


def _case_view(case: AssessmentCase) -> dict[str, Any]:
    data = case.model_dump(mode="json")
    data["findings"] = [f.model_dump(mode="json") for f in case.findings]
    for outcome in data["outcomes"]:
        outcome["raw"] = _raw_result(outcome.get("raw_result_ref"))
    data["business_name"] = store.profiles[case.request.business_id].name
    return data


def _case(case_id: str) -> AssessmentCase:
    if case_id not in store.cases:
        raise HTTPException(404, "case not found")
    return store.cases[case_id]


# ---- system ------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"status": "ok", "llm_provider": settings.llm_provider, "model": team.manager.llm.model_name}


@app.get("/api/agents")
def agents():
    return [a.info() for a in team.all()]


# ---- business profiles and documents ----------------------------------------

@app.get("/api/businesses")
def list_businesses():
    return list(store.profiles.values())


@app.get("/api/businesses/{business_id}")
def get_business(business_id: str):
    if business_id not in store.profiles:
        raise HTTPException(404, "business not found")
    return store.profiles[business_id]


@app.patch("/api/businesses/{business_id}")
def update_business(business_id: str, updates: dict[str, Any]):
    profile = get_business(business_id)
    merged = profile.model_copy(update={k: v for k, v in updates.items() if k != "business_id"})
    store.profiles[business_id] = type(profile).model_validate(merged.model_dump())
    return store.profiles[business_id]


@app.get("/api/businesses/{business_id}/documents")
def list_documents(business_id: str):
    return [d.model_dump(exclude={"text"}) | {"words": len(d.text.split())}
            for d in store.documents_for(business_id)]


class NewDocument(BaseModel):
    filename: str
    doc_type: str = "contract"
    text: str


@app.post("/api/businesses/{business_id}/documents", status_code=201)
def upload_document(business_id: str, body: NewDocument):
    get_business(business_id)
    doc = Document(business_id=business_id, **body.model_dump())
    store.documents[doc.document_id] = doc
    return doc.model_dump(exclude={"text"})


@app.post("/api/businesses/{business_id}/documents/file", status_code=201)
async def upload_document_file(business_id: str, file: UploadFile = File(...), doc_type: str = Form("contract")):
    """Upload .txt/.md/.docx/.pdf; the ingestion service converts it to plain text."""
    get_business(business_id)
    try:
        text = extract_text(file.filename or "upload.txt", await file.read())
    except UnreadableDocument as exc:
        raise HTTPException(422, str(exc)) from exc
    doc = Document(business_id=business_id, filename=file.filename, doc_type=doc_type, text=text)
    store.documents[doc.document_id] = doc
    return doc.model_dump(exclude={"text"}) | {"words": len(text.split())}


@app.get("/api/documents/{document_id}")
def get_document(document_id: str):
    if document_id not in store.documents:
        raise HTTPException(404, "document not found")
    return store.documents[document_id]


# ---- assessment cases (UC-01) -------------------------------------------------

@app.post("/api/cases", status_code=201)
async def create_case(request: AssessmentRequest):
    get_business(request.business_id)
    return _case_view(team.manager.submit(request))


@app.get("/api/cases")
def list_cases(status: Optional[CaseStatus] = None):
    cases = sorted(store.cases.values(), key=lambda c: c.created_at, reverse=True)
    return [{"case_id": c.case_id, "business_name": store.profiles[c.request.business_id].name,
             "question": c.request.question, "status": c.status, "created_at": c.created_at,
             "findings": len(c.findings), "review_reasons": c.review_reasons}
            for c in cases if status is None or c.status == status]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return _case_view(_case(case_id))


@app.get("/api/cases/{case_id}/events")
async def case_events(case_id: str, request: Request):
    """Server-Sent Events: replays history, then streams live AgentEvents."""
    _case(case_id)

    async def stream():
        queue = event_bus.subscribe(case_id)
        try:
            for event in event_bus.history(case_id):
                yield f"data: {event.model_dump_json()}\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield f"data: {event.model_dump_json()}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(case_id, queue)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/cases/{case_id}/trace")
def case_trace(case_id: str):
    """Every LLM call made for this case: task, prompt, input, output, latency."""
    _case(case_id)
    return [c.model_dump(mode="json") for c in store.llm_traces.get(case_id, [])]


class InformationUpdate(BaseModel):
    profile_updates: dict[str, Any] = {}
    document_ids: Optional[list[str]] = None
    website: Optional[str] = None


@app.post("/api/cases/{case_id}/information")
async def provide_information(case_id: str, body: InformationUpdate):
    _case(case_id)
    try:
        case = team.manager.provide_information(case_id, body.profile_updates, body.document_ids, body.website)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return _case_view(case)


@app.post("/api/cases/{case_id}/review")
def review_case(case_id: str, decision: ReviewDecision):
    _case(case_id)
    try:
        return _case_view(team.manager.record_review(case_id, decision))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/cases/{case_id}/report", response_class=HTMLResponse)
def case_report(case_id: str):
    """Optional R3: printable report (use the browser's Save as PDF), only for released results."""
    case = _case(case_id)
    if case.status != CaseStatus.RELEASED:
        raise HTTPException(409, "only released results can be exported")
    return render_report(case, store.profiles[case.request.business_id])


@app.get("/api/cases/{case_id}/report.pdf")
def case_report_pdf(case_id: str):
    """Optional R3: the same report as a downloadable PDF file, only for released results."""
    case = _case(case_id)
    if case.status != CaseStatus.RELEASED:
        raise HTTPException(409, "only released results can be exported")
    pdf = render_report_pdf(case, store.profiles[case.request.business_id])
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="compliance-report-{case_id}.pdf"'})


@app.get("/api/notifications")
def notifications():
    return store.notifications[:20]


@app.post("/api/notifications/read")
def mark_notifications_read():
    for n in store.notifications:
        n["read"] = True
    return {"ok": True}


# ---- Policy Agent (UC P01 / P02) ---------------------------------------------

@app.get("/api/policy/sources")
def policy_sources():
    return [s.model_dump(mode="json") | {"simulated_offline": s.source_id in regulatory_feed.offline_sources}
            for s in store.sources.values()]


@app.post("/api/policy/sources/{source_id}/offline")
def toggle_source_offline(source_id: str, offline: bool = True):
    """Demo control: make a source unreachable to show the Unreachable -> Suspended path."""
    if source_id not in store.sources:
        raise HTTPException(404, "source not found")
    (regulatory_feed.offline_sources.add if offline else regulatory_feed.offline_sources.discard)(source_id)
    if not offline:
        store.sources[source_id].consecutive_failures = 0
        store.sources[source_id].state = SourceState.ACTIVE
    return policy_sources()


class CycleRequest(BaseModel):
    business_id: str


@app.post("/api/policy/cycles")
async def run_policy_cycle(body: CycleRequest):
    get_business(body.business_id)
    return await team.policy.run_cycle(body.business_id)


@app.get("/api/policy/cycles")
def policy_cycles(business_id: Optional[str] = None):
    cycles = [c for c in store.cycles.values() if business_id in (None, c.business_id)]
    return sorted(cycles, key=lambda c: c.started_at, reverse=True)[:20]


@app.get("/api/policy/changes")
def policy_changes(business_id: Optional[str] = None):
    return [c for c in store.changes.values() if business_id in (None, c.business_id)]


@app.get("/api/policy/warnings")
def policy_warnings(business_id: Optional[str] = None):
    return [w for w in store.warnings.values() if business_id in (None, w.business_id)]


@app.post("/api/policy/reset")
def reset_policy(business_id: str):
    """Demo control: forget detected changes so the next cycle finds them again."""
    for cid in [c.change_id for c in store.changes.values() if c.business_id == business_id]:
        del store.changes[cid]
    for wid in [w.warning_id for w in store.warnings.values() if w.business_id == business_id]:
        del store.warnings[wid]
    store.processed_bulletins = {k for k in store.processed_bulletins if k[0] != business_id}
    return {"ok": True}


# ---- serve the built frontend (Docker image) ---------------------------------

FRONTEND_DIST = Path(BACKEND_DIR.parent / "frontend" / "dist")
if not FRONTEND_DIST.exists():
    FRONTEND_DIST = BACKEND_DIR / "static"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = FRONTEND_DIST / path
        return FileResponse(file if path and file.is_file() else FRONTEND_DIST / "index.html")
