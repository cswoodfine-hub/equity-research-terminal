"""Book and data's markup (book_data_view.py): pure builders on /book/data's answer."""

import ast
import html
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
BUILDERS = FRONTEND / "book_data_view.py"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import book_data_view as V  # noqa: E402

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _visible(markup):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


PAYLOAD = {
    "sources": {"run": {"id": 129, "started_at": "2026-11-21 16:20:46", "status": "partial"},
                "families": [
                    {"key": "markets", "label": "Prices and markets", "from": "Yahoo",
                     "cadence": "every run", "rows": 778285, "state": "ok", "not_ok": [],
                     "sources": [{"source": "prices", "rows": 778285, "state": "ok"}]},
                    {"key": "payers", "label": "Payers", "from": "CMS", "cadence": "on release",
                     "rows": 0, "state": "bad", "not_ok": ["partd_formulary"],
                     "sources": [{"source": "partd_formulary", "rows": 0, "state": "failed",
                                  "error": "403 Forbidden"}]}]},
    "tiles": [
        {"key": "valued", "label": "companies with a fair value", "count": 36, "whole": 75,
         "state": "warn", "items": [{"ticker": "ALT", "why": "not read yet"}],
         "not_computed": 0, "note": "recorded 2026-11-24"},
        {"key": "unmodelled", "label": "revenue carried at nothing", "count": None,
         "whole": None, "value": 10400.0, "unit": "musd", "state": "pending",
         "items": [], "not_computed": 70},
    ]}


def test_the_builders_touch_no_streamlit_network_or_clock():
    tree = ast.parse(BUILDERS.read_text(), feature_version=(3, 9))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert not imported & {"streamlit", "urllib", "requests", "os", "time", "datetime"}


def test_sources_run_in_order_and_a_family_that_is_not_clean_names_its_sources():
    text = _visible(V.source_cards(PAYLOAD))
    assert text.index("Prices and markets") < text.index("Payers")
    assert "778,285 rows read" in text and "Not clean: partd_formulary" in text
    assert "fetched nothing and erred: 403 Forbidden" in text
    assert 'class="bd-card bad"' in V.source_cards(PAYLOAD)
    assert "run 129" in _visible(V.run_line(PAYLOAD))


def test_a_tile_is_a_count_over_its_whole_and_a_pending_one_says_so():
    markup = V.tiles_html(PAYLOAD)
    text = _visible(markup)
    assert "36 /75 companies with a fair value" in text
    assert "$10.4bn" in text and "70 companies' reads not computed yet" in text
    assert 'class="bd-tile warn"' in markup and 'class="bd-tile pending"' in markup
    assert "<details" in markup and "ALT" in text
    assert V.tiles_html({}) == "" and V.source_cards({}) == ""


def test_every_word_keeps_the_house_style():
    for markup in (V.source_cards(PAYLOAD), V.tiles_html(PAYLOAD), V.run_line(PAYLOAD)):
        text = _visible(markup).lower()
        assert "—" not in text and not [b for b in BANNED if b in text]
