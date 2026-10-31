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
| 28 Oct | Sprint 1 continues: every agent run end to end on the course model; ten measured runs, each followed by a fix; course feedback (Ed #93, #95, read on 28 Oct) moved the demo from the mock to the course model and from invented to real regulator data | SCRUM-46 – 56, [evaluation.md](evaluation.md) |
| 28 Oct (evening) | Sprint 1 review: Docker rehearsal on the course model, then fixes from what it showed | SCRUM-57, PR #6 – #7 |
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

### Sprint 1 result (28 Oct)

![Sprint 1 burn-down](agile/sprint1-burndown.png)

The chart is drawn from the created and resolved timestamps of the 39 Sprint 1 issues in Jira
(epics excluded). Two things it shows honestly: work was closed in two batches (the framework PRs on
26 Oct and the real-model work on 28 Oct) rather than steadily, and the scope rose by six issues on
28 Oct when the real-model runs uncovered new work. At the Sprint 1 review SCRUM-25 (a PDF test was
added), SCRUM-33 (built from scratch and run on the course model) and SCRUM-36 were closed. Four
issues move to Sprint 2 because their remaining Definition-of-Done check needs the whole group:
SCRUM-12 (every member runs it), SCRUM-15 (a failing test turns CI red), SCRUM-29 (two-profile
priority check) and SCRUM-35 (each member presents their part).

## Adapting to change and impediments

| When | Change or impediment | How the team adapted | Jira |
|---|---|---|---|
| 26 Oct | The interface draft and the first Jira epics used the earlier three-agent design; the final Stage 1 report has five agents | Epics renamed to the final module names (old names kept in brackets) and a Cybersecurity epic added; the data contract was rebuilt around the report's Figure G1b | SCRUM-6 – 9, SCRUM-40 |
| 19 – 26 Oct | Blocked waiting for LLM API access | Built an offline mock behind the shared LLMClient so every agent can be developed and demoed without the API; a real model is one environment variable away | SCRUM-42 |
| 26 Oct | GitHub Actions is not available on github.sydney.edu.au | CI runs on a private github.com mirror; the uni repo stays the main repo | SCRUM-15 |
| 26 Oct | Review against UC P02 found failed assessments were never retried | Fixed with a regression test | SCRUM-45 |
| 26 Oct | Review against the Definition of Done showed several stories were built but not fully verified | Kept them In Review with the remaining check written on each issue instead of closing them | SCRUM-12, 15, 25, 29, 33, 35 |
| 26–28 Oct | Course staff answers on Ed (posted 26 Oct, read by the team 28 Oct): #93 a mock or fake data in the demo loses marks; #95 use the in-house model | Demo switched to the course model; the mock is kept for tests and CI only | SCRUM-51 |
| 28 Oct | First runs on the course model failed in new ways (proxy timeouts, reasoning output, loosely formatted fields) | One change per run, measured each time; the failure modes became regression tests | SCRUM-52 – 55 |
| 28 Oct | The demo's regulator bulletins were invented | Replaced with verbatim excerpts from official regulator pages, each with its URL | SCRUM-23 |

## Feedback loops

| When | Feedback from | What changed |
|---|---|---|
| 26 Oct | Self-review of the code against the Stage 1 use cases | Retry bug fixed (SCRUM-45); conflict detection added (SCRUM-44) |
| 28 Oct | Course staff answers on Ed (#93, #95) | Demo on the course model; real regulator data (SCRUM-51, SCRUM-23) |
| 28 Oct | Ten measured runs on the course model ([evaluation.md](evaluation.md)) | Batching, reasoning switch, tolerant reading of model output, de-duplication; from no complete café run to 28 of 28 calls succeeding (SCRUM-52 – 54) |
| Sprint 1 review (28 Oct) | Docker rehearsal of the real-model demo | A full run took about 4.5 min → parallel model calls (−39 %, run 12); real data left F3 empty → clause-less changes kept; "0 new change(s)" read as if the Policy Agent found nothing → clearer cycle message; a stale `.env` ran the mock without anyone noticing → green/red model indicator in the header (SCRUM-57, PR #6 – #7) |
| Sprint 2 review (1 Nov) | Clean-download deployment and end-to-end test recorded Done; Jira still shows business-priority and demo-rehearsal stories In Review at sprint close | The core integration, real-model evaluation, Docker packaging and clean-install check were delivered. The Jira snapshot does not record a final group rehearsal outcome or board/burndown screenshots, so those are not claimed here | SCRUM-29, SCRUM-34, SCRUM-35 |

## Retrospectives

### Sprint 1 (28 Oct)

**Went well**
- The shared framework landed on day one (26 Oct), so every agent could be run end to end from the
  start, and the offline mock removed the week-long wait for API access.
- Measuring every real-model run and changing one thing at a time turned each failure into a fix
  and a regression test: no complete café run in runs 2–9, all expected findings in run 12.
- Switching to real regulator data early exposed a bug the invented data had hidden (rules without
  clause numbers), with three days left to fix it.

**To improve**
- Planning happened a week before Jira was set up, so early decisions were only recorded afterwards.
- Most of the implementation was done by one member in two large batches (26 and 28 Oct); reviews
  were concentrated at the end and the other owners had little time with their own agent's code.
- The course answers on Ed (#93, #95) were posted on 26 Oct but only read on 28 Oct.
- The first Docker rehearsal ran in the development folder with an old `.env` and silently used the
  mock; it was only noticed because the Policy cycle finished too fast.

**Actions for Sprint 2**
- Every member clones the repository, runs it on the course model and checks their own agent's
  part; changes go through a PR (SCRUM-12).
- Rehearse from the exact Canvas zip on a member's machine that has never run the project (SCRUM-34).
- Each member presents their own agent in the demo and knows the course-model fallback (SCRUM-35).
- Check Ed daily until the demo.

### Sprint 2 (1 Nov)

**Sprint outcome**
- The integration and demo sprint delivered the Coordinator-connected agents, dashboard, one-command Docker deployment, real course-model runs, prompt and output fixes, edge-case coverage, and evaluation evidence (SCRUM-22 – 24, SCRUM-30 – 34, SCRUM-44, SCRUM-46 – 57).
- The clean-download submission test (SCRUM-34) is recorded Done. Jira still records SCRUM-29 (business-impact prioritisation) and SCRUM-35 (full demo rehearsal and each member's presentation) as In Review, and SCRUM-38 (contribution statement) as To Do. The sprint therefore finished with important review and submission checks still open in Jira.

**Went well**
- Testing the actual course model exposed failures that the offline mock could not show: proxy timeouts, loosely worded fields and duplicate findings. The team measured runs, fixed these issues and kept the failure modes as regression tests (SCRUM-52 – 55; [evaluation.md](evaluation.md)).
- Real regulator excerpts and the clean-contract sample made the demo evidence more credible. The Docker workflow and clean-download check addressed the risk that a development-only setup would fail on the submission package (SCRUM-23, SCRUM-33 – 34).
- Parallel model calls reduced the measured run time by 39%, while the real-data and model-indicator fixes made the demo clearer and safer to operate (SCRUM-57, PR #6 – #7).

**To improve**
- The first sprint concentrated implementation and review into two large batches. Sprint 2 added real-model debugging and submission work on a short deadline, leaving less room for the shared rehearsal and the outstanding Jira checks.
- The clean-download test is recorded complete, but the Jira record does not capture the exact machine, command output or any rehearsal findings.

**Lessons carried forward from both sprints**
- Agree the interface and acceptance checks before parallel implementation; keep work in small reviewed PRs so integration problems surface earlier.
- Use mocks for reliable CI, but validate prompts and demo behavior on the required real model with measured runs.
- Rehearse from the exact handoff package on a clean machine early enough to fix issues, and record evidence as part of the task rather than after the deadline.

## Definition of done

- Code merged through a reviewed PR with the Jira key in the title.
- `pytest` and `npm run build` pass in CI.
- The agent's flow still matches its Stage 1 use case and state machine (update `docs/architecture.md` if not).
- The offline mock path still works for the tests and CI.
- A change to a prompt or to how model output is read is checked on the course model with
  `scripts/real_llm_check.py`, and the run is added to `docs/evaluation.md`.
- The story's own DoD checks in Jira are met; otherwise it stays In Review with what's left written on it.
