"""What a product with no exclusivity on file is given (roadmap R6b part 3; audit W3-13).

Until 2026-12-23 a small molecule took a certain cliff fourteen years from its approval or
launch, the most the law allows, and a biologic still to launch took one at its twelve-year
floor, the least the law allows. On the FDA's own records the first generic came to the
median challenged new molecular entity 13.7 years on, to a quarter by year ten and to
seven in ten by fifteen (data/generic_entry.csv), and on the book's own record a
biosimilar comes years after the floor or not at all (data/copy_entry.csv). A biosimilar,
licensed under 351(k), has no reference exclusivity of its own, yet carried twelve years
too."""

import pytest

import assumptions
import db
import forecast as F
import loe
from fetchers.exclusivity_purplebook import (APPLICANT_MAP, FLOOR_PROTECTION,
                                             parse_purple_book)

SHARES = {k: v for k, v in assumptions.generic_entry()["share"].items()}
SCHEDULE = {"share": SHARES, "source": "s"}
DEFAULTS = {"biologic": {"years_from_launch": 12, "source": "BPCIA"},
            "small molecule": {"years_from_launch": 14, "source": "measured"},
            "unknown": {"years_from_launch": 12, "source": "the shorter"}}
ENTRY = {"biologic": {"first_year": 2, "from_peak_musd": 500.0, "full_peak_musd": 4000.0,
                      "hazard": 0.0983, "pooled_hazard": 0.0297, "until_years": 10,
                      "source": "s"}}
SHAPES = {"biologic": {"year1_pct": 0.25, "decay_pct": 0.25, "late_decay_pct": None,
                       "late_from_year": None, "tail_decay_pct": 0.08, "source": "s"},
          "small molecule": {"year1_pct": 0.71, "decay_pct": 0.31, "late_decay_pct": 0.23,
                             "late_from_year": 4, "tail_decay_pct": None, "source": "s"},
          "unknown": {"year1_pct": 0.25, "decay_pct": 0.25, "late_decay_pct": None,
                      "late_from_year": None, "tail_decay_pct": None, "source": "s"}}


def _pipeline(modality="small molecule", start=2028, price=0.1, copied_as=None, **over):
    """A product still to launch, its patients built up from 1,000 a year at 20%
    stopping, so its stock settles at 5,000 and its revenue at 5,000 times the price."""
    scalars = {"therapy_mode": "chronic", "net_price_per_patient": price, "wacc": 0.08,
               "forecast_start_year": start, "forecast_years": 10, "cogs_pct": 0.2,
               "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.15, "pos": 1.0,
               "discontinuation_pct": 0.2, "terminal_growth_pct": 0.0}
    scalars.update(over)
    return {"scalars": scalars, "is_marketed": False, "modality": modality,
            "copied_as": copied_as or ("protein" if modality == "biologic" else None),
            "indications": [{"name": "X", "scalars": {},
                             "series": {"new_patients": {y: 1000
                                                         for y in range(start, start + 45)}}}],
            "loe": None, "loe_defaults": DEFAULTS, "generic_entry": SCHEDULE,
            "copy_entry": ENTRY, "erosion_defaults": SHAPES, "regions": [],
            "competitor": None, "actuals": []}


def _selling(approval_year, **over):
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0,
               "revenue_growth_pct": 0.0, "terminal_growth_pct": 0.0,
               "forecast_start_year": 2026, "forecast_years": 10, "wacc": 0.08,
               "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.15}
    scalars.update(over)
    return {"scalars": scalars, "indications": [], "is_marketed": True,
            "modality": "small molecule", "approval_year": approval_year, "loe": None,
            "loe_defaults": DEFAULTS, "generic_entry": SCHEDULE, "copy_entry": ENTRY,
            "erosion_defaults": SHAPES, "regions": [], "competitor": None, "actuals": []}


def test_the_schedule_is_read_from_its_file_and_its_middle_is_the_default():
    """The fourteen years are the middle of the measured spread, not the law's ceiling."""
    assert sum(SHARES.values()) == pytest.approx(1.0, abs=1e-3)
    running, median = 0.0, None
    for k in sorted(SHARES):
        running += SHARES[k]
        if running >= 0.5:
            median = k
            break
    assert median == 14 == int(assumptions.loe_defaults()["small molecule"]["years_from_launch"])
    # a quarter by year ten, seven in ten by fifteen
    assert sum(v for k, v in SHARES.items() if k <= 10) == pytest.approx(0.25, abs=0.03)
    assert sum(v for k, v in SHARES.items() if k <= 15) == pytest.approx(0.70, abs=0.03)


def test_a_small_molecule_with_nothing_on_file_waits_on_its_generic():
    got = F.build(_pipeline())
    entry = got["copy_entry"]
    assert entry["kind"] == "generic" and entry["median"] == 2028 + 14
    assert got["loe_year"] == 2042 and got["loe_basis"].startswith("default")
    # the line is the expectation over the year the generic comes, each cliff at the turn
    # of its year, and no fall before it: the product is still under its patents
    years, path = got["years"], got["revenue"]
    total = sum(v for v in SHARES.values() if v > 0)
    expected = [0.0] * len(years)
    for k, share in sorted(SHARES.items()):
        if share <= 0:
            continue
        line = F.follow(path, years, float(2028 + k), (0.71, 0.31, 0.23, 4))
        expected = [e + share / total * v for e, v in zip(expected, line)]
    assert got["revenue_after_loe"] == pytest.approx(expected)
    assert got["held_decline"] is None
    assert any("not a date a generic is known to come on" in n for n in got["notes"])
    # worth less than the certain cliff at its middle, the spread reaching both ways
    certain = F.build({**_pipeline(), "generic_entry": None})
    assert certain["copy_entry"] is None and got["rnpv"] < certain["rnpv"]


def test_a_product_whose_modality_is_not_on_file_keeps_the_certain_cliff():
    """A gene therapy as often as a tablet: neither measured treatment is known to fit,
    so the shorter statutory term stands as a certain cliff, as before."""
    got = F.build(_pipeline(modality=None))
    assert got["copy_entry"] is None and got["loe_year"] == 2028 + 12
    at = got["years"].index(2041)               # the year after the cliff: its year-one level
    assert got["revenue_after_loe"][at] == pytest.approx(0.75 * got["revenue"][at])


def test_a_stated_year_sets_the_middle_of_the_spread():
    moved = F.build(_pipeline(loe_year=2045))
    assert moved["copy_entry"]["median"] == 2045 and moved["loe_year"] == 2045


def test_a_stated_year_moves_the_schedule_and_never_falls():
    """The slider at the default's own year is the base, and a later year is never worth
    less: the stated year moves the whole spread. On the first cycle's path: under the
    approval tree (R7) a stated year is a date that stays while the default moves with a
    later launch, so the two meet only where the launch is the seeded one."""
    base = F.build(_pipeline(first_cycle_pct=1.0))
    record = base["loe_year"]
    at = {y: F.build(_pipeline(loe_year=y, first_cycle_pct=1.0))["rnpv"]
          for y in range(record - 5, record + 6)}
    assert at[record] == pytest.approx(base["rnpv"])
    assert all(at[y + 1] >= at[y] for y in range(record - 5, record + 5))
    tree = {y: F.build(_pipeline(loe_year=y))["rnpv"] for y in range(record - 5, record + 6)}
    assert all(tree[y + 1] >= tree[y] for y in range(record - 5, record + 5))


def test_a_product_selling_with_no_generic_on_file_is_read_from_where_it_stands():
    """Approved in 2014, nothing on file: no generic came in the twelve years behind it,
    so those are ruled out and the rest scaled up."""
    got = F.build(_selling(2014))
    entry = got["copy_entry"]
    assert entry["kind"] == "generic" and entry["from"] == 2026
    left = sum(v for k, v in SHARES.items() if 2014 + k >= 2026)
    first = min(k for k, v in SHARES.items() if 2014 + k >= 2026 and v > 0)
    years, path = got["years"], got["revenue"]
    line = F.follow(path, years, float(2014 + first), (0.71, 0.31, 0.23, 4))
    # the first year's own share, scaled up
    assert got["revenue_after_loe"][1] >= line[1] * SHARES[first] / left
    # older than the whole schedule: held, as a line past its date with nothing copying it
    old = F.build(_selling(1995))
    assert old["copy_entry"] is None and old["loe_in_base"]
    assert old["revenue_after_loe"] == pytest.approx(old["revenue"])


def test_a_biologic_still_to_launch_waits_on_a_copy_from_its_floor():
    """The twelve years are the floor a biosimilar waits on, for a product still to launch
    as for one selling (part 2), sized by what its forecast says it will sell."""
    got = F.build(_pipeline(modality="biologic", price=0.8))
    entry = got["copy_entry"]
    assert entry["sized_by"] == "forecast"
    assert entry["peak_musd"] == pytest.approx(max(got["revenue"]))
    assert entry["from"] == 2028 + 12
    assert entry["hazard"] == pytest.approx(0.0983 * min(1.0, (max(got["revenue"]) - 500)
                                                         / 3500))
    certain = F.build({**_pipeline(modality="biologic", price=0.8), "copy_entry": {}})
    assert got["rnpv"] > certain["rnpv"]


def test_a_biologic_sized_by_its_forecast_is_never_worth_less_when_it_sells_more():
    """Its size moves the chance of a copy: a larger forecast must never be worth less."""
    values = [F.build(_pipeline(modality="biologic", price=p))["rnpv"]
              for p in (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7, 0.8, 1.0, 1.5)]
    assert all(b > a for a, b in zip(values, values[1:])), values


def test_a_vaccine_or_a_gene_therapy_still_to_launch_keeps_its_floor():
    for kind in ("vaccine", "cell or gene therapy"):
        got = F.build(_pipeline(modality="biologic", price=0.8, copied_as=kind))
        assert got["copy_entry"] is None
        assert got["revenue_after_loe"][got["years"].index(2041)] < 0.8 * max(got["revenue"])


def test_a_biosimilar_has_no_exclusivity_of_its_own(tmp_path):
    """Byooviz is licensed under 351(k): the twelve years run for Lucentis, never for it."""
    path = tmp_path / "b.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'Biogen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " modality, is_marketed, internal_code) VALUES"
                 " (1, 1, 'Byooviz', 'ranibizumab-nuna', 'biologic', 1, 'BLA761202'),"
                 " (2, 1, 'Tysabri', 'natalizumab', 'biologic', 1, 'BLA125104')")
    conn.execute("INSERT INTO biosimilar_licences (bla_number, proprietary_name,"
                 " proper_name, applicant, licence_type, reference_proprietary,"
                 " reference_proper, approval_date) VALUES ('BLA761202', 'Byooviz',"
                 " 'ranibizumab-nuna', 'Samsung Bioepis', '351(k) Interchangeable',"
                 " 'Lucentis', 'ranibizumab', '2021-09-17')")
    conn.execute("INSERT INTO exclusivities (asset_id, region, protection_type, identifier,"
                 " expiry_date, source) VALUES"
                 " (1, 'US', 'reference product exclusivity (12y)', 'floor', '2033-09-17',"
                 " 'purple_book'),"
                 " (2, 'US', 'reference product exclusivity (12y)', 'floor', '2016-11-23',"
                 " 'purple_book')")
    conn.commit()
    assert loe.licensed_as_biosimilar(conn) == {1}
    got = loe.for_assets(conn, [1, 2])
    assert got[1]["date"] is None and got[1]["past"] is True
    assert got[1]["basis"].startswith("not a reference product")
    assert got[2]["date"] == "2016-11-23"          # a reference product keeps its floor
    conn.close()


def test_the_purple_book_writes_no_floor_for_a_biosimilar():
    header = ("N/R/U,Applicant,BLA Number,Proprietary Name,Proper Name,License Type,"
              "Strength,Dosage Form,Route of Administration,Product Presentation,"
              "Marketing Status,Licensure,Approval Date,Inter. Approval Date,"
              "Ref. Product Proper Name,Ref. Product Proprietary Name,Supplement Number,"
              "Submission Type,Inter. Supplement Number,License Number,Product Number,"
              "Center,Date of First Licensure,Exclusivity Expiration Date,"
              "First Interchangeable Exclusivity Exp. Date,"
              "Ref. Product Exclusivity Exp. Date,Orphan Exclusivity Exp. Date,"
              "Patent List Provided\n")
    rows = (",Amgen Inc.,103951,Aranesp,darbepoetin alpha,351(a),25MCG/1ML,Injection,"
            "IV,Vial,Rx,Licensed,17-Sep-01,,N/A,N/A,,Original,,1080,001,CDER,,,,,,\n"
            ",Amgen Inc.,761024,Amjevita,adalimumab-atto,351(k) Biosimilar,40MG,Injection,"
            "SC,Pen,Rx,Licensed,23-Sep-16,,adalimumab,Humira,,Original,,1080,001,CDER,"
            ",,,,,\n")
    by_code = {r["internal_code"]: r for r in parse_purple_book(
        "Purple Book\n\nlegend\n" + header + rows, APPLICANT_MAP)}
    floors = {code: [e for e in r["exclusivities"]
                     if e["protection_type"] == FLOOR_PROTECTION]
              for code, r in by_code.items()}
    assert floors.get("BLA103951")                   # the reference product's twelve years
    assert not floors.get("BLA761024")               # none for the copy
    assert all("biosimilar" not in r for r in by_code.values())


def test_the_schedule_reaches_the_engine():
    got = assumptions.generic_entry()
    assert got["share"][14] == pytest.approx(0.1157) and "Paragraph IV" in got["source"]
