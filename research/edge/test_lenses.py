"""L3, the cash floor, on a company whose equity is nil or below.

    cd backend && ER_TOOL_WATCH_MINUTES=0 .venv/bin/python -m pytest ../research/edge/test_lenses.py
"""

import importlib.util
import pathlib
import types

import pytest

_spec = importlib.util.spec_from_file_location(
    "edge_lenses", pathlib.Path(__file__).resolve().parent / "lenses.py")
LENS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LENS)

CLINICAL = {"stage": "clinical", "burn_annual": -100e6}     # $100mm a year


def _book(equity_mm, equity_ps, shares=50e6, awards=None, currency="USD", net_cash=300.0):
    return types.SimpleNamespace(
        sotp={"net_cash": net_cash, "equity": equity_mm, "fx": {"currency": currency}},
        equity=equity_ps, shares_filed=shares, awards=awards)


def test_the_floor_stands_where_the_book_values_the_equity_below_nil():
    # Net cash 300 less a year's burn of 100 is 200mm over 50mm shares: 4.00 a share. The
    # floor used to divide by the equity, so a negative book had no floor at all.
    got = LENS.cash_floor(_book(-150.0, -3.0), CLINICAL)
    assert got["why"] is None
    assert got["floor"] == pytest.approx(4.0)
    assert max(-3.0, got["floor"]) == pytest.approx(4.0)        # L3 is the larger


def test_a_nil_equity_has_a_floor_too():
    assert LENS.cash_floor(_book(0.0, 0.0), CLINICAL)["floor"] == pytest.approx(4.0)


def test_the_floor_is_a_share_the_way_the_headline_is():
    # Units join the count; options out of the money at the floor's own value stay out.
    awards = {"units": 2e6, "options": 5e6, "strike": 20.0}
    got = LENS.cash_floor(_book(500.0, 9.5, shares=48e6, awards=awards), CLINICAL)
    assert got["floor"] == pytest.approx(200e6 / 50e6)


def test_burn_beyond_the_cash_floors_at_nil():
    got = LENS.cash_floor(_book(-150.0, -3.0, net_cash=80.0), CLINICAL)
    assert got["floor_mm"] == 0.0 and got["floor"] == 0.0


def test_only_a_clinical_stage_dollar_filer_has_one():
    assert LENS.cash_floor(_book(-150.0, -3.0), {"stage": "commercial",
                                                 "burn_annual": -1e8})["floor"] is None
    assert LENS.cash_floor(_book(-150.0, -3.0, currency="EUR"), CLINICAL)["why"] == \
        "not a dollar filer"
    assert LENS.cash_floor(_book(-150.0, -3.0), {"stage": "clinical"})["why"] == \
        "no burn or net cash on file"
