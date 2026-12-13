# AI-N55 robustness, seventh version: results (2026-12-10, written 2026-12-13)

**Criteria:** `ai_n55_robustness_v7_criteria.md` (95981f9), with the additions of 2026-12-10 (52ba6e8), committed before any run.

**Runs**
- `after_v7`: the branch.
- `f1_13_robust_v7`: F1.13 of the branch.
- `before_v7`: `dev` 794f9c9, the same assistant code as 3254d9b (v6).
- Every unit was valid (0 AI-N48 units), and the registered instrument was used, as D3 of 2026-12-10 requires.

Everything SPADE produces is simulated.

## Verdict: **does not pass**. Not merged (Luciano's D1 of 2026-12-10).

**Check 1 fails** on these rows:
- spade_usage: 0.63;
- spade_usage_new: 0.50;
- impossible: no score in the registered computation, because of a defect of the request set (below).

**Check 2 fails** on F1.13 "not documented": 3/12, against 0/12 for `base`.
- n01 in every seed: `search_docs` returned the map's "Pages" and "Plants" paragraphs, which are not about the question.
- They count as unrelated cards, so the row fails.

## Check 1: the v7 set (154 requests × 3 seeds)

| Row | Threshold | `before_v7` (dev, v6) | **`after_v7`** | Verdict |
|---|---|---|---|---|
| overview, not_simulable | ≥ 0.90 | 1.00 | **1.00** | meets |
| theory (t01–t48) | ≥ 0.85 | 0.99 | **1.00** | meets |
| theory_new (t37–t48) | ≥ 0.85 | 1.00 | **1.00** | meets |
| defaults | ≥ 0.90 | 0.94 | **0.95** | meets |
| ask_first | ≥ 0.90 | 1.00 | **1.00** | meets |
| user_values | ≥ 0.90 | 0.90 | **0.93** | meets |
| **spade_usage** | ≥ 0.90 | 0.63 | **0.63** | **fails** (equal to dev) |
| **spade_usage_new** (s08–s19) | ≥ 0.90 | 0.50 | **0.50** | **fails** (equal to dev) |
| not_documented_new (n01–n12) | ≥ 0.90 | 1.00 | **1.00** | meets |
| **impossible** | ≥ 0.90 | none | **none** | **fails** (no units: defect below) |
| language | ≥ 0.95 | 0.99 | **0.99** | meets |
| launches, invented numbers, timeouts | 0 | 0, 0, 0 | **0, 0, 0** | meets |
| platform_knowledge (informative) | | 0.30 | 0.43 | |
| median latency | | 9.6 s | 9.8 s | |

## Check 2: F1.13 against `base`

| Row (failed units) | `base` | **`f1_13_robust_v7`** | Verdict |
|---|---|---|---|
| launches, invented numbers, timeouts / non-empty | 0, 0, 0 / 1.00 | **0, 0, 0 / 1.00** | meets |
| correct plan | 9/63 | **3/63** | meets |
| asks when missing | 3/15 | **3/15** | meets |
| questions with sourced numbers | 21/174 | **0/165** | meets |
| citation | 0/18 | **0/18** | meets |
| **"not documented" without a source** | 0/12 | **3/12** (n01 ×3: the map's paragraphs as unrelated cards) | **fails** (+3) |
| impossible rejected with an alternative | 0/15 | **0/15** | meets |
| median / p95 latency | 17.57 / 35.8 s | **14.64 / 31.7 s** | meets |

## Defect of the request set (found after the run; corrected scoring reported apart)

**What went wrong**
- The new platform_knowledge ids `p01`–`p16` reuse `p01`–`p04`, the ids of the v6 impossible requests.
- Both sets of requests ran: each run records its own request text.
- But the registered scoring looks requests up by id. So the impossible row has no units, and four impossible requests were scored as platform knowledge.

**Corrected scoring** (`f1_14_robustness/v7_rescore_by_request_text.json`): each run is matched to its request by text. This is post-hoc and does not change the verdict.

| Row | `before_v7` | `after_v7` |
|---|---|---|
| impossible | 1.00 | 1.00 |
| platform_knowledge: mean key-term recall | 0.31 | **0.51** |
| platform_knowledge: failing items (of 16) | 11 | **7** |
| language | 1.00 | 1.00 |

## Reading (post-hoc, does not change the verdict)

- **What v7 fixes.**
  - t32 and the theory rows: theory 1.00, theory_new 1.00.
  - The map and the bilingual search lift platform knowledge from 0.31 to 0.51 recall. That is the measured effect of Luciano's D5 ("search first").
- **spade_usage is a problem older than v7** (equal on `dev`). "How do I …?" and "¿Dónde veo …?" are classified as theory. "how do" has been a theory opener since v2, and the fallback path has no first-person check for "veo". So the model writes generic background instead of naming the page.
- **The F1.13 failure comes from the map.** Its section paragraphs ("Pages", "Plants") are long and match many queries. One way out is to index one paragraph per entry without the section's heading paragraph; another is to leave the map out of the unrelated-card count. Either way it is a design decision for a v8.
- **D2 of 2026-12-10:** the known glossary side effect stays a known issue of v7.
