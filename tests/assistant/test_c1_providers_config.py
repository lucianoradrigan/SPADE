"""C1 (round 2026-12-02): configs/assistant_providers.yaml and docs/assistant/PROVIDERS.md agree; every model has a
price with a source and a date; no key is written; Ollama stays the default (D7)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "configs/assistant_providers.yaml").read_text(encoding="utf-8"))
DOC = (ROOT / "docs/assistant/PROVIDERS.md").read_text(encoding="utf-8")


def test_four_providers_with_sources_dates_and_key_variables():
    assert set(CFG["providers"]) == {"anthropic", "openai", "gemini", "openai_compatible"}
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", CFG["checked"])
    for name, p in CFG["providers"].items():
        assert p["sources"] and all(u.startswith("https://") for u in p["sources"].values()), name
        assert p["key_env"] and all(re.fullmatch(r"[A-Z_]+", v) for v in p["key_env"]), name
        assert p["benchmark"] == "not benchmarked", name  # D11 until C8 runs with a key
        for model, price in p["models"].items():
            assert price["input_per_mtok"] > 0 and price["output_per_mtok"] > 0, model
            assert p["price_checked"], name
            assert f"`{model}`" in DOC, model  # every configured model is documented


def test_no_key_and_ollama_is_still_the_default():
    raw = (ROOT / "configs/assistant_providers.yaml").read_text(encoding="utf-8")
    assert not re.search(r"sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{30,}", raw)
    assert yaml.safe_load((ROOT / "configs/assistant.yaml").read_text(encoding="utf-8"))["runtime"] == "ollama"


def test_the_doc_says_what_spade_does_not_do_with_sources():
    assert "## What SPADE does not do" in DOC
    sec = DOC[DOC.index("## What SPADE does not do"):]
    assert "https://code.claude.com/docs/en/legal-and-compliance" in sec and "claude -p" in sec and "not benchmarked" in DOC
