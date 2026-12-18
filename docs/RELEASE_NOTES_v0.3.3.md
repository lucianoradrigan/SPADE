# SPADE v0.3.3 (DRAFT, not published)

**Status: draft.** Prepared in the round of 2026-12-15 (T7, D6). It is not published without Luciano's OK. The package version stays 0.3.2 until that OK.

Everything SPADE produces is **simulated**. The assistant (local `qwen3.5:9b`) is **experimental**.

## What would be new since v0.3.2

**Nothing that changes the application.** The candidates of the round were measured against their pre-registered criteria, and none passed:

| Candidate | Result | Evidence |
|---|---|---|
| A3, faster configuration turns (iteration 3, the last) | not merged | `docs/audit/assistant/plan_v040/a3_it3_results.md` on `feat/fast-config` |
| AI-N66 action guard | not merged | `docs/audit/assistant/round_2026-12-15/t3_t5_results.md` |
| Search glossary | not merged | same file |
| AI-N67 fix plus unit tests | not merged | same file |

Since v0.3.2, `dev` adds only audit records: the v0.3.2 publication and this round's results. So there is no before/after latency to report.

## Known issues (as in v0.3.2, plus)

- **AI-N67 (Medium, open in `dev`):** a request that says "default" (e.g. "keep the defaults") can be blocked as a fault request, because "fault" is inside "default". The correction exists on `feat/map-and-unit-tests` and is not merged.
- **AI-N66 (Medium, open):** an answer may claim an action (launch, save, change) that the turn did not do.
- The rest is unchanged from v0.3.2:
  - F1.13 median about 13 s, p95 about 36 s on a 16 GB GPU;
  - tuning is slow;
  - AI-N62;
  - the pipeline engine is experimental and frozen;
  - β5 and β6 are pending.

## Recommendation

Do not publish v0.3.3 with this content: it adds nothing for the user. Publish it once a measured improvement is merged.
