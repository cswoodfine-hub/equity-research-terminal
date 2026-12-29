"""The page never moves: every tab ends where the window does (frontend/assets/fixedpage.css),
and Themes and Runway, the two that ran furthest past it, are one screen each."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONT))

import cohort_page  # noqa: E402
import theme  # noqa: E402

CSS = (FRONT / "assets" / "fixedpage.css").read_text()
APP = (FRONT / "streamlit_app.py").read_text()


def test_the_page_is_locked_to_the_window_and_its_content_can_still_be_reached():
    assert CSS in theme.css()
    wide = CSS[CSS.index("@media (min-width: 900px)"):]
    assert re.search(r'\[data-testid="stMain"\] \{ overflow: hidden !important; \}', wide)
    # A tab taller than the window moves inside its own panel; nothing is cut off.
    panel = wide[wide.index('[data-baseweb="tab-panel"]:not([hidden])'):]
    assert "overflow-y: auto" in panel[:panel.index("}")]
    # Never sideways, a phone included.
    assert '[data-testid="stMain"] { overflow-x: hidden !important; }' in CSS[:CSS.index("@media")]


def test_the_containers_the_stylesheet_names_are_the_ones_the_app_draws():
    assert 'key="company_tabs"' in APP
    assert 'key="fx_page"' in (FRONT / "strategy_page.py").read_text()
    strategy = (FRONT / "strategy_page.py").read_text()
    for name in ("market", "gate", "map", "pairs"):
        assert f'key="fx_pane_{name}"' in strategy, name


def test_a_brief_says_who_wrote_it_and_whether_it_is_current():
    note = lambda body: f"<p>{body}</p>"                                    # noqa: E731
    assert cohort_page.brief_for_frame({"theme": "RNA", "body": "", "model": None}, note) == {}
    got = {"body": "Words.", "model": "m1", "generated_at": "2026-12-29T10:11:12"}
    now = cohort_page.brief_for_frame({**got, "freshness": "current"}, note)
    assert now["html"] == "<p>Words.</p>" and now["by"] == "m1, 2026-12-29 10:11 UTC"
    assert now["warn"] == ""
    assert "Outdated" in cohort_page.brief_for_frame({**got, "freshness": "outdated"}, note)["warn"]
    assert "cannot be checked" in cohort_page.brief_for_frame(got, note)["warn"]


def _drawn(monkeypatch):
    shown = {}
    monkeypatch.setattr(cohort_page.companypage, "show",
                        lambda page, payload, key: shown.update({page: payload}))
    return shown


def test_themes_hands_the_frame_every_theme_with_its_programmes(monkeypatch):
    shown = _drawn(monkeypatch)
    monkeypatch.setattr(cohort_page.st, "session_state", {})
    answers = {"/themes": {"themes": [{"theme": "RNA"}, {"theme": "Gene therapy"}], "coverage": {"assets": 3}},
               "/themes/RNA": {"assets": [1]}, "/themes/Gene%20therapy": {"assets": [2]},
               "/themes/RNA/brief": {"body": ""}, "/themes/Gene%20therapy/brief": {"body": "B"}}
    cohort_page.themes("http://x", lambda _b, path: answers[path], None, str)
    assert shown["themes"]["details"] == {"RNA": {"assets": [1]}, "Gene therapy": {"assets": [2]}}
    assert shown["themes"]["briefs"]["RNA"] == {} and shown["themes"]["briefs"]["Gene therapy"]["html"] == "B"
    json.dumps(shown["themes"])


def test_runway_hands_the_frame_the_rows_as_the_api_gave_them(monkeypatch):
    shown = _drawn(monkeypatch)
    rows = [{"ticker": "SANA", "runway_months": 10.3}]
    cohort_page.runway("http://x", "SANA", lambda _b, _p: rows, "2026-12-29")
    assert shown["runway"] == {"rows": rows, "ticker": "SANA", "today": "2026-12-29"}


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_frame_parses_and_knows_the_two_pages():
    folder = FRONT / "components" / "companypage"
    subprocess.run(["node", "--check", str(folder / "cohort.js")], check=True)
    assert "themes: cohort, runway: cohort" in (folder / "main.js").read_text()
    assert "cohort.css" in (folder / "index.html").read_text()


def test_our_value_is_gold_and_our_target_takes_its_direction():
    folder = FRONT / "components"
    price, small, card = ((folder / p).read_text() for p in (
        "companypage/price.js", "companypage/smallcharts.js", "universeboard/card.js"))
    assert 'OURS = "#F2C14E"' in price and 'OUR = "#F2C14E"' in card
    # The 12-month target: green above the price, red below it, the same two on each chart.
    rule = '(value < now ? "#E07C65" : "#62B08F")'
    assert rule in (folder / "companypage/core.js").read_text()
    assert rule.replace("value", "v") in card
    for text in (price, small):
        assert 'k === "ours" ? C.aimInk(v, now) : STREET' in text
    # A reader's own drawing never opens in the colour of our value.
    pens = re.search(r"const PENS = (\[.*?\]);", price)
    assert "#F2C14E" not in json.loads(pens[1])
