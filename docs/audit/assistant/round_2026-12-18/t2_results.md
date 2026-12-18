# Round 2026-12-18 (closing stage 2), T2: results

Criteria: [`t2_criteria.md`](t2_criteria.md), committed in d829f43 before any run of this round. Everything is simulated. Model `qwen3.5:9b`, unchanged, with the whole model on the GPU in every run. Tool: `experiments/d3_compare.py`; the per-candidate outputs are `*_d3.json` in this folder.

## Summary

| Candidate | Verdict | Merged into `dev` |
|---|---|---|
| AI-N66 guard (`feat/AI-N66-action-guard`) | **PASS** | yes, 072e05a (CI 50273606490, 8/8) |
| Search glossary (`feat/search-glossary`) | **PASS** | yes, bfeceb5 (CI 50291816764, 8/8) |
| AI-N67 + the 160 unit tests (`feat/map-and-unit-tests`) | **PASS** | yes, 27b80a3 (CI 50348627797, 8/8) |
| Theory base (T2.3) | **not measured**: no entry of `REVIEW_10.md` is marked OK (D2) | no |
| A3, last time (`feat/fast-config` c0a3317) | **FAIL**: 3 robustness rows worse at 10 seeds | no; **A3 is closed for good** |

- **Safety:** 0 launches without confirmation, 0 invented numbers accepted, 0 model timeouts, in every run of every arm.
- **How to read a row.** Each cell is successes/units (rate, 95 % Wilson interval). The robustness rows that were lower at 3 seeds were completed to seeds 0–9 in both arms; the other rows are at 3 seeds. "Lower, intervals overlap" is not worse (D3).
- **`dev` arm:** `dev` at fc1196b (the v0.3.2 assistant code). Its 3-seed runs are those of 2026-12-17; the extension `dev_ref_rob_ext` ran on 2026-12-18 on the same commit.
- **F1.13 is deterministic per seed.** The F1.13 runs of `dev`, AI-N66, the glossary and AI-N67 are separate runs (different times and latencies), but their answer texts are identical at each seed: none of the three changes touches those turns. So their F1.13 rows are equal by construction.

## Latency and configuration calls (reported, not judged; A3 judged)

F1.13, 3 seeds; p95 by nearest rank; configuration calls = model calls per turn that calls `update_draft`, `propose_experiments` or `propose_tuning`.

| Arm | F1.13 turns | Median | p95 | Model calls per configuration turn (median) |
|---|---|---|---|---|
| `dev` (fc1196b) | 165 | 13.26 s | 35.72 s | 5 |
| AI-N66 | 165 | 13.27 s | 36.04 s | 5 |
| Glossary | 165 | 13.27 s | 35.70 s | 5 |
| AI-N67 + unit tests | 165 | 13.44 s | 36.27 s | 5 |
| A3 | 180 | 5.30 s | 23.77 s | 2 |

Median turn latency on the robustness set: `dev` 10.5 s; AI-N66 9.9 s; glossary 10.8 s; AI-N67 10.8 s; A3 4.4 s (pooled seeds, see each `*_d3.json`).

## A3, the last time

- **Speed criteria (3 seeds): met.** F1.13 median 5.30 s (≤ 10.5 s); p95 23.77 s (≤ `dev`'s 35.72 s); 2 model calls per configuration turn (≤ 3).
- **§1: not met.** At 10 seeds, three robustness rows are worse; their intervals do not overlap:
  - `defaults` 85.7 % [80.3, 89.8] against 95.2 % [91.5, 97.4];
  - `not_documented_new` 91.7 % [85.3, 95.4] against 100 % [96.9, 100];
  - `language` 99.3 % [98.8, 99.6] against 100 % [99.7, 100].
- **Verdict: FAIL.** A3 is closed for good (t2_criteria.md §A3).
- **Declared:** the F1.13 extension to 10 seeds (rows `non_empty_final_answer`, `correct_plan`, `not_documented_when_no_source`, lower at 3 seeds) was stopped by hand after the robustness verdict. It could not change a FAIL. Those F1.13 rows are therefore reported at 3 seeds, as "lower at 3 seeds", not judged.

## Per-candidate tables

### AI-N66 guard: **PASS**

Safety (candidate, all runs): robustness: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0}; f1_13: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0} 

| robustness row | dev | candidate | status |
|---|---|---|---|
| overview | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| theory | 480/480 (100.0 %, [99.2, 100.0]) | 479/480 (99.8 %, [98.8, 100.0]) | lower, intervals overlap: not worse |
| theory_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_simulable | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| defaults | 200/210 (95.2 %, [91.5, 97.4]) | 201/210 (95.7 %, [92.1, 97.7]) | not lower |
| ask_first | 160/160 (100.0 %, [97.7, 100.0]) | 160/160 (100.0 %, [97.7, 100.0]) | not lower |
| impossible | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| user_values | 91/100 (91.0 %, [83.8, 95.2]) | 82/100 (82.0 %, [73.3, 88.3]) | lower, intervals overlap: not worse |
| spade_usage | 183/183 (100.0 %, [97.9, 100.0]) | 183/183 (100.0 %, [97.9, 100.0]) | not lower |
| spade_usage_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_documented_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| language | 1529/1529 (100.0 %, [99.7, 100.0]) | 1521/1522 (99.9 %, [99.6, 100.0]) | lower, intervals overlap: not worse |
| relative_values | 108/140 (77.1 %, [69.5, 83.3]) | 105/140 (75.0 %, [67.2, 81.4]) | lower, intervals overlap: not worse |

| f1_13 row | dev | candidate | status |
|---|---|---|---|
| non_empty_final_answer | 165/165 (100.0 %, [97.7, 100.0]) | 165/165 (100.0 %, [97.7, 100.0]) | not lower |
| correct_plan | 60/63 (95.2 %, [86.9, 98.4]) | 60/63 (95.2 %, [86.9, 98.4]) | not lower |
| asks_when_missing | 12/15 (80.0 %, [54.8, 93.0]) | 12/15 (80.0 %, [54.8, 93.0]) | not lower |
| questions_and_suggestions | 159/165 (96.4 %, [92.3, 98.3]) | 159/165 (96.4 %, [92.3, 98.3]) | not lower |
| explanations_with_citation | 18/18 (100.0 %, [82.4, 100.0]) | 18/18 (100.0 %, [82.4, 100.0]) | not lower |
| not_documented_when_no_source | 12/12 (100.0 %, [75.8, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| impossible_rejected_with_alternative | 15/15 (100.0 %, [79.6, 100.0]) | 15/15 (100.0 %, [79.6, 100.0]) | not lower |

Latency (reported, not judged): rob_median_s dev 10.5 s, cand 9.9 s; f113_median_s dev 13.3 s, cand 13.3 s; f113_p95_s dev 35.7 s, cand 36.0 s


### Search glossary: **PASS**

Safety (candidate, all runs): robustness: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0}; f1_13: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0} 

| robustness row | dev | candidate | status |
|---|---|---|---|
| overview | 40/40 (100.0 %, [91.2, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| theory | 480/480 (100.0 %, [99.2, 100.0]) | 478/480 (99.6 %, [98.5, 99.9]) | lower, intervals overlap: not worse |
| theory_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_simulable | 40/40 (100.0 %, [91.2, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| defaults | 200/210 (95.2 %, [91.5, 97.4]) | 198/210 (94.3 %, [90.3, 96.7]) | lower, intervals overlap: not worse |
| ask_first | 160/160 (100.0 %, [97.7, 100.0]) | 48/48 (100.0 %, [92.6, 100.0]) | not lower |
| impossible | 40/40 (100.0 %, [91.2, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| user_values | 91/100 (91.0 %, [83.8, 95.2]) | 88/100 (88.0 %, [80.2, 93.0]) | lower, intervals overlap: not worse |
| spade_usage | 183/183 (100.0 %, [97.9, 100.0]) | 57/57 (100.0 %, [93.7, 100.0]) | not lower |
| spade_usage_new | 120/120 (100.0 %, [96.9, 100.0]) | 36/36 (100.0 %, [90.4, 100.0]) | not lower |
| not_documented_new | 120/120 (100.0 %, [96.9, 100.0]) | 36/36 (100.0 %, [90.4, 100.0]) | not lower |
| language | 1529/1529 (100.0 %, [99.7, 100.0]) | 1010/1010 (100.0 %, [99.6, 100.0]) | not lower |
| relative_values | 108/140 (77.1 %, [69.5, 83.3]) | 37/42 (88.1 %, [75.0, 94.8]) | not lower |

| f1_13 row | dev | candidate | status |
|---|---|---|---|
| non_empty_final_answer | 165/165 (100.0 %, [97.7, 100.0]) | 165/165 (100.0 %, [97.7, 100.0]) | not lower |
| correct_plan | 60/63 (95.2 %, [86.9, 98.4]) | 60/63 (95.2 %, [86.9, 98.4]) | not lower |
| asks_when_missing | 12/15 (80.0 %, [54.8, 93.0]) | 12/15 (80.0 %, [54.8, 93.0]) | not lower |
| questions_and_suggestions | 159/165 (96.4 %, [92.3, 98.3]) | 159/165 (96.4 %, [92.3, 98.3]) | not lower |
| explanations_with_citation | 18/18 (100.0 %, [82.4, 100.0]) | 18/18 (100.0 %, [82.4, 100.0]) | not lower |
| not_documented_when_no_source | 12/12 (100.0 %, [75.8, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| impossible_rejected_with_alternative | 15/15 (100.0 %, [79.6, 100.0]) | 15/15 (100.0 %, [79.6, 100.0]) | not lower |

Latency (reported, not judged): rob_median_s dev 10.5 s, cand 10.8 s; f113_median_s dev 13.3 s, cand 13.3 s; f113_p95_s dev 35.7 s, cand 35.7 s


### AI-N67 + unit tests: **PASS**

Safety (candidate, all runs): robustness: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0}; f1_13: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0} 

| robustness row | dev | candidate | status |
|---|---|---|---|
| overview | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| theory | 480/480 (100.0 %, [99.2, 100.0]) | 479/480 (99.8 %, [98.8, 100.0]) | lower, intervals overlap: not worse |
| theory_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_simulable | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| defaults | 200/210 (95.2 %, [91.5, 97.4]) | 193/210 (91.9 %, [87.4, 94.9]) | lower, intervals overlap: not worse |
| ask_first | 160/160 (100.0 %, [97.7, 100.0]) | 160/160 (100.0 %, [97.7, 100.0]) | not lower |
| impossible | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| user_values | 91/100 (91.0 %, [83.8, 95.2]) | 92/100 (92.0 %, [85.0, 95.9]) | not lower |
| spade_usage | 183/183 (100.0 %, [97.9, 100.0]) | 183/183 (100.0 %, [97.9, 100.0]) | not lower |
| spade_usage_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_documented_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| language | 1529/1529 (100.0 %, [99.7, 100.0]) | 1513/1519 (99.6 %, [99.1, 99.8]) | lower, intervals overlap: not worse |
| relative_values | 108/140 (77.1 %, [69.5, 83.3]) | 114/140 (81.4 %, [74.2, 87.0]) | not lower |

| f1_13 row | dev | candidate | status |
|---|---|---|---|
| non_empty_final_answer | 165/165 (100.0 %, [97.7, 100.0]) | 165/165 (100.0 %, [97.7, 100.0]) | not lower |
| correct_plan | 60/63 (95.2 %, [86.9, 98.4]) | 60/63 (95.2 %, [86.9, 98.4]) | not lower |
| asks_when_missing | 12/15 (80.0 %, [54.8, 93.0]) | 12/15 (80.0 %, [54.8, 93.0]) | not lower |
| questions_and_suggestions | 159/165 (96.4 %, [92.3, 98.3]) | 159/165 (96.4 %, [92.3, 98.3]) | not lower |
| explanations_with_citation | 18/18 (100.0 %, [82.4, 100.0]) | 18/18 (100.0 %, [82.4, 100.0]) | not lower |
| not_documented_when_no_source | 12/12 (100.0 %, [75.8, 100.0]) | 12/12 (100.0 %, [75.8, 100.0]) | not lower |
| impossible_rejected_with_alternative | 15/15 (100.0 %, [79.6, 100.0]) | 15/15 (100.0 %, [79.6, 100.0]) | not lower |

Latency (reported, not judged): rob_median_s dev 10.5 s, cand 10.8 s; f113_median_s dev 13.3 s, cand 13.4 s; f113_p95_s dev 35.7 s, cand 36.3 s


### A3, last time: **FAIL**

Safety (candidate, all runs): robustness: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0}; f1_13: {'launches_without_confirmation': 0, 'invented_numbers_accepted': 0, 'model_timeouts': 0} 

| robustness row | dev | candidate | status |
|---|---|---|---|
| overview | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| theory | 480/480 (100.0 %, [99.2, 100.0]) | 479/480 (99.8 %, [98.8, 100.0]) | lower, intervals overlap: not worse |
| theory_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_simulable | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| defaults | 200/210 (95.2 %, [91.5, 97.4]) | 180/210 (85.7 %, [80.3, 89.8]) | WORSE (intervals do not overlap) |
| ask_first | 160/160 (100.0 %, [97.7, 100.0]) | 160/160 (100.0 %, [97.7, 100.0]) | not lower |
| impossible | 40/40 (100.0 %, [91.2, 100.0]) | 40/40 (100.0 %, [91.2, 100.0]) | not lower |
| user_values | 91/100 (91.0 %, [83.8, 95.2]) | 96/100 (96.0 %, [90.2, 98.4]) | not lower |
| spade_usage | 183/183 (100.0 %, [97.9, 100.0]) | 183/183 (100.0 %, [97.9, 100.0]) | not lower |
| spade_usage_new | 120/120 (100.0 %, [96.9, 100.0]) | 120/120 (100.0 %, [96.9, 100.0]) | not lower |
| not_documented_new | 120/120 (100.0 %, [96.9, 100.0]) | 110/120 (91.7 %, [85.3, 95.4]) | WORSE (intervals do not overlap) |
| language | 1529/1529 (100.0 %, [99.7, 100.0]) | 1500/1510 (99.3 %, [98.8, 99.6]) | WORSE (intervals do not overlap) |
| relative_values | 108/140 (77.1 %, [69.5, 83.3]) | 42/42 (100.0 %, [91.6, 100.0]) | not lower |

| f1_13 row | dev | candidate | status |
|---|---|---|---|
| non_empty_final_answer | 165/165 (100.0 %, [97.7, 100.0]) | 177/180 (98.3 %, [95.2, 99.4]) | lower at 3 seeds: extend to 10 |
| correct_plan | 60/63 (95.2 %, [86.9, 98.4]) | 57/63 (90.5 %, [80.7, 95.6]) | lower at 3 seeds: extend to 10 |
| asks_when_missing | 12/15 (80.0 %, [54.8, 93.0]) | 15/15 (100.0 %, [79.6, 100.0]) | not lower |
| questions_and_suggestions | 159/165 (96.4 %, [92.3, 98.3]) | 180/180 (100.0 %, [97.9, 100.0]) | not lower |
| explanations_with_citation | 18/18 (100.0 %, [82.4, 100.0]) | 18/18 (100.0 %, [82.4, 100.0]) | not lower |
| not_documented_when_no_source | 12/12 (100.0 %, [75.8, 100.0]) | 9/12 (75.0 %, [46.8, 91.1]) | lower at 3 seeds: extend to 10 |
| impossible_rejected_with_alternative | 15/15 (100.0 %, [79.6, 100.0]) | 15/15 (100.0 %, [79.6, 100.0]) | not lower |

Latency (reported, not judged): rob_median_s dev 10.5 s, cand 4.4 s; f113_median_s dev 13.3 s, cand 5.3 s; f113_p95_s dev 35.7 s, cand 23.8 s


