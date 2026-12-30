"""Roadmap R2 to R4 of the 2026-12-18 audit (2026-12-23): a product carries its own costs, a
pipeline programme its own development, and the company its G&A, research budget, the
launches that budget buys, the tax on its whole profit and the cost of financing its
shortfall, priced by one function the headline and every trial share.

The audit's own regression tests are here where they hold: W4-03 (a launch year shows
the loss a launch makes), W4-02 (no comparator plug, tax or R&D), W2-03 (a nil programme's
launch year moves nothing), W2-04 (retiring a programme lowers spend only once nothing is
left), W2-02 and W7-08 (a trial moves the spend and the financing), W4-07 (no unnamed
launch before the visible horizon), W7-07 (a failure frees research, it buys no launch),
W4-04 (a growing franchise's margin widens and a cliff's narrows), W1-08 and W7-18 (losses
shelter later profit), W4-01 (Lilly's charge under 8%), W6-03 (no partner share in the
launches' ratios), W4-11 (a growing company pays for growth), LEAD-01 (the parts and the
company's lines add to the enterprise value)."""

import csv
import glob
import math
import pathlib

import pytest

import cost_structure
import db
import dev_costs
import forecast
import forecast_view as V
import future_pipeline as FP

DATA = db.BACKEND_DIR.parent / "data"


# --- the development tree ------------------------------------------------------------

def _dev(phase="Phase 3", area="Neuroscience"):
    got = dev_costs.inputs_for(area, phase)
    assert got is not None
    return got


def test_a_programme_with_no_chance_carries_no_development():
    """W2-03: a nil asset's launch year must not move the company's value."""
    assert dev_costs.tree(_dev(), 0.0, 2028, 2025) is None


def test_the_remaining_stages_are_charged_at_the_chance_each_is_reached():
    tree = dev_costs.tree(_dev("Phase 2"), 0.15, 2031, 2025, inflation=0.0)
    stages = tree["stages"]
    assert [s["stage"] for s in stages] == ["Phase 2", "Phase 3", "the review"]
    assert stages[0]["reach"] == 1.0
    assert stages[1]["reach"] == pytest.approx(stages[0]["odds"])
    # The chain's product is the asset's own probability.
    assert math.prod(s["odds"] for s in stages) == pytest.approx(0.15)
    assert sum(tree["schedule"].values()) == pytest.approx(
        sum(s["cost"] * s["reach"] for s in stages))


def test_odds_alone_never_skip_a_phase_the_launch_date_leaves_time_for():
    """Vaxcyte's 31-valent vaccine: Phase 3 at 93%, launching in 2030, with the time for
    its trials. A filed product with its launch next year starts at the review."""
    long_way = dev_costs.tree(_dev("Phase 3", "Infectious disease"), 0.93, 2030, 2025)
    assert long_way["stages"][0]["stage"] == "Phase 3"
    filed = dev_costs.tree(_dev("Phase 3"), 0.87, 2027, 2025)
    assert [s["stage"] for s in filed["stages"]] == ["the review"]


def test_launch_preparation_is_spent_but_is_not_research():
    tree = dev_costs.tree(_dev(), 0.5, 2029, 2025, prep=100.0)
    assert sum(tree["schedule"].values()) > sum(tree["rd_schedule"].values())
    assert tree["schedule"][2028] - tree["rd_schedule"].get(2028, 0.0) > 0


def test_a_leg_is_the_npv_at_its_odds_less_the_development_and_averages_back():
    built = {"npv": 1000.0, "pos": 0.5,
             "development": {"pv_pre": 40.0, "pv_post": 60.0}}
    built["rnpv"] = 1000.0 * 0.5 - 100.0
    p_gate, success, failure = 0.625, 0.8, 0.0
    assert p_gate * success + (1 - p_gate) * failure == pytest.approx(0.5)
    value = (p_gate * forecast.leg_value(built, success)
             + (1 - p_gate) * forecast.leg_value(built, failure))
    assert value == pytest.approx(built["rnpv"])
    assert forecast.leg_value(built, 0.5) == pytest.approx(built["rnpv"])


# --- fixed selling -------------------------------------------------------------------

def test_a_product_on_sale_holds_its_selling_in_real_terms_and_halves_it_after_its_cliff():
    scalars = {"selling_fixed_pct": 0.1}
    inputs = {"is_marketed": True, "inflation": 0.02, "fixed_taper": 0.5}
    years = [2026, 2027, 2028, 2029, 2030]
    fixed = forecast.selling_fixed(scalars, inputs, years, [100.0] * 5, 100.0, 2028, False)
    assert fixed[0] == pytest.approx(10.0 * 1.02)
    assert fixed[2] == pytest.approx(10.0 * 1.02 ** 3)
    assert fixed[3] == pytest.approx(10.0 * 1.02 ** 4 * 0.5)
    assert fixed[4] == pytest.approx(10.0 * 1.02 ** 5 * 0.25)


def test_a_launch_carries_its_selling_from_its_first_year_sized_on_its_peak():
    scalars = {"selling_fixed_pct": 0.07}
    inputs = {"is_marketed": False, "inflation": 0.0}
    years = [2026, 2027, 2028, 2029]
    revenue = [0.0, 100.0, 600.0, 1000.0]
    fixed = forecast.selling_fixed(scalars, inputs, years, revenue, 0.0, None, False)
    assert fixed == [0.0, 70.0, 70.0, 70.0]


def test_an_approved_drug_with_no_sales_yet_carries_the_selling_of_a_launch():
    """Approval does not shrink a field force. With no sales in the year before the window
    a patient build is sized on its peak, on sale or not; one that sold is on its base, and
    so is a franchise, whose revenue is grown from what it reports."""
    years = [2026, 2027, 2028]
    revenue = [100.0, 600.0, 1000.0]

    def fixed(mode, opening, on_sale=True, series=revenue):
        return forecast.selling_fixed({"selling_fixed_pct": 0.07, "therapy_mode": mode},
                                      {"is_marketed": on_sale, "inflation": 0.0}, years,
                                      series, opening, None, False)
    for mode in forecast.PATIENT_MODES:
        assert fixed(mode, 0.0) == pytest.approx([70.0, 70.0, 70.0])
        assert fixed(mode, 0.0) == fixed(mode, 0.0, on_sale=False)
        assert fixed(mode, 50.0) == pytest.approx([3.5, 3.5, 3.5])
        # Nothing is charged before it sells, and nothing at all where it never does.
        assert fixed(mode, 0.0, series=[0.0, 600.0, 1000.0]) == pytest.approx([0.0, 70.0, 70.0])
        assert fixed(mode, 0.0, series=[0.0] * 3) == [0.0] * 3
    assert fixed("franchise", 0.0) == pytest.approx([7.0, 7.0, 7.0])
    assert fixed("marketed", 200.0) == pytest.approx([14.0, 14.0, 14.0])


def test_a_launch_year_shows_the_loss_a_launch_makes():
    """W4-03: the operating result is negative while revenue is below the fixed cost."""
    scalars = {"cogs_pct": 0.067, "sga_pct": 0.08, "rd_pct": 0.0, "other_costs_pct": 0.0,
               "tax_rate": 0.2557}
    rows = forecast.fcff([100.0, 1000.0], [0.0, 0.0], scalars, "chronic",
                         fixed=[150.0, 150.0])
    assert rows[0]["ebit"] < 0 < rows[1]["ebit"]
    assert rows[0]["tax"] == 0.0


def test_a_growing_franchise_widens_its_margin_and_a_cliff_narrows_it():
    """W4-04: a ratio of revenue cannot do either."""
    scalars = {"cogs_pct": 0.05, "sga_pct": 0.08, "rd_pct": 0.0, "tax_rate": 0.2}
    inputs = {"is_marketed": True, "inflation": 0.0}
    years = [2026, 2027, 2028, 2029]
    revenue = [1000.0, 1500.0, 2000.0, 600.0]
    fixed = forecast.selling_fixed({"selling_fixed_pct": 0.15}, inputs, years, revenue,
                                   1000.0, 2028, False)
    rows = forecast.fcff(revenue, [0.0] * 4, scalars, "marketed", fixed=fixed)
    margins = [r["ebit"] / r["revenue"] for r in rows]
    assert margins[0] < margins[1] < margins[2]
    assert margins[3] < margins[2]


def test_a_royalty_is_a_line_of_its_own_and_a_received_one_adds():
    rows = forecast.fcff([100.0], [0.0], {"royalty_pct": 0.2}, "marketed")
    assert rows[0]["royalty"] == pytest.approx(20.0) and rows[0]["ebit"] == pytest.approx(80.0)
    rows = forecast.fcff([100.0], [0.0], {"royalty_pct": -0.05}, "marketed")
    assert rows[0]["ebit"] == pytest.approx(105.0)


# --- the cost rules ------------------------------------------------------------------

def test_every_company_has_a_stack_and_every_comparator_names_its_donor():
    stacks = cost_structure.stacks()
    assert len(stacks) >= 76
    for ticker, row in stacks.items():
        assert row["stack"] in ("own", "comparator", "none"), ticker
        if row["stack"] == "comparator":
            assert row["donor"] and row["cogs"] in ("modality", "seed"), ticker
            assert cost_structure.statutory_rate(row["domicile"])[0] is not None, ticker


def test_a_clinical_small_molecule_is_costed_on_its_modality_not_its_donor():
    """W4-02: below 12% (W4-03: below 10%)."""
    rate, basis = cost_structure.cogs_rate("small molecule", "ulixacaltamide")
    assert rate < 0.10 and "small molecule" in basis
    assert cost_structure.modality_class(None, "retatrutide") == "peptide"
    assert cost_structure.modality_class("biologic", "dulaglutide") == "biologic"


def _launching(mature=False):
    return {"stack": "comparator", "cogs_rule": "modality", "donor": "BIIB",
            "domicile": "US", "selling_own": 1.3, "mature": mature, "admin_only": False,
            "revenue": 50.0, "sga": 110.0, "sbc_share": 0.0}


def test_a_company_still_launching_costs_its_product_on_sale_as_a_launch(monkeypatch):
    """Revolution Medicines' filed selling was 130% of its first year's revenue. A
    comparator whose filings show no business at scale takes the launch analogue on its
    product on sale, struck on that product's own peak, not its own launch-year ratio."""
    seeded = {"cogs_pct": 0.3, "sga_pct": 0.5, "rd_pct": 0.2, "other_costs_pct": 0.05,
              "tax_rate": 0.1}
    monkeypatch.setattr(cost_structure, "company", lambda *a, **k: _launching())
    out = cost_structure.for_asset(None, 1, "TEST", seeded, modality="small molecule",
                                   name="testinib", is_marketed=True, anchor_year=2025)
    assert out["selling_pct"] == pytest.approx(cost_structure.value("launch_selling_pct"))
    assert out["selling_base"] == "peak"
    monkeypatch.setattr(cost_structure, "company", lambda *a, **k: _launching(mature=True))
    out = cost_structure.for_asset(None, 1, "TEST", seeded, modality="small molecule",
                                   name="testinib", is_marketed=True, anchor_year=2025)
    assert out["selling_pct"] == pytest.approx(1.3) and "selling_base" not in out
    # Struck on the peak, carried from the first year it sells.
    fixed = forecast.selling_fixed({"selling_fixed_pct": 0.07, "selling_base": "peak"},
                                   {"is_marketed": True, "inflation": 0.0},
                                   [2026, 2027, 2028], [100.0, 400.0, 1000.0], 50.0, None,
                                   False)
    assert fixed == pytest.approx([70.0, 70.0, 70.0])


def test_capital_spending_above_revenue_is_not_plant_that_scales_with_sales(monkeypatch):
    """Collaboration income made Revolution Medicines' capital spending read as 300% of
    revenue, and so as a company that builds its own plant. Above its revenue it is not."""
    import sqlite3
    import growth_investment as GI
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE companies (id INTEGER, ticker TEXT)")
    conn.execute("INSERT INTO companies VALUES (1, 'TEST')")
    monkeypatch.setattr(GI, "pooled", lambda c: {"intensity": 0.5, "capex": 0.314,
                                                 "working_capital": 0.221, "counted": 30,
                                                 "added": 1e12})
    monkeypatch.setattr(cost_structure, "stack", lambda t: {"stack": "comparator"})

    def series(revenue, capex):
        def fy(conn_, cid, metric, start, end):
            v = revenue if metric == "Revenues" else capex
            return {y: {"value": v} for y in (2023, 2024, 2025)}
        return fy
    monkeypatch.setattr(GI.IA, "fy_series", series(10.0, 30.0))
    got = GI.rule(conn, "TEST")
    assert got["value"] == pytest.approx(0.221) and got["wc"] == pytest.approx(0.221)
    monkeypatch.setattr(GI.IA, "fy_series", series(1000.0, 60.0))
    assert GI.rule(conn, "TEST")["value"] == pytest.approx(0.314 + 0.221)


def test_parameters_are_sourced():
    for key, row in cost_structure.params().items():
        assert row["source"] and "PLACEHOLDER" not in row["source"], key


def test_no_seed_both_nets_a_royalty_and_charges_it():
    """A royalty re-expressed as a line leaves the share that is left after it, never the
    share that already netted it."""
    for path in glob.glob(str(DATA / "assumptions" / "*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(line for line in handle if not line.startswith("#")))
        keys = {r["key"]: r for r in rows if (r.get("scenario") or "base") == "base"}
        if "royalty_pct" not in keys or "economics_share" not in keys:
            continue
        assert keys["economics_share"]["source"].startswith("re-expressed 2026-12-23"), path


def test_lillys_charge_is_solved_on_matched_vintages():
    """W4-01: the charge solved against 2018-2025 cash, applied to 2026 lines, carried 17
    points of margin expansion as a cost. Under 8%."""
    seen = 0
    for path in glob.glob(str(DATA / "assumptions" / "*.csv")):
        with open(path, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(line for line in handle if not line.startswith("#")):
                if row.get("ticker") == "LLY" and row.get("key") == "other_costs_pct":
                    seen += 1
                    assert float(row["value"]) < 0.08, path
    assert seen >= 40


def test_bristols_cost_of_sales_leaves_pfizers_share_on_eliquis():
    """W6-03: the company blend carries no partner share; Eliquis carries it."""
    with open(DATA / "assumptions" / "bmy_eliquis.csv", newline="", encoding="utf-8") as h:
        rows = {r["key"]: r for r in csv.DictReader(l for l in h if not l.startswith("#"))}
    assert float(rows["royalty_pct"]["value"]) == pytest.approx(6980 / 14443, abs=1e-4)
    assert float(rows["cogs_pct"]["value"]) == pytest.approx((13936 - 6980) / 48194,
                                                               abs=1e-4)


# --- the research programme ----------------------------------------------------------

def _programme(**over):
    args = dict(budget={"base": 100.0, "inflation": 0.0, "hold_until": 2030,
                        "blend_years": 5, "intensity": 0.2, "going": {},
                        "development": {}},
                rate=0.3, lag=8, life=12, erosion_year1=0.25, erosion_decay=0.2,
                ratios={"cogs": 0.1, "sga": 0.2, "royalty": 0.0, "other": 0.0, "tax": 0.2},
                discount=0.07, base_year=2025, horizon=60)
    args.update(over)
    return FP.programme(**args)


def test_no_unnamed_launch_comes_before_the_research_spent_after_the_anchor_can_buy_one():
    """W4-07: research already spent bought the named pipeline; the first unnamed launch
    is the first forecast year's research, a lag later."""
    got = _programme()
    assert got["first_launch_year"] == 2026 + 8
    assert all(f["revenue"] == 0 for f in got["flows"] if f["year"] < 2034)


def test_the_named_pipelines_development_comes_out_of_the_research_budget():
    got = _programme(budget={"base": 100.0, "inflation": 0.0, "hold_until": 2030,
                             "blend_years": 5, "intensity": 0.2, "going": {},
                             "development": {2026: 60.0, 2027: 150.0}})
    spend = {f["year"]: f["spend"] for f in got["flows"]}
    assert spend[2026] == pytest.approx(40.0)
    assert spend[2027] == 0.0


def test_a_failure_frees_research_and_buys_no_launch_before_the_lag():
    """W7-07: a named programme's development dropping (it failed) raises the research
    budget that year, whose launches come a lag later, never at once."""
    alive = _programme(budget={"base": 100.0, "inflation": 0.0, "hold_until": 2030,
                               "blend_years": 5, "intensity": 0.2, "going": {},
                               "development": {2026: 50.0}})
    failed = _programme()
    early = lambda got: sum(f["revenue"] for f in got["flows"] if f["year"] < 2034)
    assert early(alive) == early(failed) == 0.0
    assert failed["spend_value"] > alive["spend_value"]


def test_the_spend_winds_down_with_the_chance_the_company_is_still_going():
    full = _programme()
    half = _programme(budget={"base": 100.0, "inflation": 0.0, "hold_until": 2030,
                              "blend_years": 5, "intensity": 0.2,
                              "going": {y: 0.5 for y in range(2026, 2086)},
                              "development": {}})
    held = lambda got: {f["year"]: f["spend"] for f in got["flows"] if f["year"] <= 2030}
    assert all(held(half)[y] == pytest.approx(0.5 * held(full)[y]) for y in held(full))
    assert half["spend_value"] < full["spend_value"]


def test_the_renewal_cap_binds_spend_and_credit_alike():
    """W4-19: the uncredited share of the launches' research is neither bought with nor
    spent."""
    got = _programme(rate=0.6, budget={"base": 100.0, "inflation": 0.0,
                                       "hold_until": 2030, "blend_years": 5,
                                       "intensity": 0.5, "going": {}, "development": {}},
                     long_run_growth=0.02)
    assert got["credited_share"] < 1.0
    tail = got["flows"][-1]
    assert tail["envelope"] < 0.5 * tail["revenue"] + 1e-9 or tail["revenue"] == 0


def test_a_decline_across_cohorts_lowers_the_launches():
    assert _programme(decay=0.037)["launches_value"] < _programme()["launches_value"]


def test_working_capital_comes_back_when_revenue_falls():
    assert FP.growth_step(100.0, 0.5, 0.2) == pytest.approx(50.0)
    assert FP.growth_step(-100.0, 0.5, 0.2) == pytest.approx(-20.0)


# --- the company's lines -------------------------------------------------------------

def _context(**over):
    ctx = {"anchor": "2025-12-31", "base_year": 2025,
           "company": {"sga": 100.0, "rd": 300.0, "revenue": 0.0, "mature": False,
                       "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"},
           "coverage": 1.0, "growth": {"value": 0.2, "wc": 0.2}, "opening": 0.0,
           "long_run": 0.02, "long_run_basis": "test",
           "pool": {"rate": 0.3, "n": 16, "filers": []}, "own": None,
           "bounds": {"horizon_years": {"value": 60},
                      "lag_years": {"value": 8, "source": "DiMasi"}},
           "loe_default": {"years_from_launch": 12},
           "erosion": {"year1_pct": 0.25, "decay_pct": 0.2},
           "nol": {"value": 0.0, "as_of": None}, "net_cash": 500.0,
           "sheet_date": "2025-12-31", "ke": 0.1, "close_date": "2026-06-30",
           "ga_share": 0.407, "hold_years": 5, "blend_years": 5,
           "rd_intensity_median": 0.2, "nol_limit": 0.8}
    ctx.update(over)
    return ctx


def _pipeline_part(launch=2028, pos=0.5, revenue=400.0, asset_id=1):
    years = list(range(2026, 2041))
    rows = []
    for y in years:
        rev = revenue if y >= launch else 0.0
        ebit = rev * 0.6
        rows.append({"revenue": rev, "cogs": rev * 0.07, "royalty": 0.0, "sga": rev * 0.33,
                     "rd": 0.0, "other": 0.0, "ebit": ebit, "tax": max(0.0, ebit * 0.25),
                     "fcff": ebit * 0.75})
    tree = dev_costs.tree(_dev("Phase 3"), pos, launch, 2025) if pos else None
    dev = None
    if tree:
        dev = {**tree, "launch_year": launch, "tax_rate": 0.25,
               "pv": 1.0, "pv_pre": 0.5, "pv_post": 0.5}
    return {"asset_id": asset_id, "is_marketed": False, "pos": pos, "wacc": 0.1,
            "dcf_years": years, "pnl_share": rows, "rnpv_share": 100.0,
            "development": dev, "cost_rates": {"tax_rate": 0.25, "selling_pct": 0.33},
            "buys_launches": True}


def test_nothing_modelled_is_nothing_spent():
    """A company with no modelled programme carries no spend, so its value is its cash
    and the line says so; no enterprise value is conjured for it."""
    got = V.company_bridge(None, [], _context())
    assert got["ev_lines"] == 0.0
    assert got["g_and_a"]["value"] == 0.0


def test_a_nil_programmes_launch_year_moves_nothing():
    """W2-03."""
    lead = _pipeline_part(launch=2029, pos=0.6, asset_id=1)
    early = V.company_bridge(None, [lead, _pipeline_part(launch=2027, pos=0.0, asset_id=2)],
                             _context())
    late = V.company_bridge(None, [lead, _pipeline_part(launch=2031, pos=0.0, asset_id=2)],
                            _context())
    assert early["ev_lines"] == pytest.approx(late["ev_lines"])
    assert early["financing"]["cost"] == pytest.approx(late["financing"]["cost"])


def test_retiring_a_programme_spends_less_only_as_the_company_winds_down():
    """W2-04: with another programme alive the company keeps spending; with none left it
    winds down."""
    one = _pipeline_part(launch=2029, pos=0.6, asset_id=1)
    two = _pipeline_part(launch=2030, pos=0.4, asset_id=2)
    both = V.company_bridge(None, [one, two], _context())
    single = V.company_bridge(None, [one], _context())
    none = V.company_bridge(None, [], _context())
    assert both["g_and_a"]["value"] > single["g_and_a"]["value"] > none["g_and_a"]["value"]
    assert min(both["going"].values()) > min(single["going"].values())


def test_the_room_cap_holds_only_a_business_at_scale():
    """2026-12-26: the launches are held to the book's best real year only where the
    filings show a business at scale. A company whose book is its risked pipeline is not
    held to it, so the research it pays for is not thrown away; what the research costs
    while the run-rate is held does not change."""
    part = _pipeline_part(launch=2028, pos=0.3, revenue=200.0)
    filed = {"sga": 100.0, "rd": 600.0, "revenue": 0.0, "admin_only": False,
             "sga_basis": "FY2025", "rd_basis": "FY2025"}
    pipeline = V.company_bridge(None, [part], _context(company={**filed, "mature": False}))
    scale = V.company_bridge(None, [part], _context(company={**filed, "mature": True}))
    free, held = pipeline["research"], scale["research"]
    assert held["cap"]["applies"] is True and held["cap"]["binds"]
    assert held["capped_share"] > 0.5
    assert free["cap"]["applies"] is False and not free["cap"]["binds"]
    assert free["capped_share"] == 0 and free["capped_from"] is None
    assert free["launches_value"] > held["launches_value"]
    spend = lambda got: {f["year"]: f["spend"] for f in got["flows"] if f["year"] <= 2030}
    assert spend(free) == pytest.approx(spend(held))


def test_a_later_launch_needs_more_financing():
    """W2-02, W4-15: the cash path reads the trial's own launch."""
    soon = V.company_bridge(None, [_pipeline_part(launch=2027, pos=0.8)],
                            _context(net_cash=100.0))
    late = V.company_bridge(None, [_pipeline_part(launch=2031, pos=0.8)],
                            _context(net_cash=100.0))
    assert late["financing"]["cost"] > soon["financing"]["cost"]


def test_losses_carried_forward_shelter_later_profit():
    """W1-08, W7-18: the company pays no tax until its losses are used, at most 80% of a
    year's profit; the parts, each on its own, paid from their first profit."""
    part = _pipeline_part(launch=2027, pos=1.0, revenue=2000.0)
    with_losses = V.company_bridge(None, [part], _context(nol={"value": 5000.0,
                                                               "as_of": "2025-12-31"}))
    without = V.company_bridge(None, [part], _context())
    assert with_losses["tax"]["value"] > without["tax"]["value"]
    first = next(f for f in with_losses["tax"]["flows"] if f["ebit"] > 0)
    assert first["paid"] == pytest.approx(0.2 * 0.25 * first["ebit"], rel=1e-6)


def test_g_and_a_leaves_out_the_lines_that_carry_their_own_stack():
    """Bayer's Crop Science, J&J's MedTech: a line that is not a medicine keeps its own
    stack, its SG&A included, so the company's G&A is the share of the rest. Until this
    was fixed Bayer read -9.61 a share against a 14.59 close."""
    years = list(range(2026, 2041))
    medicine = _pipeline_part(launch=2026, pos=1.0, revenue=800.0)
    medicine["is_marketed"] = True
    crops = {"line": "Crop Science", "buys_launches": False, "wacc": 0.1,
             "dcf_years": years, "pos": 1.0,
             "pnl_share": [{"revenue": 200.0, "cogs": 100.0, "royalty": 0.0, "sga": 30.0,
                            "rd": 10.0, "other": 0.0, "ebit": 60.0, "tax": 15.0,
                            "fcff": 45.0} for _ in years],
             "cost_rates": {"tax_rate": 0.25, "sga_pct": 0.15}}
    company = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    got = V.company_bridge(None, [medicine, crops], _context(company=company))
    assert got["g_and_a"]["base"] == pytest.approx(0.407 * (100.0 - 30.0))
    budget = got["research"]["budget"]
    assert budget["base"] == pytest.approx(300.0 - 10.0)
    assert budget["intensity"] == pytest.approx(290.0 / 800.0)


def test_a_line_outside_reported_revenue_does_not_shrink_the_revenue_research_is_read_on():
    """Sanofi and Novartis report other revenues beside net sales. Taken out of net sales
    too, they read Sanofi's R&D share at 18.1% where its filings give 16.9%."""
    years = list(range(2026, 2041))
    medicine = _pipeline_part(launch=2026, pos=1.0, revenue=800.0)
    medicine["is_marketed"] = True

    def line(inside, rd=10.0):
        return {"line": "VaxServe", "buys_launches": False, "in_reported_revenue": inside,
                "wacc": 0.1, "dcf_years": years, "pos": 1.0,
                "pnl_share": [{"revenue": 200.0, "cogs": 100.0, "royalty": 0.0, "sga": 30.0,
                               "rd": rd, "other": 0.0, "ebit": 60.0, "tax": 15.0,
                               "fcff": 45.0} for _ in years],
                "cost_rates": {"tax_rate": 0.25, "sga_pct": 0.15}}
    company = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}

    def share(*lines):
        got = V.company_bridge(None, [medicine, *lines], _context(company=company))
        return got["research"]["budget"]["intensity"]
    assert share(line(True)) == pytest.approx(290.0 / 800.0)
    assert share(line(False)) == pytest.approx(290.0 / 1000.0)
    assert share(line(False, rd=0.0)) == share() == pytest.approx(0.30)


def test_costs_follow_the_revenue_the_book_carries_not_only_the_tagged_rows():
    """AbbVie's tagged product rows held 78% of its revenue while its book sold all of it,
    so its G&A and R&D were scaled to 78%. The book's own anchor-year revenue is read
    beside the rows and the larger taken, never above the whole."""
    medicine = _pipeline_part(launch=2026, pos=1.0, revenue=800.0)
    medicine.update(is_marketed=True, base_revenue=1000.0)
    company = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    got = V.company_bridge(None, [medicine], _context(company=company, coverage=0.5))
    assert got["coverage"]["share"] == pytest.approx(1.0)
    assert got["g_and_a"]["base"] == pytest.approx(0.407 * 100.0)
    medicine["base_revenue"] = 400.0
    got = V.company_bridge(None, [medicine], _context(company=company, coverage=0.5))
    assert got["coverage"]["share"] == pytest.approx(0.5)
    assert got["g_and_a"]["base"] == pytest.approx(0.407 * 50.0)


def test_year_one_is_the_first_forecast_year_and_names_what_opens_later():
    """W6-11. Read at the first forecast year against the filed twelve months; a product
    whose forecast opens a year later (Alnylam's Amvuttra) comes out of the filed revenue
    and is named, instead of the year moving on and reading a year's growth as a gap."""
    now = _pipeline_part(launch=2026, pos=1.0, revenue=700.0, asset_id=1)
    now.update(is_marketed=True, base_revenue=700.0)
    later = _pipeline_part(launch=2027, pos=1.0, revenue=400.0, asset_id=2)
    later.update(is_marketed=True, base_revenue=300.0,
                 dcf_years=later["dcf_years"][1:], pnl_share=later["pnl_share"][1:])
    company = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025",
               "operating": 200.0}
    got = V.company_bridge(None, [now, later], _context(company=company))["year_one"]
    assert got["year"] == 2026
    assert got["filed_revenue_compared"] == pytest.approx(700.0)
    assert [o["first_year"] for o in got["opens_later"]] == [2027]
    assert got["modelled"]["revenue"] == pytest.approx(700.0)
    assert not got["flags"]


def _to_date(**rows):
    """Filed revenue by (year, months), as _filed_to_date returns it, calendar years."""
    out = {"ends": {}}
    for key, value in rows.items():
        metric, year, months = key.split("_")
        name = {"rev": "Revenues", "op": "OperatingIncomeLoss"}[metric]
        out[(name, int(year), int(months))] = value
        if months == "12":
            out["ends"][int(year)] = "12-31"
    return out


def _selling(revenue=700.0, base=700.0, asset_id=1, opens=2026):
    part = _pipeline_part(launch=opens, pos=1.0, revenue=revenue, asset_id=asset_id)
    part.update(is_marketed=True, base_revenue=base)
    if opens > 2026:
        part.update(dcf_years=part["dcf_years"][opens - 2026:],
                    pnl_share=part["pnl_share"][opens - 2026:])
    return part


def _year_one_of(parts, to_date, coverage=1.0, **company):
    co = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": True,
          "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025",
          "revenue_basis": "twelve months to 2026-09-30", **company}
    return V.company_bridge(None, parts, _context(company=co, to_date=to_date,
                                                  coverage=coverage))["year_one"]


def test_year_one_is_read_against_the_same_year_at_the_company_s_own_pace():
    """SC-3. The model forecasts calendar 2026, so it is set against 2026: the nine
    months filed, carried to the year by the share of 2025 its own nine months were.
    Against the trailing twelve months a growing company reads a quarter of its growth
    as a gap (Lilly +10.7% where its nine months say -1.3%)."""
    # 2025: 660 of 1,000 in nine months. 2026: 792 in nine, so 1,200 for the year.
    filed = _to_date(rev_2025_12=1000.0, rev_2025_9=660.0, rev_2026_9=792.0,
                     rev_2025_6=420.0, rev_2026_6=500.0)
    got = _year_one_of([_selling(revenue=1200.0)], filed, revenue=1132.0)
    assert got["like_for_like"] is True and got["year"] == 2026
    assert got["to_date"]["months"] == 9                    # the longest span on file
    assert got["to_date"]["share"] == pytest.approx(0.66)
    assert got["to_date"]["year_at_this_pace"] == pytest.approx(1200.0)
    assert got["filed_revenue_compared"] == pytest.approx(1200.0)
    assert got["revenue_gap"] == pytest.approx(0.0) and not got["flags"]
    assert "first nine months" in got["filed_basis"] and "FY2025" in got["filed_basis"]
    # The same model against the trailing twelve months (1,132) would have read +6%.
    old = _year_one_of([_selling(revenue=1200.0)], None, revenue=1132.0)
    assert old["like_for_like"] is False
    assert old["revenue_gap"] == pytest.approx(1200.0 / 1132.0 - 1.0)
    assert "not the year the model forecasts (2026)" in old["flags"][0]


def test_year_one_falls_back_where_the_year_has_nothing_on_file_and_says_so():
    """A filer with no interim rows (a 20-F filer until its interim statements are read)
    is still set against its last full year, and the block says it is not like for like:
    argenx read +57%, which is a year of growth."""
    filed = _to_date(rev_2025_12=1000.0, rev_2024_12=800.0)
    got = _year_one_of([_selling(revenue=1250.0)], filed, revenue=1000.0,
                       revenue_basis="FY2025")
    assert got["like_for_like"] is False and got["to_date"] is None
    assert got["filed_basis"] == "FY2025"
    assert got["revenue_gap"] == pytest.approx(0.25)
    assert "nothing of that year is on file" in got["basis"]
    # Its half year arrives (six months on both years): now it is measured.
    filed.update(_to_date(rev_2025_6=480.0, rev_2026_6=600.0))
    got = _year_one_of([_selling(revenue=1250.0)], filed, revenue=1000.0)
    assert got["like_for_like"] is True and got["to_date"]["months"] == 6
    assert got["filed_revenue_compared"] == pytest.approx(1000.0 * 600.0 / 480.0)
    assert got["revenue_gap"] == pytest.approx(0.0)


def test_a_span_with_no_match_a_year_earlier_or_a_fiscal_year_off_the_calendar_is_not_used():
    nine_only_now = _to_date(rev_2025_12=1000.0, rev_2026_9=792.0, rev_2025_6=420.0,
                             rev_2026_6=500.0)
    got = _year_one_of([_selling()], nine_only_now)
    assert got["to_date"]["months"] == 6                    # nine months has no 2025 twin
    june_year = _to_date(rev_2025_12=1000.0, rev_2025_9=660.0, rev_2026_9=792.0)
    june_year["ends"][2025] = "06-30"
    assert _year_one_of([_selling()], june_year)["like_for_like"] is False
    # A 52 or 53 week year that ends in the first days of January is the calendar year
    # (Exelixis's 2025 ended on 2 January 2026).
    june_year["ends"][2025] = "01-02"
    assert _year_one_of([_selling()], june_year)["like_for_like"] is True
    # The year itself filed: read as it is.
    whole = _to_date(rev_2025_12=1000.0, rev_2026_12=1180.0, rev_2025_9=660.0,
                     rev_2026_9=792.0)
    got = _year_one_of([_selling(revenue=1180.0)], whole)
    assert got["to_date"]["months"] == 12 and got["filed_basis"] == "FY2026 as filed"
    assert got["revenue_gap"] == pytest.approx(0.0)


def test_the_lines_that_open_later_are_tested_at_their_base_and_not_only_set_aside():
    """FC-6. Alnylam's Amvuttra opens in 2027, so its 2026 is out of the model's year and
    out of the filed figure it is set against. As the model opens, the whole of any gap
    then falls on the little that is left (630 against 1,195: -47%). With the line at its
    base on the model's side the same dollars are read against the company (-11%)."""
    filed = _to_date(rev_2025_12=3714.0, rev_2025_9=2617.0, rev_2026_9=3916.0)
    year = 3714.0 * 3916.0 / 2617.0
    parts = [_selling(revenue=630.0, base=600.0),
             _selling(revenue=5000.0, base=4162.0, asset_id=2, opens=2027)]
    got = _year_one_of(parts, filed, coverage=0.964, revenue=5013.0)
    assert got["opens_later_base"] == pytest.approx(4162.0)
    assert [(o["asset_id"], o["first_year"]) for o in got["opens_later"]] == [(2, 2027)]
    assert got["filed_revenue_compared"] == pytest.approx(year * 0.964 - 4162.0)
    assert got["revenue_gap"] == pytest.approx(630.0 / (year * 0.964 - 4162.0) - 1.0)
    assert got["revenue_gap_gross"] == pytest.approx((630.0 + 4162.0) / (year * 0.964) - 1.0)
    assert got["revenue_gap"] < -0.45 and -0.12 < got["revenue_gap_gross"] < -0.10
    assert "as the model opens (-11% with the lines that open later at their base)" \
        in got["flags"][0]
    assert got["operating_gap"] is None             # not read while a product is out


def test_income_reported_beside_net_sales_is_set_against_nothing_in_the_revenue_check():
    """Sanofi's other revenues and its royalty on Amvuttra are booked beside net sales, so
    the filed figure never held them. Counted on the model's side alone they read as
    growth, and the base of one that opens a year later came out of net sales it was
    never in."""
    def beside(name, revenue, base, opens=2026):
        line = _selling(revenue=revenue, base=base, asset_id=None, opens=opens)
        del line["is_marketed"]
        line.update(line=name, name=None, in_reported_revenue=False)
        return line
    filed = _to_date(rev_2025_12=1000.0, rev_2025_9=660.0, rev_2026_9=792.0)
    sold = _selling(revenue=1200.0, base=1000.0)
    lines = [beside("Other revenues", 150.0, 140.0),
             beside("Amvuttra royalty", 130.0, 100.0, opens=2027)]
    got = _year_one_of([sold, *lines], filed)
    assert got["revenue_gap"] == pytest.approx(0.0) == got["revenue_gap_gross"]
    assert got["filed_revenue_compared"] == pytest.approx(1200.0) and not got["flags"]
    assert got["modelled"]["revenue"] == pytest.approx(1350.0)      # still the whole
    assert got["beside_filed_revenue"] == [
        {"name": "Other revenues", "revenue": pytest.approx(150.0)},
        {"name": "Amvuttra royalty", "revenue": pytest.approx(0.0)}]
    assert got["opens_later_base"] == 0.0
    # The same lines inside the reported total are read on both sides, as before.
    for line in lines:
        line["in_reported_revenue"] = True
    got = _year_one_of([sold, *lines], filed)
    assert got["filed_revenue_compared"] == pytest.approx(1100.0)
    assert got["revenue_gap"] == pytest.approx(1350.0 / 1100.0 - 1.0)
    assert got["beside_filed_revenue"] == []


def test_the_operating_result_is_read_on_the_same_span():
    filed = _to_date(rev_2025_12=1000.0, rev_2025_9=660.0, rev_2026_9=792.0, op_2026_9=198.0)
    got = _year_one_of([_selling(revenue=1200.0)], filed, operating=250.0)
    # Nine months' 198 at the same pace is 300 for the year.
    assert got["to_date"]["operating"] == pytest.approx(198.0)
    assert got["operating_gap"] == pytest.approx(
        (got["modelled"]["operating"] - 300.0) / 1200.0)


def test_the_filed_spans_are_read_from_the_book_by_year_and_months(tmp_path):
    """Year-to-date rows as the filer tags them, the first quarter as three months and no
    other quarter, the full year as twelve, in millions."""
    import db
    path = str(tmp_path / "f.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'TST', 'Test')")
    rows = (("Revenues", "FY", 2025, "12M", "2025-12-31", 1000e6),
            ("Revenues", "YTD", 2025, "9M", "2025-09-30", 660e6),
            ("Revenues", "YTD", 2026, "9M", "2026-09-30", 792e6),
            ("Revenues", "YTD", 2026, "6M", "2026-06-30", 500e6),
            ("Revenues", "Q", 2026, "3M", "2026-03-31", 240e6),
            ("Revenues", "Q", 2026, "3M", "2026-09-30", 292e6),     # the third quarter
            ("OperatingIncomeLoss", "YTD", 2026, "9M", "2026-09-30", 198e6),
            ("Revenues", "FY", 2023, "12M", "2023-12-31", 700e6),   # before the window
            ("CostOfRevenue", "YTD", 2026, "9M", "2026-09-30", 80e6))
    for metric, ptype, fy, fp, end, value in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " fiscal_period, period_end, value, unit) VALUES (1, ?, ?, ?, ?, ?, ?,"
                     " 'USD')", (metric, ptype, fy, fp, end, value))
    conn.commit()
    got = V._filed_to_date(conn, 1, 2025)
    conn.close()
    assert got == {"ends": {2025: "12-31"},
                   ("Revenues", 2025, 12): 1000.0, ("Revenues", 2025, 9): 660.0,
                   ("Revenues", 2026, 9): 792.0, ("Revenues", 2026, 6): 500.0,
                   ("Revenues", 2026, 3): 240.0,
                   ("OperatingIncomeLoss", 2026, 9): 198.0}
    assert V._to_date_basis(got, 2026)["months"] == 9


def test_the_lines_add_to_what_the_bridge_reports():
    """LEAD-01: research net, less G&A and growth, plus the tax adjustment, is the
    company's line in the enterprise value, to the dollar."""
    got = V.company_bridge(None, [_pipeline_part(launch=2027, pos=0.7)], _context())
    assert got["ev_lines"] == pytest.approx(
        (got["research"]["value"] or 0.0) - got["g_and_a"]["value"]
        - (got["growth"]["value"] or 0.0) + got["tax"]["value"])


# --- on the book ---------------------------------------------------------------------

def _book_or_skip(ticker):
    import breakpoints
    book = breakpoints.Book(str(db.DB_PATH), ticker)
    if not book.ok:
        pytest.skip(f"the book on this machine holds no {ticker} sum")
    return book


def test_a_trial_that_changes_nothing_reproduces_the_headline():
    book = _book_or_skip("PRAX")
    same = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert same == pytest.approx(book.equity, abs=1e-6)


def test_delaying_every_launch_moves_the_spend_and_the_financing_with_it():
    """W2-02, W7-08: the what-if engine prices the company's lines on the trial's parts,
    so a delay is charged the longer wait rather than the base book's."""
    book = _book_or_skip("PRAX")

    def later(part, inputs):
        start = (inputs.get("scalars") or {}).get("forecast_start_year")
        if part.get("is_marketed") or not start:
            return None
        return V.apply_lever(inputs, "forecast_start_year", int(start) + 3)
    delayed = book.equity_with(later, lambda part, scalars: None)
    assert delayed < book.equity


def test_a_delay_tried_on_the_book_prices_the_spend_as_a_revaluation_does(
        tmp_path, monkeypatch):
    """W2-02, W7-08: Book.equity_with(launch +3y) must price the company's spend and its
    financing as a full revaluation with the same inputs does. The same delay is written
    into a copy of the book and valued from scratch, and the company's lines (research,
    G&A, growth, tax) and the cost of financing are compared to the cent."""
    import sqlite3

    import assumptions
    book = _book_or_skip("PRAX")
    seen = {}
    real = V.company_bridge

    def capture(db_path, parts, ctx, rate_override=None, decay=0.0):
        seen["got"] = real(db_path, parts, ctx, rate_override=rate_override, decay=decay)
        return seen["got"]

    def later(part, inputs):
        start = (inputs.get("scalars") or {}).get("forecast_start_year")
        if part.get("is_marketed") or not start:
            return None
        return V.apply_lever(inputs, "forecast_start_year", int(start) + 3)
    monkeypatch.setattr(V, "company_bridge", capture)
    book.equity_with(later, lambda part, scalars: None)
    monkeypatch.setattr(V, "company_bridge", real)
    trial = seen["got"]

    copy = tmp_path / "book.db"
    source = sqlite3.connect(str(db.DB_PATH))
    target = sqlite3.connect(str(copy))
    source.backup(target)
    source.close()
    target.close()
    conn = db.get_connection(str(copy))
    moved = 0
    for part in book.counted:
        inputs = book.inputs_by_asset.get(part["asset_id"]) or {}
        start = (inputs.get("scalars") or {}).get("forecast_start_year")
        if part.get("is_marketed") or not start:
            continue
        assumptions.save(conn, part["asset_id"],
                         [{"key": "forecast_start_year", "value": int(start) + 3,
                           "region": "US", "scenario": "base", "source": "test: a delay"}],
                         reason="correction")
        moved += 1
    conn.commit()
    conn.close()
    if not moved:
        pytest.skip("Praxis has no pipeline launch to delay on the book on this machine")
    cost_structure.clear_cache()
    sotp = V.company_verdict(str(copy), "PRAX")["sotp"]
    assert trial["research"]["value"] == pytest.approx(sotp["research"]["value"], abs=1e-6)
    assert trial["g_and_a"]["value"] == pytest.approx(sotp["g_and_a"]["value"], abs=1e-6)
    assert trial["growth"]["value"] == pytest.approx(sotp["growth_investment"]["value"],
                                                     abs=1e-6)
    assert trial["tax"]["value"] == pytest.approx(sotp["tax_adjustment"]["value"], abs=1e-6)
    assert trial["financing"]["cost"] == pytest.approx(sotp["financing"]["cost"], abs=1e-6)


def test_no_comparator_carries_its_donors_charge_tax_or_research():
    """W4-02, W7-13, W4-13."""
    import assumptions
    path = str(db.DB_PATH)
    if not pathlib.Path(path).exists():
        pytest.skip("no book on this machine")
    conn = db.get_connection(path)
    try:
        rows = conn.execute(
            """SELECT a.id, c.ticker FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE EXISTS (SELECT 1 FROM assumptions s WHERE s.asset_id = a.id
                                AND s.key = 'rd_pct')""").fetchall()
        checked = 0
        for row in rows:
            reg = cost_structure.stack(row["ticker"])
            if reg.get("stack") != "comparator":
                continue
            scalars = assumptions.load(conn, row["id"])["scalars"]
            if scalars.get("buys_launches", 1) == 0:
                continue
            assert scalars.get("rd_pct") == 0.0, row["ticker"]
            assert scalars.get("other_costs_pct") == 0.0, row["ticker"]
            assert scalars.get("tax_rate") == pytest.approx(
                cost_structure.statutory_rate(reg.get("domicile"))[0]), row["ticker"]
            checked += 1
    finally:
        conn.close()
    if not checked:
        pytest.skip("no comparator-costed asset in the book on this machine")


def test_every_growing_company_pays_for_its_growth():
    """W4-11: never nil for a company whose revenue grows because its charge is nil."""
    import growth_investment as GI
    path = str(db.DB_PATH)
    if not pathlib.Path(path).exists():
        pytest.skip("no book on this machine")
    conn = db.get_connection(path)
    try:
        if GI.pooled(conn).get("intensity") is None:
            pytest.skip("no growth investment measured in the book on this machine")
        for ticker in ("NBIX", "ALNY", "PRAX", "VKTX"):
            got = GI.rule(conn, ticker)
            assert (got.get("value") or 0.0) > 0, ticker
    finally:
        conn.close()


# --- the forward tax rate and its floor (accuracy plan D3) -----------------------------

def test_every_guided_tax_rate_cites_the_filing_it_is_read_from():
    rows = cost_structure.forward_tax()
    assert rows, "data/tax_forward.csv is empty"
    for ticker, row in rows.items():
        assert row["form"] and row["filed"] and row["accession"] and row["quote"], ticker
        assert float(row["low"]) <= row["rate"] <= float(row["high"]), ticker
        assert 0.10 <= row["rate"] <= 0.35, ticker


def test_a_guided_rate_replaces_the_seeded_one_up_or_down(monkeypatch):
    monkeypatch.setattr(cost_structure, "forward_tax", lambda: {
        "UP": {"rate": 0.18, "kind": "core", "guided_for": "2026", "form": "6-K",
               "accession": "x", "filed": "2026-10-30", "quote": "18%"},
        "DOWN": {"rate": 0.20, "kind": "non-GAAP", "guided_for": "2026", "form": "8-K",
                 "accession": "y", "filed": "2026-05-07", "quote": "~20%"}})
    rate, why = cost_structure.tax_rate_for("UP", 0.1037)
    assert rate == pytest.approx(0.18) and "in place of the seeded 10.4%" in why
    rate, _ = cost_structure.tax_rate_for("DOWN", 0.231)
    assert rate == pytest.approx(0.20)


def test_no_rate_is_below_the_floor_and_a_seed_above_it_stands(monkeypatch):
    monkeypatch.setattr(cost_structure, "forward_tax", lambda: {
        "LOW": {"rate": 0.12, "kind": "GAAP", "guided_for": "2026", "form": "8-K",
                "accession": "z", "filed": "2026-01-01", "quote": "12%"}})
    floor = cost_structure.value("tax_floor")
    assert floor == pytest.approx(0.15)
    rate, why = cost_structure.tax_rate_for("NONE", 0.0291)
    assert rate == pytest.approx(floor) and "minimum" in why
    rate, why = cost_structure.tax_rate_for("LOW", 0.20)
    assert rate == pytest.approx(floor) and "minimum" in why
    assert cost_structure.tax_rate_for("NONE", 0.187) == (0.187, None)
    assert cost_structure.tax_rate_for("NONE", None) == (None, None)


def test_an_own_stack_product_is_taxed_at_the_forward_rate_and_a_comparator_is_not(monkeypatch):
    own = {"stack": "own", "cogs_rule": "seed", "donor": None, "domicile": None,
           "selling_own": 0.1, "mature": True, "admin_only": False, "revenue": 1000.0,
           "sga": 200.0, "sbc_share": 0.0}
    seeded = {"cogs_pct": 0.3, "sga_pct": 0.2, "rd_pct": 0.2, "other_costs_pct": 0.05,
              "tax_rate": 0.0501}
    monkeypatch.setattr(cost_structure, "company", lambda *a, **k: own)
    monkeypatch.setattr(cost_structure, "forward_tax", lambda: {})
    out = cost_structure.for_asset(None, 1, "TEST", seeded, modality="small molecule",
                                   name="testinib", is_marketed=True, anchor_year=2025)
    assert out["tax_rate"] == pytest.approx(0.15) and out["tax_rate_seed"] == 0.0501
    assert "minimum" in out["cost_basis"]["tax"]
    monkeypatch.setattr(cost_structure, "company", lambda *a, **k: _launching())
    out = cost_structure.for_asset(None, 1, "TEST", seeded, modality="small molecule",
                                   name="testinib", is_marketed=True, anchor_year=2025)
    assert out["tax_rate"] == pytest.approx(cost_structure.statutory_rate("US")[0])


def test_a_company_not_at_scale_carries_its_whole_cost_base():
    """Arrowhead's first Redemplo row was 1.5% of a reported revenue that is collaboration
    income, and the share of revenue modelled took its G&A and R&D down to 1.5% with it.
    The share carves out unmodelled products' costs only where the filings show a
    business at scale."""
    medicine = _pipeline_part(launch=2026, pos=1.0, revenue=800.0)
    medicine.update(is_marketed=True, base_revenue=15.0)
    company = {"sga": 100.0, "rd": 300.0, "revenue": 1000.0, "mature": False,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    got = V.company_bridge(None, [medicine], _context(company=company, coverage=0.015))
    assert got["coverage"]["share"] == pytest.approx(1.0)
    assert got["coverage"]["applies"] is False
    assert got["g_and_a"]["base"] == pytest.approx(0.407 * 100.0)
    assert got["research"]["budget"]["base"] == pytest.approx(300.0)
    at_scale = V.company_bridge(None, [medicine],
                                _context(company={**company, "mature": True}, coverage=0.015))
    assert at_scale["coverage"]["share"] == pytest.approx(0.015)
    assert at_scale["coverage"]["applies"] is True


# --- general and administrative cost: its own share and its size (accuracy plan D2) ----

def _franchise(revenue, base=1000.0, opens=2026, asset_id=1, loe=None):
    """A medicine on sale with ``revenue(year)``, held flat past its forecast."""
    years = list(range(opens, 2041))
    rows = [{"revenue": revenue(y), "cogs": 0.0, "royalty": 0.0, "sga": 0.0, "rd": 0.0,
             "other": 0.0, "ebit": revenue(y), "tax": 0.0, "fcff": revenue(y)} for y in years]
    return {"asset_id": asset_id, "is_marketed": True, "pos": 1.0, "wacc": 0.1,
            "dcf_years": years, "pnl_share": rows, "rnpv_share": 100.0,
            "base_revenue": base, "loe_year": loe, "development": None,
            "cost_rates": {"tax_rate": 0.0}, "buys_launches": True}


def _sized(parts, **over):
    company = {"sga": 1000.0, "rd": 0.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    got = V.company_bridge(None, parts, _context(
        **{"company": company, "long_run": 0.0, "ga_elasticity": 0.4, **over}))["g_and_a"]
    return got, {f["year"]: f["cost"] for f in got["flows"]}


def test_g_and_a_moves_four_tenths_with_real_revenue_both_ways():
    falls, cost = _sized([_franchise(lambda y: 1000.0 if y < 2030 else 500.0)])
    assert cost[2026] == pytest.approx(407.0) and cost[2029] == pytest.approx(407.0)
    assert cost[2035] == pytest.approx(407.0 * 0.5 ** 0.4)
    rises, cost = _sized([_franchise(lambda y: 1000.0 if y < 2030 else 2000.0)])
    assert cost[2035] == pytest.approx(407.0 * 2.0 ** 0.4)
    flat, _ = _sized([_franchise(lambda y: 1000.0)])
    assert falls["value"] < flat["value"] < rises["value"]


def test_g_and_a_follows_real_revenue_not_inflation():
    """Revenue that only keeps up with prices is a company the same size."""
    got, cost = _sized([_franchise(lambda y: 1000.0 * 1.02 ** (y - 2026))], long_run=0.02)
    assert got["size_10y"] == pytest.approx(1.0)
    assert cost[2036] == pytest.approx(407.0 * 1.02 ** 10)


def test_the_launches_the_research_buys_are_part_of_the_size():
    """On the named products alone G&A would run off with them while the company goes on."""
    company = {"sga": 1000.0, "rd": 400.0, "revenue": 1000.0, "mature": True,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    fading = [_franchise(lambda y: 1000.0 * 0.8 ** (y - 2026))]
    alone, _ = _sized(fading)
    renewed, _ = _sized(fading, company=company)
    assert renewed["size_25y"] > alone["size_25y"]


def test_a_product_that_opens_late_is_not_growth_in_g_and_a():
    """Alnylam's Amvuttra opens in 2027: counted only from there, the company would read
    as several times larger in its second year."""
    now = _franchise(lambda y: 100.0, base=100.0)
    later = _franchise(lambda y: 900.0, base=900.0, opens=2027, asset_id=2)
    _, cost = _sized([now, later])
    assert cost[2027] == pytest.approx(cost[2026]) and cost[2035] == pytest.approx(cost[2026])


def test_partner_income_is_part_of_the_size_of_a_company_not_at_scale():
    """Arrowhead: a first product of $6.6mm beside $451mm of collaboration income."""
    company = {"sga": 100.0, "rd": 0.0, "revenue": 450.0, "mature": False,
               "admin_only": False, "sga_basis": "FY2025", "rd_basis": "FY2025"}
    first = [_franchise(lambda y: 10.0 if y < 2030 else 890.0, base=0.0)]
    _, cost = _sized(first, company=company)
    assert cost[2035] == pytest.approx(40.7 * ((890.0 + 440.0) / 450.0) ** 0.4)


def test_a_company_with_nothing_on_sale_has_no_size_to_follow():
    part = _pipeline_part(launch=2028, pos=0.5)
    with_rule = V.company_bridge(None, [part], _context(ga_elasticity=0.4))["g_and_a"]
    without = V.company_bridge(None, [part], _context())["g_and_a"]
    assert with_rule["value"] == without["value"] and with_rule["elasticity"] is None


def test_a_company_that_prints_the_split_uses_its_own_share():
    bayer, why = cost_structure.ga_share_for("BAYN")
    assert bayer == pytest.approx(2160.0 / 14709.0) and "2,160" in why
    assert cost_structure.ga_share_for("ROG")[0] == pytest.approx(0.4168, abs=1e-4)
    assert cost_structure.ga_share_for("PFE")[0] == pytest.approx(4157.0 / 13794.0)
    assert cost_structure.ga_share_for("AXSM")[0] == cost_structure.value("ga_share")
    for ticker, row in cost_structure.ga_splits().items():
        assert row["source"] and row["url"].startswith("https://"), ticker


def test_the_split_ties_to_the_workbooks_the_book_reads():
    openpyxl = pytest.importorskip("openpyxl")
    fixtures = pathlib.Path(__file__).parent / "fixtures"

    def lines(name, sheet, column):
        book = openpyxl.load_workbook(fixtures / name, data_only=True)
        return {str(r[0]).strip(): r[column] for r in book[sheet].iter_rows(values_only=True)
                if r[0]}
    split = cost_structure.ga_splits()
    bayer = lines("bayer_annual_report_tables.xlsx", "cfs-income-statement", 3)
    assert -bayer["General administration expenses"] == split["BAYN"]["administration"]
    assert -bayer["Selling expenses"] == split["BAYN"]["selling"]
    roche = lines("roche_group_financial_data.xlsx", "Group IFRS CHF", 12)
    assert -roche["Administration"] == split["ROG"]["administration"]
    assert -roche["Marketing and distribution"] == split["ROG"]["selling"]


def test_a_large_company_that_prints_no_split_takes_the_mean_of_those_that_do():
    share, takes, measured = cost_structure.ga_large()
    assert {"LLY", "ABBV", "JNJ", "NVS"} <= takes and not takes & set(measured)
    assert len(measured) == 8 and 0.2 < share < 0.35
    for ticker in takes:
        assert cost_structure.ga_share_for(ticker)[0] == share
    # Novo's own split is read from its seeds; it is in the mean and not overridden here.
    assert "NVO" in measured
    assert cost_structure.ga_share_for("NVO")[0] == cost_structure.value("ga_share")


def test_amortisation_booked_as_administration_is_neither_charged_nor_credited():
    """AstraZeneca: $4,059mm of its $7,404mm of administration is amortisation. Out of the
    overhead for ever, and out of the credit its products carried for it."""
    share, why = cost_structure.ga_share_for("AZN")
    assert share == pytest.approx(3345.0 / 16453.0) and "amortisation" in why
    sga, other = cost_structure.cash_costs("AZN", 20512.0 / 58739.0, -0.047173)
    assert sga == pytest.approx(16453.0 / 58739.0)
    assert other == pytest.approx(-0.047173 + 4059.0 / 58739.0)
    # The first year's margin is what it was: the same cost, off both sides.
    before = 20512.0 / 58739.0 - 0.047173
    assert sga + other == pytest.approx(before)
    assert cost_structure.cash_costs("LLY", 0.3, 0.01) == (0.3, 0.01)
    # On the filed year the company's own line is the filed administration less amortisation.
    split = cost_structure.ga_splits()["AZN"]
    assert 19933.0 * split["filed_share"] * share == pytest.approx(3345.0)


def test_every_overhead_split_adds_to_the_sga_the_book_stores():
    """The halves of the three newest years on file, against the filed total they split."""
    stored = {"AZN": 19933.0, "BAYN": 14709.0, "GILD": 5774.0, "PFE": 13794.0}
    for ticker, total in stored.items():
        row = cost_structure.ga_splits()[ticker]
        assert row["administration"] + row["selling"] == pytest.approx(total), ticker
    merck = cost_structure.ga_splits()["MRK"]
    assert merck["administration"] + merck["selling"] == pytest.approx(10733.0 - 1125.0)
