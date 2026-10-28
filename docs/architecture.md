# Architecture and Stage 1 traceability

## Runtime view

```
Browser (React) ──REST──▶ FastAPI (main.py) ──▶ ComplianceManagerAgent
       ▲                                         │  ports (Figure G1a)
       └──── Server-Sent Events (AgentEvent) ────┤
                                                 ├─▶ PolicyAgent ──▶ RegulatoryFeed (captured regulator pages | live RSS/Atom)
                                                 ├─▶ ContractAgent ─▶ DocumentStore, PolicyMonitorPort (F3)
                                                 ├─▶ CybersecurityAgent ─▶ WebObserver (TLS + HTTP, non-intrusive)
                                                 └─▶ RiskAnalysisAgent
                     every agent ──▶ LLMClient (course model campus-qwen | any OpenAI-compatible | mock for tests), traced per case
Scheduler (asyncio task) ──runCycle()──▶ PolicyAgent  (daily, UC P01 trigger)
```

The Manager depends only on ports, so any class that realises a port can play that role (Figure G3).
Policy outcomes are collected first because the Contract Agent's optional F3 reads them through
`PolicyMonitorPort.get_applicable_rules(topic)`; Contract and Cyber then run in parallel.

## Requirement → code

| Stage 1 item | Where it is implemented |
|---|---|
| UC-01 steps 1–8, A1 (2a), 7a | `ComplianceManagerAgent.assess`, `_missing_information`, `_review_reasons`, `record_review` |
| Figure M3 AssessmentCase states | `CaseStatus` in `models/case.py` |
| A3 briefing (optional) | `ComplianceManagerAgent._briefing`, `briefing_enabled` flag |
| NFR M01 human oversight | release only when no review reason or after `approve` |
| NFR M02 transparency | `checked_scope`, `limitations` on every outcome; report footer |
| UC T01 / F1, statuses PRESENT/NOT_FOUND/UNCERTAIN | `ContractAgent.extract` |
| UC T02 / F2, rules C01–C03 | `ContractAgent._check`, `CHECKLIST` |
| F3 policy comparison (optional) | `ContractAgent._compare_with_policy` against the unfair contract terms rule |
| Figure T3 task states | `TaskStatus` in `models/contract.py` |
| NFR T01 traceability | `evidence.quote_in_source` rejects unsupported quotations |
| UC-03, S1–S2, checks W01–W03 | `CybersecurityAgent.scan`, `services/web_observer.py` |
| NFR S01 authorised scanning | `authorised_domains` check before any request |
| Figure S3 scan states, urgent alert | `ScanStatus`, `UrgentAlert` event |
| UC P01 / P1 monitoring, dedupe, Unreachable→Suspended | `PolicyAgent.run_cycle`, `_mark_unreachable` |
| P2 relevance screening | `relevance_reason` |
| UC P02 / P3 AFFECTED, NO_POLICY, UP_TO_DATE | `PolicyAgent.assess_impact`, `find_sections` |
| P4 suggestion when confidence ≥ t | `policy_suggestion_threshold`, `review_recommended` |
| Figure P3 change states | `ChangeStatus` in `models/policy.py` |
| UC-05 / R1–R2 scoring, ranking, equal priority | `RiskAnalysisAgent.assess` |
| R3 export (optional) | `GET /api/cases/{id}/report.pdf` (ReportLab) and the print view `/report`, released cases only |
| NFR R01 explainable ranking | `rationale`, `equal_priority_with` on `RankedRisk` |

## How the LLM is used (marking criterion 2)

| Capability | Where the model decides |
|---|---|
| Perception | Extracting clauses from contracts, rule changes from regulator bulletins, comparing privacy notices |
| Decision-making | Manager plan (which agents and why), impact classification, severity/ease scoring |
| Interaction | Briefing for the human reviewer, plain-language suggestions and remediation actions |

Each call is recorded (`LLMCall`) and shown in the case's **LLM trace** tab. Measured runs on the course
model and the changes they led to are in [evaluation.md](evaluation.md).

## Extending

- Swap the in-memory `Store` for SQLite/PostgreSQL by changing `services/store.py` only.
- `HttpRegulatoryFeed` already polls real RSS/Atom feeds for the sources listed in `REGULATORY_RSS`.
- Add a new specialist: subclass `AIWorker`, realise a port in `agents/base.py`, wire it in `agents/__init__.py`.
