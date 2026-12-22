"""When a copy comes to a biologic whose nominal loss of exclusivity has passed with nothing
yet selling against it (roadmap R6b, part 1; audit W3-10, W3-11, W3-12).

Until 2026-12-22 such a product, with no fall in its revenue, lost its market in the first
forecast year if its date was under four years old and held flat for ever if it was older.
Bristol's Yervoy, dated by its 2023 statutory floor, read 2,172mm with the forecast opening
in 2026 and 9,200mm with it opening in 2027. On the book's own record a biologic past its
floor rarely gets a biosimilar soon: every US launch followed a Purple Book licence, and
the sizable biologics that got one got it a few years after the floor
(data/copy_entry.csv)."""

import pytest

import assumptions
import competitors as C
import db
import forecast as F
from fetchers import exclusivity_purplebook as PB

ENTRY = {"biologic": {"first_year": 2, "hazard": 0.0275, "until_years": 10,
                      "source": "s"}}
SHAPES = {"biologic": {"year1_pct": 0.25, "decay_pct": 0.25, "late_decay_pct": None,
                       "late_from_year": None, "tail_decay_pct": 0.08, "source": "s"},
          "small molecule": {"year1_pct": 0.71, "decay_pct": 0.31, "late_decay_pct": 0.23,
                             "late_from_year": 4, "tail_decay_pct": None, "source": "s"}}
ROSE = [{"fiscal_year": y, "period": "FY", "value": v}
        for y, v in ((2023, 800.0), (2024, 900.0), (2025, 1000.0))]
FELL = [{"fiscal_year": y, "period": "FY", "value": v}
        for y, v in ((2023, 1400.0), (2024, 1200.0), (2025, 1000.0))]


def _product(year=2023, modality="biologic", licensed=None, actuals=ROSE, regions=None,
             start=2026, **over):
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0,
               "revenue_growth_pct": 0.0, "terminal_growth_pct": 0.0,
               "forecast_start_year": start, "forecast_years": 10, "wacc": 0.08,
               "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1,
               "tax_rate": 0.15}
    scalars.update(over)
    return {"scalars": scalars, "indications": [], "is_marketed": True,
            "modality": modality, "loe": {"year": year, "basis": "reference product "
                                          "exclusivity (12y)"},
            "erosion_defaults": SHAPES, "copy_entry": ENTRY, "licensed": licensed,
            "competitor": None, "actuals": actuals,
            "regions": regions if regions is not None else [
                {"region": "INTL", "label": "Outside the US", "share": 0.4, "year": 2023,
                 "in_base": False, "basis": "stated"}]}


def test_a_biologic_with_nothing_licensed_waits_on_the_measured_chance_of_one():
    got = F.build(_product())
    entry = got["copy_entry"]
    # from two years after the base year to ten years past the 2023 floor
    assert (entry["from"], entry["to"], entry["hazard"]) == (2028, 2033, 0.0275)
    assert entry["none"] == pytest.approx(0.9725 ** 6)
    assert got["loe_in_base"] and got["loe_year"] == 2023
    # the US part is the expectation over the year a biosimilar comes, or none
    years, path = got["years"], [600.0] * len(got["years"])
    shape = (0.25, 0.25, None, None)
    expected, alive = [0.0] * len(years), 1.0
    for k in range(2028, 2034):
        cliff = F.follow(path, years, k + 0.5, shape)
        expected = [e + alive * 0.0275 * c for e, c in zip(expected, cliff)]
        alive *= 1 - 0.0275
    expected = [e + alive * p for e, p in zip(expected, path)]
    us = [t - r for t, r in zip(got["revenue_after_loe"],
                                got["regions"][0]["revenue_after_loe"])]
    assert us == pytest.approx(expected)
    assert any("2.75% chance a year from 2028 to 2033" in n for n in got["notes"])


def test_its_value_no_longer_jumps_when_the_forecast_opens_a_year_later():
    """The convention's edge: four years past the date the cliff stopped landing and the
    line held for ever. Yervoy's value rose four times on the day the forecast rolled."""
    now = F.build(_product(year=2023, start=2026, regions=[]))["rnpv"]
    later = F.build(_product(year=2023, start=2027, regions=[]))["rnpv"]
    assert later == pytest.approx(now, rel=0.05)
    without = {k: v for k, v in _product(regions=[]).items() if k != "copy_entry"}
    old_now = F.build(without)["rnpv"]
    old_later = F.build({**without, "scalars": {**without["scalars"],
                                                 "forecast_start_year": 2027}})["rnpv"]
    assert old_later > 4 * old_now                 # what it did before


def test_ten_years_past_the_floor_it_holds():
    got = F.build(_product(year=2012))
    assert got["copy_entry"] is None
    us = [t - r for t, r in zip(got["revenue_after_loe"],
                                got["regions"][0]["revenue_after_loe"])]
    assert us == pytest.approx([600.0] * len(us))


def test_a_licensed_biosimilar_lands_the_cliff_the_year_after_its_licence():
    """Simponi: a biosimilar licensed on 2026-05-15 and J&J expecting a US entrant."""
    got = F.build(_product(licensed={"first": "2026-05-15", "count": 1}))
    assert got["copy_entry"] == {"licensed": "2026-05-15", "cliff": 2027.5}
    assert got["loe_cliff"] == 2027.5
    us = [t - r for t, r in zip(got["revenue_after_loe"],
                                got["regions"][0]["revenue_after_loe"])]
    assert us[0] == pytest.approx(600.0)                     # 2026 whole
    assert us[1] == pytest.approx(600.0 * (0.5 + 0.5 * 0.75))  # 2027: half the drop
    # a licence old enough that its year has passed lands the cliff on the base
    old = F.build(_product(licensed={"first": "2023-08-24", "count": 1}))
    assert old["copy_entry"]["cliff"] == 2026.0


def test_a_licence_with_no_us_share_on_file_holds_the_line():
    """A US licence is of the US market alone: Novartis books Xolair outside the US."""
    got = F.build(_product(licensed={"first": "2025-03-07", "count": 1}, regions=[]))
    assert got["copy_entry"] is None
    assert got["revenue_after_loe"] == pytest.approx([1000.0] * len(got["years"]))
    assert any("US share of revenue is not on file" in n for n in got["notes"])


def test_a_small_molecule_keeps_the_convention():
    got = F.build(_product(modality="small molecule"))
    assert not got["loe_in_base"] and got["loe_year"] == 2025
    assert got["copy_entry"] is None


def test_a_fall_on_file_still_runs_down_the_curve():
    got = F.build(_product(actuals=FELL))
    assert got["copy_entry"] is None
    assert any("has fallen since" in n for n in got["notes"])


def test_the_file_and_the_register_reach_the_engine(tmp_path):
    entry = assumptions.copy_entry()["biologic"]
    assert (entry["first_year"], entry["until_years"]) == (2, 10)
    # the chance rises with the size of the product, nil below 0.5bn (R6b part 2)
    assert (entry["from_peak_musd"], entry["full_peak_musd"]) == (500.0, 4000.0)
    assert entry["hazard"] == pytest.approx(0.0983)
    assert entry["pooled_hazard"] == pytest.approx(0.0297)
    purple = ("N/R/U,Applicant,BLA Number,Proprietary Name,Proper Name,License Type,"
              "Marketing Status,Approval Date,Ref. Product Proper Name,"
              "Ref. Product Proprietary Name\n"
              ',Bio-Thera,761999,Immgolis,golimumab-x,351(k) Biosimilar,Rx,"May 15, 2026",'
              "golimumab,Simponi\n")
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'J&J')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, modality, is_marketed,"
                 " internal_code) VALUES (1, 1, 'Simponi', 'biologic', 1, 'BLA125289'),"
                 " (2, 1, 'Botox', 'biologic', 1, 'BLA103000')")
    PB.write_biosimilars(conn, PB.parse_biosimilars(purple))
    conn.commit()
    none = tmp_path / "none.csv"
    none.write_text("ticker,brand,loe,basis,note\n")
    got = C.licensed(conn, 1, launches=none, disclosed=none)
    assert got["first"] == "2026-05-15" and got["count"] == 1
    assert C.licensed(conn, 2, launches=none, disclosed=none) is None   # none licensed
    # selling is not licensed-and-waiting
    launches = tmp_path / "launches.csv"
    launches.write_text(
        "ticker,product,market,kind,status,launched,accession,form,filed,quote,note\n"
        "JNJ,Simponi,US,biosimilar,on the market,2026-09,0000200406-26-000197,10-Q,"
        '2026-11-01,"a biosimilar launched",\n')
    assert C.licensed(conn, 1, launches=launches, disclosed=none) is None
    conn.close()


# --- part 2: a floor still ahead, by the size of the product -------------------------

SIZED = {"biologic": {"first_year": 2, "from_peak_musd": 500.0, "full_peak_musd": 4000.0,
                      "hazard": 0.0963, "pooled_hazard": 0.02, "until_years": 10,
                      "source": "s"}}


def _ahead(year=2030, base=3000.0, copied_as="protein", **over):
    inputs = _product(year=year, base_revenue=base, regions=[], **over)
    inputs["copy_entry"], inputs["copied_as"] = SIZED, copied_as
    return inputs


def test_a_floor_ahead_is_waited_on_not_taken_as_the_cliff():
    got = F.build(_ahead())
    entry = got["copy_entry"]
    rate = 0.0963 * (3000 - 500) / 3500
    assert entry["hazard"] == pytest.approx(rate)
    assert (entry["from"], entry["to"]) == (2030, 2040)
    assert entry["none"] == pytest.approx((1 - rate) ** 11)
    assert not got["loe_in_base"] and got["loe_year"] == 2030
    # worth more than the certain cliff it used to take at the floor
    certain = F.build({**_ahead(), "copy_entry": {}})
    assert got["rnpv"] > certain["rnpv"]


def test_the_discount_rate_is_untouched_by_the_chance_of_a_copy():
    """The chance once took the discount rate's name inside the build: Reblozyl was
    discounted at 0.07% and read 985bn."""
    assert F.build(_ahead())["wacc"] == 0.08
    assert F.build(_product())["wacc"] == 0.08


def test_a_larger_product_is_never_worth_less_and_a_small_one_holds():
    values = [F.build(_ahead(base=b, actuals=[]))["rnpv"]
              for b in (300, 600, 1500, 3000, 5000, 9000)]
    assert all(b > a for a, b in zip(values, values[1:]))
    small = F.build(_ahead(base=300, actuals=[]))
    assert small["copy_entry"] is None
    assert any("nothing ends the line" in n for n in small["notes"])


def test_a_floor_moving_across_the_base_does_not_jump():
    values = {y: F.build(_ahead(year=y))["rnpv"] for y in range(2022, 2031)}
    steps = [abs(values[y + 1] - values[y]) / values[y] for y in range(2022, 2030)]
    assert max(steps) < 0.08, steps


def test_a_vaccine_or_a_cell_therapy_keeps_the_cliff_at_its_floor():
    for kind in ("vaccine", "cell or gene therapy"):
        got = F.build(_ahead(copied_as=kind))
        assert got["copy_entry"] is None
        assert got["revenue_after_loe"][got["years"].index(2031)] < 0.8 * 3000


def test_the_slider_moves_a_floor_and_never_falls():
    base = F.build(_ahead())["rnpv"]
    at = {y: F.build(_ahead(loe_year=y))["rnpv"] for y in range(2026, 2036)}
    assert at[2030] == pytest.approx(base)
    assert all(at[y + 1] >= at[y] for y in range(2026, 2035))


def test_how_a_biologic_is_copied_is_read_from_its_name():
    def asset(generic, brand="B"):
        return {"modality": "biologic", "generic_name": generic, "brand_name": brand}
    assert assumptions._copied_as(asset("Zoster Vaccine Recombinant, Adjuvanted")) == "vaccine"
    assert assumptions._copied_as(asset("ciltacabtagene autoleucel")) == "cell or gene therapy"
    assert assumptions._copied_as(asset("valoctocogene roxaparvovec-rvox")) == \
        "cell or gene therapy"
    assert assumptions._copied_as(asset("exagamglogene autotemcel")) == "cell or gene therapy"
    assert assumptions._copied_as(asset("ocrelizumab")) == "protein"
    assert assumptions._copied_as({"modality": "small molecule", "generic_name": "x",
                                   "brand_name": "y"}) is None
    assert assumptions._copied_as(asset("Tetanus and Diphtheria Toxoids Adsorbed")) == \
        "vaccine"
    # the modality the engine reads, which fills the register's gaps, and the label the
    # curated modality file quotes: Pfizer's TicoVac is a biologic and a vaccine by them
    # alone, and was taken for a protein a biosimilar copies
    unstated = {"modality": None, "generic_name": None, "brand_name": "FSME-IMMUN / TicoVac"}
    assert assumptions._copied_as(unstated) is None
    assert assumptions._copied_as(unstated, "biologic", "PFE") == "vaccine"
    assert assumptions._copied_as({**unstated, "brand_name": "Ocrevus"}, "biologic",
                                  "ROG") == "protein"
    # and the other names on file: Iovance's Amtagvi carries no INN on the register
    amtagvi = {"modality": "biologic", "generic_name": None, "brand_name": "Amtagvi"}
    assert assumptions._copied_as(amtagvi) == "protein"
    assert assumptions._copied_as(amtagvi, aliases=["LN-145", "lifileucel"]) == \
        "cell or gene therapy"


def test_a_regimen_is_not_one_of_a_products_own_names(tmp_path):
    path = tmp_path / "names.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'IOVA', 'Iovance')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, modality, is_marketed)"
                 " VALUES (1, 1, 'Amtagvi', 'biologic', 1)")
    conn.execute("INSERT INTO asset_aliases (internal_code, asset_id, note) VALUES "
                 "('lifileucel', 1, 'development name'), "
                 "('Lifileucel plus Pembrolizumab', 1, 'regimen'), ('LN-145', 1, 'code')")
    conn.commit()
    assert sorted(assumptions._own_names(conn, 1)) == ["LN-145", "lifileucel"]
    conn.close()


# --- the long-run fall of a line nothing copies (R6b part 2) ---------------------------
# A line past its date with nothing copying it held flat for ever: Botox, Orencia, and the
# share of every awaiting line that never gets copied. On the book's own revenue such
# lines fell a revenue-weighted 3.0% a year (data/held_lines.csv).

HELD = {"from": 2012.5, "start": 2026.0, "fade": 5, "rate": 0.03}


def _falling(inputs, decline=0.03):
    return {**inputs, "held_decline": decline}


def test_a_line_long_past_its_date_falls_at_the_measured_rate_once_its_growth_fades():
    got = F.build(_falling(_product(year=2012, regions=[])))
    line = got["revenue_after_loe"]
    assert got["copy_entry"] is None and got["held_decline"] == 0.03
    # the first forecast year keeps the reported trend, and the fall phases in as the
    # growth fades, so the growth fades to -3% rather than to nil
    assert line[0] == pytest.approx(1000.0)
    steps = [b / a - 1.0 for a, b in zip(line, line[1:])]
    assert steps[:5] == pytest.approx([-0.03 * k / 5 for k in range(1, 6)])
    assert steps[4:] == pytest.approx([-0.03] * len(steps[4:]))
    assert line == pytest.approx([1000.0 * k for k in F.held_levels(got["years"], HELD)])
    # and its terminal value goes on at that rate, never the flat perpetuity
    tail = got["terminal_tail"]
    _w, y, in_base, legacy, extra = tail["parts"][0]
    assert set(extra) == {"held"} and extra["held"] == pytest.approx(HELD)
    multiple = F.terminal_multiple(0.0, 0.08, tail["end"], y, in_base, 0.25, 0.25, None,
                                   None, legacy, **extra)
    assert multiple == pytest.approx(0.97 / 0.11)
    assert any("fades to -3.0% a year" in n for n in got["notes"])
    assert got["rnpv"] < F.build(_product(year=2012, regions=[]))["rnpv"]


def test_a_line_awaiting_a_copy_falls_until_it_comes_and_the_curve_takes_it_on():
    got = F.build(_falling(_product(regions=[])))
    years = got["years"]
    held = {**HELD, "from": 2023.5}
    shape = (0.25, 0.25, None, None)
    expected, alive = [0.0] * len(years), 1.0
    for k in range(2028, 2034):
        cliff = k + 0.5
        line = F.follow([1000.0 * h for h in F.held_levels(years, held, cliff)], years,
                        cliff, shape)
        expected = [e + alive * 0.0275 * c for e, c in zip(expected, line)]
        alive *= 1 - 0.0275
    expected = [e + alive * 1000.0 * h for e, h in zip(expected, F.held_levels(years, held))]
    assert got["revenue_after_loe"] == pytest.approx(expected)
    # past the horizon, every part carries the fall until its own cliff
    assert all(part[-1]["held"] == pytest.approx(held)
               for part in got["terminal_tail"]["parts"])


@pytest.mark.parametrize("since, cliff", [(2012.5, None), (2023.5, 2038.5),
                                          (2031.25, None), (2031.25, 2037.5),
                                          (2030.5, 2034.5), (2041.5, None)])
def test_the_terminal_path_sums_to_the_multiple_for_a_held_line(since, cliff):
    held = {"from": since, "start": 2026.0, "fade": 5, "rate": 0.0296}
    extra = {"held": held, **({"cliff": cliff} if cliff else {})}
    in_base = cliff is None
    multiple = F.terminal_multiple(0.01, 0.08, 2035, 2023, in_base, 0.25, 0.25, None, None,
                                   None, **extra)
    years = list(range(2036, 2436))
    path = F.terminal_path(0.01, 2035, 2023, in_base, 0.25, 0.25, None, None, years,
                           **extra)
    assert sum(path[y] / 1.08 ** (y - 2035) for y in years) == pytest.approx(multiple,
                                                                              rel=1e-9)
    if cliff is None:
        # in the long run the line changes at (1 + growth) x (1 - rate), once it has
        # passed its date and its growth has faded
        assert path[2435] / path[2434] == pytest.approx(1.01 * (1 - 0.0296))


def test_a_floor_ahead_lets_the_fall_in_from_its_date():
    """A product too small to have drawn a copy holds its own path to its floor and falls
    from it."""
    got = F.build(_falling(_ahead(year=2030, base=300.0, actuals=[])))
    plain = F.build(_ahead(year=2030, base=300.0, actuals=[]))
    years, line, path = got["years"], got["revenue_after_loe"], plain["revenue_after_loe"]
    upto = years.index(2030)
    assert line[:upto] == pytest.approx(path[:upto])
    assert line[upto] == pytest.approx(path[upto] * (1 - 0.03 * 0.8 * 0.5))
    assert line[-1] / line[-2] == pytest.approx(0.97)


def test_with_the_fall_a_floor_moving_across_the_base_still_does_not_jump():
    values = {y: F.build(_falling(_ahead(year=y)))["rnpv"] for y in range(2022, 2031)}
    steps = [abs(values[y + 1] - values[y]) / values[y] for y in range(2022, 2030)]
    assert max(steps) < 0.08, steps


def test_with_the_fall_the_slider_still_never_falls():
    at = {y: F.build(_falling(_ahead(loe_year=y)))["rnpv"] for y in range(2026, 2036)}
    assert at[2030] == pytest.approx(F.build(_falling(_ahead()))["rnpv"])
    assert all(at[y + 1] >= at[y] for y in range(2026, 2035))


def test_a_held_line_moves_with_its_date_by_the_month():
    values = []
    for year in range(2022, 2033):
        for month in range(1, 13):
            inputs = _falling(_ahead(year=year, base=300.0, actuals=[]))
            inputs["loe"] = {**inputs["loe"], "date": f"{year}-{month:02d}-15"}
            values.append(F.build(inputs)["rnpv"])
    steps = [(b - a) / a for a, b in zip(values, values[1:])]
    assert max(abs(s) for s in steps) < 0.01, max(steps)
    assert min(steps) > -1e-9                     # a later date is never worth less


def test_a_region_long_past_its_date_falls_as_the_line_does():
    regions = [{"region": "INTL", "label": "Outside the US", "share": 0.4, "year": 2012,
                "in_base": False, "basis": "stated"}]
    got = F.build(_falling(_product(year=2012, regions=regions)))
    region = got["regions"][0]["revenue_after_loe"]
    assert region == pytest.approx([400.0 * k for k in F.held_levels(got["years"], HELD)])


def test_a_lower_terminal_growth_stated_stands_and_a_higher_one_is_brought_down():
    lower = _product(year=2012, regions=[], terminal_growth_pct=-0.05)
    assert F.build(_falling(lower))["held_decline"] is None
    assert F.build(_falling(lower))["rnpv"] == pytest.approx(F.build(lower)["rnpv"])
    higher = F.build(_falling(_product(year=2012, regions=[], terminal_growth_pct=0.02)))
    line = higher["revenue_after_loe"]
    assert line[-1] / line[-2] == pytest.approx(0.97)


def test_a_copy_selling_never_makes_a_line_worth_more():
    """A copied line with no US share on file is held, for want of the share: it falls
    at least as a line nothing copies does, so a competitor record never raises a value."""
    none = F.build(_falling(_product(year=2012, regions=[])))
    copied = F.build(_falling({**_product(year=2012, regions=[]),
                               "competitor": {"kind": "biosimilar", "since": "2019-01-01"}}))
    assert copied["competitor_unsplit"] is not None
    assert copied["rnpv"] <= none["rnpv"] * (1 + 1e-9)


def test_the_fall_is_read_from_its_file():
    assert assumptions.held_decline() == pytest.approx(0.013)


# --- a size in dollars ----------------------------------------------------------------
# The chance of a copy was measured on sizes in dollars, and the book keeps a filer's
# figures in its own currency: Novo's kroner made its products seven times their size.

def test_a_product_reported_in_another_currency_is_sized_in_dollars():
    dollars = F.build(_ahead(base=3000.0, actuals=[]))
    kroner = F.build({**_ahead(base=3000.0 / 0.1432, actuals=[]), "usd_per_unit": 0.1432})
    assert kroner["copy_entry"]["peak_musd"] == pytest.approx(3000.0)
    assert kroner["copy_entry"]["hazard"] == pytest.approx(dollars["copy_entry"]["hazard"])
    # read as dollars, the same product would be twenty-one billion and certain to draw one
    raw = F.build(_ahead(base=3000.0 / 0.1432, actuals=[]))
    assert raw["copy_entry"]["hazard"] > kroner["copy_entry"]["hazard"]
    # a currency with no rate stored is never guessed: the rate for all sizes together
    unknown = F.build({**_ahead(base=3000.0, actuals=[]), "usd_per_unit": None})
    assert unknown["copy_entry"]["hazard"] == pytest.approx(0.02)
    assert any("not being convertible to dollars" in n for n in unknown["notes"])


def test_the_rate_for_a_filers_currency_is_read_from_the_book(tmp_path):
    path = tmp_path / "fx.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency) VALUES "
                 "(1, 'NVO', 'Novo', 'DKK'), (2, 'LLY', 'Lilly', 'USD'), "
                 "(3, 'XYZ', 'Nowhere', 'ISK')")
    conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of, source) VALUES "
                 "('DKK', 'USD', 0.1432, '2026-12-21', 'ecb')")
    conn.commit()
    def owner(i):
        return {"owner_company_id": i}
    assert assumptions._usd_per_unit(conn, owner(1)) == pytest.approx(0.1432)
    assert assumptions._usd_per_unit(conn, owner(2)) == 1.0
    assert assumptions._usd_per_unit(conn, owner(3)) is None
    conn.close()
