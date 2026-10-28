# Team workflow

## Branches and pull requests

1. Pick a Jira issue, move it to **In Progress**.
2. Branch from `main`: `feature/SCRUM-<n>-short-name` (e.g. `feature/SCRUM-21-contract-f3`).
3. Put the Jira key in every commit message: `SCRUM-21 add policy comparison to contract review`.
4. Open a pull request; at least one teammate reviews it. CI (tests + frontend build + Docker build) must pass.
5. Merge, then move the issue to **Done**.

## Who owns what

Each member owns one agent file and its data class file. Change someone else's module through a
PR they review.

| Member | Agent | Files |
|---|---|---|
| Yusi Wang | Compliance Manager | `agents/manager.py`, `models/case.py` |
| XINYU MAO | Contract | `agents/contract.py`, `models/contract.py` |
| Alex | Cybersecurity | `agents/cyber.py`, `models/scan.py`, `services/web_observer.py` |
| ZIHAO YAN | Policy | `agents/policy.py`, `models/policy.py`, `services/regulatory_feed.py` |
| Sharon | Risk Analysis | `agents/risk.py`, `models/risk.py`, `services/report.py` |

Shared files (`models/common.py`, `agents/base.py`, `llm/`) change only after telling the group.

## Rules every agent follows

1. Return a result object even on failure (`Failed` + reason); never let an exception escape.
2. Validate every model answer: quotes must be in the source (`evidence.quote_in_source`), fields must parse.
3. Report absences with a checked scope; an empty result is never a compliance certificate.
4. Emit progress with `self.emit(case_id, stage, message)` so the demo shows what the agent is doing.
5. Keep the offline mock handler (`@mock_handler`) working, so the tests and CI run without a network.
   The demo itself runs on the course model.
6. After changing a prompt or how model output is read, run `scripts/real_llm_check.py` on the course
   model and add the run to `docs/evaluation.md`.
