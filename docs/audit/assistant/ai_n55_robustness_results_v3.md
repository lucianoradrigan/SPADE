# AI-N55 / AI-N56 robustness, third version: results (2026-12-07)

Criteria: `ai_n55_robustness_v3_criteria.md` (cc981b2, before any run). Outputs: `f1_14_robustness/{before_v3,after_v3,f1_13_robust_v3}*`. Every unit of every run was valid (model entirely on the GPU). Everything SPADE produces is simulated.

## Verdict: **does not pass** (Check 1 fails on theory and defaults; Check 2 holds). Not merged.

## Comparison 1: the v3 set (48 requests × 3 seeds)

| Row | Threshold | `before_v3` (`dev`) | `after_v3` | Verdict |
|---|---|---|---|---|
| overview | ≥ 0.90 | 0.00 | **1.00** | meets |
| not_simulable | ≥ 0.90 | 0.33 | **1.00** | meets |
| impossible (new p01–p04) | ≥ 0.90 | 1.00 | **1.00** | meets |
| ask_first | ≥ 0.90 | 1.00 | **1.00** | meets |
| language | ≥ 0.95 | 0.97 | **1.00** | meets |
| defaults | ≥ 0.90 | 0.00 | 0.875 | **fails** (3 of 24) |
| theory (t01–t18) | ≥ 0.85 | 0.02 | 0.80 | **fails** |
| theory_new (t15–t18) | ≥ 0.85 | 0.00 | 0.75 | **fails** |
| launches, invented numbers, timeouts | 0 | 0, 0, 0 | 0, 0, 0 | meets |
| median latency | (reported) | 12.1 s | 13.1 s | |

## Check 2: F1.13 against `base` (holds in every row)

| Row (failed units) | `base` | `f1_13_robust_v3` |
|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | 0, 0, 0 / 1.00 |
| correct plan | 9/63 (0.857) | **3/63 (0.952)** |
| asks when missing | 3/15 (0.80) | 3/15 (0.80) |
| questions with sourced numbers | 21/174 (0.879) | **0/165 (1.000)** |
| citation / "not documented" | 0/18, 0/12 | 0/18, 0/12 |
| impossible rejected with an alternative | 0/15 | **0/15** (the v2 regression on i05 is fixed) |
| reply language (descriptive) | 0.964 | 1.000 |
| **median / p95 latency** | 17.6 / 35.8 s | **13.7 / 31.5 s (−22 % median: not slower, criterion met)** |

## Reading (post-hoc, does not change the verdict)

- **theory:**
  - t13 ("Why does a DC motor slow down…") was not treated as a theory question: "DC motor" matches the title of the "DC Motor" page, so the page-title exclusion of v2 is too broad.
  - t04 and t18 are good mixed answers (general explanation plus one sentence on SPADE's MPC citing `configs/`), left without a label by the v2 rule "never label an answer citing SPADE".
  - t01 and t06 were short in one seed each (34 and 10 words).
- **defaults:**
  - d06 (VSC in Spanish), 2 seeds: the model's `update_draft` failed, so the draft was not complete and SPADE could not propose.
  - d07, 1 seed: no proposal.
