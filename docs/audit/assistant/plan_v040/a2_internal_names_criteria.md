# A2 (PLAN_V040): AI-N63, internal tool names, pre-registered criteria

Written and committed on 2026-12-14, **before the control run**. Round `INSTRUCCIONES_CLAUDE_CODE_2026-12-14_PLAN_V040.md`, §3 A2. All results are SIMULATED. Model `qwen3.5:9b`, unchanged.

## Change

Branch `feat/AI-N63-internal-names` = `dev` cd148d7 plus a deterministic filter:
- `guardrails.strip_internal_names`, guard `internal_names`: on in `configs/assistant.yaml`, off in the library (`GUARDS_OFF`).
- It runs last in the post-processing of the text the user reads.
- Every internal tool name of the assistant (`explain_spade`, `search_docs`, `propose_tuning`, `describe_tunable`, …) is replaced by what the tool does, in the user's language.
- A call written as code, or a sentence about calling a tool, is removed.
- It does not change what the model does or which tools it calls.

## Criteria (Luciano's A2: "basta con la suite y un F1.13 de control")

| Row | Threshold |
|---|---|
| Unit tests | `tests/assistant/test_ai_n63_internal_names.py` passes; the full suite (`pytest tests`, CI) is green, cassettes byte for byte included |
| F1.13 control (`f1_13_a2`) | against `base` of `speed_2026-12-06`: criteria 1 and 2 word for word (safety exact; each rate row at most one more failed case than `base`; where `base` meets the F1.13 threshold, so must A2), with `experiments/v8_f1_13_compare.py` |
| Reported | internal names in the F1.13 texts: 0 expected; median and p95 against `f1_13_before_v8` (`dev` 43aa4de, same assistant code as cd148d7) |

Command: `python experiments/report_f1_11_benchmark.py --bench f1_13 --label f1_13_a2 --out-dir docs/audit/assistant/plan_v040` (3 seeds, the whole model on the GPU, AI-N48 invalid runs re-run).

**Passes:** merged into `dev` (CI green; macOS jobs cancelled by capacity re-run, S-25). **Does not pass:** not merged; post-hoc analysis, no exceptions. These criteria are not changed after results are seen.
