"""A product's value moves with its loss-of-exclusivity date and does not jump (roadmap
R6a; audit W3-10, W3-11, W3-14, W6-07, W6-09).

Until 2026-12-22 a cliff dated before the year the base was reported in held the base flat
for ever, where the same cliff a year later took the whole erosion curve: J&J's Xarelto
was worth 1,189mm with its cliff in 2025 and 22,512mm with it in 2024. The LOE year
itself was kept whole, as though every loss fell on 31 December, and a region past its
date held flat for ever however recently it had lost.

Two kinds of test. Holding the reported base, the value is continuous in the date: a
cliff a day before the base ends is worth what one a day after is. Holding the drug, its
sales before the cliff, an earlier cliff is never worth more: with the reported base what
the curve says such a drug would have reported, the value never falls as the date moves
later. The first cannot be monotone as well, since a cliff further behind a fixed base
has more of its fall already in that base."""

import pytest

import forecast as F

SMALL = {"year1_pct": 0.71, "decay_pct": 0.31, "late_decay_pct": 0.23, "late_from_year": 4,
         "tail_decay_pct": None, "source": "s"}
BIOLOGIC = {"year1_pct": 0.25, "decay_pct": 0.25, "late_decay_pct": None,
            "late_from_year": None, "tail_decay_pct": 0.08, "source": "s"}
DEFAULTS = {"small molecule": SMALL, "biologic": BIOLOGIC}


def _shape(row):
    return (row["year1_pct"], row["decay_pct"], row["late_decay_pct"], row["late_from_year"])


def _month(year: int, month: int) -> str:
    return f"{year}-{month:02d}-01"


def _months(first: int, last: int):
    return [_month(y, m) for y in range(first, last + 1) for m in range(1, 13)]


def _product(date=None, year=None, base=1000.0, modality="small molecule", copied=False,
             regions=None, actuals=None, growth=0.0, **over):
    """A marketed product opening in 2026 on a 2025 base, half its revenue in the US.
    ``copied``: a generic on the US market since the LOE date."""
    scalars = {"therapy_mode": "marketed", "base_revenue": base,
               "revenue_growth_pct": growth, "terminal_growth_pct": 0.0,
               "forecast_start_year": 2026, "forecast_years": 10, "wacc": 0.08,
               "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1,
               "tax_rate": 0.15}
    scalars.update(over)
    if year is None and date is not None:
        year = int(date[:4])
    loe = None
    if year is not None:
        loe = {"year": year, "basis": "generic marketed" if copied else "compound patent",
               **({"date": date} if date else {}),
               **({"observed": True} if copied else {})}
    return {"scalars": scalars, "indications": [], "is_marketed": True,
            "modality": modality, "loe": loe, "erosion_defaults": DEFAULTS,
            "competitor": ({"kind": "generic", "since": date or str(year),
                            "basis": "FDA Paragraph IV list"} if copied else None),
            "actuals": actuals or [],
            "regions": regions if regions is not None else [
                {"region": "INTL", "label": "Outside the US", "share": 0.5, "year": None,
                 "in_base": True, "basis": "expired"}]}


# --- where the cliff falls --------------------------------------------------------------

def test_a_cliff_falls_on_its_day_and_a_bare_year_at_its_middle():
    assert F.cliff_instant("2028-04-01") == pytest.approx(2028 + 91 / 366)
    assert F.cliff_instant("2028-01-01") == 2028.0
    assert F.cliff_instant("2016-12") == pytest.approx(2016 + 335 / 366)
    assert F.cliff_instant("2024-Q2") == pytest.approx(2024 + 91 / 366)
    # a year alone, and a filer's year alone stored on its last day
    assert F.cliff_instant(2030) == F.cliff_instant("2030") == 2030.5
    assert F.cliff_instant("2032-12-31") == 2032.5
    assert F.cliff_instant(None) is None and F.cliff_instant("soon") is None


def test_a_december_the_filer_states_is_december_and_not_the_year():
    """Audit FC-5. A filer's "2026-12" and "2026" are both stored as 2026-12-31
    (loe._period_end), the day a year alone is read at its middle. The record keeps the
    period as stated, and a month alone falls on the day it is stored on."""
    december = {"year": 2026, "date": "2026-12-31", "stated": "2026-12"}
    year = {"year": 2026, "date": "2026-12-31", "stated": "2026"}
    assert F.record_instant(december) == pytest.approx(2026 + 364 / 365)
    assert F.record_instant(year) == 2026.5
    # with nothing stated the date reads as it always did
    assert F.record_instant({"year": 2026, "date": "2026-12-31"}) == 2026.5
    assert F.record_instant({"year": 2028, "date": "2028-04-01"}) == F.cliff_instant("2028-04-01")
    # every other month already fell on its last day, and still does
    assert F.record_instant({"date": "2026-06-30", "stated": "2026-06"}) == pytest.approx(
        F.cliff_instant("2026-06-30"))
    assert F.record_instant(None) is None and F.record_instant({}) is None


def test_a_line_keeps_the_year_before_a_december_loss():
    """Pfizer states Vyndaqel's extension to December 2026. Read as the year 2026 the
    cliff fell at its middle and half of 2026 took the year-one level; read as December
    the year is whole and 2027 is the first year down."""
    def line(stated):
        inp = _product("2026-12-31", regions=[])
        inp["loe"]["stated"] = stated
        return F.build(inp)
    as_year, as_december = line("2026"), line("2026-12")
    at = as_year["years"].index(2026)
    assert as_year["revenue_after_loe"][at] == pytest.approx(1000.0 * (1 - 0.71 / 2))
    assert as_december["revenue_after_loe"][at] == pytest.approx(1000.0, rel=0.003)
    assert as_december["revenue_after_loe"][at + 1] == pytest.approx(1000.0 * (1 - 0.71))
    assert as_december["rnpv"] > as_year["rnpv"]


def test_the_loe_year_takes_the_year_one_level_after_the_date():
    """Audit W3-14's test: revenue in the LOE year is the share of it before the date at
    the level before the cliff and the share after it at the year-one level."""
    shape = _shape(SMALL)
    for before in (0.0, 0.25, 0.5, 0.75):
        assert F.kept(2028, 2028 + before, *shape) == pytest.approx(
            before + (1 - before) * (1 - 0.71))
    # every year after a cliff at the middle of its year is the measured curve exactly,
    # since the shapes were measured by year after the launch year
    for year in range(2029, 2045):
        assert F.kept(year, 2028.5, *shape) == F.erosion_factor(year - 2028, *shape)


def test_a_cliff_moved_from_january_to_december_costs_about_the_year_one_drop():
    """Audit W6-07's test. Eliquis's US generics come on 1 April 2028; with the year
    whole, 2028 was modelled at its peak."""
    january = F.build(_product("2028-01-01"))
    december = F.build(_product("2028-12-01"))
    at = january["years"].index(2028)
    us = 500.0                                               # flat growth, half in the US
    assert january["revenue_after_loe"][at] == pytest.approx(500.0 + us * (1 - 0.71))
    assert december["revenue_after_loe"][at] == pytest.approx(
        500.0 + us * (F.kept(2028, F.cliff_instant("2028-12-01"), *_shape(SMALL))))
    assert december["rnpv"] > january["rnpv"]


# --- continuous in the date, with the base held ------------------------------------------

def _sweep(dates, **kw):
    return [(d, F.build(_product(d, **kw))["rnpv"]) for d in dates]


@pytest.mark.parametrize("modality", ["small molecule", "biologic"])
def test_a_copied_line_is_worth_the_same_a_day_either_side_of_the_base(modality):
    """J&J's Xarelto moved from 1,189mm to 22,512mm as its date crossed the year before
    the base. Now a copy launched on the base's last day and one on the forecast's first
    are worth the same, and no month moves the value by more than a few per cent."""
    # (31 December is how a filer's year alone is stored, so the day before is used)
    before = F.build(_product("2025-12-30", modality=modality, copied=True))["rnpv"]
    after = F.build(_product("2026-01-01", modality=modality, copied=True))["rnpv"]
    assert after == pytest.approx(before, rel=0.01)
    path = _sweep(_months(2018, 2033), modality=modality, copied=True)
    steps = [abs(b - a) / max(a, b) for (_, a), (_, b) in zip(path, path[1:])]
    assert max(steps) < 0.05, max(steps)


def test_a_line_on_the_record_alone_is_continuous_across_the_base_year():
    """A date inside the base year with the fall on file: the base carries the part of
    the cliff the months since give it, and the forecast the rest. No fall on file and
    the base is read as untouched, as a bare year always read it."""
    fell = [{"fiscal_year": y, "period": "FY", "value": v}
            for y, v in ((2023, 1400.0), (2024, 1300.0), (2025, 1000.0))]
    path = _sweep(_months(2025, 2026), actuals=fell)
    steps = [abs(b - a) / max(a, b) for (_, a), (_, b) in zip(path, path[1:])]
    assert max(steps) < 0.05, max(steps)
    rose = [{"fiscal_year": y, "period": "FY", "value": v}
            for y, v in ((2023, 800.0), (2024, 900.0), (2025, 1000.0))]
    untouched = F.build(_product("2025-03-01", actuals=rose))
    assert untouched["revenue_after_loe"][0] == pytest.approx(500.0 + 500.0 * (1 - 0.71))


# --- the same drug: an earlier cliff is never worth more -----------------------------------

@pytest.mark.parametrize("modality", ["small molecule", "biologic"])
def test_the_same_drug_with_an_earlier_cliff_is_never_worth_more(modality, ):
    """Hold the drug, not the base: before the cliff it sold 1,000mm a year, and its
    reported base is what the curve says it would have reported with the cliff where it
    is. A later cliff is then worth at least as much, across eight years either side of
    the window's first year (audit W3-10's regression)."""
    shape = _shape(DEFAULTS[modality])
    previous = None
    for date in _months(2018, 2033):
        cliff = F.cliff_instant(date)
        base = 1000.0 * (0.5 + 0.5 * F.kept(2025, cliff, *shape))
        got = F.build(_product(date, base=base, modality=modality, copied=True))["rnpv"]
        if previous is not None:
            assert got >= previous[1] - 1e-6 * previous[1], (previous[0], date)
        previous = (date, got)


# --- no flat perpetuity once a copy has taken the line -----------------------------------

def test_a_line_a_copy_has_taken_never_carries_the_flat_perpetuity():
    """Audit W3-11's test: the US part of a copied line past its cliff is valued past the
    horizon on the falling curve, never on the flat multiple."""
    got = F.build(_product("2021-06-01", copied=True))
    us = got["terminal_tail"]["parts"][0]
    assert us[2] is False and us[4]["cliff"] == pytest.approx(F.cliff_instant("2021-06-01"))
    flat = (1.0 + 0.0) / (0.08 - 0.0)
    multiple = F.terminal_multiple(0.0, 0.08, got["terminal_tail"]["end"], us[1], us[2],
                                   0.71, 0.31, 0.23, 4, None, **us[4])
    assert multiple < 0.5 * flat


def test_the_terminal_path_sums_to_the_multiple_for_a_dated_cliff_and_a_floor():
    for cliff, floor in ((2031.37, None), (2041.8, None), (2024.6, 0.23), (2020.1, 0.30)):
        multiple = F.terminal_multiple(0.01, 0.08, 2035, None, False, 0.71, 0.31, 0.23, 4,
                                       None, cliff=cliff, floor=floor)
        path = F.terminal_path(0.01, 2035, None, False, 0.71, 0.31, 0.23, 4,
                               years=range(2036, 2600), cliff=cliff, floor=floor)
        present = sum(f / 1.08 ** (y - 2035) for y, f in path.items())
        assert present == pytest.approx(multiple, rel=1e-9), (cliff, floor)


# --- a fall on file since a recent loss --------------------------------------------------

def test_a_fall_since_a_recent_loss_goes_on_down_the_curve_and_an_old_one_holds():
    """Bayer's Xarelto, sold outside the US and down 42% a year since its 2024 date, held
    flat for ever at 504mm (audit W3-11). Nothing copying a product on file and a fall
    since a loss inside the curve's steep years: it goes on down the curve. No fall, or a
    loss long past, and it holds as such products are found to."""
    fell = [{"fiscal_year": y, "period": "FY", "value": v}
            for y, v in ((2023, 2200.0), (2024, 1500.0), (2025, 1000.0))]
    recent = F.build(_product(year=2024, actuals=fell, regions=[]))
    assert recent["loe_in_base"]
    assert recent["revenue_after_loe"][0] < 0.9 * recent["revenue"][0]
    assert recent["revenue_after_loe"][-1] < 0.2 * recent["revenue"][-1]
    rose = [{"fiscal_year": y, "period": "FY", "value": v}
            for y, v in ((2023, 800.0), (2024, 900.0), (2025, 1000.0))]
    held = F.build(_product(year=2021, actuals=rose, regions=[]))
    assert held["loe_in_base"] and held["revenue_after_loe"] == pytest.approx(held["revenue"])
    old = F.build(_product(year=2019, actuals=fell, regions=[]))
    assert old["loe_in_base"] and old["revenue_after_loe"] == pytest.approx(old["revenue"])


# --- regions ---------------------------------------------------------------------------

def _region(year, date=None):
    return [{"region": "EU", "label": "Europe", "share": 0.5, "share_basis": "filed",
             "year": year, "date": date, "in_base": False, "basis": "stated"}]


def test_a_region_moves_with_its_date_and_does_not_jump():
    """Bristol's Eliquis was worth 24.7bn with Europe opening in 2025 and 71.7bn with it
    in 2024, the region then held flat for ever (audit W6-09). Now a region behind the
    base goes on down the curve while the steep years run and hands over to holding
    across the year either side of their end: no month moves the value by much, and a
    region a year past its date is no longer worth several times one at the base."""
    values = []
    for date in _months(2016, 2031):
        got = F.build(_product(year=2040, regions=_region(int(date[:4]), date)))
        values.append((date, got["rnpv"]))
    steps = [abs(b - a) / max(a, b) for (_, a), (_, b) in zip(values, values[1:])]
    assert max(steps) < 0.05, max(steps)
    at = dict(values)
    assert at["2024-06-01"] < 1.2 * at["2025-06-01"]


def test_a_region_long_past_its_date_holds_as_before():
    got = F.build(_product(year=2040, regions=_region(2015, "2015-06-01")))
    europe = got["regions"][0]
    assert europe["in_base"] and europe["eroding"] == 0.0
    assert europe["revenue_after_loe"] == pytest.approx([v * 0.5 for v in got["revenue"]])
