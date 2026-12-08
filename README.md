# AI Small Business Compliance System

> University of Sydney · ELEC5620 Model-Based Software Engineering (Semester 2, 2026) · 5-person team

A multi-agent LLM system that works like a small compliance team for a business owner. Five agents read the owner's supplier contracts and website, watch real Australian regulator publications, rank what to fix first and explain why. Anything legally sensitive or high-impact goes to a human compliance professional, who approves it before the owner sees it. Every finding carries a verbatim quote from its source, so nothing is reported without evidence.

> This repository is a personal archive of the group's main branch, mirrored from the team's university GitHub Enterprise repository with the full commit history.

---

## ✨ Key Features

- **Five cooperating LLM agents**: a Compliance Manager plans the work and dispatches four specialists (contracts, website security and privacy, regulatory change, risk)
- **Evidence-backed findings**: every finding quotes its source word for word and links to the regulator page; quotes that are not in the source are rejected
- **Regulatory change monitoring**: real publications from the Fair Work Ombudsman, OAIC, ACCC, ASIC and WGEA, screened for relevance to each business and matched to its own internal policies
- **Contract review**: key clauses extracted from supplier contracts and checked for missing terms, vague wording, conflicting deadlines and unfair contract terms
- **Website scan**: HTTPS/TLS, trackers without consent, privacy-notice gaps and security headers, only on verified domains
- **Risk ranking**: severity × effort matrix with a recommended action for each risk
- **Human in the loop**: escalated cases wait in a review queue; the reviewer approves, rejects or asks for more information before release
- **Live activity stream**: each agent's steps appear in real time (Server-Sent Events)
- **Full LLM trace**: every prompt, input, output and latency is recorded for audit
- **PDF report** of the released case for the owner
- **Model-agnostic**: runs on the course's in-house Qwen model or any OpenAI-compatible API; an offline mock mode runs the whole system for tests and CI

## 🧱 Tech Stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic, asyncio, Server-Sent Events, httpx |
| LLM | OpenAI-compatible client (course `campus-qwen` / Qwen3 on vLLM, Gemini, OpenAI, Ollama), deterministic offline mock |
| Frontend | React 18, TypeScript, Vite |
| Documents & reports | .txt / .docx / .pdf uploads (pypdf), PDF reports (ReportLab) |
| Testing & DevOps | pytest (41 tests), GitHub Actions CI, Docker, Docker Compose |
| Design | UML (use case, class, sequence and state diagrams) mapped to code |

## 🗺️ Architecture

```
React UI ──► FastAPI REST API + SSE event stream
                    │
                    ▼
           Compliance Manager agent ── plans, verifies, escalates, controls release
             │        │        │        │
             ▼        ▼        ▼        ▼
         Contract  Cyber-    Policy    Risk
         Agent     security  Agent     Analysis
                   Agent       │       Agent
                     │         └──► Regulatory feed (FWO, OAIC, ACCC, ASIC, WGEA)
                     └──► Website observer (TLS, headers, trackers, privacy notice)
                    │
                    ▼
     LLMClient ──► course model / any OpenAI-compatible API / offline mock
                    │
                    ▼
     Human Compliance Professional ──► review queue ──► released case + PDF report
```

## 👤 My Role — Zihao (Hanser) Yan

- **Built the Policy Agent** (regulatory change monitor, [policy.py](backend/app/agents/policy.py)):
  - polls regulator publications and extracts each new or amended rule with its effective date and a verbatim quote
  - screens every change for relevance to the business (industry, state, size) and records why a change is discarded
  - finds the affected section of the owner's internal policies and issues a warning with a plain-language suggested update
  - tracks each change through its lifecycle (Detected → Assessing → Warning issued / Up to date / Discarded) and marks a source Unreachable, then Suspended, after repeated failures
- **Set up the Stage 2 codebase** the team built on: FastAPI backend, the shared agent base class, the LLM client with offline mock, the SSE event bus, the React frontend, Docker and GitHub Actions CI
- Wrote most of the commits on the main branch, plus the team guide, the architecture-to-code traceability and the contribution workflow
- Ran and recorded the **real-model evaluation** on the course model ([docs/evaluation.md](docs/evaluation.md)): per-agent expected findings, failed or rejected calls and latency, and the fixes each run led to

## 📸 Screenshots

Screenshots were taken in the offline mock mode (no model or API key needed), so the agent output is deterministic test output; on the course model the same screens show the model's own wording. The demo business is a made-up Sydney café.

截图来自离线模式（不需要模型和 API key），所以智能体的输出是固定的测试内容；接上课程模型后，同样的页面显示的是模型自己写的内容。演示用的是一家虚构的悉尼咖啡馆。

### 1. Dashboard: the five agents and recent cases / 首页：五个智能体和最近的案例
![Dashboard](images/01-dashboard.png)

### 2. New assessment: business, contracts and website / 发起评估：选择商家、合同和网站
![New assessment](images/02-new-assessment.png)

### 3. Case page: live agent activity and the reviewer briefing / 案例页：智能体实时动态和审核摘要
![Live agent activity](images/03-case-live-activity.png)

### 4. Ranked risks: severity × effort matrix / 风险排序：严重程度 × 修复难度矩阵
![Ranked risks](images/04-ranked-risks.png)

### 5. Findings with verbatim quotes and regulator links / 每条发现都附原文引用和监管机构链接
![Findings and sources](images/05-findings-and-sources.png)

### 6. LLM trace: every model call with latency / 模型调用记录：每次调用及耗时
![LLM trace](images/06-llm-trace.png)

### 7. Human review queue / 人工审核队列
![Human review queue](images/07-human-review-queue.png)

### 8. Approved and released, with the PDF report / 审核通过并发布，可下载 PDF 报告
![Case released](images/08-case-released.png)

### 9. Policy monitor (my agent): sources, detected changes and relevance screening / 政策监控（我负责的智能体）：信息源、检测到的变化和相关性筛选
![Policy monitor](images/09-policy-monitor.png)

## 🚀 Running Locally

**Offline mock (no key, no network)**

```bash
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt      # macOS/Linux: .venv/bin/pip
cd frontend && npm install && npm run build && cd ..
cd backend && LLM_PROVIDER=mock ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000. The header shows **Offline mock (tests only)**.

**With a real model**: copy `.env.example` to `.env`, set the `LLM_` lines for any OpenAI-compatible model (examples for the course model, Gemini, OpenAI and Ollama are in the file), then:

```bash
docker compose up --build
```

**Tests**

```bash
cd backend && ../.venv/Scripts/python -m pytest -q
```

## 📁 Repository Structure

```
backend/
  app/agents/      one file per agent + base.py (shared AIWorker and ports)
  app/models/      Pydantic data classes from the Stage 1 class diagrams
  app/llm/         LLMClient interface, OpenAI-compatible client, offline mock
  app/services/    store, event bus (SSE), regulatory feed, web observer, scheduler, reports
  app/main.py      REST API
  data/            sample businesses, documents, regulator publications, fixture websites
  scripts/         real-model evaluation
  tests/
frontend/          React + TypeScript + Vite
docs/              architecture and traceability, evaluation, technologies, agile process
images/            README screenshots
```

## 👥 Team

| Agent | Owner |
|---|---|
| Compliance Manager | Yusi Wang |
| Contract Agent | Xinyu Mao |
| Cybersecurity Agent | Alex Hanson |
| Policy Agent | Zihao (Hanser) Yan |
| Risk Analysis Agent | Sharon |

Built by a 5-person team for ELEC5620 at the University of Sydney. See [docs/architecture.md](docs/architecture.md) for how each Stage 1 model maps to code and [docs/evaluation.md](docs/evaluation.md) for the real-model runs.
