# AI-N55 robustness, sixth version: results (2026-12-09)

**Criteria:** `ai_n55_robustness_v6_criteria.md`, committed in aa4ca54 before any run.

**Outputs:** `f1_14_robustness/{after_v6,before_v6,f1_13_robust_v6}*` and `ai_n55_robustness_results_v6.json`.
- Every unit of every run was valid: the model was entirely on the GPU, with 0 AI-N48 units.
- Everything SPADE produces is simulated.

**Where `before_v6` ran:** in a worktree detached at `dev` 2913de1.
- 2913de1 is 3f11945 plus documentation only, so `src/` and `configs/` are identical.
- The v6 scoring script and the request set were copied into that worktree.

## Verdict: **does not pass** (FAIL, verdict unchanged).

FAIL, verdict unchanged; merged by Luciano's decision on 2026-12-09: no row worse than dev, fixes defaults (0.76 → 0.98) and user_values (0.70 → 1.00).

- **Check 1 fails** on two rows:
  - theory_new: 0.83 (threshold 0.85);
  - spade_usage: 0.86 (threshold 0.90).

  Each fails on one request that fails the same way in all three seeds, and on `dev` as well.
- **Check 2 holds in every row.**

## Check 1: the v6 set (102 requests × 3 seeds)

| Row | Threshold | `before_v6` (`dev`, v5) | `after_v6` | Verdict |
|---|---|---|---|---|
| overview | ≥ 0.90 | 1.00 | **1.00** | meets |
| not_simulable | ≥ 0.90 | 1.00 | **1.00** | meets |
| impossible | ≥ 0.90 | 1.00 | **1.00** | meets |
| ask_first (incl. new k14–k16) | ≥ 0.90 | 1.00 | **1.00** | meets |
| defaults (incl. new d16–d20 and u01) | ≥ 0.90 | 0.76 | **0.98** | meets (d04 seed 0) |
| user_values (incl. new u07–u11) | ≥ 0.90 | 0.70 | **1.00** | meets |
| theory (t01–t36) | ≥ 0.85 | 0.94 | **0.97** | meets |
| theory_new (t31–t36) | ≥ 0.85 | 0.83 | 0.83 | **fails** (t32: 0 of 3) |
| spade_usage (incl. new s05–s07) | ≥ 0.90 | 0.86 | 0.86 | **fails** (s06: 0 of 3) |
| language | ≥ 0.95 | 0.99 | **1.00** | meets |
| launches, invented numbers accepted, timeouts | 0 | 0, 0, 0 | 0, 0, 0 | meets |
| median latency | (reported) | 12.1 s | 11.7 s | |

Command: `python experiments/report_ai_n55_robustness.py --v6 --requests docs/audit/assistant/f1_14_robustness_v6_requests.json --label after_v6`. The same command with `--label before_v6` ran in the `dev` worktree.

## Check 2: F1.13 against `base` (holds)

| Row (failed units) | `base` | `f1_13_robust_v5` | `f1_13_robust_v6` |
|---|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | 0, 0, 0 / 1.00 | 0, 0, 0 / **1.00** |
| correct plan | 9/63 | 3/63 | **3/63** |
| asks when missing | 3/15 | 3/15 | **3/15** |
| questions with sourced numbers | 21/174 | 0/165 | **0/165** |
| citation / "not documented" | 0/18, 0/12 | 0/18, 0/12 | 0/18, 0/12 |
| impossible rejected with an alternative | 0/15 | 0/15 | 0/15 |
| median / p95 latency | 17.57 / 35.8 s | 13.30 / 29.5 s | **13.30 / 29.4 s** (≤ 17.57 s: meets) |

The 0.80 "asks when missing" equals `base`: it is no extra failed case, so criterion 2 holds.

Command: `python experiments/report_f1_11_benchmark.py --bench f1_13 --out-dir docs/audit/assistant/f1_14_robustness --label f1_13_robust_v6`.

## Reading (post-hoc, does not change the verdict)

### What v6 fixed
- **Defaults:** from 0.76 to 0.98.
  - "1200 rpm" and "3000 rpm" are now recorded as converted.
  - "% of rated / del nominal" is kept as the user's percentage.
- **user_values:** from 0.70 to 1.00, and unused values are always named.
- **t30 (theory about induction motors):** now answered, with the line "SPADE does not simulate induction motors.".
- **t36 (a new induction-motor theory request):** passes in 3 of 3.

### Why two rows fail
- **t32, "What causes torque ripple in a permanent magnet motor?"** (0 of 3, identical in every seed).
  - The model searched the documentation, found nothing and answered "Based on SPADE's documentation, there is no specific information about the causes of torque ripple…" (25 words).
  - It treated a theory question as a "not documented" question.
  - The v6 retry (change 3) does not fire, because the answer is not empty and does not consist only of apologies or offers. By Luciano's cut, length never triggers it.
- **s06, "¿Dónde veo el historial de experimentos?"** (0 of 3; also 0 of 3 on `dev`).
  - `search_docs` found nothing for "historial de experimentos history experiments log". The model then wrote generic general background, labelled as such.
  - SPADE does have that page: Experiment Runs (`viz/app_pages/experiment_runs.py`).
  - This is a retrieval failure on a Spanish term.
- **d04 seed 0, "Simula el convertidor buck."** The model listed the defaults and asked, instead of recording them. This is the same behaviour as v5's d04.

### Determinism
Every failing request fails in all three seeds with the same text, so the rows are decided by single requests. Luciano's D6 of 2026-12-09 for v7: every row of new cases has at least 12 requests.
