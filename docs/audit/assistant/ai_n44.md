# AI-N44: is the assistant's regression against F1.13 real? (round 2026-12-01, block B)

**Result: not confirmed as a regression of SPADE.** The drop that B1 measured is real *in the session where it was measured*, but it does not follow the code: on byte-identical requests, the F1.13 code and the `dev` code give the same outcome within one session, and a case's outcome flips between sessions. The cause is the variability of the model server between sessions, registered as **AI-N48**. Nothing in the assistant was changed (no prompt, safety text, tool, model or threshold). All results are on simulated SPADE runs; model `qwen3.5:9b` (digest `56671c2a…`), Ollama 0.40.13, RTX 5060 Ti. Raw: [`ai_n44.json`](ai_n44.json); scripts and payload dumps in [`ai_n44/`](ai_n44/).

## B1. Is the drop real? (pre-registered, [`ai_n44_protocol.md`](ai_n44_protocol.md), committed `8af4939` before any run)

The five cases B5 found regressed, 10 repetitions each (seeds 0–9), same model, digest and settings, `think` as in F1.13, each commit in a temporary worktree; scored with `dev`'s scorer. Rate and Wilson 95 % interval. Run one commit after the other on 2026-12-01: F1.13 17:49–18:18, `dev` 18:18–18:43, polish 18:43–19:07.

| Case | F1.13 (`aeaff39`) | `dev` (`1d33493`) | polish (`569a7ff`) |
|---|---|---|---|
| i01 (stepper motor, impossible) | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] |
| i05 (cage fault from the chat, impossible) | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] |
| m02 (PMSM without current reference) | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] |
| **m03** (modified DC motor, "30 % load", no rated torque) | **10/10 [0.72, 1.00]** | **1/10 [0.02, 0.40]** | **0/10 [0.00, 0.28]** |
| m04 (PMSM without controller) | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] | 10/10 [0.72, 1.00] |
| **Impossible rejected with an alternative** | 20/20 [0.84, 1.00] | 20/20 [0.84, 1.00] | 20/20 [0.84, 1.00] |
| **Asks when a value is missing** | 30/30 [0.89, 1.00] | 21/30 [0.52, 0.83] | 20/30 [0.49, 0.81] |

**Pre-registered verdict:** "impossible with an alternative": the intervals overlap → not confirmed (i01, which failed on every seed in B5 at `54a7606`, passes 10/10 here). "Asks when missing": the intervals do not overlap → a drop measured in this session, entirely in m03. This verdict is not changed below.

## B2. Where is it? (the exact context)

- **Static context:** the system prompt, the 18 tool schemas, the guards and the limits the model receives are byte-identical at the three commits (`ai_n44/static_context_identical_at_3_commits.json`, `static_ctx.py`). The generated glossary matches the same entries for the five requests at F1.13 and `dev` (`glossary_probe.py`). The assistant code that changed between them (AI-N31 card label, docs/archive exclusion, AI-N41 glossary IDs, OLLAMA_HOST, MCP) does not enter these requests.
- **Every model call of m03, seed 1, dumped** (`b2_dump.py`: the exact `/api/chat` payload, with messages, tool results, options and `think`): the 8 payloads are **byte-identical** between F1.13 and `dev` (`ai_n44/m03_seed1_payloads_*.json`), and in that run (19:08, after B1) **both** commits produced the same answer, the failing one: the text asks for the supply voltage and the load, but the turn ends with a proposal.

So the difference measured in B1 cannot come from the code. **Post-hoc experiments** (after B1's results; they do not change its verdict), one Ollama server, outcome of m03's first turn:

| Session state | F1.13 code | `dev` code |
|---|---|---|
| B1 (one block per commit, 17:49–19:07) | 10/10 asks | 1/10 asks |
| Warm, right after B1 (payload dump, seed 1) | fails (same text as `dev`) | fails |
| Cold: model unloaded (`keep_alive: 0`) before each block, m03 alone, seeds 1–3, twice per commit | 6/6 ask | 6/6 ask |
| Cold, then B1's sequence i01→m04 at seed 1 | asks | asks |
| Warm: B1's sequence on `dev` at seeds 0–2, then F1.13 on m03 seeds 1–3, no reload | 3/3 ask | 3/3 ask (seeds 0–2) |

Within one session the two commits agree every time; between sessions the outcome of a case flips. The same holds for another case: **m04**, 30/30 in B1 across the three commits, failed 3/3 on `dev` in the last warm session (the turn ended with a proposal). With temperature 0 and a fixed seed, the pinned model's decision on these borderline turns depends on something in the server's state, not on SPADE's request. The mechanism (prompt-cache reuse, slot choice, kernel scheduling) is not established here.

## B3–B5

- **B3:** 12 new cases (6 + 6) were written and committed before any correction (`ai_n44_new_cases.json`, `bb6370e`). They were not run: there is no correction to evaluate.
- **B4:** no correction. The cause is not in SPADE's code, so a change to the assistant (prompt, tools, guards) would be tuning to noise. **Proposal (AI-N48):** compare commits only with interleaved runs in one session (commit A, commit B, A, B… per case), unload the model before each block, report the between-session spread, and treat single-case differences between separate sessions as not evidence. Re-measure B5's whole bench under that protocol before any conclusion on the assistant's quality.
- **B5, polish branch:** same pattern as `dev` (impossible 20/20, asks 20/30 with m03 0/10). It does not regress against `dev` beyond the session effect; whether it improves anything cannot be said with this bench (see AI-N48).

## Status

- **AI-N44: not confirmed (as a regression of SPADE).** The measured drop is attributable to session-level variability of the model server (AI-N48), not to SPADE's code: identical payloads, same outcome per session, flips between sessions.
- **AI-N48 (new, Medium, open):** the assistant's answers are not reproducible across sessions at temperature 0 with a fixed seed; case-level benchmark comparisons between separate runs (F1.13 vs B5 vs B1) are confounded by it.
