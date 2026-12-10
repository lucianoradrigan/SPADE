"""v0.3.1 (2026-12-08): Streamlit treats a folder named pages/ next to the main script as its old multipage mode until
st.navigation is first called, so the first URL opened directly after a server start (/assistant) ran the page without
app.py (flat menu, narrow layout). The pages live in app_pages/; the browser test opens each one by its URL on a fresh
server (tests/browser/test_gui_cross_os.py)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_pages_folder_next_to_the_main_script():
    # A checkout updated with git pull keeps an untracked pages/__pycache__/ (git does not remove it). Checked on a
    # fresh server on 2026-12-08: with no page script in it, Streamlit falls back to app.py and the pages open
    # correctly, so only a page script there is an error.
    assert not list((ROOT / "src/driveflow/viz/pages").glob("*.py"))
    assert len(list((ROOT / "src/driveflow/viz/app_pages").glob("*.py"))) == 18


def test_every_page_has_its_url_fixed_to_its_file_name():
    from driveflow.viz.app import PAGES

    paths = [p for items in PAGES.values() for p, _, _ in items]
    assert len(paths) == 18 and all(p.startswith("app_pages/") and (ROOT / "src/driveflow/viz" / p).exists() for p in paths)
    assert "url_path=Path(path).stem" in (ROOT / "src/driveflow/viz/app.py").read_text(encoding="utf-8")
