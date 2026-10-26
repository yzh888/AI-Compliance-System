# Team guide: what's built and what each of us finishes

The whole framework is done and runs end to end: all five agents, the API, the UI, demo data,
tests, Docker and CI. Your job is the **details of your own agent**. Everything below is scoped so
you only need to touch your own files.

**Deadline:** source code on Canvas by **Sun 1 Nov 2026, 11:59 PM**. Demo in Week 13 (tutors
download from Canvas and deploy on site, so `main` must always run).

## 1. Get it running (15 minutes)

```bash
git clone https://github.sydney.edu.au/zyan0339/AI-Compliance-System-Group1.git
cd AI-Compliance-System-Group1
cd frontend && npm install && npm run build && cd ..
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt      # macOS/Linux: .venv/bin/pip
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000 and run the café demo from the README's "Demo script". Then read
your own agent file top to bottom; it follows your Stage 1 use case step by step.

## 2. How an agent is put together

Every agent file has the same three parts:

1. **System prompts** (`*_SYSTEM` constants): what the real LLM is asked.
2. **The agent class**: the use-case flow and state machine. It calls
   `await self.llm.complete_json(task, system, payload)`, **validates** the JSON it gets back,
   and calls `self.emit(case_id, stage, message)` so the UI shows progress.
3. **Mock handlers** (`@mock_handler("task.name")`, bottom of the file): offline heuristics that
   answer when `LLM_PROVIDER=mock`. They keep the demo working without internet.

Rules (also in CONTRIBUTING.md): always return a result object (never raise out of the agent), every
quote must pass `quote_in_source`, report absences with a checked scope, keep the mock working.

To try a real model, create `backend/.env`:

```
LLM_PROVIDER=openai
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=<your free Groq key from console.groq.com>
LLM_MODEL=llama-3.3-70b-versatile
```

Run a case and open the **LLM trace** tab to see exactly what your prompt sent and got back.

## 3. Your details to finish

Each list is in priority order. **Must** = needed for the demo marks; **Nice** = only if time allows.
Search the code for `TODO(<your first name>)`, e.g. `TODO(Yusi)`; the main items below have a matching marker.

### Yusi Wang: Compliance Manager (`agents/manager.py`, `models/case.py`)
- **Must** Conflict detection (UC-01 7a lists "conflicting findings"; not implemented yet). Example:
  Policy says a rule is UP_TO_DATE but Contract raises a POLICY_MISMATCH on the same topic. Add it to `_review_reasons`.
- **Must** Tune `PLAN_SYSTEM` and `BRIEFING_SYSTEM` with a real model; check the plan reasons read well in the demo.
- **Must** "Request more information" loop: today the information form only takes a contact email and website.
  Let the owner also attach a document (`document_ids`) when the reviewer asks for more.
- **Nice** Persist cases across restarts (swap `services/store.py` to SQLite).

### XINYU MAO: Contract Agent (`agents/contract.py`, `models/contract.py`)
- **Must** Tune `EXTRACT_SYSTEM` and `CHECK_SYSTEM` with a real model on both demo contracts; make sure
  quotes come back verbatim (the validator rejects anything else).
- **Must** Show extracted clauses in the UI (`ReviewResult.clauses` with PRESENT / NOT_FOUND / UNCERTAIN).
  Add a "Clauses" table to the Contract card in `frontend/src/pages/CaseView.tsx`; the API needs to return
  the task result (add `GET /api/contract-tasks/{task_id}` in `main.py`; `raw_result_ref` holds the task id).
- **Must** Add one more demo contract that is complete and clean, to show "no issues ≠ compliant".
- **Nice** PDF/DOCX upload (today only `.txt`); e.g. `pypdf` on the backend.

### Alex: Cybersecurity Agent (`agents/cyber.py`, `models/scan.py`, `services/web_observer.py`)
- **Must** Test a real scan of an authorised site (e.g. `example.com` is in the café's verified domains)
  and make sure failures are clean (timeouts, redirects, no privacy page).
- **Must** Show the raw observation in the UI (TLS expiry, trackers found, consent banner yes/no) so
  tutors see what the agent *perceived*. The data is in `WebScanResult.observation`.
- **Must** Tune `PRIVACY_SYSTEM` with a real model and return a supporting quote for W03.
- **Nice** Security headers check (HSTS, CSP) as part of W01; proper ownership verification (DNS TXT record) instead of the profile list.

### ZIHAO YAN: Policy Agent (`agents/policy.py`, `models/policy.py`, `services/regulatory_feed.py`)
- **Must** Tune `EXTRACT_SYSTEM` / `IMPACT_SYSTEM` / `SUGGEST_SYSTEM` with a real model.
- **Must** Let the owner upload internal policy documents in the UI (`doc_type: "policy"`); the API already supports it.
- **Nice** `HttpRegulatoryFeed`: poll one real source (an RSS feed from a regulator) behind the same interface.
- **Nice** Operator notification when a source is Suspended (an event/toast in the Policy monitor page).
- Done already: retry of failed assessments next cycle (UC P02 A2).

### Sharon: Risk Analysis Agent (`agents/risk.py`, `models/risk.py`, `services/report.py`)
- **Must** Tune `SCORE_SYSTEM` and `ACTION_SYSTEM` with a real model; scores must stay within 1–3 and every
  action must reference a supplied finding (the validator enforces this).
- **Must** Make the report look professional (R3). It is currently HTML + browser "Save as PDF"; either
  polish it or generate a real PDF (e.g. `reportlab`). Export stays allowed only for Released cases.
- **Must** In the UI, show `review_reasons` and the equal-priority disclosure clearly (NFR R01).
- **Nice** A small chart of risks by severity/ease on the case page.

## 4. Shared tasks (everyone)

| Task | Who | By |
|---|---|---|
| Create a Jira issue for each "Must" above and use it in branch names / commits | each owner | 27 Oct |
| Run the full demo once with a real model (Groq) and note any failures | each owner | 30 Oct |
| Fill in `docs/agile.md` (sprints, feedback, retro) + Jira screenshots in `docs/agile/` | everyone | 31 Oct |
| Contribution statement form (Stage 2 criteria, page 2) | everyone | 31 Oct |
| Demo rehearsal from a fresh Canvas-style download (zip, unzip, `docker compose up --build`) | everyone | 31 Oct |
| Zip and upload to Canvas | one person | 1 Nov |

## 5. Workflow

1. `git checkout main && git pull`, then `git checkout -b feature/SCRUM-<n>-short-name`.
2. Work only in your files; if you need a shared file (`models/common.py`, `agents/base.py`, `llm/`), tell the group first.
3. Run `pytest -q` in `backend/` and `npm run build` in `frontend/` before pushing.
4. Push, open a PR, ask one teammate to review, merge.
5. CI runs on the github.com mirror (Actions is not available on the uni GitHub); Zihao pushes `main` there after merges.
