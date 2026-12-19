"""Plan 2026-12-19, F0.3: what the user reads. Human names with units, never field identifiers; numbered lists stay
well formed; sources are ranked and folded; the frozen-v1 card only when the user asked about v1."""

import yaml

from driveflow.assistant import answer, cards, field_names, guardrails
from driveflow.viz.views import assistant as view


def test_every_catalog_field_has_a_human_name_in_both_languages():
    cat = yaml.safe_load(field_names.CATALOG.read_text(encoding="utf-8"))["fields"]
    table = yaml.safe_load(field_names.TABLE.read_text(encoding="utf-8"))["fields"]
    assert set(cat) <= set(table)
    assert all(v.get("en") and v.get("es") for v in table.values())


def test_identifiers_become_human_names_with_units():
    out = field_names.humanize("omega_ref_rad_s = 200, `load_torque_nm` = 4, duration_s = 0.5 (SPADE default: runner.X)", "es")
    assert out == "velocidad de referencia (rad/s) = 200, par de carga (N·m) = 4, duración (s) = 0.5 (SPADE default)"
    assert "_" not in field_names.humanize("dc_nominal_overrides.torque", "en")


def test_a_list_marker_is_part_of_its_item():
    us = answer.units("Pasos:\n1. Abre la página.\n2. Pulsa Simulate.")
    assert [u for u, _ in us] == ["Pasos:", "1. Abre la página.", "2. Pulsa Simulate."]


def test_removing_an_item_keeps_the_list_well_formed():
    t = "Pasos:\n1. Abre la página DC Motor.\n2. Llama a propose_experiments.\n3. Pulsa Simulate.\n\nListo."
    out = answer.renumber(guardrails.strip_internal_names(t, "es")[0])
    assert "1. Abre la página DC Motor.\n2. Pulsa Simulate.\n\nListo." in out


def test_repeated_numbers_are_renumbered():
    assert answer.renumber("1. a\n1. b\n1. c") == "1. a\n2. b\n3. c"


def test_sources_carry_their_relevance_and_have_a_human_title():
    res = {"query": "x", "hits": [{"file": "docs/VALIDATION_SUMMARY.md", "section": "S", "snippet": "a", "score": 10},
                                  {"file": "docs/INSTALL.md", "section": "T", "snippet": "b", "score": 2}]}
    cs = cards.card_from_tool("search_docs", {}, res)
    assert [c["relevance"] for c in cs] == [1.0, 0.2]
    assert [c for c in cs if c["relevance"] >= view.SOURCE_RELEVANCE] == cs[:1]
    from driveflow.assistant.catalog import doc_title

    assert not doc_title("docs/VALIDATION_SUMMARY.md").endswith(".md")


def test_the_frozen_v1_card_only_when_the_user_asked_about_v1():
    assert view.V1_ASKED.search("simula el pmg132 v1 congelado")
    assert not view.V1_ASKED.search("cómo uso el motor DC? qué parámetros pongo?")
