# SPADE v0.5.2

Everything SPADE produces is simulated. The assistant is experimental: it runs on a local model (`qwen3.5:9b` through
Ollama) and can be wrong; nothing is launched without your confirmation.

v0.5.2 only corrects texts. The code that simulates, diagnoses and answers is the same as in v0.5.1, and so are the
models, plants, page defaults and trained envelopes.

## Corrected

- **Installation guide:** it still asked for v0.4.1. The installation guide, the beta guide, the invitation and the issue
  template now name v0.5.2.
- **Promoted classifiers:** the notes of the PC and Raspberry Pi 5 classifiers (`2026-11-10_run01`), shown in Model
  Registry and AI Diagnostics, said "NOT promoted". Both have been the promoted models since v0.2.3.
- **README, validation summary and platform status:** they still named the classifiers of 2026-11-04 as the promoted ones.

## Known issues

- The same as in [v0.5.1](RELEASE_NOTES_v0.5.1.md).
- Windows and macOS are tested on GitHub's machines, not on users' computers.
