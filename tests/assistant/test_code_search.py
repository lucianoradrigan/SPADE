"""search_code, the platform knowledge base and the code-change guard (Luciano, 2026-12-07: the assistant must know where
to look in SPADE's code, and code-change requests get a proposal). Scripted model replies, no Ollama."""

import json
from pathlib import Path

from driveflow.assistant import catalog, code_search, guardrails, objective, tools
from driveflow.assistant.cards import card_from_tool
from driveflow.assistant.core import llm
from driveflow.assistant.core.loop import DEFAULT_GUARDS, Agent

ROOT = Path(__file__).resolve().parents[2]
ALL = tools.CONFIG_TOOLS + objective.OBJECTIVE_TOOLS + catalog.CATALOG_TOOLS + code_search.CODE_TOOLS


def test_definitions_are_found_with_file_and_line():
    r = code_search.search_code(None, "_sidebar_status queue_summary")
    cites = {h["name"]: h["cite"] for h in r["hits"]}
    assert cites["_sidebar_status"].startswith("src/driveflow/viz/app.py:") and cites["queue_summary"].startswith("src/driveflow/viz/adapters/jobs_adapter.py:")
    r = code_search.search_code(None, "extract_quantities parse_number to_si")
    assert {h["name"] for h in r["hits"]} >= {"extract_quantities", "parse_number", "to_si"}
    assert any(h["name"] == "PAGES" for h in code_search.search_code(None, "PAGES navigation")["hits"])


def test_only_the_repository_source_is_read():
    files = {e[0] for e in code_search._index()}
    assert files and all(f.startswith(code_search.ROOTS) for f in files)
    assert not any(f.startswith(("tests/", "docs/", ".venv")) for f in files)


def test_search_code_results_are_cards_with_their_source():
    cards = card_from_tool("search_code", {"query": "update_draft"}, code_search.search_code(None, "update_draft"))
    assert cards[0]["source"].startswith("src/driveflow/assistant/tools.py:")


def test_a_claim_of_a_code_change_is_replaced_by_the_proposal_sentence():
    text, n = guardrails.bound_change_claims("He añadido un índice buscable en documentation.py. Prueba con una consulta vacía.", "es")
    assert n == 1 and "He añadido" not in text and text.endswith(guardrails.PROPOSAL_ONLY["es"]) and "Prueba con una consulta vacía." in text
    assert guardrails.bound_change_claims("Propongo añadir un índice en documentation.py.", "es") == ("Propongo añadir un índice en documentation.py.", 0)


def test_in_question_mode_the_loop_applies_the_guard():
    def reply(content="", *calls):
        msg = {"role": "assistant", "content": content, **({"tool_calls": list(calls)} if calls else {})}
        return {"request": {"messages": [], "tools": [], "seed": 0}, "reply": {"message": msg, "prompt_eval_count": 3, "eval_count": 2}}

    call = {"function": {"name": "search_code", "arguments": {"query": "documentation view"}}}
    a = Agent(llm.ReplayClient({"format": 1, "exchanges": [reply("", {"function": {"name": "set_mode", "arguments": {"mode": "question"}}}, call),
                                                           reply("I added a searchable index to the Documentation view.")]}, strict=False),
              ALL, guards=DEFAULT_GUARDS)
    res = a.user_turn("Add a searchable page-title index to the Documentation view.")
    assert "I added" not in res.text and guardrails.PROPOSAL_ONLY["en"] in res.text
    assert any(c["tool"] == "search_code" for c in res.cards)


def test_the_knowledge_base_has_only_train_items():
    sp = json.loads((ROOT / "docs/audit/assistant/f1_15_platform_eval/split.json").read_text())["split"]
    kb = (ROOT / "docs/assistant/platform_knowledge.md").read_text(encoding="utf-8")
    ids = [line.split(" ")[1] for line in kb.splitlines() if line.startswith("## Q")]
    assert ids and all(sp[i] == "train" for i in ids)
