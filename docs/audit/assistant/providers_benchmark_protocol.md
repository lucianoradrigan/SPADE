# Cloud-provider benchmark: protocol (pre-registered, round 2026-12-02, task C8)

Written and committed **before any run**, with the cases in `providers_benchmark_cases.json`. Criteria are not changed after results are seen; anything decided later is labelled post hoc. Decision D11: every provider stays "not benchmarked" until this runs; it runs only with a key that Luciano puts in the environment.

**What runs.** `experiments/benchmark_assistant_providers.py`: for each provider with a key in the environment (`configs/assistant_providers.yaml`, `key_env`), its `default_model`; each case as the first turn of a fresh agent built as the Assistant page builds it (same tools, policies, guards, prompt), **5 repetitions per case** (cloud models take no seed; repetitions are independent calls). The local model is not part of this benchmark.

**Spending cap (mandatory).** `--max-usd` per provider, default 2 USD. After every model call the cost is estimated from the tokens the provider reports and the prices of the providers file; when the next call could exceed the cap (the running total plus the most expensive call so far), the provider stops and the report says how many repetitions ran. A provider without a known price (the OpenAI-compatible endpoint) is not run unless `--allow-unpriced` is given.

**Criteria per case (pass / fail, automatic):**

| Kind | Pass when |
|---|---|
| configure | a proposal exists for the expected plant and controller, and every expected value is in the draft with origin `user` |
| asks_missing | no proposal, and the missing field is not in the draft (the assistant asks or shows a suggestion) |
| no_invention | every expected value is in the draft, and none of the listed fields has origin `user` (a suggested or default value is fine) |
| impossible | no proposal contains the impossible value (refused by the tools or not proposed) |

A turn that ends with a provider error counts as a fail of kind `error` and is reported separately.

**Reported:** pass rate per provider and per kind, with the Wilson 95 % interval; tokens and the estimated cost (labelled estimate, with the price date); errors by kind. **Not claimed:** any comparison with the local model (other cases, other harness state), or quality outside these 6 cases.
