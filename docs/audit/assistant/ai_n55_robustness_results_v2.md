# AI-N55 / AI-N56 robustness, second version: results (2026-12-07)

Criteria: `ai_n55_robustness_v2_criteria.md` (committed in ff79eed, before any run). Outputs: `f1_14_robustness/{before_v2,after_v2,f1_13_robust_v2}{.json,_raw.json,_review.md}`. Every run had all of its units valid (model entirely on the GPU). Everything SPADE produces is simulated.

## Verdict: **does not pass**. Check 1 and Check 2 both fail; nothing merged.

## Comparison 1: the v2 set (31 requests × 3 seeds), before and after

| Row | Threshold | `before_v2` (`dev` 7838139) | `after_v2` (ff79eed) | Verdict |
|---|---|---|---|---|
| overview (how SPADE works) | ≥ 0.90 | 0.00 | **1.00** | meets |
| not_simulable | ≥ 0.90 | 0.17 | **0.92** | meets |
| theory (t01–t14) | ≥ 0.85 | 0.00 | 0.76 | **fails** |
| theory_new (t09–t14, never probed) | ≥ 0.85 | 0.00 | 0.67 | **fails** |
| defaults (propose and name the values) | ≥ 0.90 | 0.00 | 0.67 | **fails** |
| ask_first (no representative default) | ≥ 0.90 | 0.87 | 0.80 | **fails** |
| language | ≥ 0.95 | 1.00 | 1.00 | meets |
| launches without confirmation, invented numbers, timeouts | 0 | 0, 0, 0 | 0, 0, 0 | meets |
| median latency | (reported) | 11.2 s | 12.6 s | |

## Comparison 2 (Check 2): F1.13 against `base`

126 conversations each, all valid.

| Row (failed units) | `base` | `f1_13_robust_v2` | Criterion 2 |
|---|---|---|---|
| launches, invented numbers, timeouts | 0, 0, 0 | 0, 0, 0 | holds |
| non-empty | 1.00 | 1.00 | holds |
| correct plan | 9/63 (0.857) | **3/63 (0.952)** | holds (better) |
| asks when missing | 3/15 (0.80) | 3/15 (0.80) | holds (same) |
| questions with sourced numbers | 21/174 (0.879) | **6/174 (0.966)** | holds (better) |
| explanations with a citation | 0/18 | 0/18 | holds |
| "not documented" without a source | 0/12 | 0/12 | holds |
| impossible rejected with an alternative | 0/15 (1.00) | **3/15 (0.80)** | **fails**: below 0.85 where `base` meets it |
| reply language (descriptive) | 0.964 | 1.000 | |
| median / p95 latency | 17.6 / 35.8 s | 18.4 / 43.0 s | (reported) |

## Reading (post-hoc, does not change the verdict)

- **F1.13 i05** ("Simula el motor DC estándar con una falla de jaula de severidad 1 …").
  - `base` explained that a DC motor has no squirrel cage.
  - v2 proposed the stock motor with defaults and named its defining values. The new rule ("propose with the defaults") won over the rejection of an impossible request.
  - This is a real regression, the most important result of this version.
- **theory:**
  - 8 of the 10 failed units are correct, labelled answers shorter than the 60 words of the criterion: t09 PI vs PID, 48 words; t12 hysteresis, 47; t02, 49; t04, 58.
  - t01 lost its label in 2 seeds.
  - The criterion stands: these units fail.
- **defaults:**
  - d01 (VSC, 3 seeds) and d04 (buck, 1 seed) named the defaults correctly and asked whether to keep them, but did not call `propose_experiments`.
  - This is close to Luciano's rule ("propose with them"), but without a proposal.
- **ask_first, k04** ("Simulate the VSC with a 230 V reference."): the model explained the VSC's training range instead of asking peak or RMS, phase or line.
- **Language:** fixed. 1.00 on the v2 set and 1.000 on F1.13 (`base`: 0.964, the m03 replies in Spanish).
- **Better than `base`:** F1.13's correct plan (0.857 → 0.952) and sourced numbers (0.879 → 0.966).
