"""What the Trading board's frame is given (frontend/trading_tab_view.py), from stand-in
reads. Pure functions, so no API and no book."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONTEND))

import trading_tab_page as page        # noqa: E402
import trading_tab_view as V           # noqa: E402

BOARD = FRONTEND / "components" / "tradingboard"
TODAY = dt.date(2026, 12, 29)


def prices(closes, start=dt.date(2026, 11, 2), volume=1000):
    return {"currency": "USD", "points": [
        {"as_of": (start + dt.timedelta(days=i)).isoformat(), "open": c, "high": c * 1.01,
         "low": c * 0.99, "close": c, "volume": volume} for i, c in enumerate(closes)]}


# --- the panels and the frame agree ---------------------------------------------------
def test_every_panel_is_drawn_by_the_frame_and_every_read_it_needs_is_made():
    drawn = "".join((BOARD / name).read_text() for name in ("opportunities.js", "panels.js"))
    for key, (name, group, needs, source) in V.PANELS.items():
        if key != "ask":
            assert re.search(rf"export function {key}\(", drawn), key
        assert name and group and source.endswith("."), key
        assert not set(needs) - set(page.READS) - set(page.SHARED), key
    assert set(V.UNNAMED) <= set(V.PANELS)


def test_the_copy_keeps_the_house_style():
    said = json.dumps(V.registry(), ensure_ascii=False).lower()
    for word in ("—", "additionally", "highlight", "underscore", "pivotal", "showcase", "testament"):
        assert word not in said
    code = "".join(p.read_text() for p in BOARD.glob("*.js"))
    assert "—" not in code


# --- prices ---------------------------------------------------------------------------
def test_a_share_under_a_dollar_keeps_its_places_and_no_price_is_no_price():
    assert [V.paid(x) for x in (0.04123, 12.346, None, True)] == [0.0412, 12.35, None, None]
    assert V.num(float("nan")) is None and V.rnd(None) is None


def test_a_return_runs_from_the_last_close_on_or_before_the_day_the_span_began():
    rows = [["2026-11-27", 0, 0, 0, 100.0, 1, 50.0], ["2026-12-21", 0, 0, 0, 110.0, 1, 50.0],
            ["2026-12-28", 0, 0, 0, 121.0, 1, 55.0]]
    got = {name: (share, fund) for name, share, fund in V.returns(rows)}
    assert got["1 week"] == (0.1, 0.1) and got["1 month"] == (0.21, 0.1)
    assert got["1 year"] == (None, None)
    assert V.returns([]) == [] and V.back("2026-03-31", months=1) == "2026-02-28"


def test_a_day_with_nothing_on_file_has_no_reason_given():
    rows = [["2026-12-01", 0, 0, 0, 100.0, 1, 50.0], ["2026-12-02", 0, 0, 0, 80.0, 1, 50.0],
            ["2026-12-03", 0, 0, 0, 88.0, 1, 50.0]]
    story = [{"title": "Trial fails", "date": "2026-12-01", "url": "https://example.com/a"}]
    big = V.largest_days(rows, [], [], story, [])
    assert [(b["d"], b["m"]) for b in big] == [("2026-12-02", -0.2), ("2026-12-03", 0.1)]
    assert big[0]["why"][0]["l"] == "Trial fails" and big[1]["why"] is None


# --- a company ------------------------------------------------------------------------
def test_a_company_with_nothing_on_file_still_builds_and_makes_nothing_up():
    out = V.company("AAA", "Alpha", "biotech", {}, TODAY)
    assert out["daily"] == [] and out["next"] == [] and out["ours"] is None and out["runway"] is None
    assert out["bm"] == "XBI" and out["street"]["v"] is None and out["off"] == {}
    json.dumps(out, allow_nan=False)


def test_our_target_is_drawn_only_where_the_share_can_be_rated():
    got = {"prices": prices([100.0] * 30), "value": {"rating": {"ok": True, "forward_12m": 140.0}}}
    assert V.company("AAA", "Alpha", "pharma", got, TODAY)["ours"] == 140.0
    got["value"]["rating"]["ok"] = False
    assert V.company("AAA", "Alpha", "pharma", got, TODAY)["ours"] is None


def test_a_pinned_price_panel_is_the_chart_and_nothing_else():
    out = V.company("AAA", "Alpha", "pharma", {"prices": prices([10.0, 11.0])}, TODAY, whole_page=False)
    assert out["whole"] is False and len(out["daily"]) == 2 and "report" not in out


def test_a_read_that_did_not_come_back_is_named_and_is_not_a_gap_in_the_record():
    got = V.off({}, late={"news"}, failed={"runway", "holders"})
    assert got["news"] == "late" and got["cash"] == "failed" and got["owners"] == "failed"
    assert "price" not in got


# --- boards ---------------------------------------------------------------------------
def test_a_board_saved_on_the_older_page_opens_as_bands_and_drops_what_is_gone():
    old = {"panels": [
        {"panel": "price", "ticker": None, "x": 0, "y": 0, "w": 8, "h": 10},
        {"panel": "news", "ticker": "AZN", "x": 8, "y": 0, "w": 4, "h": 10},
        {"panel": "position", "ticker": None, "x": 0, "y": 10, "w": 6, "h": 5},
        {"panel": "strategy_growth", "ticker": None, "x": 0, "y": 10, "w": 12, "h": 6}]}
    assert V.board_tree(old) == {"t": "c", "w": [10, 6], "k": [
        {"t": "r", "w": [8, 4], "k": [{"p": "price", "c": None, "o": {}}, {"p": "news", "c": "AZN", "o": {}}]},
        {"p": "growth", "c": None, "o": {}}]}
    assert V.board_tree({"panels": []}) is None and V.board_tree(None) is None


def test_a_saved_tree_opens_as_it_was_less_a_panel_the_page_no_longer_has():
    tree = {"t": "r", "w": [60, 40], "k": [{"p": "price", "c": None, "o": {}}, {"p": "gone", "c": None, "o": {}}]}
    assert V.board_tree({"tree": tree}) == {"p": "price", "c": None, "o": {}}
    kept = V.saved_layout({"t": "r", "w": [1, 1], "k": [{"p": "price", "c": "AZN"}, {"p": "ask", "c": None}]})
    assert kept["panels"] == [{"panel": "price", "ticker": "AZN"}, {"panel": "ask", "ticker": None}]


def test_the_model_is_told_the_company_panels_and_never_the_funnel_or_a_stray():
    asked = [{"p": "funnel"}, {"p": "ask"}, {"p": "news", "c": "AZN"}, {"p": "price", "c": "x; rm"}, "no", {"p": "nope"}]
    assert V.showing(asked, "LLY") == [{"panel": "news", "ticker": "AZN"}, {"panel": "price", "ticker": "LLY"}]
    assert V.showing("no", "LLY") == []
