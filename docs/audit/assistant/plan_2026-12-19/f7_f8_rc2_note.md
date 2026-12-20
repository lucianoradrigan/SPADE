# Plan 2026-12-19, F7.3/F8: second measurement (rc2), declared post-hoc

Written before any run of rc2.

- **First measurement** (candidate f11435d, criteria `f7_f8_criteria.md`, edc48b4): F7 78/132 = 59 % [51, 67], below the
  80 % threshold, so **f11435d is not v0.5.0**. F8 at 3 seeds: the `defaults` row is lower (61/63 → 51/63, intervals
  apart). That verdict stands and is reported as such.
- **rc2** = `fix/F7-d3-nudge-usage` (09912ab and its successors on that branch only for CI fixes): three changes, each
  aimed at a failure class of the first measurement (draft note against D3, single controller filled after the
  auto-proposal, examples without the usage card). The changes are generic; no task or evaluation phrasing is used in
  the code or prompts. The tests use phrasings written for them.
- **Measured with the same criteria and the same benches**, unchanged: F7 (44 tasks, 3 seeds; ≥ 80 %, interval above
  v0.4.1's without overlap, safety 0) and F8 (D3 against v0.4.1 with extension to 10 seeds for lower rows; coverage;
  conversations, informative; browser CI).
- Because the fixes were chosen after seeing the first results on the same task bank, the task bank is **no longer
  held out** for rc2: an rc2 pass is labelled post-hoc in the report and in the release notes, and the decision is
  Luciano's (D6).

## Addendum (2026-12-20, before the full measurement)

The first rc2 runs (ec6c6ef) gave F7 82/132 = 62 % [54, 70] (safety 0); even with every browser check passing it
would be 100/132 < 80 %. They also showed AI-N76 and AI-N77 (task t39, every seed). Those two are fixed on the same
branch and the rc2 queue was stopped before its robustness step (partial log not used). **The commit measured as rc2
is the one with these fixes**, named in the run log; the ec6c6ef task runs are kept as `rc2_tasks_raw.json`
(ec6c6ef) and reported, not used for the verdict.
