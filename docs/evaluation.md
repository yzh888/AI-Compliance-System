# Real-model evaluation (marking criteria 2 and 4)

The agents were developed against an offline mock, then run end to end on the course model.
Each run was measured with `backend/scripts/real_llm_check.py`; what each run showed decided the next
change. This page records those runs, the changes and their measured effect.

## Set-up

| Item | Value |
|---|---|
| Model | `campus-qwen` = Qwen3.8-27B (FP8) served by vLLM behind the ELEC5620 OpenAI-compatible proxy |
| Client | `app/llm/openai_compat.py`: JSON mode, `/no_think`, `max_tokens` 4096, timeout 120 s, retry with back-off on 429/5xx, one re-ask on invalid JSON |
| Main scenario | Harbour Bean Café: Manager plan → Policy cycle → Contract review of the Bondi Roasters agreement and Cybersecurity scan of `demo://harbourbean` in parallel → Risk ranking → Manager briefing |
| Expected result | The finding codes the Stage 1 use cases call for: C01, C02, C03, F3 (contract), W01–W03 (website), AFFECTED / NO_POLICY warnings (policy), a ranked risk list, escalation to human review |
| Evidence | Every run is archived in [`docs/evaluation/runs/`](evaluation/runs/); every individual call is also visible in the case's **LLM trace** tab |

## Runs and the changes they led to (28 Oct 2026)

| # | Time | What was run | Result | Diagnosis → change |
|---|---|---|---|---|
| 1 | 03:07 | Gemini 2.5 Flash (backup provider) | 28 of 28 calls failed: HTTP 404 | Model withdrawn for new keys → model name made configurable per provider; course model adopted as the main model (course Ed #93, #95) |
| 2 | 03:23 | Course model, default settings | First 24 calls OK, then 502 Bad Gateway; script stopped after 5 min | Qwen3 "thinks" before answering; long answers passed the proxy's gateway timeout → reasoning switch, 15-min wait per case, partial results saved |
| 3 | 03:31 | Reasoning switch as a request field | 28 of 28 calls rejected (HTTP 422) in 2.4 s | The proxy forbids extra request fields → Qwen3's in-message `/no_think` switch instead |
| 4 | 03:32 | `/no_think`, all four scenarios | 491.8 s; Policy 14/14, clean contract 4/4 and Koala Threads 15/15 calls OK; café: `contract.extract` 502 after 133 s; one policy warning duplicated | Duplicate came from the model wording the same clause differently ("Clause 29.2" vs "29.2") → clause/version normalisation, already-extracted bulletins skipped |
| 5 | 03:44 | Café only | 19/20 calls OK; `contract.extract` returned no JSON (22 s) | → client re-asks once on invalid JSON; output cap raised to 4096 tokens |
| 6 | 03:51 | Café only | 19/20; `contract.extract` 502 after 133 s again | One reply for six clause types is too long for the proxy → extraction in three calls of two clause types |
| 7 | 04:00 | Café only | 23/23 calls OK; contract review rejected by validation: `confidence: "high"` | → confidence words and percentages mapped to 0–1 (`to_confidence`) for Contract, Cybersecurity and Policy |
| 8 | 04:15 | Café only | 23/23 calls OK; validation rejected `related_clauses: "2. TERM"` | → field-by-field reading of model output; an unusable item is skipped and recorded as a limitation, a non-verbatim quote is never shown |
| 9 | 15:03 | Café only | 21/22 OK; contract **completed** (C01, C02, C03, F3); `risk.score` 502 after 133 s | Same cause as run 6 → risk scoring and actions in batches of four findings |
| 10 | 15:24 | Café only | **28/28 calls OK in 278.7 s**; Policy, Contract, Cybersecurity and Risk all completed; case escalated for human review as designed | — |

## Final run (run 10): latency per task

| Task | Calls | Mean latency |
|---|---|---|
| `manager.plan` | 1 | 4.9 s |
| `policy.extract_changes` | 6 | 9.6 s |
| `policy.impact` | 4 | 4.7 s |
| `policy.suggest` | 4 | 2.5 s |
| `cyber.privacy_compare` | 1 | 14.4 s |
| `contract.extract` | 3 | 24.2 s |
| `contract.check` | 1 | 22.6 s |
| `contract.policy_compare` | 1 | 19.8 s |
| `risk.score` | 3 | 9.6 s |
| `risk.actions` | 3 | 9.7 s |
| `manager.briefing` | 1 | 14.1 s |

Found by the model, matching the expected codes: C01 (no termination clause), C02 ("promptly"),
C03 (30 vs 60 days for the same invoice), F3, W01 (missing CSP header), W02, W03, plus AFFECTED and
NO_POLICY policy warnings.

## Measured effect of the changes

| Change | Before | After |
|---|---|---|
| Contract extraction in three short calls | 1 call, 133 s, then 502 (runs 4 and 6) | 3 calls, about 24 s each, 0 failures (runs 7–10) |
| Risk scoring in batches of four | 1 call, 133 s, 502 (run 9) | 3 calls, 9.6 s each, 0 failures (run 10) |
| Tolerant reading of model output | Contract review failed on one loosely worded field (runs 7, 8) | Completed with the expected issues (runs 9, 10) |
| Skipping already-extracted bulletins | 6 extraction calls (≈ 58 s) repeated in every case | 0 repeated calls after the first cycle of a business |
| Clause normalisation | Same rule change stored and warned twice (run 4) | One change per rule |
| Complete café assessment on the course model | none of runs 2–9 | run 10 |

## Real regulator data (run 11)

After run 10 the invented demo bulletins were replaced with verbatim excerpts from official regulator
pages (Fair Work Ombudsman, OAIC, ACCC, ASIC, WGEA). Run 11 repeats all scenarios on this data.

*Results are added from `docs/evaluation/runs/` after the run.*

## Limits of this evaluation

- One model and a handful of scenarios; model answers vary between runs, so the same scenario was
  repeated and failures were fixed at the cause rather than by retrying until a pass.
- A full café assessment takes about 4–5 minutes on the shared course model; the live activity
  stream shows progress while it runs.
- The checks confirm that the agents produce supported findings with verbatim evidence. They are not
  a legal review, which is why release requires a human compliance professional.
