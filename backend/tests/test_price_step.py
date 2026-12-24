"""A price step on the US line (forecast.build's ``price_step``), as the Medicare negotiated
price uses it from 2026-12-24 (roadmap R8 of the 2026-12-18 audit): the US share only,
from the year it starts and only until the loss of exclusivity, never on a line a copy is
already taking, lifted at a cliff past the horizon, less what the base already carries.
And the price convention the notes state. No network, no book."""

from __future__ import annotations

import pytest

import forecast as F
from test_loe_in_base import _carried, _product

EUROPE = [{"region": "EU", "label": "Europe", "share": 0.4, "share_basis": "filed",
           "year": 2040, "in_base": False, "basis": "stated"}]


def _us(built, i):
    return built["revenue_after_loe"][i] - built["regions"][0]["revenue_after_loe"][i]


def test_the_cut_lands_on_the_us_line_from_its_year_until_the_cliff_and_not_after():
    plain = F.build(_product(record=2030, regions=EUROPE))
    stepped = F.build(dict(_product(record=2030, regions=EUROPE),
                           price_step={"from_year": 2027, "factor": 0.2, "basis": "test"}))
    shape = (0.25, 0.20, None, None)
    for i, year in enumerate(plain["years"]):
        keep = F.negotiated_keep(year, 2030.5, shape, 0.2) if year >= 2027 else 1.0
        assert _us(stepped, i) == pytest.approx(_us(plain, i) * keep)
        # Outside the US nothing moves.
        assert (stepped["regions"][0]["revenue_after_loe"][i]
                == pytest.approx(plain["regions"][0]["revenue_after_loe"][i]))
    years = plain["years"]
    assert _us(stepped, years.index(2026)) == pytest.approx(_us(plain, years.index(2026)))
    assert _us(stepped, years.index(2028)) == pytest.approx(_us(plain, years.index(2028)) * 0.8)
    # The cliff's own year is cut on the half before the loss, which earned 0.5 of the
    # year's 0.875 on the curve; every year after it carries no cut at all.
    assert F.negotiated_keep(2030, 2030.5, shape, 0.2) == pytest.approx(1 - 0.2 * 0.5 / 0.875)
    for year in (2031, 2033, 2035):
        assert _us(stepped, years.index(year)) == pytest.approx(_us(plain, years.index(year)))
    assert stepped["price_step"]["applied"] and stepped["price_step"]["until"] == 2030.5
    assert any("cut by 20.0%" in n and "until the 2030 loss of exclusivity" in n
               for n in stepped["notes"])


def test_a_price_that_starts_after_the_cliff_cuts_nothing():
    plain = F.build(_product(record=2027, regions=EUROPE))
    stepped = F.build(dict(_product(record=2027, regions=EUROPE),
                           price_step={"from_year": 2028, "factor": 0.3, "basis": "test"}))
    assert stepped["npv"] == pytest.approx(plain["npv"])
    assert not stepped["price_step"]["applied"]
    assert any("loses its exclusivity in 2027, before the price starts" in n
               for n in stepped["notes"])


def test_a_line_a_copy_is_already_taking_is_not_cut_twice():
    copied = dict(_product(record=2025, regions=EUROPE),
                  competitor={"kind": "generic", "since": "2025-06-01",
                              "basis": "competitor record"})
    plain = F.build(copied)
    stepped = F.build(dict(copied, price_step={"from_year": 2027, "factor": 0.2,
                                               "basis": "test"}))
    assert stepped["npv"] == pytest.approx(plain["npv"])
    assert stepped["revenue_after_loe"] == pytest.approx(plain["revenue_after_loe"])
    assert not stepped["price_step"]["applied"]
    assert any("is not applied" in n for n in stepped["notes"])


def test_past_the_horizon_the_price_runs_to_the_cliff_and_is_lifted_from_it():
    plain = F.build(_product(record=2040, regions=EUROPE))
    stepped = F.build(dict(_product(record=2040, regions=EUROPE),
                           price_step={"from_year": 2027, "factor": 0.2, "basis": "test"}))
    assert stepped["terminal_value"] < plain["terminal_value"]
    shape = (0.25, 0.20, None, None)
    # Europe carries no price, so the US part of what the terminal value carries is the
    # whole less Europe's, which is the same in both.
    plain_tail, stepped_tail = _carried(plain), _carried(stepped)
    europe = {y: plain_tail[y] - _us_tail(plain)[y] for y in plain_tail}
    for year in (2037, 2039, 2041, 2045, 2060):
        keep = F.negotiated_keep(year, 2040.5, shape, 0.2)
        assert stepped_tail[year] - europe[year] == pytest.approx(
            (plain_tail[year] - europe[year]) * keep)
    assert F.negotiated_keep(2041, 2040.5, shape, 0.2) == 1.0


def _us_tail(built):
    """The US part alone of what the terminal value carries past the horizon."""
    tail = built["terminal_tail"]
    final = built["revenue_after_loe"][built["years"].index(tail["end"])]
    years = range(2036, 2121)
    out = {y: 0.0 for y in years}
    us_parts = tail["parts"][:-1]          # the region is the last part
    for weight, loe, in_base, *rest in us_parts:
        path = F.terminal_path(tail["growth"], tail["end"], loe, in_base,
                               tail["year1_pct"], tail["decay_pct"],
                               tail["late_decay_pct"], tail["late_from_year"], list(years),
                               tail=rest[0] if rest else None,
                               **(rest[1] if len(rest) > 1 else {}))
        for y in years:
            out[y] += weight * final * path[y]
    return out


def test_a_base_that_runs_past_the_start_already_carries_part_of_the_price():
    inputs = dict(_product(record=2040, regions=EUROPE), base_period_end="2026-09-30",
                  price_step={"from_year": 2026, "factor": 0.2, "basis": "test"})
    got = F.build(inputs)["price_step"]
    carried = F.year_fraction("2026-10-01") - 2026
    assert got["carried"] == pytest.approx(carried)
    assert got["cut"] == pytest.approx(1 - 0.8 / (1 - 0.2 * carried))
    # A base wholly after the start carries all of it, and nothing more is cut.
    inputs = dict(inputs, base_period_end="2027-03-31",
                  price_step={"from_year": 2026, "factor": 0.2, "basis": "test"})
    built = F.build(inputs)
    assert built["price_step"]["cut"] == 0.0 and not built["price_step"]["applied"]
    assert any("already in the base" in n for n in built["notes"])


def test_the_price_convention_is_stated_where_a_price_builds_the_revenue():
    inputs = {"scalars": {"therapy_mode": "one_time", "net_price_per_patient": 0.1,
                          "forecast_start_year": 2026, "forecast_years": 5, "wacc": 0.08,
                          "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1,
                          "tax_rate": 0.15},
              "indications": [{"name": "X", "scalars": {},
                               "series": {"new_patients": {y: 1000.0
                                                           for y in range(2026, 2031)}}}],
              "loe": None, "regions": [], "actuals": [], "inflation": 0.0217}
    notes = F.build(inputs)["notes"]
    assert any("held flat in nominal terms" in n and "about 2.2% a year" in n
               for n in notes)
