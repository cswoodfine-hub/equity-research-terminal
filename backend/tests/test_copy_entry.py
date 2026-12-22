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
    assert (entry["first_year"], entry["hazard"], entry["until_years"]) == (2, 0.0275, 10)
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
