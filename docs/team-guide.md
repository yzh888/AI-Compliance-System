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
   answer when `LLM_PROVIDER=mock`. They keep the automated tests and CI working without a network.

Rules (also in CONTRIBUTING.md): always return a result object (never raise out of the agent), every
quote must pass `quote_in_source`, report absences with a checked scope, keep the mock working.

To run on the course model, copy `.env.example` to `backend/.env`, put your own course API key in
`LLM_API_KEY`, and connect to the university network or VPN. The mock (`LLM_PROVIDER=mock`) is for
the automated tests only.

Run a case and open the **LLM trace** tab to see exactly what your prompt sent and got back.

## 3. Your details to finish

Every item that changes the UI or the flow has been built (marked **Done**, so you know what's
there and can explain it in the demo).
Every agent now runs on the course model (28 Oct). What is left for each owner: check your agent's
output in a real run, be ready to explain it in the demo, and the optional extras. Search the code for `TODO(<your first name>)`, e.g. `TODO(Yusi)`.

### Yusi Wang: Compliance Manager (`agents/manager.py`, `models/case.py`)
- **Done** Conflict detection (UC-01 7a): `_conflicts()` escalates when the Policy Agent rates a policy up to
  date but another agent raised an issue on the same topic.
- **Done** "More information" loop: the form lets the owner edit the contact email and data purposes, pick or
  upload contracts, and change the website, then resumes from step 2.
- **Done (28 Oct)** Runs end to end on the course model; the prompts and the reading of model output were adjusted from measured runs ([evaluation.md](evaluation.md)). After any prompt change, re-run `scripts/real_llm_check.py`.
- **Nice** Persist cases across restarts (swap `services/store.py` to SQLite).

### XINYU MAO: Contract Agent (`agents/contract.py`, `models/contract.py`)
- **Done** Extracted clauses table (PRESENT / NOT_FOUND / UNCERTAIN, with section and quote) on the case page.
- **Done** Clean demo contract `sparkle_cleaning_agreement.txt`: all six clauses present, no issues, and the
  report still says "not a compliance certificate".
- **Done** Upload of `.txt`, `.md`, `.docx` and `.pdf` (`services/ingestion.py`; scanned PDFs are rejected with a reason).
- **Done (28 Oct)** Runs end to end on the course model; the prompts and the reading of model output were adjusted from measured runs ([evaluation.md](evaluation.md)). After any prompt change, re-run `scripts/real_llm_check.py`.

### Alex: Cybersecurity Agent (`agents/cyber.py`, `models/scan.py`, `services/web_observer.py`)
- **Done** Real scan tested: `https://example.com` (a verified café domain) completes with a live TLS check
  and reports "No privacy notice found".
- **Done** The scanner's observation (certificate, trackers, consent banner, privacy notice) is shown on the case page.
- **Done** W03 findings now carry verbatim quotes from the privacy notice.
- **Done (28 Oct)** Runs end to end on the course model; the prompts and the reading of model output were adjusted from measured runs ([evaluation.md](evaluation.md)). After any prompt change, re-run `scripts/real_llm_check.py`.
- **Done** Security headers check (HSTS, CSP) as part of W01.
- **Nice** Proper ownership verification (DNS TXT record).

### ZIHAO YAN: Policy Agent (`agents/policy.py`, `models/policy.py`, `services/regulatory_feed.py`)
- **Done** Upload internal policy documents on the Policy monitor page.
- **Done** Operator notification when a source is Suspended (red banner on the Policy page, badge in the nav).
- **Done** Retry of failed assessments next cycle (UC P02 A2).
- **Done (28 Oct)** Runs end to end on the course model; the prompts and the reading of model output were adjusted from measured runs ([evaluation.md](evaluation.md)). After any prompt change, re-run `scripts/real_llm_check.py`.
- **Done** `HttpRegulatoryFeed` polls real RSS/Atom feeds (`REGULATORY_RSS`); the demo data are verbatim excerpts from five official regulators.

### Sharon: Risk Analysis Agent (`agents/risk.py`, `models/risk.py`, `services/report.py`)
- **Done** Professional report (R3): summary figures, ranked risks with evidence quotes, checked scope,
  limitations, review history and disclaimer; released cases only.
- **Done** Equal-priority disclosure shown on each risk (NFR R01) and a severity × effort matrix on the case page.
- **Done (28 Oct)** Runs end to end on the course model; the prompts and the reading of model output were adjusted from measured runs ([evaluation.md](evaluation.md)). After any prompt change, re-run `scripts/real_llm_check.py`.
- **Done** Real PDF download (`/report.pdf`, ReportLab); scoring and actions run in batches of four for the course model.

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
