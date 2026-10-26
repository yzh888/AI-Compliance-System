## Stage 2 framework: five agents end to end

Builds the prototype skeleton from the final Stage 1 report so each member can deepen their own agent.

**What's included**
- FastAPI backend with the Compliance Manager, Contract, Cybersecurity, Policy and Risk Analysis agents, following UC-01, UC T01/T02, UC-03, UC P01/P02 and UC-05 and their state machines
- Shared LLMClient: offline mock (default, for the demo), any OpenAI-compatible API, or local Ollama; every call is traced per case
- Evidence validation (quotes must appear in the source), human review and release, live progress over Server-Sent Events
- React + TypeScript UI: new assessment, live case view, human review queue, policy monitor, report export
- Demo data for two businesses, pytest suite (10 tests), Dockerfile, docker-compose, GitHub Actions CI

**Ownership:** see CONTRIBUTING.md. Each member owns one file under `backend/app/agents/`.

**How to try it:** follow README.md (Option B works without Docker), then the demo script.

**Not yet verified:** Docker image build; a run against a real LLM.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
