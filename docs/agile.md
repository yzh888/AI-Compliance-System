# Agile process (marking criterion 3)

Jira: https://elec5620-group1.atlassian.net (project SCRUM, board "SCRUM board").
Everything below uses real dates. Work that happened before Jira was set up is recorded with the
date it happened and the date it was logged.

## Timeline

| When | What happened | Evidence |
|---|---|---|
| Aug – 17 Oct 2026 | Stage 1: requirements, feature/use-case/class/behaviour models; the group report went through several versions (latest v4_1, 17 Oct) | Stage 1 report |
| Before 26 Oct | First agent interface contract drafted for a three-agent design (Regulatory Monitoring, Document Review, Business), with the open question whether to keep Cybersecurity and Risk Analysis | `ai-compliance-system/docs/agent-contract.md` draft |
| Week of 19–23 Oct | Planning discussions: tech stack, task split, implementation approach, GitHub repo and Jira agreed. Coding blocked waiting for LLM API access | SCRUM-41, SCRUM-42 (logged 26 Oct) |
| 26 Oct (Mon) | Jira backlog and two sprints created. Sprint 1 started. Framework, all five agents, UI, Docker and CI built and merged in four PRs | Jira, PR #1–#4, CI runs #1–#4 |
| 26 – 28 Oct | Sprint 1 continues: each owner runs and tunes their agent on a real LLM | SCRUM-46 – SCRUM-50 |
| 29 Oct – 1 Nov | Sprint 2: integration polish, clean-download test, rehearsal, contribution statement, Canvas upload | Sprint 2 in Jira |

## Sprints

| Sprint | Dates | Goal (from Jira) |
|---|---|---|
| Sprint 1 – Core Agents | 26 – 28 Oct 2026 | Agree the tech stack and agent interface contract, set up the shared repo, and get each agent running standalone with the LLM on sample data |
| Sprint 2 – Integration & Demo | 29 Oct – 1 Nov 2026 | Connect all agents through the Coordinator, finish the dashboard, package one-command deployment and verify a clean install before the 1 Nov submission |

### Sprint 1 progress (as of 26 Oct)

- **Done:** shared contract and LLM client, Manager routing and aggregation, failure handling, Policy
  source/relevance/confidence output/scheduler, contract clause review, company profile, upload page,
  report view, live activity view, Cybersecurity scan, conflict detection, retry bug fix.
- **In review (DoD not fully met yet):** SCRUM-12 (each member runs it locally), SCRUM-15 (failing-test
  check), SCRUM-25 (real PDF sample), SCRUM-29 (two-profile priority test), SCRUM-33 (fresh-machine
  compose), SCRUM-35 (rehearsal).
- **To do:** prompt tuning on a real LLM, one task per owner (SCRUM-46 – SCRUM-50).

## Adapting to change and impediments

| When | Change or impediment | How the team adapted | Jira |
|---|---|---|---|
| 26 Oct | The interface draft and the first Jira epics used the earlier three-agent design; the final Stage 1 report has five agents | Epics renamed to the final module names (old names kept in brackets) and a Cybersecurity epic added; the data contract was rebuilt around the report's Figure G1b | SCRUM-6 – 9, SCRUM-40 |
| 19 – 26 Oct | Blocked waiting for LLM API access | Built an offline mock behind the shared LLMClient so every agent can be developed and demoed without the API; a real model is one environment variable away | SCRUM-42 |
| 26 Oct | GitHub Actions is not available on github.sydney.edu.au | CI runs on a private github.com mirror; the uni repo stays the main repo | SCRUM-15 |
| 26 Oct | Review against UC P02 found failed assessments were never retried | Fixed with a regression test | SCRUM-45 |
| 26 Oct | Review against the Definition of Done showed several stories were built but not fully verified | Kept them In Review with the remaining check written on each issue instead of closing them | SCRUM-12, 15, 25, 29, 33, 35 |

## Feedback loops

| When | Feedback from | What changed |
|---|---|---|
| 26 Oct | Self-review of the code against the Stage 1 use cases | Retry bug fixed (SCRUM-45); conflict detection added (SCRUM-44) |
| Sprint 1 review (28 Oct) | Team demo with a real LLM | *fill in after the review* |
| Sprint 2 review (1 Nov) | Rehearsal from a clean download | *fill in after the rehearsal* |

## Retrospectives

Hold these at the end of each sprint and write down what the group actually said.
Points worth discussing in Sprint 1:

- Planning happened a week before Jira was set up, so early decisions were only recorded afterwards.
- The API wait blocked coding for a week; the mock removed that dependency.
- Most of the framework landed in one day, so reviews were concentrated at the end.

### Sprint 1 (28 Oct)
- Went well:
- To improve:
- Action for Sprint 2:

### Sprint 2 (1 Nov)
- Went well:
- To improve:

## Definition of done

- Code merged through a reviewed PR with the Jira key in the title.
- `pytest` and `npm run build` pass in CI.
- The agent's flow still matches its Stage 1 use case and state machine (update `docs/architecture.md` if not).
- The offline mock path still works for the demo.
- The story's own DoD checks in Jira are met; otherwise it stays In Review with what's left written on it.
