# Stage 2 Group Contribution Statement — DRAFT for the group to confirm

**Not final.** Each member checks their own row, fills in their own work and student ID, and the
group agrees the percentages together before anything is submitted. The facts below come from the
git history and Jira as of 28 Oct 2026; add what happened after that.

Group Number: 1

## Contribution by assessment criterion

Percentages are left blank on purpose: the group decides them together. Each row must add up to 100%.

| Assessment criterion | Yusi Wang | XINYU MAO | Alex | ZIHAO YAN | Sharon | Row total |
|---|---|---|---|---|---|---|
| Student ID | 540992177 | | | 550163143 | | |
| 1. Implementation of Stage 1 Requirements and Design (7 marks) | | | | | | 100% |
| 2. Demonstrating AI Agent Capabilities (4 marks) | | | | | | 100% |
| 3. Agile Development Experience (4 marks) | | | | | | 100% |
| 4. Incorporation of Advanced Technologies (5 marks) | | | | | | 100% |

## Specific work completed by each student

**Yusi Wang** (Compliance Manager Agent)
- Stage 1 design of the Compliance Manager (AR M01, A1–A3, UC-01, Figures M1–M3), which the Stage 2 Manager implements.
- Took part in the planning discussions in the week of 19–23 Oct.
- Stage 2:
  - Deployed and tested the system locally using Docker, the university VPN and a personal course API key with campus-qwen.
  - Verified the Manager’s planning, reviewer briefing and human-review workflow.
  - Fixed F3 evidence attribution to preserve separate contract and regulatory sources, references and URLs.
  - Fixed stale plans and briefings remaining when a case is reassessed.
  - Added six regression tests; all 43 automated tests passed. Verified the F3 fix with campus-qwen.
  - Submitted the fixes through PR #10, which was reviewed and merged (SCRUM-58).

**XINYU MAO** (Contract Agent)
- Stage 1 design of the Contract Agent (AR T01–T02, F1–F3, UC T01–T02, Figures T1–T6), which the Stage 2 Contract Agent implements.
- Took part in the planning discussions in the week of 19–23 Oct.
- Stage 2: *[fill in, e.g. SCRUM-47]*

**Alex** (Cybersecurity Agent)
- Stage 1 design of the Cybersecurity Agent (AR S01, S1–S2, UC-03, Figures S1–S3), which the Stage 2 scanner implements.
- Took part in the planning discussions in the week of 19–23 Oct.
- Stage 2: *[fill in, e.g. SCRUM-48]*

**ZIHAO YAN** (Policy Agent)
- Stage 1 design of the Policy Agent (AR P01–P02, P1–P4, UC P01–P02, Figures P1–P5).
- Took part in the planning discussions in the week of 19–23 Oct; set up the Jira backlog and sprints and the GitHub repository.
- Stage 2, 26 Oct: built and merged the prototype framework (PR #1–#4): shared data models and LLM client
  with offline mock, all five agents following the Stage 1 use cases, FastAPI backend, React frontend,
  demo data, tests, Docker and CI (github.com mirror); team guide and Jira status updates.
- Stage 2, 28 Oct, Sprint 1 real-model work (SCRUM-23, 46–57, PR #6–#7):
  - Moved the demo from the offline mock to the course model (`campus-qwen`) after the Ed answers
    #93/#95, and wrote the evaluation harness (`scripts/real_llm_check.py`).
  - Ran and recorded 12 measured runs on the course model ([evaluation.md](evaluation.md)) and fixed
    each failure found: retry with back-off, the `/no_think` switch, re-ask on invalid JSON, request
    batching, tolerant reading of model output, change de-duplication.
  - Replaced the invented regulator bulletins with verbatim excerpts from the FWO, OAIC, ACCC, ASIC
    and WGEA pages (with URLs) and extended the café's documents to match; fixed the clause-less
    changes that real data exposed.
  - Parallel model calls and shared bulletin extraction: four scenarios from 508.2 s to 311.5 s
    (−39 %), every expected finding found on real data.
  - PDF report export (R3), HSTS/CSP website check, green/red model indicator, UI restyle.
  - 37 automated tests (LLM failure modes, malformed model output, API edge cases, PDF upload,
    parallel calls).
  - Documentation: README, evaluation, technologies, agile record with the Sprint 1 burn-down,
    team guide; Jira kept up to date; Docker deployment rehearsed on the course model.

**Sharon** (Risk Analysis Agent)
- Stage 1 design of the Risk Analysis Agent (AR R01, R1–R3, UC-05, Figures R1–R3), which the Stage 2 Risk Agent implements.
- Took part in the planning discussions in the week of 19–23 Oct.
- Stage 2: *[fill in, e.g. SCRUM-50]*
