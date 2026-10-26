# AI Small Business Compliance System — ELEC5620 Group 1

[![CI](https://github.com/zyan0339/AI-Compliance-System-Group1/actions/workflows/ci.yml/badge.svg)](https://github.com/zyan0339/AI-Compliance-System-Group1/actions/workflows/ci.yml)

> CI runs on a github.com mirror because GitHub Actions is not available on github.sydney.edu.au.
> The university repo stays the group's main repo; push to both with `git push origin main && git push github main`.

Stage 2 prototype of the multi-agent system designed in Stage 1. Five LLM agents work as a
small compliance team for a business owner, and a human compliance professional approves
escalated cases before results are released.

| Agent | Owner | Stage 1 scope | Code |
|---|---|---|---|
| Compliance Manager | Yusi Wang | AR M01, A1–A3, UC-01, M1–M3 | [manager.py](backend/app/agents/manager.py) |
| Contract Agent | XINYU MAO | AR T01–T02, F1–F3, UC T01–T02, T1–T6 | [contract.py](backend/app/agents/contract.py) |
| Cybersecurity Agent | Alex | AR S01, S1–S2, UC-03, S1–S3 | [cyber.py](backend/app/agents/cyber.py) |
| Policy Agent | ZIHAO YAN | AR P01–P02, P1–P4, UC P01–P02, P1–P5 | [policy.py](backend/app/agents/policy.py) |
| Risk Analysis Agent | Sharon | AR R01, R1–R3, UC-05, R1–R3 | [risk.py](backend/app/agents/risk.py) |

## Run it

### Option A — Docker (recommended for the Week 13 demo)

```bash
docker compose up --build
```

Open http://localhost:8000. No API key and no internet needed (offline mock LLM).

### Option B — without Docker

Needs Python 3.11+ and Node 20+.

```bash
cd frontend && npm install && npm run build && cd ..
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt   # macOS/Linux: .venv/bin/pip
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000. For frontend hot reload, also run `npm run dev` in `frontend/`
and use http://localhost:5173 (it proxies `/api` to port 8000).

### Using a real LLM

Copy `.env.example` to `.env` (Docker) or `backend/.env` (local) and set `LLM_PROVIDER=openai`.
Any OpenAI-compatible endpoint works:

- **Local model with Ollama** (nothing leaves the laptop): `docker compose --profile local-llm up --build`,
  then `docker compose exec ollama ollama pull qwen2.5:7b`.
- **Cloud**: Groq, OpenAI or DeepSeek — set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`.

The agents' control flow is identical for every provider; only the "brain" changes. Every model
answer is validated (quotes must appear verbatim in the source, fields must parse), and a bad
answer ends that task as Failed rather than producing an unsupported finding.

### Tests

```bash
cd backend && ../.venv/Scripts/python -m pytest -q
```

## Demo script (about 5 minutes)

1. **Dashboard**: the five agents and their roles.
2. **New assessment**: Harbour Bean Café, both supplier contracts (coffee + cleaning), `demo://harbourbean`, then Submit.
3. **Case page**: watch the live activity stream (Server-Sent Events):
   - the Manager's LLM plan with a reason per agent (decision-making);
   - Policy Agent: relevant award change kept; WA mining and 20+ employee rules discarded with reasons (perception);
   - Contract Agent: C01 missing termination, C02 "promptly", C03 30 vs 60 days, F3 conflict with the Payment Times rule;
   - Cybersecurity Agent: trackers without consent, privacy notice gaps;
   - Risk Agent ranks by severity then ease; the Manager escalates (legally sensitive, high impact).
   - **Ranked risks** tab: the severity × effort matrix and the equal-priority notes;
   - **Findings & sources** tab: the clauses each contract yielded (the cleaning contract is clean, which is
     still not a compliance certificate) and what the website scanner actually observed.
4. **LLM trace** tab: every prompt, input and output, with latency.
5. Approve as the reviewer, so the case is **Released**, then Export PDF report (R3).
6. **Koala Threads** with `demo://koalathreads`: the Manager asks for a missing privacy contact (A1);
   provide it, and the expired certificate raises an **urgent** W01.
7. Try `https://google.com` as the website: the scanner refuses an unverified domain (NFR S01).
8. **Policy monitor**: tick "Simulate outage" on OAIC and run the cycle three times: Unreachable, then
   Suspended, with a red operator notice. Upload an internal policy (.docx/.pdf works) to see it used next cycle.

## Repository layout

```
backend/
  app/agents/      one file per agent + base.py (AIWorker and ports, Figure G1a)
  app/models/      Pydantic data classes (Figures G1b, T4, P4)
  app/llm/         LLMClient interface, OpenAI-compatible client, offline mock
  app/services/    store, event bus (SSE), regulatory feed, web observer, scheduler, report
  app/main.py      REST API
  data/            demo businesses, contracts, policies, regulatory feed, fixture websites
  tests/
frontend/          React + TypeScript + Vite
docs/              architecture and traceability, agile process
```

**Team members: start with [docs/team-guide.md](docs/team-guide.md)** — what's built and what each of us finishes.

See [docs/architecture.md](docs/architecture.md) for how each Stage 1 model maps to code and
[CONTRIBUTING.md](CONTRIBUTING.md) for the team workflow.
