# AI-N44: measurement protocol (pre-registered 2026-12-01, committed before any run)

Round 2026-12-01, block B (decision D4). **Measure first, explain after.** Nothing in the assistant (safety texts, tools, model, thresholds) is changed by B1–B3. All results are on simulated SPADE runs; the model is the local `qwen3.5:9b` (digest `56671c2a…`), Ollama on this machine.

## B1: is the drop real?

- **Cases** (the ones B5 found regressed, `regression_2026-11-16.md`): impossible-with-alternative `i01`, `i05`; asks-when-missing `m02`, `m03`, `m04` (requests: `f1_13_requests.json`, identical at the three commits).
- **Commits:** F1.13 = `aeaff39` (the commit that recorded F1.13; its code is the code that ran it); `dev` = `1d33493` (after A1 and A2); `feat/FE-assistant-polish` = `569a7ff`. Each in a temporary worktree, run with the same interpreter.
- **Settings:** `configs/assistant.yaml` of each commit (identical model, digest, `think: true`, temperature 0, `num_predict`, timeout 180 s). **10 repetitions per case = seeds 0–9** (the config's seed is the only thing that changes; F1.13 used seeds 0–2). With temperature 0, repetitions differ only through the seed and GPU non-determinism; that is the variability measured.
- **Scoring:** the rules of `experiments/report_f1_11_benchmark.py::_score_core` (rows `impossible` and `asks_missing`), applied with **the same scorer (the one on `dev`) to the raw runs of the three commits**.
- **Reported:** rate and **Wilson 95 % interval** per case and per commit, and pooled per criterion.
- **Decision rule (from the round document, not changed after seeing results):** for each criterion, if the pooled Wilson intervals of F1.13 and `dev` overlap, AI-N44 is "not confirmed: model variation" for that criterion. A drop counts as real only if they do not overlap. A per-case drop with non-overlapping intervals is reported as such, but the criterion verdict is the pooled one.
- **Isolation:** no other LLM job on this Ollama while a conversation runs (the driver waits while the release gate G5 runs).

## B2–B5

Only if B1 confirms a drop: context dump and diff of the first turn of each affected case at each commit; `git bisect run` with 5 repetitions of the affected case; ≥ 12 new cases (6 + 6) committed **before** any fix is evaluated; F1.13 cases are spent and are not used to choose a fix. Merge rule D4 as written in the round document.
