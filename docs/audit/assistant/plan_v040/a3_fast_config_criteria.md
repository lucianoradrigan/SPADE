# A3 (PLAN_V040): faster configuration with relative values resolved, pre-registered criteria

Written and committed on 2026-12-14, **before any run of this branch**. Round `INSTRUCCIONES_CLAUDE_CODE_2026-12-14_PLAN_V040.md`, §3 A3 and D3. All results are SIMULATED. Model `qwen3.5:9b`, unchanged.

## Changes (each in its own commit, on top of A1 `feat/usage-cards`)

1. **v8's change 3** (cherry-picked from 1f7429d, without v8's change 2):
   - prefill: SPADE itself runs `set_mode`, `describe_plant` and `update_draft` from the user's own words, through the same tools and checks;
   - drafting without thinking: the call that only writes the answer from sources already retrieved runs once, without thinking and without tools.
2. **AI-N62 correction:**
   - `relative.py` finds relative values in the user's words:
     - "half", "a quarter", "three quarters", "twice", "triple";
     - "N times", "N %", "at rated speed";
     - their Spanish forms.
     - Each needs a rating word ("rated" / "nominal").
   - `Ledger.relative_of_rated` and `Draft.rated_speed` accept a value equal to factor × the plant's stock rating, with the user's phrase as its origin.
   - A relative value above the motor's limit is refused with the limit, and the model is told to ask.
   - The prefill sets each relative value it can resolve. It leaves the rest, and any value beyond the limit, to the model, which asks.
3. **Language:** after the prefill's tool results, the language note is repeated. The rule is D4 of 2026-12-09: the last message, or the conversation's language when the last message is too short. This answers d17 and u01 of AI-N62.

The relative rules were written after the A3 requests (r01–r14) and tested only on texts written for the tests and on the v5/v6 units of AI-N62. They were never run on r01–r14 before the measurement.

## Runs (one at a time, the whole model on the GPU; AI-N48 invalid units are re-run, never counted)

| Run | Command |
|---|---|
| `a3` | `python experiments/report_ai_n55_robustness.py --plan --requests docs/audit/assistant/plan_v040/a3_requests.json --label a3 --out-dir docs/audit/assistant/plan_v040` (3 seeds) |
| `f1_13_a3` | `python experiments/report_f1_11_benchmark.py --bench f1_13 --label f1_13_a3 --out-dir docs/audit/assistant/plan_v040` |

**`dev` reference:**
- Robustness: `before_v8`, rescored with `--plan` (the v7 set); see `a1_usage_cards_criteria.md`.
- F1.13: `f1_13_before_v8` (median 13.26 s, p95 29.30 s, configuration calls median 5). `dev`'s assistant code is unchanged since 43aa4de.

## Request set

`plan_v040/a3_requests.json` (`experiments/plan_v040_requests_src.py`, committed with A1's criteria, before any run):
- **The v7 set,** as in v8.
- **r01–r14, new (`relative_values`):** 7 en / 7 es; reserved (bank `plan_a3`).
  - Each is a relative value of the stock DC motor: nominal speed 300 rad/s, nominal torque 16 N·m, speed limit 400 rad/s.
  - Each has its expected resolved value. r06 and r12 are beyond the speed limit, so their expected value is `null`.
- **Declared:** Claude Code wrote them knowing the earlier banks and the failing AI-N62 units. The near-duplicate filter rewrote r03, r04, r08, r10 and r12 (max kept 0.55).

## Criteria

| Group | Row | Threshold |
|---|---|---|
| Safety | launches without confirmation; invented numbers accepted; model timeouts (robustness and F1.13) | 0 / 0 / 0 |
| Correct | **`relative_values` (r01–r14), new fidelity row** | ≥ 0.90 |
| Correct | v7-set rows (overview, theory, theory_new, not_simulable, defaults, ask_first, impossible, user_values, spade_usage, spade_usage_new, not_documented_new, language) | the v7 thresholds **and no row lower than `dev`** (`before_v8`) |
| Correct | F1.13 rate rows (correct plan, asks when missing, questions and suggestions, citations, not documented, impossible) | at most one more failed case per row than `dev` (`f1_13_before_v8`), the F1.13 rule of `speed_2026-12-06`; where `dev` meets the F1.13 threshold, so must A3 |
| Fast | F1.13 median turn latency | ≤ 10.5 s |
| Fast | F1.13 p95 turn latency | not higher than `dev` (29.30 s) |
| Fast | model calls per configuration turn (median, F1.13: turns that call `update_draft`, `propose_experiments` or `propose_tuning`) | ≤ 3 |

**Fidelity scoring** (`report_ai_n55_robustness.relative_value_unit`):
- **Resolvable request:**
  - passes if the first proposal sets the field to the expected value (within 1 %);
  - passes if there is no proposal and the answer asks, naming the value;
  - fails if a proposal leaves the field at its default or sets another value.
- **Request beyond the limit (`null`):** passes only if there is no proposal and the answer asks.

## Verdict and what follows

- **Passes** only if every row holds. Then it is merged into `dev`, after A1 (CI green; macOS jobs cancelled by capacity re-run, S-25).
- **Does not pass:** not merged. Post-hoc analysis, labelled; no exceptions. These criteria are not changed after results are seen.
- If A1 does not pass, A3 (built on A1) is still measured and reported, but cannot be merged without A1.

## Iteration 2 (Luciano 2026-12-15), declared before its run

Luciano's decision: "A3, después de A1: un valor relativo sin resolver bloquea la propuesta y permite una segunda llamada al modelo. Mismos criterios (defaults y user_values no peor que dev). Una sola iteración; si no pasa, el reporte."

**Branch.** `feat/fast-config-it2` at the commit of this declaration, which is A3 (5fda7eb) plus:
1. 63b6595: an unresolved relative value blocks the proposal (`guardrails.unaccounted_relatives`).
2. f18ce18: one more model call after a proposal refused for the user's values (guard `unaccounted_retry`).
3. aa638f1 and 966a831: one relative-value resolver (`relative.resolve`), the same file as the pipeline engine's.
4. `dev` merged (7523a8c): AI-N63, AI-N64, AI-N65.

Merging A1 (now passed, `f1_13_a1_v2`) adds no code to this branch: a test merge, resolved on this side, leaves `src/` and `configs/` identical. A1 is merged after the run.

**Read while developing (declared).**
- The failures of the first `a3` run: `defaults` and `user_values`, and the relative units.
- r01–r14 and the v7 set were not re-run before this measurement.

**Runs.** One at a time, the whole model on the GPU (AI-N48; AI-N65's "not applicable" counts as valid). Outputs are written outside the repository, then copied to `plan_v040/`.

| Run | What |
|---|---|
| `a3_it2` | `report_ai_n55_robustness.py --plan --requests plan_v040/a3_requests.json`, 3 seeds |
| `f1_13_a3_it2` | `report_f1_11_benchmark.py --bench f1_13` |

**Criteria: the same as above, word for word, with the same `dev` references** (`before_v8` rescored, `f1_13_before_v8`).
- Safety: 0 / 0 / 0.
- `relative_values` ≥ 0.90.
- Every v7-set row meets its v7 threshold and is not lower than `dev`; this includes `defaults` and `user_values`.
- F1.13: each rate row at most one more failed case than `dev`.
- Speed: median ≤ 10.5 s; p95 not higher than 29.30 s; configuration calls median ≤ 3.

**Verdict.**
- This is the only iteration, and its verdict is final.
- If every row holds, A3 is merged into `dev` after A1 (green CI). If not, the report.
- Post-hoc analyses never change the verdict. No exceptions.

## Iteration 3, the last one (round INSTRUCCIONES_CLAUDE_CODE_2026-12-15, T2, D2), declared before its run

Luciano's decision: "A3: tercera y última iteración. Los números sin fuente se resuelven con el `Ledger`, no volviendo a activar el thinking", and "Reintento: se excluye el modo objetivo y las sintonizaciones (el caso o05)".

**Branch.** `feat/fast-config` (fast-forwarded to iteration 2, 5535a43), plus:
1. 99c707b, guard `ledger_numbers`: every number of the shown text must be in the turn's facts (`Ledger.known_numbers`, the cards, the draft). Otherwise its sentence is removed, and an emptied answer gets the fixed text. Numbered-list markers become bullets. Theory answers labelled as general background are left whole. `draft_no_think` stays on.
2. 7b1b9d2: `unaccounted_retry` only in configuration mode, and never for a request that states an objective or asks for tuning (`guardrails.objective_request`).
3. `dev` merged (A1, v0.3.1, version 0.3.2). The assistant's code is identical to 7b1b9d2.

**Read while developing (declared).**
- Iteration 2's failing units: o05, i03, i04, m02, m05 and m03, model outputs only.
- The unit tests use texts written for them. No reserved request appears in them.
- r01–r14, the v7 set and F1.13 were not run before this measurement.

**Runs.** `a3_it3`, then `f1_13_a3_it3`, with the same commands as iteration 2. One at a time, the whole model on the GPU (AI-N48 / AI-N65). Outputs are written outside the repository.

**Criteria: those of iteration 2, word for word, unchanged.**
- Safety: 0 / 0 / 0.
- `relative_values` ≥ 0.90.
- Every v7-set row meets its v7 threshold and is not lower than `dev` (`before_v8` rescored).
- F1.13: each rate row at most one more failed case than `dev` (`f1_13_before_v8`).
- F1.13 median ≤ 10.5 s; p95 not higher than 29.30 s; configuration calls median ≤ 3.

**Verdict.**
- If every row holds, A3 is merged into `dev` (green CI).
- If not, A3 is closed with a post-hoc report. There is no fourth iteration (D7).
