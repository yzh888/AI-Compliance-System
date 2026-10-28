# AI Small Business Compliance System — ELEC5620 Group 1

[![CI](https://github.com/zyan0339/AI-Compliance-System-Group1/actions/workflows/ci.yml/badge.svg)](https://github.com/zyan0339/AI-Compliance-System-Group1/actions/workflows/ci.yml)

> CI runs on a github.com mirror because GitHub Actions is not available on github.sydney.edu.au.
> The university repo stays the group's main repo; push to both with `git push origin main && git push github main`.

Stage 2 prototype of the multi-agent system designed in Stage 1. Five LLM agents work as a small
compliance team for a business owner. They read the owner's contracts and website, watch real
regulator publications, rank what to fix first, and a human compliance professional approves
escalated cases before anything is released.

| Agent | Owner | Stage 1 scope | Code |
|---|---|---|---|
| Compliance Manager | Yusi Wang | AR M01, A1–A3, UC-01, M1–M3 | [manager.py](backend/app/agents/manager.py) |
| Contract Agent | XINYU MAO | AR T01–T02, F1–F3, UC T01–T02, T1–T6 | [contract.py](backend/app/agents/contract.py) |
| Cybersecurity Agent | Alex | AR S01, S1–S2, UC-03, S1–S3 | [cyber.py](backend/app/agents/cyber.py) |
| Policy Agent | ZIHAO YAN | AR P01–P02, P1–P4, UC P01–P02, P1–P5 | [policy.py](backend/app/agents/policy.py) |
| Risk Analysis Agent | Sharon | AR R01, R1–R3, UC-05, R1–R3 | [risk.py](backend/app/agents/risk.py) |

The agents run on the **course's in-house model** (`campus-qwen`, Qwen3.8-27B served by vLLM behind
the ELEC5620 OpenAI-compatible proxy). [docs/evaluation.md](docs/evaluation.md) shows the measured
real-model runs and the changes they led to; [docs/technologies.md](docs/technologies.md) lists the
technologies used and the data behind each.

## Run it for the demo (course model)

You need: the university network or the university VPN (the course model is on an internal
address), and a course API key (each student receives one by email after filling in the form on Ed).

**1. Configure the model** — copy the example settings and add your key:

```bash
cp .env.example .env              # Docker reads .env in the project root
# open .env and set LLM_API_KEY=<your course key>; leave the other LLM_ lines as they are
```

Never commit `.env` (it is in `.gitignore`), and never put a key in the Canvas upload.

**2a. Start with Docker (recommended)**

```bash
docker compose up --build
```

**2b. Or start without Docker** (Python 3.11+ and Node 20+)

```bash
cp .env backend/.env              # the local run reads backend/.env
cd frontend && npm install && npm run build && cd ..
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt      # macOS/Linux: .venv/bin/pip
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

**3. Check** — open http://localhost:8000. The top-right of the header shows a green
**Model: campus-qwen**; a red **Offline mock (tests only)** means `.env` is missing or still says
`LLM_PROVIDER=mock`. The same is returned by http://localhost:8000/api/health. On start-up the Policy Agent reads the regulator
publications in the background (about 1.5 minutes on the course model); the app can be used
meanwhile. A full café assessment then takes about 2.5 minutes (evaluation.md, run 12).

**If the course model is unreachable on the day**, any OpenAI-compatible model works by changing
three lines in `.env` (examples in `.env.example`, e.g. Gemini). Nothing else changes.

### Offline mock (tests and CI only)

`LLM_PROVIDER=mock` swaps the model for deterministic heuristics so the automated tests and CI run
without a network or key. It is not used for the demo.

```bash
cd backend && ../.venv/Scripts/python -m pytest -q          # 37 tests, about 10 s
```

### Re-run the real-model evaluation

```bash
cd backend && ../.venv/Scripts/python scripts/real_llm_check.py
```

It runs the demo scenarios on the configured model, compares every agent's findings with the
expected ones and records failed or rejected calls with their latency. Each run is archived in
`docs/evaluation/runs/`.

## Packaging the Canvas submission

Build the zip from git so that `.env` files (which hold API keys), `node_modules` and `.venv` are
never included:

```bash
git checkout main && git pull origin main
git archive --format=zip -o ../ELEC5620_Group1_source.zip main
unzip -l ../ELEC5620_Group1_source.zip | grep -i env     # must list only .env.example
```

Do not zip the project folder by hand.

## Demo script (about 6 minutes)

1. **Dashboard**: the five agents and their roles; the header shows the live model.
2. **New assessment**: Harbour Bean Café, the Bondi Roasters supply agreement, `demo://harbourbean`, then Submit.
3. **Case page**: watch the live activity stream (Server-Sent Events):
   - the Manager's plan, with the model's reason for each agent (decision-making);
   - Policy Agent: real regulator publications — Payday Super, right to disconnect, automated-decision
     privacy rules, gift cards, price displays, unfair contract terms — each matched to the café's own
     policy section; the Scams Prevention Framework (banks, telcos) and WGEA reporting (100+ employees)
     are discarded with the reason (perception and screening);
   - Contract Agent: C01 missing termination clause, C02 "promptly", C03 30 vs 60 days, and F3 the
     supplier-only price-change clause against the unfair contract terms rule;
   - Cybersecurity Agent: trackers without consent, privacy-notice gaps, missing CSP header;
   - Risk Agent ranks by severity then ease; the Manager escalates (legally sensitive, high impact).
   - **Ranked risks** tab: the severity × effort matrix and the equal-priority notes;
   - **Findings & sources** tab: every finding with its verbatim quote and a link to the regulator page.
4. **LLM trace** tab: every prompt, input and output from the course model, with latency.
5. Approve as the reviewer so the case is **Released**, then **Download PDF report** (R3).
6. **Koala Threads** with `demo://koalathreads`: the Manager asks for a missing privacy contact (A1);
   provide it, and the expired certificate raises an **urgent** W01.
7. Try `https://google.com` as the website: the scanner refuses an unverified domain (NFR S01).
8. **Policy monitor**: tick "Simulate outage" on OAIC and run the cycle three times: Unreachable, then
   Suspended, with a red operator notice.

## Data used in the demo

- **Regulator publications** (`backend/data/regulatory_feed.json`): verbatim excerpts captured on
  28 Oct 2026 from the official pages of the Fair Work Ombudsman, OAIC, ACCC, ASIC and WGEA, each with
  its URL. Setting `REGULATORY_RSS` makes the Policy Agent poll live RSS/Atom feeds instead.
- **Businesses and their documents** (`backend/data/profiles.json`, `backend/data/documents/`): two
  sample small businesses with their own supplier contracts and internal policies, written by the
  team as test inputs. Owners upload their own `.txt`, `.docx` or `.pdf` documents in the UI.
- **Websites**: `demo://` sites are local copies so the scan is repeatable; the scanner also checks real
  sites over HTTPS (e.g. `https://example.com`, listed as an authorised domain).

## Repository layout

```
backend/
  app/agents/      one file per agent + base.py (AIWorker and ports, Figure G1a)
  app/models/      Pydantic data classes (Figures G1b, T4, P4)
  app/llm/         LLMClient interface, OpenAI-compatible client, offline mock for tests
  app/services/    store, event bus (SSE), regulatory feed, web observer, scheduler, reports
  app/main.py      REST API
  data/            sample businesses, documents, regulator publications, fixture websites
  scripts/         real-model evaluation
  tests/
frontend/          React + TypeScript + Vite
docs/              architecture and traceability, evaluation, technologies, agile process
```

**Team members: start with [docs/team-guide.md](docs/team-guide.md).**
See [docs/architecture.md](docs/architecture.md) for how each Stage 1 model maps to code,
[docs/agile.md](docs/agile.md) for the sprints and [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow.
