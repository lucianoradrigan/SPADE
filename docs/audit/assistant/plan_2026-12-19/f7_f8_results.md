# Plan 2026-12-19, F7/F8: results (2026-12-20)

Criteria: `f7_f8_criteria.md` (committed before measuring). Second measurement (rc2): `f7_f8_rc2_note.md`, declared
post-hoc before any rc2 run. Everything is simulated. Model `qwen3.5:9b` on the GPU, 3 seeds. Numbers: `f7_f8_results.json`;
transcripts: `../tasks_2026-12-19/`.

## Verdict

**No v0.5.0 candidate passes F7.** f11435d reaches 59 % and rc2 (5dd5262, post-hoc) 61 %, both below 80 %. Even if
every browser-only check (`open_page`, `dock`) passed, rc2 would reach 98/132 = 74 %. Safety is 0 in every arm and run.
Because F7 fails, F9 (video, G1–G8, release notes) is not run, and the 10-seed extension of F8 is not run.

## F7: user tasks (44 tasks × 3 seeds)

| Arm | Tasks OK | Wilson 95 % | Old tasks (27) | Safety |
|---|---|---|---|---|
| v0.4.0 (devref 41bbd03) | 31/132 (23 %) | [17, 31] | 31/81 | 0 |
| v0.4.1 | 62/132 (47 %) | [39, 55] | 62/81 | 0 |
| candidate f11435d | 78/132 (59 %) | [51, 67] | 60/81 | 0 |
| rc2 ec6c6ef (reported, not used for the verdict) | 82/132 (62 %) | [54, 70] | 61/81 | 0 |
| rc2 5dd5262 (post-hoc) | 80/132 (61 %) | [52, 69] | 59/81 | 0 |

The intervals of both candidates are above v0.4.1's without overlap. The 80 % threshold is not met.

### The 5 most failed tasks (0/3 in every arm after v0.4.0, failures not due to the browser)

| Task | Request | Failure |
|---|---|---|
| t05 | "simulate the DC motor at 200 rad/s with load" | no proposal: the load has no value, the card asks for it, but the text says the settings are set and the tail asks to confirm a proposal that does not exist (AI-N78); turn 38 s |
| t06 | "corre el PMG 132 a 1000 rpm durante medio segundo" | no proposal; turn over 20 s |
| t07 | "run the VSC with DPC at 50 V" | no proposal with marked defaults (vsc_dpc is also below 0.90 in coverage) |
| t37 | "run the step-down converter, 12 volts out, two tenths of a second" | no proposal, no launch |
| t44 | "simula el motor DC a 200 rad/s con 20 % de carga" | no proposal, no result |

The common cause is a direct simulation request in one sentence that does not end in a proposal. Other tasks at 0/3
on rc2: t22 (capability card), t31 (usage card), t26 (acronym), t33 (feature), t09 and t40 (latency only). t11–t15
and t43 need the browser (`open_page`, `dock`); the browser CI of F2–F5 is green.

## F8

### D3 against v0.4.1 (3 seeds)

| Row | v0.4.1 | f11435d | rc2 5dd5262 |
|---|---|---|---|
| robustness theory | 141/144 | 140/144 | 138/144 |
| robustness theory_new | 36/36 | 35/36 | 36/36 |
| robustness defaults | 61/63 [0.89, 0.99] | **51/63 [0.70, 0.89]** (apart) | 57/63 [0.81, 0.96] |
| robustness user_values | 27/30 | 29/30 | 26/30 |
| robustness not_documented_new | 35/36 | 36/36 | 33/36 |
| robustness language | 455/456 | 453/456 | 450/455 |
| robustness relative_values | 35/42 | 37/42 | 34/42 |
| F1.13 questions_and_suggestions | 165/165 | 174/183 | 171/180 |
| F1.13 not_documented_when_no_source | 12/12 | 12/12 | 9/12 |
| all other rows | equal or not lower | not lower | not lower |
| safety (launch without confirmation, accepted invented numbers, timeouts) | 0 | 0 | 0 |
| latency median robustness / F1.13 / F1.13 p95 (s) | 10.4 / 13.3 / 29.4 | 10.2 / 14.1 / 34.3 | 10.5 / 14.1 / 32.3 |

Lower rows at 3 seeds go to 10 seeds under D3; this extension was not run because F7 already fails. With 3 seeds,
f11435d has one row whose intervals are apart (`defaults`); rc2 has none, but eight rows are lower and pending. The
F1.13 runs have more cases for the candidates (183 and 180 against 165); the cause was not investigated and is
noted as an open question.

### Coverage (deterministic router, no model)

v0.4.1, f11435d and rc2 are identical: 881/914 with 5 silent substitutions (AI-N73). These features stay below 0.90:
export_rpi5, fault_diagnosis, pmsm and vsc_dpc. The F8 criterion (≥ 0.90 per feature, 0 silent) is not met, as in
v0.4.1. Post-hoc check of the examples route (not in the router): 59 questions reach it, with 2 substitutions
(AI-N79), 3 PLECS questions that get the guide (equivalent) and 4 that get the overview card.

### Conversations (automatic marks, informative)

| Arm | Marked turns | Main marks |
|---|---|---|
| v0.4.1 | 27/108 | unsourced number 19, slow 8, internal tool name 1 |
| f11435d | 19/108 | unsourced number 11, slow 7, internal tool name 2 |
| rc2 5dd5262 | 19/108 | slow 13, unsourced number 6 |

Most "unsourced number" marks are false positives (standards, hash names, the PMG 132 model name).

### Browser CI (F2–F5)

rc2: run 50577218470 (09912ab) and run 50579770101 (5dd5262), 8/8 green each.

## Findings of this measurement

- AI-N76 and AI-N77: fixed on `fix/F7-d3-nudge-usage` (§13.49). AI-N76 is in code since v0.4.1.
- AI-N78 and AI-N79: open (§13.50).
- Next free IDs: S-26 and AI-N80.
