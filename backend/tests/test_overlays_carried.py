"""A first forecast year struck on its own filed periods already carries what happened in
them, so a price step and a loss of exclusivity on or before the last of those periods are
charged once (audit FC-3 of the accuracy plan, 2026-12-27).

A growth rate struck on the nine months of 2026 holds a Medicare price that started on
1 January 2026 in every month it was struck on, and a generic launched in April 2026 in six
of the nine. The engine cut the year that rate implies by the price again and ran the
cliff over it again: on 17 lines the first forecast year fell 10.9bn below what the filed
quarters imply. Eliquis, Jardiance and Enbrel on the price; Revlimid, Xeljanz, Farxiga and
Januvia on the cliff."""

import pytest

import forecast as F
from test_loe_in_base import _product

SHAPE = (0.25, 0.20, None, None)          # the erosion test_loe_in_base._product states
THROUGH = "2026-09-30"
T = F.year_fraction("2026-10-01")         # where the nine months end, as a year


def _own(record=None, date=None, growth=0.05, through=THROUGH, observed=False, **over):
    """A marketed product on its 2025 year, its growth struck on the nine months of 2026."""
    inputs = _product(record=record, revenue_growth_pct=growth, **over)
    inputs["base_period_end"] = "2025-12-31"
    inputs["growth_period_end"] = through
    inputs["actuals"] = inputs["actuals"] or [
        {"fiscal_year": 2025, "period": "FY", "value": 1000.0}]
    if date and inputs["loe"]:
        inputs["loe"]["date"] = date
    if observed and inputs["loe"]:
        inputs["loe"]["observed"] = True
        inputs["competitor"] = {"kind": "generic", "since": date, "basis": "t"}
    return inputs


STEP_2026 = {"from_year": 2026, "factor": 0.22, "basis": "Medicare negotiated price"}


# --- the price ------------------------------------------------------------------------------

def test_a_price_in_force_through_the_periods_the_year_was_struck_on_is_not_cut_again():
    """Enbrel, Jardiance: a 2026 negotiated price, a full-year base, a rate struck on the
    nine months of 2026. The year the rate implies is at the new price already."""
    plain = F.build(_own(record=2040))
    stepped = F.build(dict(_own(record=2040), price_step=STEP_2026))
    info = stepped["price_step"]
    assert info["carried"] == 1.0 and info["cut"] == 0.0 and not info["applied"]
    assert info["in_own_year"] is True
    assert stepped["revenue_after_loe"] == pytest.approx(plain["revenue_after_loe"])
    assert stepped["rnpv"] == pytest.approx(plain["rnpv"])
    assert any("is already in 2026" in n and "not cut again" in n for n in stepped["notes"])


def test_a_rate_from_another_year_still_takes_the_whole_price():
    stale = dict(_own(record=2040, through=None), price_step=STEP_2026)
    info = F.build(stale)["price_step"]
    assert info["carried"] == 0.0 and info["cut"] == pytest.approx(0.22) and info["applied"]
    assert info["in_own_year"] is False


def test_a_price_that_starts_the_year_after_is_not_in_the_periods():
    later = dict(_own(record=2040), price_step={**STEP_2026, "from_year": 2027})
    info = F.build(later)["price_step"]
    assert info["carried"] == 0.0 and info["cut"] == pytest.approx(0.22) and info["applied"]


def test_a_redated_base_under_such_a_rate_carries_the_whole_year_of_the_price():
    """Eliquis: the base re-dated to September 2026 carried nine months of the price, and
    the quarter left was cut though the rate had the whole year at the new price."""
    inputs = dict(_own(record=2040), base_period_end="2026-09-30", price_step=STEP_2026)
    built = F.build(inputs)
    assert built["growth_own_year"]["applied"] is True
    assert built["price_step"]["carried"] == 1.0 and built["price_step"]["cut"] == 0.0
    # with a rate from another year the base's nine months are all that is carried
    inputs = dict(_own(record=2040, through=None), base_period_end="2026-09-30",
                  price_step=STEP_2026)
    assert F.build(inputs)["price_step"]["carried"] == pytest.approx(T - 2026)


# --- the cliff ------------------------------------------------------------------------------

def test_a_cliff_before_the_year_is_in_the_year_the_rate_implies():
    """Dificid: lost in July 2025, a rate of -68% struck on the nine months of 2026. The
    year the rate implies is the year after the cliff as filed, and the curve was run
    over it again: 78mm read 47mm."""
    fell = [{"fiscal_year": 2024, "period": "FY", "value": 1400.0},
            {"fiscal_year": 2025, "period": "FY", "value": 1000.0}]
    built = F.build(_own(record=2025, date="2025-07-31", growth=-0.6, actuals=fell))
    assert built["revenue_after_loe"][0] == pytest.approx(built["revenue"][0])
    # and it goes on down from there, never back up
    assert built["revenue_after_loe"][1] < built["revenue_after_loe"][0]
    assert any("before the 2026 the growth rate was struck on" in n for n in built["notes"])


def test_a_cliff_before_the_year_no_full_year_shows_lands_no_earlier_than_the_year():
    """The same date with no full year on file that fell: only 2026's own periods say the
    loss has bitten, so it is read from the start of 2026 and the year is still whole."""
    built = F.build(_own(record=2025, date="2025-07-31", growth=-0.6))
    assert built["revenue_after_loe"][0] == pytest.approx(built["revenue"][0])
    assert any("read as landing at the start of 2026" in n for n in built["notes"])


def test_a_cliff_inside_the_periods_is_charged_for_the_part_they_did_not_see():
    """Revlimid: the volume limits ended on 31 January 2026 and the nine months fell 54%.
    The year the rate implies carries the fall for the eight of nine months after it."""
    date, cliff = "2026-01-31", F.cliff_instant("2026-01-31")
    built = F.build(_own(record=2026, date=date, growth=-0.5))
    end = cliff + (T - cliff) / (T - 2026)                 # where the level stands for it
    held = F.kept(end - 1.0, cliff, *SHAPE)                # what the year already carries
    assert held < 1.0
    year = F.kept(2026, cliff, *SHAPE)
    first = built["revenue_after_loe"][0] / built["revenue"][0]
    # no more than the part the periods did not see, and far from the whole cliff again
    assert first == pytest.approx(year / held, rel=0.02)
    assert first > 0.97 and year < 0.80
    assert any("already carries" in n and "as much of it as those periods saw" in n
               for n in built["notes"])


def test_a_cliff_in_the_last_of_the_periods_is_nearly_all_to_come():
    """Bridion: lost on 27 July 2026, two of the nine months after it. The year the rate
    implies has seen little of the fall, so most of it is still charged."""
    late = F.build(_own(record=2026, date="2026-07-27", growth=-0.17))
    early = F.build(_own(record=2026, date="2026-01-31", growth=-0.17))
    kept_late = late["revenue_after_loe"][0] / late["revenue"][0]
    kept_early = early["revenue_after_loe"][0] / early["revenue"][0]
    assert kept_late < kept_early <= 1.0 + 1e-9
    assert kept_late == pytest.approx(
        F.kept(2026, F.cliff_instant("2026-07-27"), *SHAPE)
        / F.kept(F.cliff_instant("2026-07-27") + (T - F.cliff_instant("2026-07-27"))
                 / (T - 2026) - 1.0, F.cliff_instant("2026-07-27"), *SHAPE), rel=0.03)


def test_the_value_does_not_jump_where_the_periods_end():
    """A cliff a day before the last of the periods and one a day after are worth about
    the same: the first has almost none of its fall in the year, the second none."""
    before = F.build(_own(record=2026, date="2026-09-29", growth=-0.1))
    after = F.build(_own(record=2026, date="2026-10-02", growth=-0.1))
    assert before["rnpv"] == pytest.approx(after["rnpv"], rel=0.01)
    assert before["revenue_after_loe"][0] == pytest.approx(after["revenue_after_loe"][0],
                                                           rel=0.01)


def test_a_year_that_did_not_fall_has_not_seen_the_cliff():
    """Krystexxa: a patent date in April 2026 and nine months that grew. Nothing fell in
    the periods the year was struck on, so the cliff is read as landing when they end."""
    built = F.build(_own(record=2026, date="2026-04-11", growth=0.11))
    first = built["revenue_after_loe"][0] / built["revenue"][0]
    assert first == pytest.approx(F.kept(2026, T, *SHAPE))
    assert first == pytest.approx((T - 2026) + (2027 - T) * 0.75)
    assert any("has not been seen in them" in n for n in built["notes"])
    # read on its date, as before, the same year lost three times as much
    on_its_date = F.build(_own(record=2026, date="2026-04-11", growth=0.11, through=None))
    assert on_its_date["revenue_after_loe"][0] / on_its_date["revenue"][0] < first - 0.1


def test_the_value_never_falls_as_the_rate_rises():
    """The step this replaced: with a sign test, a line growing 2% a year was worth less
    than the same line shrinking 0.2%, because one had not seen its cliff and the other
    had seen all of it. The cliff now lands where the periods' own fall puts it."""
    rates = [-0.40, -0.30, -0.20, -0.12, -0.06, -0.02, -0.002, 0.0, 0.018, 0.038, 0.08]
    for date in ("2026-02-15", "2026-06-30", "2026-08-20"):
        values = [F.build(_own(record=2026, date=date, growth=g))["rnpv"] for g in rates]
        assert all(b >= a - 1e-9 for a, b in zip(values, values[1:])), (date, values)
        first = [F.build(_own(record=2026, date=date, growth=g))["revenue_after_loe"][0]
                 for g in rates]
        assert all(b >= a - 1e-9 for a, b in zip(first, first[1:])), (date, first)


def test_the_cliff_lands_where_the_periods_own_fall_puts_it():
    """A cliff on 1 April with nine months measured: the curve gives 1 - 6/9 x 25% on
    those months. Periods that fell that far have seen it from its date; periods that
    fell half as far, from the day that gives half the fall; periods that rose, not yet."""
    cliff, year1 = F.cliff_instant("2026-04-01"), 0.25
    whole = F.measured_share(cliff, 2026, T, SHAPE)
    assert whole == pytest.approx(1 - (T - cliff) / (T - 2026) * year1)
    assert F.shown_from(cliff, whole - 0.05, 2026, T, SHAPE) == cliff
    assert F.shown_from(cliff, 1.02, 2026, T, SHAPE) == T
    half = F.shown_from(cliff, 1 - (1 - whole) / 2, 2026, T, SHAPE)
    assert cliff < half < T
    assert F.measured_share(half, 2026, T, SHAPE) == pytest.approx(1 - (1 - whole) / 2)
    # a record before the year is never read earlier than the year's first day here
    assert F.shown_from(2025.4, 0.1, 2026, T, SHAPE) == 2026.0


def test_a_copy_on_the_market_is_a_cliff_whatever_the_rate():
    """A generic on sale is a fact of the market: the year carries its share of the fall
    whether or not the rate is below nought."""
    built = F.build(_own(record=2026, date="2026-04-06", growth=0.02, observed=True,
                         regions=[{"region": "INTL", "share": 0.0}]))
    assert not any("has not been seen" in n for n in built["notes"])
    assert any("with a generic on the market" in n for n in built["notes"])
    assert built["revenue_after_loe"][0] / built["revenue"][0] > 0.9


def test_a_cliff_after_the_periods_is_charged_as_it_always_was():
    own = F.build(_own(record=2028, date="2028-04-01"))
    plain = F.build(_own(record=2028, date="2028-04-01", through=None))
    assert own["revenue_after_loe"] == pytest.approx(plain["revenue_after_loe"])
    assert own["rnpv"] == pytest.approx(plain["rnpv"])


# --- a region -------------------------------------------------------------------------------

def _europe(year, date=None):
    return [{"region": "EU", "label": "Europe", "share": 0.4, "share_basis": "filed",
             "year": year, "date": date, "in_base": False, "basis": "stated"}]


def test_a_region_lost_inside_the_periods_is_not_run_over_the_year_again():
    """Pfizer's Eliquis: Europe lost in 2026, a bare year read at its middle, under a rate
    struck on the nine months. The region's 2026 was cut as though the year had seen none
    of it."""
    # ``late``: a shape with its steep years stated, inside which a region goes on falling
    late = (0.6, 0.35, 0.10, 4)
    own = F.build(_own(record=2040, regions=_europe(2026), late=True))
    plain = F.build(_own(record=2040, regions=_europe(2026), late=True, through=None))
    region = lambda built, i: built["regions"][0]["revenue_after_loe"][i]
    part = 0.4 * own["revenue"][0]
    end = 2026.5 + (T - 2026.5) / (T - 2026)
    assert region(own, 0) / part == pytest.approx(
        F.kept(2026, 2026.5, *late) / F.kept(end - 1.0, 2026.5, *late), rel=0.02)
    # before, the whole half year after the date came off a year that had seen it
    assert region(plain, 0) / part == pytest.approx(F.kept(2026, 2026.5, *late))
    assert region(own, 0) > region(plain, 0)
    # the United States part, with its own date far off, does not move
    us = lambda built, i: built["revenue_after_loe"][i] - region(built, i)
    assert us(own, 0) == pytest.approx(us(plain, 0))
    assert any("already carries the share of the fall those periods saw" in n
               for n in own["notes"])


def test_a_region_lost_after_the_periods_is_untouched():
    own = F.build(_own(record=2040, regions=_europe(2026, "2026-11-01"), late=True))
    plain = F.build(_own(record=2040, regions=_europe(2026, "2026-11-01"), late=True,
                         through=None))
    assert own["revenue_after_loe"] == pytest.approx(plain["revenue_after_loe"])


# --- the book -------------------------------------------------------------------------------

def test_no_line_struck_on_its_own_year_is_cut_for_what_that_year_already_holds(book):
    """Every marketed line in the book whose first forecast year is the year its own
    periods imply: a price step that started on or before the first day of that year cuts
    nothing, and a US cliff before the year leaves the year whole."""
    import assumptions as A
    rows = book.execute(
        """SELECT m.asset_id, c.ticker, COALESCE(a.brand_name, a.generic_name) AS name
             FROM assumptions m JOIN assets a ON a.id = m.asset_id
             JOIN companies c ON c.id = a.owner_company_id
            WHERE m.key = 'therapy_mode' AND m.scenario = 'base' AND m.indication_id IS NULL
              AND m.text_value = 'marketed'""").fetchall()
    stepped = 0
    for row in rows:
        inputs = A.load(book, row["asset_id"])
        if not inputs.get("growth_period_end"):
            continue
        try:
            built = F.build(inputs)
        except F.ForecastError:
            continue
        info = built.get("price_step") or {}
        if info.get("in_own_year"):
            stepped += 1
            assert info["cut"] == 0.0 and not info["applied"], (row["ticker"], row["name"])
    if not stepped:
        pytest.skip("no line in this book carries a price step inside its own year")
