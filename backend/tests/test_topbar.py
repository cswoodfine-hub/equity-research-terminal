"""The top bar (topbar.py, assets/topbar.css): what each control says, in words and in order.

The builders are pure, so they are read here with no app. The app's own side, a company and
an engine picked from the bar, is in test_company_home.py.
"""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import theme  # noqa: E402
import topbar as TB  # noqa: E402

BOOK = [{"ticker": "ALT", "name": "Altimmune, Inc.", "engine": None},
        {"ticker": "AZN", "name": "AstraZeneca PLC", "engine": "pharma"},
        {"ticker": "KRYS", "name": "Krystal Biotech, Inc.", "engine": "cellgene"},
        {"ticker": "PFE", "name": "Pfizer Inc.", "engine": "pharma"},
        {"ticker": "VKTX", "name": "Viking Therapeutics, Inc.", "engine": "biotech"}]
CSS = (FRONTEND / "assets" / "topbar.css").read_text()
BARE = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)


# ------------------------------------------------------------------ the company
def test_the_list_holds_every_company_by_engine_and_then_those_on_none():
    assert [c["ticker"] for c in TB.in_order(BOOK)] == ["AZN", "PFE", "VKTX", "KRYS", "ALT"]


def test_a_line_of_the_list_can_be_found_by_ticker_or_name():
    assert TB.option(BOOK[1]) == "AZN · AstraZeneca PLC"
    assert TB.option({"ticker": "NEW", "name": None}) == "NEW"


@pytest.mark.parametrize("row, said", [
    ({"is_sec_filer": 1, "is_foreign_private_issuer": 1}, "20-F filer"),
    ({"is_sec_filer": 1}, "10-K filer"),
    ({"is_sec_filer": 0, "lei": "549300J4U55H3WP1XT59"}, "ESEF filer"),
    ({"is_sec_filer": 0}, "not an SEC filer"),
])
def test_the_filing_basis(row, said):
    assert TB.filer(row) == said


def test_the_company_says_its_listing_and_the_currency_it_is_quoted_in():
    row = {"ticker": "AZN", "name": "AstraZeneca <PLC>", "primary_exchange": "London",
           "is_sec_filer": 1, "is_foreign_private_issuer": 1}
    drawn = TB.company(row, "USD")
    assert "<small>London · 20-F filer · USD</small>" in drawn
    assert "quoted in USD" in drawn and "AstraZeneca &lt;PLC&gt;" in drawn
    # No price on file: the currency is left out, never guessed.
    assert "<small>London · 20-F filer</small>" in TB.company(row, None)


# ------------------------------------------------------------------- the engine
def test_the_engine_list_counts_each_engine_and_ends_on_the_lab_and_the_dial():
    assert TB.engine_options(BOOK, "pharma") == {
        "pharma": "Big pharma · 2", "biotech": "Biotech · 1", "cellgene": "Cell and gene · 1",
        "strategy": "Strategy lab", "dial": "Engine dial"}


def test_a_company_on_no_engine_has_a_line_for_where_it_is():
    listed = TB.engine_options(BOOK, "")
    assert next(iter(listed.items())) == ("", "Whole universe · 5")
    assert "Whole universe" in TB.engine("")


@pytest.mark.parametrize("engine, last, opens", [
    ("pharma", "PFE", "PFE"),        # where the reader left it
    ("pharma", None, "AZN"),         # the house default, where it is one of the engine's
    ("biotech", "AZN", "VKTX"),      # neither is: the engine's first
    ("nothing", None, None),
])
def test_an_engine_opens_where_it_was_left(engine, last, opens):
    assert TB.opening(BOOK, engine, last, "AZN") == opens


# ------------------------------------------------------------- the last refresh
@pytest.mark.parametrize("run, tone, short, word", [
    ({"finished_at": "2026-12-28 07:20:48", "status": "complete"}, "ok", "28 Dec, 07:20", ""),
    ({"finished_at": "2026-12-28 07:20:48", "status": "partial"}, "part", "28 Dec, 07:20",
     "partial"),
    ({"finished_at": "2026-12-28 07:20:48", "status": "failed"}, "bad", "28 Dec, 07:20",
     "failed"),
    ({"started_at": "2026-12-28 07:20:48", "status": "running"}, "part", "28 Dec, 07:20",
     "running"),
    ({}, "bad", "never", ""), (None, "bad", "never", ""),
])
def test_the_last_refresh_in_a_few_words(run, tone, short, word):
    state = TB.run_state(run)
    assert (state["tone"], state["short"], state["word"]) == (tone, short, word)


def test_a_refresh_from_here_names_each_source_that_failed_in_its_own_words():
    last = {"id": 9, "status": "partial", "detail": {"sources": [
        {"source": "prices", "errors": ["429 <slow down>"], "rows_fetched": 12},
        {"source": "trials", "errors": []},
        {"source": "news", "errors": list("abcdef"), "rows_fetched": 0}]}}
    said = TB.run_notes({"finished_at": "2026-12-28 07:20:48", "status": "partial"}, last)
    assert "prices<small>12 rows kept</small>" in said and "429 &lt;slow down&gt;" in said
    assert "and 2 more" in said and "trials" not in said
    assert "failed: no route" in TB.run_notes(None, None, "no route")


def test_a_run_read_from_the_book_says_where_the_sources_are():
    partial = TB.run_notes({"finished_at": "2026-12-28 07:20:48", "status": "partial"}, None)
    assert "a refresh started from here" in partial and "Book and data" not in partial
    clean = TB.run_notes({"finished_at": "2026-12-28 07:20:48", "status": "complete"}, None)
    assert "started from here" not in clean


# --------------------------------------------------------------- the stylesheet
def test_the_page_carries_the_stylesheet_and_every_colour_is_a_token():
    assert CSS in theme.css()
    values = [d.split(":", 1)[1] for body in re.findall(r"\{([^{}]*)\}", BARE)
              for d in body.split(";") if ":" in d]
    assert not [v for v in values if re.search(r"#[0-9A-Fa-f]{3,8}\b|\brgba?\(", v)]


def test_every_property_it_reads_is_defined():
    used = set(re.findall(r"var\(\s*(--[\w-]+)", BARE))
    missing = [name for name in used if not re.search(rf"{name}\s*:", theme.css())]
    assert not missing


def test_the_three_controls_stay_reachable_by_keyboard():
    """Each widget is laid over its label unseen, so its focus has to show on the bar."""
    for key in ("company_pick", "engine_switch", "topbar_run"):
        assert f"st-key-{key}" in BARE
    assert ":focus-within" in BARE or ":focus-visible" in BARE
