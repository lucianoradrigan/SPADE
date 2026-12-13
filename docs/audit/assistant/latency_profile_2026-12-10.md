# Latency profile of an assistant turn (2026-12-10, R2)

**Measured before any speed change.** Code: `dev` cd1ec3b, through `experiments/profile_latency.py`, with `qwen3.5:9b` pinned on the system Ollama, `think: true` and `num_ctx` 16384.
- **Requests:** 10 representative ones (theory, overview, configuration, proposal, "not documented"; English and Spanish), × 3 seeds, each in a fresh session.
- Every unit had the model entirely on the GPU: 0 AI-N48 units out of 30.

Everything SPADE produces is simulated.

## Where the time goes

Share of the total turn time, over all 30 units:

| Part | Share |
|---|---|
| Model loading | 0% (the model stayed loaded) |
| Prefill (reading the prompt) | 13% |
| **Thinking** (estimated with the Qwen tokenizer) | **45%** |
| **Visible output** (text and tool-call arguments) | **35%** |
| HTTP and parsing between SPADE and Ollama | 5% |
| SPADE's tools (`search_docs`, the draft, …) | 1% |

**Thinking vs. visible output:** Ollama reports thinking and visible output together as `eval_count`. The split comes from tokenising each call's thinking text and its visible text with the Qwen tokenizer: 7719 thinking tokens and 6140 visible tokens in all.

**What is left over:** guards and post-processing are the turn time minus the model calls and the tools. Their median is 0.0 s, so they are below the resolution of the measurement.

## Per kind of request (medians over 6 units each)

| Kind | Model calls | Turn | Prefill tokens (sum of calls) | Prefill | Thinking | Output | Tools |
|---|---|---|---|---|---|---|---|
| theory | 1.0 | 7.42 s | 1548 | 0.34 s | 3.22 s | 3.6 s | 0.0 s |
| overview | 2.0 | 7.66 s | 3334 | 0.53 s | 2.74 s | 4.33 s | 0.0 s |
| configuration | 6.5 | 15.81 s | 20770 | 2.4 s | 7.97 s | 4.13 s | 0.0 s |
| proposal | 5.0 | 11.87 s | 16141 | 2.27 s | 5.79 s | 2.51 s | 0.0 s |
| not_documented | 4.0 | 5.65 s | 6396 | 0.64 s | 1.66 s | 2.6 s | 0.37 s |

- **Model calls per turn:** median 3.5.
- **Turn:** median 8.31 s, p95 16.71 s.
- A configuration turn calls the model about 6 times. Every call thinks again and reads the whole conversation again; its prefill sums to more than 20,000 tokens.

## The prompt

| Part | Qwen tokens |
|---|---|
| System prompt (`prompts/system_v1.md`) | 707 |
| Every tool schema | 2108 |
| Tool schemas actually sent per mode | question 319, undetermined 531, configuration 1,221, objective 1,574 |
| SPADE's map (v7, 3,863 tokens) | **not in the prompt**. It is in `docs/` and searched on demand; in `dev` it does not exist yet, because the v7 was not merged |

## In the browser (Assistant page, `spade gui`, one run per request)

| Kind | Lang | First visible text | End of the turn |
|---|---|---|---|
| theory | en | 8.6 s | 8.8 s |
| theory | es | 14.7 s | 14.7 s |
| overview | en | 8.0 s | 8.0 s |
| overview | es | 8.3 s | 8.5 s |
| configuration | en | 16.2 s | 16.2 s |
| configuration | es | 11.1 s | 11.1 s |
| proposal | en | 10.7 s | 10.7 s |
| proposal | es | 13.0 s | 13.0 s |
| not_documented | en | 5.8 s | 6.0 s |
| not_documented | es | 6.1 s | 6.3 s |

- **Medians:** first text 9.63 s, end 9.75 s.
- **The page shows the answer at once**, the option adopted on 2026-12-06, so the first text arrives with the end of the turn.
- **Page overhead:** about 1.4 s over the agent's own turn (median 8.3 s on the backend against 9.75 s in the browser). That covers the Streamlit reruns and the render.
- **Not measured:** each Streamlit rerun separately. The browser figure includes them all.

## What this means for R3 (the list of D5)

1. **Generation is about 80 % of the time, and thinking alone 45%.** Selective thinking was tried and failed on 2026-12-06, and D5 forbids repeating it. The lever left is fewer model calls (item 4): each call thinks again.
2. **Prefill is 13%.** A stable prefix (item 3) could save part of it on the calls after a mode change, but making the tool list the same in every mode changes the policy.
3. **The model never had to load** (0 %). `keep_alive` (item 2) helps only after more than 5 minutes idle, which happens in real use, not in a benchmark.
4. **The interface adds about 1.4 s.** Streaming (item 1) would show the first text earlier, but before the guards have checked it.
5. **`num_ctx` (item 6) is not taken.** The longest turn's prompt is well below 16,384 tokens, and the KV-cache size does not set the generation speed.
