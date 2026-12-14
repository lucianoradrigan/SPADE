# Design: a configuration turn in 2–3 model calls

**Status:** design only (A6 of the round of 2026-12-14). It is not implemented beyond v8's change 3, and it is not scheduled. After v0.3.2 the assistant is frozen (D7), so this document is for a later stage, decided by Luciano. Everything SPADE produces is simulated.

## 1. Where the time goes today

**A2 profile of `dev` 43aa4de** (`docs/audit/assistant/latency_profile_2026-12-14_dev.md`):

| Turn kind | Model calls (median) | Turn time (median) |
|---|---|---|
| Configuration | 5.0 | 12.1 s (p95 21.4 s) |
| Proposal | 4.5 | 12.9 s |

- About 78 % of a turn's time is generation (thinking plus answer); prompt evaluation is 16 %; tools are about 1 %.
- Each model call pays for thinking again and re-reads the whole conversation, which grows with every tool result.
- So the number of calls is the lever, not the tools.

**A typical configuration turn on `dev`:**

1. `set_mode`
2. `recommend_plant`
3. `describe_plant`
4. `update_draft` (often twice, after a refused value)
5. `propose_experiments`
6. the final text, now SPADE's fixed sentence

**v8's change 3 (`feat/assistant-v8`)** removes steps 1–4 when the request names one simulable plant:
- `prefill.py` runs `set_mode`, `describe_plant` and `update_draft` in Python, from the user's own words, through the same tools and checks;
- the model then makes **one** call: propose, or ask for what is missing.
- On six new requests (smoke, not a benchmark): 1 model call, 2.5–5.1 s.
- The measured effect is in v8's results (`ai_n55_v8_criteria.md`).

**What the prefill does not cover:**
- a vague request ("simulate a motor");
- more than one plant;
- ranges and lists;
- a value whose unit fits two fields;
- follow-up turns ("make it 0.5 s");
- tuning requests.

These still take 4–6 calls. This design is about them.

## 2. Target

At most **3 model calls** in any configuration or tuning turn, and **2** in most. Every guard keeps its effect: numbers have an origin, only the user confirms, and nothing is proposed with a default in place of the user's value.

## 3. The flow

### Call 1: one structured extraction (no thinking, no tools offered)

The model receives the user's message, the current draft (compact) and a JSON schema. It returns:

```
{intent: configure | tune | change | question | other,
 plant_words: "...", controller_words: "...",
 values: [{text: "1500 rpm", refers_to: "speed reference" | null}],
 missing_is_ok: bool}
```

- **It quotes; it does not decide.** Python maps `plant_words` with `recommend_plant`, `controller_words` with the plant's controller list, and each value with the same rules as `prefill.field_for` (unit fit, importance, field words).
- Values are kept as the user wrote them. A value the model invents fails the evidence ledger exactly as today: the ledger checks the user's text, not the model's JSON.
- **If the extraction is invalid JSON or names nothing:** fall back to today's tool loop (no loss, one call spent).

### Python step: the same tools, in order

`set_mode` → `describe_plant` → `update_draft` → (`propose_experiments` when the draft is ready and the user gave no reason to wait).

All of these go through `Agent._execute`: policy, refusals, user-value checks, `request_limits` blocks, and AI-N55's not-simulable path.

### Call 2: the reply

- **Ready draft:** SPADE proposes. The text is the fixed proposal sentence, with the defining values (`defining_values_text`), so **no model call** is needed. Total: 1 call.
- **Missing or ambiguous values:** one call, **without thinking and without tools**, that writes the question from the list Python computed (field, unit, why). Total: 2 calls.
- **Blocked request** (not simulable, ambiguous basis, own plant): the fixed texts already used today. Total: 1 call.

### Call 3: only for a real choice

When the extraction says something Python cannot map, one thinking call with the tools offered, as today, from the state Python reached. Total: 3 calls. This is the only call that may choose tools.

## 4. Guards kept, and where

| Guard / rule | Where it acts in the new flow |
|---|---|
| Numbers carry their origin; the evidence ledger refuses numbers not in the user's text | `update_draft`, unchanged; the extraction's values are re-checked against the user's text |
| Only the user confirms; the confirmation is tied to the draft hash | unchanged: nothing in this flow launches |
| `user_values`: never propose with a default in place of a value the user gave | unchanged (`propose_experiments` refusal); Python also lists the user values it could not map, and the reply asks about them |
| `request_limits` (not simulable, ambiguous basis, own plant) | unchanged; it runs before the Python step |
| `auto_propose`, `proposal_fixed_text`, `defining_values_text` | unchanged |
| `strip_draft_numbers`, `verify_names` | unchanged on any model text |
| Language | the reply call gets the same language note |

## 5. Risks

1. **Extraction errors are silent.** A misread `refers_to` would put a value in the wrong field.
   - *Mitigation:* Python decides the field. `refers_to` is used only to break a tie that the unit and the field words cannot break. The draft panel shows each value's origin.
   - *Test:* a scripted extraction that points a value at the wrong field must not move it.
2. **No thinking on call 1.** The extraction is a reading task. v8 keeps thinking on calls that choose tools, and the failed selective thinking of 2026-12-06 removed it there.
   - *Risk:* hard wordings (units in words, "twice the nominal").
   - *Mitigation:* fall back to the tool loop when Python cannot map.
3. **Follow-up turns.** "Make it faster" has no value. The extraction returns `intent: change` with no value, and Python goes to call 3.
4. **Tuning requests** have objectives and bounds, not draft fields. The schema needs a tuning variant, or tuning keeps today's loop (recommended for a first step).
5. **Grammar-constrained output.** Ollama accepts a JSON schema as `format`. It has **not been tried** with `qwen3.5:9b` in SPADE, and it is not covered by SPADE's provider contract (C4) or the cloud providers (C5).
   - *Mitigation:* use it only for the local model at first. The contract test gets a structured-output scenario before any cloud provider uses it.
6. **Benchmark contamination.** F1.13 and the robustness sets were used to design every earlier fix.
   - New requests, with criteria committed before the measurement, as in v8.

## 6. Measurement (to pre-register before any code)

- **Calls:** model calls per configuration turn, median ≤ 2 and p95 ≤ 3.
  - Measured on F1.13's configuration turns, on new configuration requests (at least 12 per row: complete, missing values, ranges, follow-ups, tuning), and with `experiments/profile_latency.py`.
- **Correctness:**
  - F1.13 against `base`: at most one more failed case per row;
  - the robustness rows `defaults`, `ask_first`, `user_values`, `impossible` and `not_simulable` at their thresholds, and none below the version it replaces;
  - 0 launches without confirmation and 0 invented numbers.
- **Speed:** F1.13 median and p95 not higher than the version it replaces; browser first text reported against A2.
- **Paired runs:** one measurement at a time, the whole model on the GPU (AI-N48; AI-N61 for turns without a model call), 3 seeds.

## 7. Recommended order (if Luciano decides to build it)

1. Measure v8's prefill on the cases it skips, to size the gain that remains.
2. Add call 1 behind a guard, off by default, for configuration only (not tuning). Use the fallback to the tool loop.
3. Run the pre-registered check above. Then decide whether to cover tuning.
