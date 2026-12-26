"""AI-N55 v7 (Luciano's D5 of 2026-12-09): SPADE's map is generated from the code; Spanish names come from a fixed table
(configs/assistant_synonyms.yaml), never from the LLM; search_docs expands a query that names a map entry."""

import ast
import json
import subprocess
import sys
from pathlib import Path

from driveflow.assistant import catalog, objective, spade_map, tools
from driveflow.assistant.core.loop import SET_MODE

REPO = Path(__file__).resolve().parents[2]


def test_the_committed_map_is_what_the_code_gives_today():
    entries = spade_map.build()
    assert spade_map.MAP_MD.read_text(encoding="utf-8") == spade_map.render_md(entries), "run python scripts/build_spade_map.py"
    assert spade_map.MAP_JSON.read_text(encoding="utf-8") == spade_map.render_json(entries), "run python scripts/build_spade_map.py"
    r = subprocess.run([sys.executable, "scripts/build_spade_map.py", "--check"], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_map_covers_every_page_plant_controller_job_and_tool():
    from driveflow.datagen.plant_catalog import NATIVE_PLANTS
    from driveflow.datagen.scenario import Scenario
    from driveflow.jobs.handlers import HANDLERS

    e = spade_map.build()
    tree = ast.parse((REPO / "src/driveflow/viz/app.py").read_text(encoding="utf-8"))
    pages = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PAGES")
    assert [x["file"] for x in e if x["kind"] == "page"] == [f"src/driveflow/viz/{p}" for items in pages.values() for p, _t, _i in items]
    assert len([x for x in e if x["kind"] == "page"]) == 19
    assert {x["name"] for x in e if x["kind"] == "plant"} == set(NATIVE_PLANTS)
    assert {x["name"] for x in e if x["kind"] == "controller"} == {c for c, _p in Scenario._VALID_PAIRS}
    assert {x["name"] for x in e if x["kind"] == "job"} == set(HANDLERS)
    agent_tools = {t.name for t in [SET_MODE, *tools.CONFIG_TOOLS, *objective.OBJECTIVE_TOOLS, *catalog.CATALOG_TOOLS]}
    assert {x["name"] for x in e if x["kind"] == "tool"} == agent_tools
    pkgs = {p.name for p in (REPO / "src/driveflow").iterdir() if (p / "__init__.py").exists()}
    assert {x["name"].split(".", 1)[1] for x in e if x["kind"] == "module"} == pkgs
    assert all(x["url"] == ("/" if x["name"] == "Overview" else "/" + Path(x["file"]).stem) for x in e if x["kind"] == "page")


def test_every_entry_has_a_spanish_name_from_the_fixed_table():
    e = spade_map.build()
    syn = spade_map.synonyms()
    assert all(x["es"] for x in e), [x["id"] for x in e if not x["es"]]
    assert set(syn) == {x["id"] for x in e}, set(syn) ^ {x["id"] for x in e}
    assert "configs/assistant_synonyms.yaml" in spade_map.MAP_MD.read_text(encoding="utf-8")


def test_the_map_is_compact():
    assert len(spade_map.MAP_MD.read_text(encoding="utf-8")) < 20_000  # about 5 000 tokens: fits the 16 384-token context


def test_s06_the_experiment_history_question_finds_experiment_runs():
    """F1.14 v6 s06: "¿Dónde veo el historial de experimentos?" (the model's query was "historial de experimentos history
    experiments log") found nothing; SPADE has the page Experiment Runs."""
    for q in ("historial de experimentos history experiments log", "¿Dónde veo el historial de experimentos?", "historial de experimentos"):
        r = catalog.search_docs(None, q)
        assert "Experiment Runs" in r["expanded_with"], q
        first = r["hits"][0]
        assert first["file"] == "docs/assistant/SPADE_MAP.md" and "**Experiment Runs**" in first["snippet"] and "/experiment_runs" in first["snippet"], q
    assert catalog.explain_spade(None, "historial de experimentos")["entries"][0]["id"] == "experiment_runs"


def test_expansion_is_deterministic_and_bounded():
    q = "¿Dónde veo el historial de experimentos?"
    assert spade_map.expansions(q) == spade_map.expansions(q) == ["Experiment Runs", "experiment history", "run history"]
    assert spade_map.expansions("Simulate the stock DC motor with PI at 100 rad/s.")[:1] == ["dc_perm_ex_v2"]  # longest alias first
    assert spade_map.expansions("Does SPADE have a Modbus interface?") == []
    for short in ("runs", "chat", "docs", "MPC"):  # a single short word does not trigger an expansion
        assert spade_map.expansions(f"what about {short}") == [], short
    r = catalog.search_docs(None, "historial de experimentos history experiments log")
    assert len(r["hits"]) <= catalog.MAX_HITS


def test_a_feature_that_does_not_exist_is_still_not_found():
    r = catalog.search_docs(None, "Modbus interface")
    assert r["hits"] == [] and "expanded_with" not in r


def test_evaluation_reports_are_not_searched():
    for f in ("docs/audit/assistant/ai_n55_robustness_results_v6.md", "docs/audit/assistant/ai_n55_robustness_v6_criteria.md",
              "docs/audit/assistant/model_selection_2026-12-08_criteria.md", "docs/audit/assistant/platform_retrain_v2_criteria.md"):
        assert catalog.EXCLUDED_DOCS.match(f), f
    assert not catalog.EXCLUDED_DOCS.match("docs/assistant/SPADE_MAP.md")


def test_the_map_json_lists_its_counts():
    d = json.loads(spade_map.MAP_JSON.read_text(encoding="utf-8"))
    # hotfix v0.4.1 (H6): the features without a page of their own (catalog kind "feature") are in the map too
    assert d["counts"] == {"page": 19, "feature": 11, "module": d["counts"]["module"], "plant": 7, "controller": 5, "job": 11, "tool": 18}
