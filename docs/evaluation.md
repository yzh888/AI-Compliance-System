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
pages (Fair Work Ombudsman, OAIC, ACCC, ASIC, WGEA). Run 11 (16:41, all four scenarios, 508.2 s)
repeated every scenario on this data.

| Scenario | Calls | Result |
|---|---|---|
| Policy cycle (café) | 10, 0 failed | Only 1 of the 8 publications produced a recorded change (APP 1 automated decisions → AFFECTED, with suggestion) |
| Café full assessment | 11, 0 failed | C01, C02, C03, W01, W02, W03 and the APP 1 warning found; **F3 missing**; escalated for human review |
| Clean contract | 5, 0 failed | No issues, released |
| Koala Threads (missing information) | 15, 0 failed | Asked for the privacy contact, then NO_POLICY warning and W01; escalated |

**Diagnosis.** Every call succeeded, but the cycle's limitations showed the changes being rejected
when they were recorded: real regulator pages rarely number their rules, so the model returned
`clause: null` and the strict model check discarded the whole change. Without the ACCC unfair
contract terms rule on record the Contract Agent had nothing to compare against, which is why F3 was
missing. The invented bulletins used in runs 1–10 always had clause numbers, so the problem only
appeared on real data.

**Changes after run 11.**
- Extracted changes are read field by field: a missing clause becomes `general`, a missing title is
  taken from the publication, topics and scope fields are normalised, an unreadable date is left
  empty. A change is only dropped when its quotation is not verbatim.
- The run 11 timings showed where the time went: 8 publications × 16.4 s read one after another
  (131 s), the three contract batches one after another (70 s), and the website scan waiting for the
  Policy cycle. Independent calls now run in parallel, at most `LLM_MAX_CONCURRENCY` (default 4) at a
  time so the shared course server is not flooded: publications, contract batches, C01–C03 checking
  together with F3, risk batches, and the website scan alongside the Policy cycle.
- A publication says the same thing to every business, so it is sent to the model once and the
  answer is shared by all businesses (the Koala Threads scenario repeated all 8 extraction calls).
- The start-up monitoring cycle runs the businesses in parallel in the background; the web app can be
  used straight away.

Tests added for each change (`tests/test_performance.py`): the concurrency cap, contract batches in
flight together, one extraction per publication for two businesses, and a clause-less change kept.

## Run 12: after the changes (17:01)

Same four scenarios, same real regulator data, same course model.

| Scenario | Run 11 | Run 12 |
|---|---|---|
| Policy cycle (café) | 10 calls; 1 change recorded | 20 calls, 0 failed, **90.5 s**; all 8 publications recorded: 6 warnings (right to disconnect, Payday Super, APP 1 automated decisions, gift cards, total price, unfair contract terms), 2 correctly discarded (Scams Prevention Framework: banks and telcos only; WGEA: 100+ employees) |
| Café full assessment | C01–C03, W01–W03, AFFECTED; **F3 missing** | 16 calls, 0 failed, **142.5 s**; C01, C02, C03, **F3**, W01, W02, W03, AFFECTED, NO_POLICY: every expected code; escalated for human review |
| Clean contract | released | 6 calls, 0 failed, 28.3 s; no issues, released |
| Koala Threads | 15 calls (8 of them repeated extractions) | 19 calls, 0 failed, 50.2 s; **0 extraction calls** (shared with the café); escalated |
| **All four scenarios** | **508.2 s**, 41 calls | **311.5 s (−39 %)**, 61 calls, 0 failed |

The second run did more work in less time: 8 recorded changes instead of 1, and 6 policy
warnings each with an assessment and a suggestion.

What the timings show:

- **Policy cycle.** In parallel, each extraction call took longer on the shared server (mean 34.2 s,
  up from 16.4 s), but the 8 calls overlapped. The whole cycle, including 12 assessment and
  suggestion calls, took 90.5 s; the 8 extractions alone took 131 s when run one after another.
- **Café assessment.** Contract extraction (3 calls of about 27 s), C01–C03 with F3, and the website
  scan now overlap. The case finishes in 142.5 s. In run 10 it took 278.7 s, including about 58 s of
  bulletin extraction that is now done by the start-up cycle; even without that, it is about 35 %
  faster, while running 4 risk batches for the larger set of findings.
- **Shared extraction.** The second business made no extraction calls.

**What this means for the demo.** After `docker compose up`, the start-up Policy cycle reads the
publications in the background, for about 1.5 minutes, while the dashboard is shown. A café
assessment then takes about 2.5 minutes on the course model, which leaves time inside the 12-minute
slot for the review, the PDF and the other demo steps.

## Limits of this evaluation

- One model and a handful of scenarios; model answers vary between runs, so the same scenario was
  repeated and failures were fixed at the cause rather than by retrying until a pass.
- A full café assessment takes about 4–5 minutes on the shared course model; the live activity
  stream shows progress while it runs.
- The checks confirm that the agents produce supported findings with verbatim evidence. They are not
  a legal review, which is why release requires a human compliance professional.
