"""What the Price tab's chart is given (frontend/price_tab_view.py)."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))

import price_tab_view as PV  # noqa: E402

BAR = {"as_of": "2026-12-24", "open": 10.0, "high": 11.0, "low": 9.0, "close": 10.5, "volume": 7}


def test_a_bar_with_no_close_is_left_out_and_a_missing_open_stays_missing():
    assert PV.rows([BAR, {"as_of": "2026-12-25", "close": None}, dict(BAR, open=None)]) == [
        ["2026-12-24", 10.0, 11.0, 9.0, 10.5, 7], ["2026-12-24", None, 11.0, 9.0, 10.5, 7]]


def test_the_status_says_whether_the_price_is_live_or_a_close():
    assert PV.status([BAR], None, {}) == "Close, 24 Dec 2026"
    live = {"market": {"exchange_timezone": "America/New_York"}}
    assert PV.status([BAR], {"last_bar": "2026-12-28 13:56", "complete": False}, live) == (
        "Live, 13:56 New York")
    assert PV.status([], None, {}) == ""


def test_our_target_carries_its_tier_and_a_missing_one_says_why():
    verdict = {"rating": {"forward_12m": 989.4, "tier": {"label": "Tier 2", "grade": "restricted"}}}
    street = {"rows": [{"metric": "PriceTarget", "street": {"value": 1593.5, "low": 1000.0,
                                                           "high": 2000.0}}]}
    out = PV.targets(street, verdict)
    assert (out["ours"]["value"], out["ours"]["tier"]) == (989.4, "Tier 2")
    assert out["street"]["tip"] == "Range 1,000 to 2,000"
    none = PV.targets({}, {"reason": "This company is not modelled"})
    assert none["ours"] is None and none["street"] is None
    assert none["why"]["ours"] == "This company is not modelled"
    assert none["why"]["street"] == "No analysts\u2019 target on file"
    withheld = PV.targets({"target_withheld": "The average mixes two shares"}, {})
    assert withheld["street"] is None
    assert withheld["why"]["street"] == "The average mixes two shares"


def test_the_recorded_values_are_only_the_ones_stated_on_their_day():
    history = {"tier": {"label": "Tier 2"}, "points": [
        {"as_of": "2026-12-23", "fair_value": 138.26, "stated": True},
        {"as_of": "2026-12-24", "fair_value": 99.0, "stated": False},
        {"as_of": "2026-12-25", "fair_value": None, "stated": True}]}
    assert PV.fair_values(history) == [["2026-12-23", 138.26]]
    assert PV.fair_note(history).endswith("It is a Tier 2 value.") and PV.fair_note({}) == ""
