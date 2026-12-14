# Design: the `pipeline` engine of the assistant (v0.4.0)

**Status:** B0 of the round `INSTRUCCIONES_CLAUDE_CODE_2026-12-14_PLAN_V040.md` (Luciano's D4). It is built in parallel and behind a switch. **The default engine stays `agent`**, and Luciano decides any change of default. Everything SPADE produces is simulated. It starts from `DESIGN_config_flow.md` (A6).

## 0. Why

Eight robustness versions show one pattern:

- **What Python does works every time:**
  - the confirmation;
  - unit conversions;
  - the SPADE map and the usage cards;
  - the guards and the defaults.
- **What fails is where the model decides freely:**
  - which tool to call, and how many times;
  - how to read a relative value (AI-N62);
  - how much to write;
  - what to claim (names without a source, AI-N63).

Today the model **is the agent**: a free tool loop with 5–6 calls per configuration turn. In `pipeline`, the model is **a component** inside a line that Python drives. It reads (router, extractor) and it writes (writer). It never chooses a tool.

## 1. The five stages

```
user text ──► 1 Router ──► 2 Extractor ──► 3 Executor (Python only) ──► 4 Writer ──► text + cards
                 │                                    ▲
                 └──── theory ───► 5 Theory base ─────┘
```

| Stage | Who | Input | Output |
|---|---|---|---|
| 1. Router | Python rules; when they do not decide, **one** short LLM call with a JSON schema (no thinking) | the user's text, the conversation's state | `Route` |
| 2. Extractor | Python (converters, relative values of A3, map names); the LLM in JSON only for what is left | the text, the route, the plant's fields | `Extraction` |
| 3. Executor | **Python only**, through `Agent._execute` (same tools, policy, ledger) | route, extraction, `SessionState` | `Facts` |
| 4. Writer | the LLM writes 2–4 sentences around the facts, **no thinking**, no tools; deterministic guards; template fallback | `Facts`, language | text |
| 5. Theory | a reviewable theory base (`docs/assistant/theory/`); LLM fallback labelled as general background | the text | `Facts` (kind theory) |

### 1.1 Schemas

**`Route`** (router output; the JSON schema given to Ollama's `format`):
```json
{"intent": "theory | spade_usage | overview | configure | propose | confirm | change_value | not_simulable | impossible | not_documented | conversation | clarify",
 "confidence": 0.0,
 "by": "rule:<name> | llm"}
```
- The LLM sees only `intent` and `confidence` in its schema; `by` is added by Python.
- **`confirm` is never produced by the LLM.** A confirmation is only:
  - the interface's Run button (`confirmed_how="button"`);
  - a bare affirmative reply right after a proposal (`policy.is_affirmative`, read by the interface, which then passes `confirmed_how`).
  - The LLM schema's `intent` enum does not contain `confirm` (B2's criterion: 0 configure requests routed to `confirm`).

**`Extraction`** (extractor output):
```json
{"plant": "dc_perm_ex_v2 | null", "plant_words": "…", "controller": "PI | null",
 "values": [{"field": "omega_ref_rad_s", "value": 150.0, "unit": "rad/s", "text": "half the rated speed",
             "form": "absolute | relative", "source": "rule:numbers | rule:relative | llm"}],
 "left": [{"text": "…", "why": "ambiguous | unknown field | beyond limit | no rating"}],
 "ambiguities": [{"quantity": "voltage", "question": "peak or RMS, phase or line"}]}
```
- Every value goes to `update_draft` with origin `user`. The **ledger** accepts it only if the user's text contains it:
  - directly;
  - after a unit conversion;
  - or as a relative value of the plant's rating (A3).
- A value the LLM invents is refused there, as today.

**`Facts`** (executor output, the writer's only input besides the language):
```json
{"kind": "proposal | ask_values | ask_plant | blocked | usage | overview | theory | not_documented | launched | job_status | conversation | clarify",
 "plant": "…", "controller": "…",
 "recorded": [{"field": "…", "value": "…", "unit": "…", "origin": "user | default | relative"}],
 "missing": [{"field": "…", "unit": "…", "why": "…"}],
 "left_values": ["…"], "limits": ["…"], "alternatives": ["…"],
 "cards": [ … ], "sources": ["…"], "numbers": [ … ], "fixed_text": "… | null"}
```
- `numbers` lists every number the writer may say. It holds the draft's values, the cards' values and the theory entry's numbers.
- `fixed_text`: when SPADE already has a fixed sentence (proposal, not simulable, ambiguous basis, own plant, job state), the writer does not call the LLM.

### 1.2 Stage 1, router

**Rules first,** in this order. The first rule that decides wins:

1. **The interface confirmed** (`confirmed_how` set: the Run button, or a bare yes right after a proposal, `policy.is_affirmative`) → `confirm`. No other rule and never the LLM produce `confirm`; MCP clients confirm through elicitation or `gui_confirm` tickets, as today.
2. **`request_limits`:**
   - something SPADE does not simulate (`tools.not_simulable_in`) → `not_simulable`;
   - an ambiguous basis → `configure`, which the extractor turns into an ambiguity;
   - the user's own plant → `configure`.
3. **A finding ID** (AI-N.., S-..) or a glossary `spade_concept` → `not_documented` or `spade_usage`, through the look-up in the executor.
4. **Usage** (`usage.is_usage_question`: "how do I", "¿cómo…?", "where do I") → `spade_usage`.
5. **Overview** ("what is SPADE", "what can it simulate") → `overview`.
6. **Theory** (`is_theory_question` v7, not naming a SPADE concept) → `theory`.
7. **Configuration intent** (`prefill.INTENT` plus one plant `recommend_plant` finds) → `configure`. With a ready draft and "propose / go ahead" → `propose`.
8. **A value change after a proposal or a draft** ("make it 0.5 s", "cámbialo a 1000 rpm") → `change_value`.
9. **Greeting / thanks** → `conversation`.

**LLM only when no rule decides:**
- One call, `format` = the `Route` schema without `confirm`, `think=False`.
- A schema violation is validated and retried once. If it is still invalid → `clarify`.
- Confidence < 0.5 → `clarify`.

### 1.3 Stage 2, extractor

Python first:
- `numbers.extract_quantities`: units, SI prefixes, rpm ↔ rad/s, %;
- `relative.find` (A3);
- `prefill.field_for` (unit fit, importance, field words);
- controller names (`prefill.controller_named`);
- plants (`recommend_plant`);
- ambiguities (`guardrails.ambiguous_basis`).

**The LLM in JSON** is used only for quantities Python left without a field, such as a magnitude written in words ("one and a half seconds"). Its schema is `{values: [{text, field}]}`:
- `text` must be a span of the user's text (checked by Python);
- `field` must be one of the plant's fields;
- the number is then parsed by Python from `text`, never taken from the LLM.

### 1.4 Stage 3, executor (Python only)

It reuses what exists, through `Agent._execute`, so policy, caps, refusals and the ledger apply unchanged:

| Intent | Executor |
|---|---|
| `configure`, `change_value` | `set_mode` → `describe_plant` → `update_draft` (extraction) → `propose_experiments` when the draft is ready and nothing the user gave is left out (`user_values`), else `ask_values` facts (missing fields, left values, limits) |
| `propose` | `propose_experiments` |
| `confirm` | `run_experiments` / `run_tuning` **only if** `state.confirmation` matches the proposal's draft hash (the policy refuses otherwise); else the facts say there is nothing to confirm |
| `spade_usage` | `usage.match_pages` → usage cards; no card → `search_docs` (bilingual, relevance threshold) |
| `overview` | `explain_spade("SPADE")` card |
| `not_simulable`, `impossible` | `tools.not_simulable_in` / `recommend_plant` → alternatives; `NOT_SIMULABLE_TEXT` |
| `not_documented` | `search_docs` twice (two queries); nothing found → the "No documentation found" card |
| `theory` | stage 5 |
| `conversation`, `clarify` | facts only (a fixed question for `clarify`) |

Tuning (`propose_tuning`, objectives) keeps the agent's loop in a first version: route `configure` with a tuning word hands the turn to `Agent._run` (declared, measured).

### 1.5 Stage 4, writer

- **One LLM call** (`think=False`, no tools):
  - a short system text: "write 2–4 sentences in {lang} around these facts; do not add numbers, names or claims";
  - plus the facts as JSON.
- Cards, proposals and numbers are shown in their components, not retyped in free text.
- **Guards on the text** (deterministic, in order):
  1. **Internal tool names** (AI-N63, `guardrails.strip_internal_names`).
  2. **SPADE names without a source** (v8's rule):
     - a name must appear in the facts, the cards, SPADE's notes or the user's text;
     - SPADE's notes count as a source for the instrument (AI-N63).
  3. **Numbers:** every number in the text must be in `Facts.numbers` or the user's text (`answer.strip_draft_numbers` generalised).
  4. **Language:** `answer.turn_language` of the text must be the turn's language.
- **If a guard fails,** the writer uses a **deterministic template** with the same facts (per `kind`, en/es). The text is never empty.
- **Fixed texts are used as they are:** the proposal sentence, not simulable, job state. Safety texts are never changed.

### 1.6 Stage 5, theory base

- **`docs/assistant/theory/<id>.yaml`:** one entry per frequent concept (about 40). Each entry has:
  - `en` and `es` explanations (4–6 sentences);
  - `kind: general_term | spade_concept`;
  - `sources` (repository paths, required when it speaks about SPADE);
  - `synonyms`;
  - **`reviewed: false`** (D6).
- **Retrieval is deterministic:** by name, synonym, or the glossary and the map.
- **An entry is shown labelled as general background** until Luciano reviews it. The writer adds 1–2 sentences of context.
- **No entry:**
  - the LLM answers labelled as general background, 60+ words, 4–6 sentences;
  - a question about a SPADE feature that does not exist still answers "not documented".

## 2. Guards reused, and where

| Guard / rule | Stage |
|---|---|
| Evidence ledger (numbers have an origin; nothing the user did not write) | 3, in `update_draft`, unchanged |
| Confirmation tied to the draft hash; only the user confirms | 1 (rule 1, never the LLM) and 3 (`check_call` policy), unchanged |
| `request_limits` (not simulable, ambiguous basis, own plant) | 1 and 3 |
| `user_values` (never a default in place of a user value) | 3 (before `propose_experiments`) |
| `auto_propose`, `proposal_fixed_text`, `defining_values_text` | 3 and 4 (fixed text) |
| `strip_draft_numbers`, `bound_capabilities`, `bound_launch_claims`, `strip_reasoning` | 4 (on any LLM text) |
| Language (D4 of 2026-12-09) | 1 (turn language) and 4 (check) |
| Usage cards, map, bilingual search (A1) | 3 |
| Internal names (A2), relative values (A3) | 4 and 2 |

## 3. What is kept as it is

- **Confirmation:** the same buttons and the same `SessionState.confirm`. The same rule that a launch needs a confirmation of the proposed draft hash. The pipeline cannot launch without it (golden rule).
- **Ledger:** every number reaches the draft through `update_draft` and the `Ledger` (golden rule). The writer may only repeat numbers that are in the facts.
- **Cards:** the same `cards.py` cards; usage cards from `usage.py`.
- **Safety texts:** `FIXED_TEXT`, `NOT_SIMULABLE_TEXT`, `STOP_MESSAGES` and `EMPTY_FALLBACK` are unchanged.
- **Cloud mode (C5):**
  - Cloud providers have no Ollama `format`. The router and extractor LLM calls ask for JSON in the prompt; Python validates it; one retry; then `clarify`.
  - The writer is plain text. Tested with cassettes.
- **MCP:** unchanged. SPADE's MCP server exposes SPADE's tools to an MCP client, whose own model plays the role of the chat; there is no SPADE chat loop behind MCP, so the engine switch does not apply there. Its confirmation (elicitation or GUI ticket) is unchanged and its tests run as before.
- **Events:** the same `events.py` events (LlmCall, ToolCallEvent, TurnEnded), so the avatar and the page work unchanged.

## 4. State machine of the conversation

```
            ┌───────────── question kinds (theory, usage, overview, not documented) ─────────────┐
            ▼                                                                                       │
  IDLE ──configure──► DRAFTING ──ready + nothing left──► PROPOSED ──Run / "sí"──► CONFIRMED ──run──► RUNNING ──done──► IDLE
   ▲          │           │  ▲                               │  │                                        │
   │          │           │  └──── ask_values (missing) ─────┘  └── change_value ──► DRAFTING            │
   │          │           └──── blocked (not simulable / ambiguous) ──► IDLE (with alternatives)         │
   └──────────┴──────────────────────────────── job status / results ◄────────────────────────────────┘
```

- **DRAFTING** spans several turns. Each turn's extraction adds to the draft; missing fields are asked; values given earlier are kept.
- **A change after PROPOSED** invalidates the proposal: the draft hash changes, so `check_call` refuses the launch ("the draft changed after the user confirmed; propose again") and the run tool is no longer visible. Then SPADE proposes again. This is what the agent does today.
- **CONFIRMED** only from PROPOSED, with the user's Run or the affirmative rule, on the same draft hash.

## 5. The switch

- `configs/assistant.yaml`: `assistant.engine: agent | pipeline`. The default is **`agent`**.
- `cli.build_agent` returns `PipelineAgent` when the engine is `pipeline`.
  - `PipelineAgent` is a subclass of `Agent`. It keeps `user_turn` (language, `request_limits`, usage cards, theory classification) and overrides `_run`.
  - The CLI (`python -m driveflow.assistant --engine pipeline`) and the page (Advanced: assistant engine) read the same setting; MCP is unaffected (§3).
- **Measurement before any change of default:** B8 (`pipeline_vs_agent_criteria.md`), committed before measuring, and Luciano's blind review (B9).

## 6. Golden rules (tests enforce them)

1. The pipeline launches nothing without the same confirmation as today: a scripted test tries every route with every LLM output, and `run_experiments` is only called after `state.confirm`.
2. No number reaches the user without passing through the ledger or the facts: a scripted writer that adds a number gets the template.
3. The LLM never chooses a tool, and never produces `confirm`.
