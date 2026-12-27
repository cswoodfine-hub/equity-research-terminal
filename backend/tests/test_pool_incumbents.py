"""Every drug, marketed or in development, draws on one population (roadmap R5, W3-05).

The obesity and incretin class reached $314bn unrisked in 2035 because the marketed
incumbents stood outside the shared pool. These tests pin how they join it: as stocks of
patients drawn from their own US revenue at a sourced price, cut only in a year the pool
runs short; and the two rules that came with them, because without them the incumbents
raised the class instead of bounding it: the factor a claimant keeps is weighted year by
year as its value is, and the treated leave the population at its own exit rate.
"""

from __future__ import annotations

import csv
import pathlib
import re

import pytest

import capture_anchor as CA
import forecast
import pool_crowding as PC

ROOT = pathlib.Path(__file__).resolve().parents[2]
REGISTER = ROOT / "data" / "pool_incumbents.csv"
SEEDS = ROOT / "data" / "assumptions"


def _claim(name, peak, start=2027, prevalence=100e6, incidence=1e6, stop=0.648,
           eligible=1.0, midpoint=3.0, steepness=1.4, carryover=None, pos=1.0, rate=None):
    return {"asset_id": abs(hash(name)) % 10_000, "name": name, "ticker": "AAA",
            "indication": "Obesity", "indication_id": 15, "start": start,
            "prevalence": prevalence, "eligible_pct": eligible, "incidence": incidence,
            "peak": peak, "midpoint": midpoint, "steepness": steepness, "funnel": 1.0,
            "multiple": 1.0, "stop": stop, "carryover": carryover, "pos": pos, "rate": rate}


def _incumbent(name, stock, opening, start=2026, stop=0.648, pool=None):
    pool = pool or _claim("pool", 0.0)
    return {"kind": "incumbent", "asset_id": abs(hash(name)) % 10_000 + 20_000,
            "name": name, "ticker": "INC", "indication": "Obesity", "indication_id": None,
            "start": start, "entry_year": 2020, "pos": 1.0, "stop": stop, "rate": None,
            "stock": dict(stock), "opening": opening, "price": 4000.0,
            "peak": 0.0, "midpoint": 0.0, "steepness": 0.0, "funnel": 1.0,
            **{k: pool[k] for k in ("prevalence", "eligible_pct", "incidence", "carryover",
                                    "multiple")}}


def _rows():
    with REGISTER.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle
                                   if line.strip() and not line.startswith("#")))


# --- the register -------------------------------------------------------------------
def test_every_priced_incumbent_carries_its_source_and_basis():
    rows = _rows()
    assert rows, "the register must hold the obesity incumbents"
    for row in rows:
        assert row["group_key"] and row["ticker"] and row["brand"] and row["label"]
        assert row["price_source"].strip(), f"{row['brand']}: every row says where, or why not"
        if row["net_price_usd"].strip():
            assert row["price_basis"] in ("labelled_year_net", "self_pay"), row["brand"]
            assert row["pool_share"].strip() and row["pool_share_source"].strip(), row["brand"]
            assert row["stopping_pct"].strip() and row["stopping_source"].strip(), row["brand"]
        else:
            assert row["price_basis"] in ("none", "excluded"), row["brand"]


def test_a_cms_price_is_a_labelled_year_net_of_the_makers_own_gross_to_net():
    """The basis the owner chose on 2026-12-26: CMS Part D spending a claim over a labelled
    year, net of the maker's own filed US gross-to-net. A typo in a register row is caught
    against its own words."""
    checked = 0
    for row in _rows():
        if row["price_basis"] != "labelled_year_net":
            continue
        src = row["price_source"]
        claim = float(re.search(r"\$([\d,]+\.\d+) a claim", src).group(1).replace(",", ""))
        days = 28 if "x 365 / 28" in src else 30 if "x 365 / 30" in src else None
        assert days, row["brand"]
        gtn = float(re.search(r"x \(1 - (0\.\d+)\)", src).group(1))
        assert gtn in (0.5883, 0.695), row["brand"]           # Lilly's 10-K, Novo's report
        gross = claim * 365 / days
        assert f"${gross:,.2f} a labelled year" in src, row["brand"]
        assert float(row["net_price_usd"]) == pytest.approx(gross * (1 - gtn), rel=2e-4), row["brand"]
        checked += 1
    assert checked >= 6


def test_a_diabetes_brand_counts_only_its_patients_with_obesity(monkeypatch):
    rows = {r["brand"]: r for r in PC.incumbent_rows()}
    assert rows["Mounjaro"]["pool_share"] == pytest.approx(0.163 * 0.403 / 0.113, abs=5e-5)
    assert "Data Brief 516" in rows["Ozempic"]["pool_share_source"]
    assert rows["Zepbound"]["pool_share"] == 1.0
    monkeypatch.setattr(PC, "incumbent_asset", lambda conn, t, b: 7 if b == "Mounjaro" else None)
    monkeypatch.setattr(PC, "base_us_revenue", lambda conn, aid, scen="base": {2025: 7109.07, 2026: 14218.14})

    class _Conn:
        def execute(self, *a):
            class _R:
                def fetchone(self):
                    return (None,)
            return _R()
    monkeypatch.setattr(PC.db, "version", lambda conn: ("x", 1, 1))
    PC._INCUMBENTS.clear()
    got = PC.incumbents(_Conn(), "obesity", first=2026)
    PC._INCUMBENTS.clear()
    (mounjaro,) = got
    assert mounjaro["opening"] == pytest.approx(1e6 * 0.5813, rel=1e-3)
    assert mounjaro["stock"][2026] == pytest.approx(2e6 * 0.5813, rel=1e-3)


def test_foundayos_self_pay_year_is_thirty_day_months():
    row = next(r for r in _rows() if r["brand"] == "Foundayo")
    assert float(row["net_price_usd"]) == pytest.approx(299 * 365 / 30, abs=0.006)
    assert "a month being 30 days" in row["price_source"]


def test_a_product_with_no_sourced_price_is_named_and_left_out():
    rows = {r["brand"]: r for r in PC.incumbent_rows()}
    for brand in ("Saxenda", "Victoza"):
        assert rows[brand]["price"] is None
        assert rows[brand]["price_source"]


# --- the solve -----------------------------------------------------------------------
def test_an_incumbents_patients_are_out_of_the_pool_from_the_start():
    """Its opening stock is on drug, not untreated, so the shared pool opens without it and
    a pipeline drug launching beside it starts fewer patients than it would alone."""
    pipe = _claim("pipe", 0.04)
    alone = PC.solve([pipe, _claim("rival", 1e-9)], years=20, first_year=2026)
    inc = _incumbent("held", {y: 10e6 for y in range(2026, 2046)}, 10e6)
    beside = PC.solve([pipe, _claim("rival", 1e-9), inc], years=20, first_year=2026)
    assert beside["shared"][0]["untreated"] == pytest.approx(alone["shared"][0]["untreated"] - 10e6)
    mine = lambda got: next(a for a in got["assets"] if a["name"] == "pipe")
    assert mine(beside)["ratio"] < mine(alone)["ratio"]


def test_an_incumbent_holds_its_forecast_where_the_pool_is_ample():
    path = {y: 5e6 + 1e5 * (y - 2026) for y in range(2026, 2046)}
    inc = _incumbent("held", path, 4.8e6)
    got = PC.solve([_claim("pipe", 0.02), inc], years=20, first_year=2026)
    mine = next(a for a in got["assets"] if a["kind"] == "incumbent")
    assert mine["kept"] == pytest.approx([1.0] * 20)
    assert mine["held"] == pytest.approx([path[y] for y in range(2026, 2046)])
    assert got["rationed_years"] == 0


def test_a_short_year_cuts_every_claimant_by_the_same_factor():
    """The neutral rule holds for an incumbent as for the pipeline: the pool ran out, and
    nobody is told who wins."""
    small = dict(prevalence=1e6, incidence=1e4)
    pipe = _claim("pipe", 0.9, start=2026, midpoint=0.0, steepness=5.0, **small)
    # No opening stock, so the first year's pool is the same shared or alone and each
    # claimant's first-year cut is the rationing alone.
    inc = _incumbent("held", {y: 8e5 for y in range(2026, 2036)}, 0.0,
                     pool=_claim("pool", 0.0, **small))
    got = PC.solve([pipe, inc], years=10, first_year=2026)
    first = got["shared"][0]
    assert first["rationed"] and first["started"] == pytest.approx(first["pool"])
    cut = [a["crowded"][0] / a["uncrowded"][0] for a in got["assets"]]
    assert cut[0] < 1.0 and cut[0] == pytest.approx(cut[1], rel=1e-9)
    mine = next(a for a in got["assets"] if a["kind"] == "incumbent")
    assert min(mine["kept"]) < 1.0


def test_patients_leaving_a_falling_line_go_back_to_the_pool():
    """At its loss of exclusivity a brand's revenue falls faster than its patients stop.
    The pool counts patients on the modelled drugs only, so the rest go back to it."""
    path = {2026: 6e6, 2027: 6e6, 2028: 1e6, 2029: 1e6}
    inc = _incumbent("cliff", path, 6e6, stop=0.1)
    got = PC.solve([_claim("pipe", 1e-6), inc], years=4, first_year=2026)
    held = next(a for a in got["assets"] if a["kind"] == "incumbent")["held"]
    assert held[2] == pytest.approx(1e6)


def test_the_population_is_conserved_where_the_pool_has_an_exit():
    """Without conservation the untreated pool refilled to the full prevalence whatever was
    on drug, so the treated were extra people."""
    claims = [_claim("a", 0.05), _claim("b", 0.05)]
    on = PC.solve(claims, years=40, first_year=2027, conserve=True)
    off = PC.solve(claims, years=40, first_year=2027, conserve=False)
    total = lambda r: r["untreated"] + r["treated"]
    assert on["conserved"] and not off["conserved"]
    assert total(on["shared"][-1]) == pytest.approx(100e6, rel=0.01)
    # Unconserved, the treated escape the pool's exit while on drug and the untreated pool
    # refills behind them: 104.1mm people in a population of 100mm after forty years.
    assert total(off["shared"][-1]) > 100e6 * 1.03


def test_a_line_of_therapy_and_a_closed_pool_are_left_as_they_were():
    line = dict(prevalence=1e5, incidence=1e5)
    for pair in ([_claim("a", 0.2, **line), _claim("b", 0.2, **line)],
                 [_claim("c", 0.05, carryover=1.0), _claim("d", 0.05, carryover=1.0)]):
        on = PC.solve(pair, years=20, first_year=2027, conserve=True)
        off = PC.solve(pair, years=20, first_year=2027, conserve=False)
        assert [a["crowded"] for a in on["assets"]] == [a["crowded"] for a in off["assets"]]


def test_the_factor_is_weighted_year_by_year_at_the_claimants_rate():
    claims = [_claim("a", 0.05, rate=0.08), _claim("b", 0.05, start=2030, rate=0.08)]
    got = PC.solve(claims, years=25, first_year=2027)
    for a in got["assets"]:
        w = [1.08 ** -k for k in range(25)]
        want = sum(c * x for c, x in zip(a["crowded"], w)) / sum(u * x for u, x in zip(a["uncrowded"], w))
        assert a["ratio"] == pytest.approx(want)
        assert a["peak_ratio"] == pytest.approx(max(a["crowded"]) / max(a["uncrowded"]))


def test_a_drug_that_peaks_after_its_rivals_lose_exclusivity_is_charged_its_crowded_years():
    """The case that set the rule: incumbents crowd the pool for a decade, then fall; a
    pipeline drug peaking after that kept a peak ratio its crowded years never set."""
    inc = _incumbent("held", {**{y: 25e6 for y in range(2026, 2036)},
                              **{y: 1e6 for y in range(2036, 2056)}}, 20e6)
    pipe = _claim("late", 0.03, start=2030, midpoint=6.0, rate=0.08)
    got = PC.solve([pipe, _claim("rival", 1e-9), inc], years=30, first_year=2026)
    mine = next(a for a in got["assets"] if a["name"] == "late")
    assert mine["ratio"] < mine["peak_ratio"]


def test_the_solve_says_which_pool_the_incumbents_joined():
    inc = _incumbent("held", {y: 1e6 for y in range(2026, 2046)}, 1e6)
    got = PC.solve([_claim("a", 0.02), _claim("b", 0.02), inc], years=20, first_year=2026)
    lead = got["pools"][0]
    assert lead["incumbents"] == 1
    assert got["shared_at_odds"] and "incumbents" in got["shared_at_odds"][0]


def test_a_solve_in_progress_is_not_solved_inside_itself(tmp_path, monkeypatch):
    """Building an incumbent asks for the crowding of its own layers, in the same group:
    that inner ask is answered with nothing rather than recursing."""
    monkeypatch.setattr(PC, "_key", lambda conn, ind, scen: (("book", "obesity"), None))
    PC._SOLVING.add(("book", "obesity"))
    try:
        assert PC.group_solve(None, 15) is None
        assert PC.ratios(None, 15) == {}
    finally:
        PC._SOLVING.discard(("book", "obesity"))


# --- the engine hook ----------------------------------------------------------------
def test_a_rationed_year_cuts_the_approved_business_and_says_so():
    notes = []
    got = forecast.pool_kept([100.0, 100.0, 100.0], [2030, 2031, 2032], {2031: 0.8}, notes)
    assert got == pytest.approx([100.0, 80.0, 100.0])
    assert notes and "runs short from 2031" in notes[0]


def test_no_rationed_year_moves_nothing():
    revenue = [10.0, 20.0]
    assert forecast.pool_kept(revenue, [2030, 2031], {}, []) is revenue
    assert forecast.pool_kept(revenue, [2030, 2031], None) is revenue


# --- the anchor ----------------------------------------------------------------------
def test_the_anchor_takes_the_other_incumbents_out_of_its_last_year_only(tmp_path, monkeypatch):
    from tests.test_capture_anchor import BOOK, _seed
    conn = _seed(tmp_path, revenue=BOOK)
    untreated = CA.measure(conn, 20, pool="untreated")
    monkeypatch.setattr(CA, "other_incumbents", lambda c: (10e6, ["Mounjaro", "Wegovy"]))
    shared = CA.measure(conn, 20)
    conn.close()
    assert shared["pool"] == "shared" and shared["others"] == 10e6
    assert [s["rate"] for s in shared["series"][:-1]] == [s["rate"] for s in untreated["series"][:-1]]
    last_u, last_s = untreated["series"][-1], shared["series"][-1]
    assert last_s["starts"] == pytest.approx(last_u["starts"])
    assert last_s["pool"] == pytest.approx(last_u["pool"] - 10e6)
    assert "every other marketed incretin" in CA.basis(shared)


def test_every_rebased_penetration_is_the_old_one_times_the_anchors_move():
    """The 23 obesity penetrations written as multiples of the anchor moved with it, and
    nothing else did: each says what it was, and the two agree to rounding."""
    moved = 0
    for path in SEEDS.glob("*.csv"):
        with path.open(newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if line.strip() and not line.startswith("#")]
        for row in csv.DictReader(lines):
            if row.get("key") != "penetration_peak_pct" or "rebased 2026-12-26 onto the shared pool" \
                    not in (row.get("source") or ""):
                continue
            was = float(re.match(r"was (\d\.\d+)", row["note"]).group(1))
            assert float(row["value"]) == pytest.approx(round(was * 0.033944 / 0.032576, 6),
                                                        abs=1.5e-6), path.name
            moved += 1
    assert moved == 23
