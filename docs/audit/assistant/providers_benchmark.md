# Cloud-provider benchmark (round 2026-12-02, task C8)

Protocol: `providers_benchmark_protocol.md` (pre-registered); cases: `providers_benchmark_cases.json`; 5 repetitions per case; cap 2.0 USD per provider (estimated). Run 2026-12-02T13:10:06Z. Everything SPADE produces is SIMULATED.

**not executed: no API keys.** No provider had a key in the environment, so nothing was run and every provider stays **not benchmarked** (D11). To run it, put a key in the environment (for example `export ANTHROPIC_API_KEY=...`) and run `python experiments/benchmark_assistant_providers.py --max-usd 2`.

| Provider | Key | Model | Status | Pass (Wilson 95 %) | Tokens in / out | Spent (estimate) |
|---|---|---|---|---|---|---|
| anthropic | absent | — | not benchmarked | — | — | — |
| openai | absent | — | not benchmarked | — | — | — |
| gemini | absent | — | not benchmarked | — | — | — |
| openai_compatible | absent | — | not benchmarked | — | — | — |
