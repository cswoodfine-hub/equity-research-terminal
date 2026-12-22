"""The forecast engine, tested against the CASGEVY workbook's own computed values.

The milestone for Build 1 is reproducing CASGEVY_DCF_Model_v2.xlsx inside the terminal.
The targets below were read out of the workbook with data_only=True, so they are what the
spreadsheet itself computed, not a re-derivation: any drift between engine and reference
fails here first.
"""

import pytest

import forecast as F

# The workbook's hand-typed patient curves, revenue build row 6 and row 12.
SCD = {2024: 5, 2025: 45, 2026: 120, 2027: 200, 2028: 320, 2029: 450,
       2030: 550, 2031: 600, 2032: 550, 2033: 480, 2034: 400, 2035: 350}
TDT = {2024: 0, 2025: 19, 2026: 50, 2027: 80, 2028: 130, 2029: 180,
       2030: 220, 2031: 240, 2032: 220, 2033: 190, 2034: 160, 2035: 140}

SCALARS = {
    "therapy_mode": "one_time",
    "net_price_per_patient": 1.8, "cogs_per_patient": 0.75,
    "sga_pct": 0.20, "rd_pct": 0.10, "tax_rate": 0.15,
    "risk_free": 0.0437, "erp": 0.05, "beta": 1.15,
    "cost_of_debt": 0.055, "debt_weight": 0.05,
    "pos_regulatory": 1.0, "pos_launch": 1.0,
    "pos_reimbursement": 0.95, "pos_durability": 0.85,
    "terminal_growth": 0, "terminal_mode": "perpetuity",
    "economics_share": 0.6,
    "forecast_start_year": 2026, "forecast_years": 10,
}


def casgevy_inputs(**overrides):
    scalars = dict(SCALARS)
    scalars.update(overrides.pop("scalars", {}))
    inputs = {
        "scalars": scalars,
        "indications": [
            {"name": "Anemia, Sickle Cell", "scalars": {},
             "series": {"new_patients": dict(SCD)}},
            {"name": "beta-Thalassemia", "scalars": {},
             "series": {"new_patients": dict(TDT)}},
        ],
        "loe": {"year": 2035, "basis": "reference product exclusivity (12y)"},
        "actuals": [{"fiscal_year": 2025, "period": "FY", "value": 115.8},
                    {"fiscal_year": 2026, "period": "H1", "value": 76.4}],
    }
    inputs.update(overrides)
    return inputs


# --- the milestone: the workbook, reproduced --------------------------------

def test_the_workbook_revenue_series_is_reproduced_exactly():
    got = F.build(casgevy_inputs())
    assert got["years"] == list(range(2024, 2036))
    assert [round(v, 1) for v in got["revenue"]] == \
        [9.0, 115.2, 306.0, 504.0, 810.0, 1134.0, 1386.0, 1512.0,
         1386.0, 1206.0, 1008.0, 882.0]


def test_the_workbook_wacc_is_derived_from_its_capm_components():
    got = F.build(casgevy_inputs())
    assert got["wacc"] == pytest.approx(0.0984775, abs=1e-9)
    assert got["wacc_basis"] == "CAPM from components"


def test_the_workbook_composite_pos():
    got = F.build(casgevy_inputs())
    assert got["pos"] == pytest.approx(0.8075, abs=1e-9)
    assert got["pos_basis"] == "composite factors"


def test_the_workbook_valuation_to_the_dollar():
    """Base NPV 2,367.46; rNPV 1,911.72; PV of FCFFs 1,483.70; PV of terminal 883.76.
    All read from the workbook's own cells with data_only=True."""
    got = F.build(casgevy_inputs())
    assert got["pv_fcff"] == pytest.approx(1483.70, abs=0.5)
    assert got["terminal_pv"] == pytest.approx(883.76, abs=0.5)
    assert got["npv"] == pytest.approx(2367.46, abs=0.5)
    assert got["rnpv"] == pytest.approx(1911.72, abs=0.5)


def test_the_economics_split_matches_the_workbook():
    """Vertex 60% = 1,147.03 (row 43) and CRISPR 40% = 764.69 (row 44), both read from
    the workbook's own cached cells. An earlier read of this block was off by one row
    and called the CRISPR cell a stale cache; it never was, and this pins the truth."""
    got = F.build(casgevy_inputs())
    assert got["owner_rnpv"] == pytest.approx(1147.03, abs=0.5)
    assert got["partner_rnpv"] == pytest.approx(764.69, abs=0.5)


def test_calibration_prefers_the_filed_figure_to_the_workbook_estimate():
    """The workbook calibrated against a 95m estimate for 2025. The terminal holds the
    10-K figure, 115.8, and the model was within half a percent of it."""
    got = F.build(casgevy_inputs())
    fy = next(r for r in got["calibration"] if r["period"] == "FY")
    assert fy["reported"] == 115.8
    assert fy["variance_pct"] == pytest.approx(-0.0052, abs=0.001)
    assert any(r["period"] == "H1" for r in got["calibration"])


# --- the pool identity ------------------------------------------------------

def flat(_):
    return 0.05


def test_the_pool_never_goes_negative_and_nothing_treats_more_than_exists():
    series = F.derive_new_patients(pool=100, incidence=0,
                                   penetration=lambda i: 0.9, years=10)
    assert all(v >= 0 for v in series)
    assert sum(series) <= 100 + 1e-9


def test_the_tail_converges_on_the_incidence_run_rate():
    """The Zolgensma shape: a one-time therapy depletes its prevalent pool and then runs
    at incidence. The workbook draws that hump by hand; here it is arithmetic."""
    series = F.derive_new_patients(pool=10000, incidence=200,
                                   penetration=lambda i: 0.5, years=30)
    assert series[-1] == pytest.approx(0.5 * (200 / 0.5), rel=0.05)
    peak = max(series)
    assert series.index(peak) < 5 and series[-1] < peak / 3


def test_capacity_binds_when_it_is_lower_than_demand():
    series = F.derive_new_patients(pool=10000, incidence=0,
                                   penetration=lambda i: 0.5, years=3,
                                   capacity=[100, 100, None])
    assert series[0] == 100 and series[1] == 100
    assert series[2] > 100      # unconstrained year reverts to the funnel


def test_an_explicit_series_beats_the_derived_curve_and_both_are_returned():
    ind = {"name": "x",
           "scalars": {"prevalence": 1000, "eligible_pct": 0.5, "incidence": 10,
                       "penetration_peak_pct": 0.1, "ramp_midpoint_year": 2,
                       "ramp_steepness": 1.0},
           "series": {"new_patients": {2026: 7, 2027: 8}}}
    notes = []
    got = F.patients_for_indication(ind, [2026, 2027], notes)
    assert got["used"] == [7.0, 8.0]
    assert got["basis"] == "analyst series"
    assert got["derived"] is not None       # shown beside, never silently dropped


def test_derived_mode_without_incidence_reports_itself_unavailable():
    ind = {"name": "TDT", "scalars": {"prevalence": 3000, "eligible_pct": 0.5},
           "series": {}}
    notes = []
    got = F.patients_for_indication(ind, [2026], notes)
    assert got["used"] is None
    assert any("incidence" in n for n in notes)


# --- refusals: nothing is invented ------------------------------------------

def test_a_missing_required_assumption_is_refused_by_name():
    inputs = casgevy_inputs()
    del inputs["scalars"]["net_price_per_patient"]
    with pytest.raises(F.ForecastError) as err:
        F.build(inputs)
    assert "net_price_per_patient" in str(err.value)


def test_a_wacc_with_no_components_is_refused():
    inputs = casgevy_inputs()
    for key in ("risk_free", "erp", "beta", "cost_of_debt", "debt_weight"):
        del inputs["scalars"][key]
    with pytest.raises(F.ForecastError) as err:
        F.build(inputs)
    assert "wacc" in str(err.value)


def test_no_patient_series_at_all_is_refused():
    inputs = casgevy_inputs()
    for ind in inputs["indications"]:
        ind["series"] = {}
    with pytest.raises(F.ForecastError):
        F.build(inputs)


def test_pos_with_no_factors_no_value_and_no_phase_is_refused():
    inputs = casgevy_inputs()
    for key in ("pos_regulatory", "pos_launch", "pos_reimbursement", "pos_durability"):
        del inputs["scalars"][key]
    with pytest.raises(F.ForecastError) as err:
        F.build(inputs)
    assert "pos" in str(err.value)


def test_a_pipeline_asset_takes_the_curated_phase_ramp_and_says_so():
    inputs = casgevy_inputs(phase="Phase 3",
                            pos_defaults={"Phase 3": {"pos": 0.65, "source": "BIO"}})
    for key in ("pos_regulatory", "pos_launch", "pos_reimbursement", "pos_durability"):
        del inputs["scalars"][key]
    got = F.build(inputs)
    assert got["pos"] == 0.65
    assert "phase default" in got["pos_basis"] and "BIO" in got["pos_basis"]


# --- erosion ----------------------------------------------------------------

def test_erosion_starts_the_year_after_loe_and_decays_the_remainder():
    revenue = [100.0] * 5
    got = F.erode(revenue, [2030, 2031, 2032, 2033, 2034], loe_year=2031,
                  year1_pct=0.6, decay_pct=0.5)
    assert got[0] == 100 and got[1] == 100          # at or before LOE untouched
    assert got[2] == pytest.approx(40.0)            # year one: -60%
    assert got[3] == pytest.approx(20.0)            # then half the remainder
    assert got[4] == pytest.approx(10.0)


def test_an_loe_beyond_the_horizon_erodes_nothing_and_says_so():
    got = F.build(casgevy_inputs())
    assert got["revenue_after_loe"] == got["revenue"]
    assert any("no erosion applies" in n for n in got["notes"])


def test_an_loe_inside_the_horizon_cuts_the_valuation():
    base = F.build(casgevy_inputs())
    early = F.build(casgevy_inputs(
        scalars={"loe_year": 2030, "erosion_year1_pct": 0.6,
                 "erosion_decay_pct": 0.35}))
    assert early["loe_basis"] == "assumed"
    assert early["rnpv"] < base["rnpv"] * 0.8


def test_a_curated_erosion_default_carries_its_source():
    got = F.build(casgevy_inputs(
        scalars={"loe_year": 2030}, modality="small molecule",
        erosion_defaults={"small molecule": {
            "year1_pct": 0.6, "decay_pct": 0.35, "source": "FDA/ASPE"}}))
    assert "curated default" in got["erosion_basis"]
    assert "FDA/ASPE" in got["erosion_basis"]


# --- sensitivity ------------------------------------------------------------

def test_the_grid_moves_the_right_way_on_both_axes():
    grid = F.sensitivity(casgevy_inputs(), "wacc", [0.08, 0.10, 0.12],
                         "net_price_per_patient", [1.4, 1.8, 2.2])
    assert len(grid["grid"]) == 3 and len(grid["grid"][0]) == 3
    for row in grid["grid"]:                        # higher wacc, lower rnpv
        assert row[0] > row[1] > row[2]
    for i in range(3):                              # higher price, higher rnpv
        assert grid["grid"][0][i] < grid["grid"][1][i] < grid["grid"][2][i]


def test_a_cell_the_engine_refuses_is_none_not_a_guess():
    inputs = casgevy_inputs()
    grid = F.sensitivity(inputs, "wacc", [0.10], "therapy_mode", ["nonsense"])
    assert grid["grid"] == [[None]]


def test_the_loe_by_erosion_preset_spans_the_question_that_cannot_be_pinned():
    """The roadmap's mandate: neither the date nor the steepness can be evidenced, so
    the model's output here is a range, and the grid is the deliverable."""
    grid = F.sensitivity(
        casgevy_inputs(scalars={"erosion_decay_pct": 0.2}),
        "loe_year", [2030, 2032, 2034],
        "erosion_year1_pct", [0.25, 0.60])
    for row in grid["grid"]:                        # later LOE is worth more
        assert row[0] < row[1] < row[2]
    for i in range(3):                              # gentler year one is worth more
        assert grid["grid"][0][i] >= grid["grid"][1][i]


def test_incidence_passes_the_same_eligibility_filter_as_the_pool():
    """2,000 sickle cell births a year are not 2,000 patients with two crises a year
    aged twelve or more. Feeding raw births into the eligible pool overstated the inflow
    six-fold and the derived curve climbed forever instead of humping."""
    ind = {"name": "SCD",
           "scalars": {"prevalence": 100000, "eligible_pct": 0.16, "incidence": 2000,
                       "exus_multiple": 1.5, "penetration_peak_pct": 0.5,
                       "ramp_midpoint_year": 0, "ramp_steepness": 5.0},
           "series": {}}
    notes = []
    years = list(range(2024, 2074))
    got = F.patients_for_indication(ind, years, notes)
    # At a high, fast penetration the tail is the eligible inflow: 2000 x 16% x 2.5.
    assert got["derived"][-1] == pytest.approx(2000 * 0.16 * 2.5, rel=0.05)
    assert any("eligibility share" in n for n in notes)


def test_with_no_carryover_the_tail_is_the_peak_share_of_the_inflow():
    """A line of cancer therapy: a patient not started this year starts something else.
    Carried forward, the untreated patients were all treated in the end."""
    carried = F.derive_new_patients(pool=0, incidence=1000,
                                    penetration=lambda i: 0.2, years=30)
    kept = F.derive_new_patients(pool=0, incidence=1000,
                                 penetration=lambda i: 0.2, years=30, carryover=0.0)
    assert carried[-1] == pytest.approx(1000, rel=0.01)
    assert kept[-1] == pytest.approx(200) and kept[0] == pytest.approx(200)


def _lung(**extra):
    return {"name": "NSCLC",
            "scalars": {"prevalence": 192650, "incidence": 192650, "eligible_pct": 0.35,
                        "penetration_peak_pct": 0.2, "ramp_midpoint_year": 0,
                        "ramp_steepness": 8.0, **extra},
            "series": {}}


def test_a_pool_equal_to_its_inflow_is_the_years_diagnoses_alone():
    notes = []
    got = F.patients_for_indication(_lung(), list(range(2030, 2050)), notes)
    assert got["derived"][-1] == pytest.approx(192650 * 0.35 * 0.2, rel=0.01)
    # The opening pool is the first year's diagnoses, not a second cohort beside them.
    assert got["derived"][0] <= 192650 * 0.35 * 0.2 + 1e-6
    assert any("does not carry into the next" in n for n in notes)


def test_a_stated_carryover_outranks_the_inflow_rule():
    notes = []
    got = F.patients_for_indication(_lung(untreated_carryover_pct=1.0),
                                    list(range(2030, 2050)), notes)
    assert got["derived"][-1] == pytest.approx(192650 * 0.35, rel=0.02)
    assert not any("does not carry into the next" in n for n in notes)


# --- the untreated pool's exit (forecast.pool_rule) -------------------------
# A prevalent pool with an inflow and no stated exit ran at a carryover of 1.0, so it grew
# by its whole inflow every year and never lost a patient. The default is now the steady
# state the seed's own two figures describe: exits equal entries, carryover P / (P + I).

def _prevalent(**extra):
    """A pool of 1,000 with 100 arriving a year, started at a share too small to dent it,
    so each year's starts over the share read back the eligible pool."""
    return {"name": "Chronic disease",
            "scalars": {"prevalence": 1000, "incidence": 100, "eligible_pct": 1.0,
                        "penetration_peak_pct": 1e-9, "ramp_midpoint_year": -50,
                        "ramp_steepness": 5.0, **extra},
            "series": {}}


def test_a_prevalent_pool_with_no_exit_stated_holds_its_size():
    notes = []
    got = F.patients_for_indication(_prevalent(), list(range(2030, 2045)), notes)
    eligible = [n / 1e-9 for n in got["derived"]]
    # The opening 1,000 plus the year's 100, every year: the pool keeps the size stated.
    assert eligible == pytest.approx([1100.0] * 15, rel=1e-6)
    note = next(n for n in notes if "inferred from the stated prevalence and incidence" in n)
    assert "100 a year into 1,000" in note and "90.91%" in note
    assert "—" not in note
    # Read as 1.0, the same pool gained its whole inflow every year.
    grown = F.patients_for_indication(_prevalent(untreated_carryover_pct=1.0),
                                      list(range(2030, 2045)), [])
    assert grown["derived"][-1] / 1e-9 == pytest.approx(1000 + 15 * 100, rel=1e-6)


def test_the_inferred_carryover_is_the_steady_state_not_one_less_the_inflow_share():
    """1 - I/P settles the pool at P - I under this engine's timing, so year two would step
    down from year one. P / (P + I) is the carryover at which year one's pool is also the
    pool every later year. The metastatic breast pair is where the two differ most."""
    carry, opening, basis = F.pool_rule(160_000, 65_000)
    assert carry == pytest.approx(160_000 / 225_000) and opening is True
    assert basis == F.POOL_INFERRED
    pool = F.derive_new_patients(pool=160_000, incidence=65_000,
                                 penetration=lambda i: 1e-12, years=10, carryover=carry)
    assert [p / 1e-12 for p in pool] == pytest.approx([225_000.0] * 10, rel=1e-6)
    naive = F.derive_new_patients(pool=160_000, incidence=65_000,
                                  penetration=lambda i: 1e-12, years=10,
                                  carryover=1 - 65_000 / 160_000)
    assert naive[1] < naive[0] * 0.9


def test_a_pool_with_no_inflow_keeps_every_patient():
    """No incidence, no exit to infer: a closed pool still keeps every untreated patient,
    and says so."""
    assert F.pool_rule(1000, 0) == (1.0, True, F.POOL_CLOSED)
    assert F.pool_rule(1000, None) == (1.0, True, F.POOL_CLOSED)
    notes = []
    got = F.patients_for_indication(_prevalent(incidence=0), list(range(2030, 2040)), notes)
    assert [n / 1e-9 for n in got["derived"]] == pytest.approx([1000.0] * 10, rel=1e-6)
    assert any("no inflow is stated" in n for n in notes)


def test_the_rule_takes_a_stated_exit_first_then_the_line_of_therapy():
    # A stated row wins and keeps its opening stock, including a stated 0 on a pool whose
    # prevalence differs from its incidence (the metastatic breast lines).
    assert F.pool_rule(160_000, 65_000, 0.0) == (0.0, True, F.POOL_STATED)
    assert F.pool_rule(10_300_000, 293_900, 0.9806) == (0.9806, True, F.POOL_STATED)
    assert F.pool_rule(192_650, 192_650, 1.0) == (1.0, True, F.POOL_STATED)
    # Equal figures are the year's diagnoses: nothing carries and nothing opens.
    assert F.pool_rule(192_650, 192_650) == (0.0, False, F.POOL_LINE)
    assert F.pool_rule(192_650, 192_650.3) == (0.0, False, F.POOL_LINE)


def test_a_stated_zero_on_an_unequal_pool_keeps_the_opening_stock_in_year_one():
    """The line-of-therapy convention for a pool stated wider than its inflow. Year one
    draws on the opening pool and the year's inflow together; every later year on the
    inflow alone, so the tail is the peak share of the inflow."""
    breast = {"name": "Breast Neoplasms",
              "scalars": {"prevalence": 160_000, "incidence": 65_000, "eligible_pct": 0.7,
                          "penetration_peak_pct": 0.2, "ramp_midpoint_year": -50,
                          "ramp_steepness": 5.0, "untreated_carryover_pct": 0.0},
              "series": {}}
    got = F.patients_for_indication(breast, list(range(2030, 2040)), [])["derived"]
    assert got[0] == pytest.approx(0.2 * 225_000 * 0.7)
    assert got[1:] == pytest.approx([0.2 * 65_000 * 0.7] * 9)


def test_no_derived_pool_in_the_book_runs_at_one_without_a_stated_exit(book):
    """Every seeded pool with an inflow, a prevalence apart from it and no stated exit runs
    at the inferred carryover, below 1.0, and the build says so."""
    import epidemiology
    rows = book.execute(
        """SELECT DISTINCT s.asset_id, s.indication_id, i.name FROM assumptions s
             JOIN indications i ON i.id = s.indication_id
            WHERE s.key = 'penetration_peak_pct' AND s.scenario = 'base'
              AND s.year IS NULL""").fetchall()
    checked = 0
    for row in rows:
        scalars = {r["key"]: r["value"] for r in book.execute(
            "SELECT key, value FROM assumptions WHERE asset_id = ? AND indication_id = ?"
            "   AND scenario = 'base' AND year IS NULL",
            (row["asset_id"], row["indication_id"]))}
        known = epidemiology.for_indication(row["name"]) or {}
        for key in ("prevalence", "incidence"):
            if scalars.get(key) is None and known.get(key) is not None:
                scalars[key] = known[key]
        prevalence, incidence = scalars.get("prevalence"), scalars.get("incidence")
        if (prevalence is None or not incidence or abs(prevalence - incidence) < 0.5
                or scalars.get("untreated_carryover_pct") is not None):
            continue
        carry, opening, basis = F.pool_rule(prevalence, incidence,
                                            scalars.get("untreated_carryover_pct"))
        assert carry < 1.0 and opening and basis == F.POOL_INFERRED, (row["asset_id"],
                                                                     row["name"])
        if None in (scalars.get("eligible_pct"), scalars.get("ramp_midpoint_year"),
                    scalars.get("ramp_steepness")):
            continue
        notes = []
        F.patients_for_indication({"name": row["name"], "scalars": scalars, "series": {}},
                                  list(range(2030, 2035)), notes)
        assert any(row["name"] + ": no exit from the untreated pool is stated" in n
                   for n in notes), (row["asset_id"], row["name"])
        checked += 1
    assert checked > 0


# --- the what-if levers (forecast_view.whatif) -------------------------------

def test_whatif_levers(tmp_path):
    """Each slider is a real driver run through the same engine: volume scales revenue
    linearly, price moves it proportionally, WACC and PoS replace the derived values,
    and no overrides means no difference."""
    import db
    import assumptions as A
    import forecast_view as V
    path = str(tmp_path / "wi.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'VRTX', 'Vertex')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Casgevy', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Anemia, Sickle Cell')")
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("net_price_per_patient", 1.8), ("cogs_per_patient", 0.75),
        ("sga_pct", 0.2), ("rd_pct", 0.1), ("tax_rate", 0.15),
        ("wacc", 0.10), ("pos", 0.8), ("forecast_start_year", 2026),
        ("forecast_years", 3))]
    rows.append({"key": "therapy_mode", "text_value": "one_time", "source": "t"})
    for year, patients in ((2026, 100), (2027, 200), (2028, 300)):
        rows.append({"key": "new_patients", "indication_id": 1, "year": year,
                     "value": patients, "source": "t"})
    A.save(conn, 1, rows)
    conn.commit(); conn.close()

    same = V.whatif(path, "VRTX", 1)
    assert same["base"]["rnpv"] == same["varied"]["rnpv"]

    volume = V.whatif(path, "VRTX", 1, volume=0.5)
    assert volume["varied"]["revenue"] == pytest.approx(
        [v * 0.5 for v in volume["base"]["revenue"]])

    price = V.whatif(path, "VRTX", 1, price=0.9)
    assert price["varied"]["revenue"] == pytest.approx(
        [v * 0.5 for v in price["base"]["revenue"]])

    rate = V.whatif(path, "VRTX", 1, wacc=0.20)
    assert rate["varied"]["rnpv"] < rate["base"]["rnpv"]
    assert rate["varied"]["wacc"] == 0.20

    pos = V.whatif(path, "VRTX", 1, pos=0.4)
    assert pos["varied"]["rnpv"] == pytest.approx(pos["base"]["rnpv"] * 0.5)

    assert V.whatif(path, "LLY", 1) is None       # another company's asset


def test_a_stated_pos_outranks_the_factors_it_inherits():
    """A bear scenario writes one pos row of 0.65 and inherits the base factors beside
    it. The row means exactly that number, and must not lose to the inheritance."""
    inputs = casgevy_inputs(scalars={"pos": 0.65})
    got = F.build(inputs)
    assert got["pos"] == 0.65
    assert got["pos_basis"] == "stated"


# --- chronic accumulation --------------------------------------------------
# Both modes ran the same revenue line, and the pool identity that fed it computes new
# starts while depleting a prevalent pool. That is a one-time therapy's shape, and it
# understated every year after the first for a drug people take every week.

def test_the_stock_accumulates_when_nobody_stops():
    assert F.treated_stock([10] * 5, 0.0) == [10, 20, 30, 40, 50]


def test_the_stock_settles_where_starts_meet_departures():
    # 10 a year against half the stock leaving converges on 20, which is 10 / 0.5.
    stock = F.treated_stock([10] * 40, 0.5)
    assert abs(stock[-1] - 20.0) < 1e-6


def test_total_discontinuation_is_the_old_behaviour():
    """At 1.0 nobody carries over, so the stock is the year's new starts. That is exactly
    what chronic mode did before it had an accumulation of its own."""
    assert F.treated_stock([7, 9, 4], 1.0) == [7, 9, 4]


def test_an_opening_stock_separates_a_launch_from_a_product_already_selling():
    assert F.treated_stock([10] * 2, 0.2, opening=100) == [90.0, 82.0]
    assert F.treated_stock([10] * 2, 0.2) == [10.0, 18.0]


def _chronic(**overrides):
    scalars = {"therapy_mode": "chronic", "net_price_per_patient": 0.01,
               "wacc": 0.10, "forecast_start_year": 2027, "forecast_years": 5,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
               "pos": 1.0, "discontinuation_pct": 0.25}
    scalars.update(overrides)
    return {"scalars": scalars,
            "indications": [{"name": "X", "scalars": {},
                             "series": {"new_patients": {y: 100 for y in range(2027, 2032)}}}]}


def test_chronic_revenue_is_the_stock_not_the_starts():
    built = F.build(_chronic())
    starts = built["patients"]["total"]
    treated = built["patients"]["treated"]
    assert starts == [100] * 5
    # 100 starts a year at 25% attrition builds a stock that is larger every year.
    assert treated[0] == 100 and treated[1] == 175.0
    assert built["revenue"][1] > built["revenue"][0]
    # And revenue meets the stock, not the starts.
    assert abs(built["revenue"][1] - treated[1] * 0.01) < 1e-9


def test_chronic_without_a_discontinuation_rate_refuses_to_guess():
    try:
        F.build(_chronic(discontinuation_pct=None))
    except F.ForecastError as exc:
        assert any("discontinuation_pct" in m for m in exc.missing)
    else:
        raise AssertionError("chronic mode invented a persistence rate")


def test_a_one_time_therapy_is_untouched_by_any_of_this():
    """Casgevy is billed once. Its patients and its treated series are the same, and no
    discontinuation rate is asked for."""
    built = F.build({
        "scalars": {"therapy_mode": "one_time", "net_price_per_patient": 1.8,
                    "wacc": 0.10, "forecast_start_year": 2027, "forecast_years": 3,
                    "cogs_per_patient": 0.1, "sga_pct": 0.2, "rd_pct": 0.1,
                    "tax_rate": 0.2, "pos": 1.0},
        "indications": [{"name": "X", "scalars": {},
                         "series": {"new_patients": {2027: 10, 2028: 20, 2029: 30}}}]})
    assert built["patients"]["treated"] == built["patients"]["total"] == [10, 20, 30]
    assert built["revenue"] == [18.0, 36.0, 54.0]


# --- marketed products -----------------------------------------------------
# Nobody rebuilds the patient funnel for a drug already selling ten billion a year. The
# reported number is the anchor and growth is the judgement.

def _marketed(**over):
    scalars = {"therapy_mode": "marketed", "base_revenue": 10312.7,
               "revenue_growth_pct": 0.04, "wacc": 0.085,
               "forecast_start_year": 2026, "forecast_years": 10,
               "cogs_pct": 0.14, "sga_pct": 0.15, "rd_pct": 0.33, "tax_rate": 0.15,
               "pos": 1.0}
    scalars.update(over)
    return {"scalars": scalars, "indications": []}


def test_revenue_grows_from_what_was_reported():
    got = F.grown_revenue(100.0, 0.10, 3)
    assert [round(v, 6) for v in got] == [110.0, 121.0, 133.1]


def test_year_one_is_the_base_grown_once():
    """The base is last year's reported figure and the forecast starts after it."""
    assert F.grown_revenue(100.0, 0.05, 1) == [105.0]


def test_a_marketed_product_needs_no_patients_at_all():
    built = F.build(_marketed())
    assert built["mode"] == "marketed"
    assert built["patients"]["total"] == [None] * len(built["years"])
    assert built["revenue"][0] > 10312.7
    assert built["rnpv"] > 0


def test_it_refuses_to_guess_the_anchor_or_the_growth():
    for missing in ("base_revenue", "revenue_growth_pct"):
        try:
            F.build(_marketed(**{missing: None}))
        except F.ForecastError as exc:
            assert any(missing in m for m in exc.missing)
        else:
            raise AssertionError(f"marketed mode invented {missing}")


def test_a_marketed_product_does_not_ask_for_a_price():
    """A price per patient is the wrong question for a drug that files its own sales."""
    try:
        F.build(_marketed())
    except F.ForecastError as exc:
        assert not any("net_price" in m for m in exc.missing)


def test_exclusivity_still_erodes_a_marketed_product():
    plain = F.build(_marketed())
    eroded = F.build({**_marketed(erosion_year1_pct=0.6, erosion_decay_pct=0.3),
                      "loe": {"year": 2030, "basis": "test"}})
    assert eroded["rnpv"] < plain["rnpv"]
    assert eroded["loe_year"] == 2030
    assert eroded["revenue_after_loe"] != eroded["revenue"]


def test_an_loe_with_no_erosion_shape_erodes_nothing():
    """The engine will not invent a decay curve. An LOE year with no shape to apply, and
    no modality to take a curated default from, leaves the revenue alone: a gap that has
    to be visible rather than filled in."""
    built = F.build({**_marketed(), "loe": {"year": 2030, "basis": "test"}})
    assert built["loe_year"] == 2030
    assert built["erosion_basis"] is None
    assert built["revenue_after_loe"] == built["revenue"]


def test_without_an_loe_it_runs_to_the_horizon():
    built = F.build(_marketed())
    assert built["loe_year"] is None
    assert built["revenue_after_loe"] == built["revenue"]


# --- growth fades ----------------------------------------------------------
# A near-term rate is not a long-run one. Vertex guides the CF franchise to about 9.6%
# for one year; held flat to 2037 that is 31bn of Trikafta, close to three times the
# entire US CF population at its net price, and Journavx's launch rate held to 2043 is
# 570bn, larger than the industry.

def test_growth_held_flat_is_still_the_default():
    # Compounded step by step rather than raised to a power, so compare with tolerance.
    got = F.grown_revenue(100.0, 0.10, 3)
    assert [round(v, 6) for v in got] == [110.0, 121.0, 133.1]


def test_the_rate_decays_to_the_long_run_one():
    got = F.grown_revenue(100.0, 0.10, 7, fade_to=0.0, fade_years=5)
    steps = [b / a - 1 for a, b in zip([100.0] + got, got)]
    # Starts at the near-term rate, arrives at the long-run one, never goes back up.
    assert round(steps[0], 6) == 0.10
    assert round(steps[-1], 6) == 0.0
    assert steps == sorted(steps, reverse=True)


def test_it_plateaus_once_the_fade_is_done():
    got = F.grown_revenue(100.0, 0.20, 9, fade_to=0.0, fade_years=4)
    assert round(got[-1], 6) == round(got[-2], 6) == round(got[-3], 6)


def test_a_fade_to_a_positive_rate_keeps_growing():
    got = F.grown_revenue(100.0, 0.20, 8, fade_to=0.02, fade_years=4)
    assert round(got[-1] / got[-2] - 1, 6) == 0.02


def test_the_fade_reaches_the_engine():
    flat = F.build(_marketed(revenue_growth_pct=0.10, forecast_years=12))
    faded = F.build(_marketed(revenue_growth_pct=0.10, forecast_years=12,
                              terminal_growth_pct=0.0, growth_fade_years=5))
    assert faded["revenue"][-1] < flat["revenue"][-1]
    assert faded["rnpv"] < flat["rnpv"]
    assert "fading to" in " ".join(faded["notes"])


# --- A bounded market -------------------------------------------------------
#
# A fade slows growth. It does not stop a product growing through the market it sells
# into, and a launch rate compounds fast enough to do that inside the fade. Vertex is
# switching CF patients from Trikafta to Alyftrek: read off the halves those two grow at
# -4.6% and +176%, one pool of patients moving between them. Alyftrek on its own rate
# passes the entire CF franchise in 2029 and reaches 26bn in 2030.

def test_the_ceiling_binds_the_level_not_the_rate():
    got = F.grown_revenue(100.0, 1.0, 8, ceiling=400.0)
    assert got[:2] == [200.0, 400.0]
    assert got[2:] == [400.0] * 6


def test_a_ceiling_above_the_path_never_binds():
    free = F.grown_revenue(100.0, 0.10, 8, fade_to=0.0, fade_years=4)
    capped = F.grown_revenue(100.0, 0.10, 8, fade_to=0.0, fade_years=4, ceiling=1e9)
    assert capped == free


def test_the_ceiling_survives_a_fade():
    """The fade is still applied underneath. A product held at its ceiling stays there
    rather than resuming growth once the rate settles."""
    got = F.grown_revenue(100.0, 1.5, 10, fade_to=0.0, fade_years=5, ceiling=500.0)
    assert max(got) == 500.0
    assert got[-1] == 500.0


def test_the_ceiling_reaches_the_engine_and_says_so():
    free = F.build(_marketed(revenue_growth_pct=1.0, forecast_years=10,
                             terminal_growth_pct=0.0, growth_fade_years=5))
    capped = F.build(_marketed(revenue_growth_pct=1.0, forecast_years=10,
                               terminal_growth_pct=0.0, growth_fade_years=5,
                               revenue_ceiling_musd=max(free["revenue"]) / 2))
    assert max(capped["revenue"]) < max(free["revenue"])
    assert capped["rnpv"] < free["rnpv"]
    assert "ceiling" in " ".join(capped["notes"])


def test_no_ceiling_is_the_old_behaviour():
    assert (F.build(_marketed(revenue_growth_pct=0.10, forecast_years=10))["revenue"]
            == F.build(_marketed(revenue_growth_pct=0.10, forecast_years=10,
                                 revenue_ceiling_musd=None))["revenue"])


# --- One pool, two products -------------------------------------------------
#
# Trikafta and Alyftrek dispense to the same CF patients. Forecast apart, on growth rates
# of -4.6% and +176% read off their own halves, the pair carried 40% more revenue by 2028
# than the franchise they are both inside. The quantity that behaves is share: Alyftrek
# went 2.0%, 5.4%, 14.6%, 17.9% over four quarters while Trikafta went 92.4%, 87.9%,
# 80.8%, 77.8%, which is one number and its complement.

def _franchise(**over):
    scalars = {"therapy_mode": "franchise", "franchise_revenue": 11150.5,
               "franchise_growth_pct": 0.089252, "share_now": 0.075136,
               "share_plateau": 0.90, "share_ramp_pct": 0.150084, "wacc": 0.085,
               "forecast_start_year": 2026, "forecast_years": 10,
               "cogs_pct": 0.14, "sga_pct": 0.15, "rd_pct": 0.33, "tax_rate": 0.15,
               "pos": 1.0}
    scalars.update(over)
    return {"scalars": scalars, "indications": []}


def test_share_starts_from_now_and_settles_at_the_plateau():
    got = F.share_path(0.10, 0.80, 0.20, 60)
    assert got[0] > 0.10 and got[0] < 0.80          # one year of ramp, not none
    assert got == sorted(got)                        # monotone
    assert got[-1] == pytest.approx(0.80, abs=1e-4)  # arrives


def test_share_runs_downhill_too():
    """The product giving the franchise up approaches its plateau from above. One curve
    does both directions, which is what lets the two shares stay complementary."""
    got = F.share_path(0.90, 0.10, 0.20, 60)
    assert got == sorted(got, reverse=True)
    assert got[-1] == pytest.approx(0.10, abs=1e-4)


def test_a_shared_ramp_makes_the_shares_sum_to_one():
    """The property the whole mode rests on. Shares that sum to one at the base year and
    at the plateau sum to one in every year between, whatever the ramp, so long as every
    member decays at the same rate. Nothing can be counted twice."""
    for ramp in (0.05, 0.150084, 0.4, 1.2):
        a = F.share_path(0.075136, 0.90, ramp, 20)
        b = F.share_path(1 - 0.075136, 0.10, ramp, 20)
        assert [round(x + y, 12) for x, y in zip(a, b)] == [1.0] * 20


def test_a_ramp_they_do_not_share_breaks_the_identity():
    """Stated as a test because it is the failure the company call watches for: differing
    ramps still start and end at one and drift in between."""
    a = F.share_path(0.075136, 0.90, 0.15, 20)
    b = F.share_path(1 - 0.075136, 0.10, 0.30, 20)
    assert max(abs(x + y - 1.0) for x, y in zip(a, b)) > 0.05


def test_two_members_sum_to_the_pool_in_every_year():
    aly = F.build(_franchise())
    tri = F.build(_franchise(share_now=1 - 0.075136, share_plateau=0.10))
    pool = aly["franchise"]["revenue"]
    assert tri["franchise"]["revenue"] == pool          # the same pool, from both sides
    for i, total in enumerate(pool):
        assert aly["revenue"][i] + tri["revenue"][i] == pytest.approx(total)


def test_the_franchise_reproduces_the_guided_first_year():
    """FY2026 is the year Vertex has guided and half reported, so the model has to land
    on it: 12,145.7mm of pool, 2,308.8 of it Alyftrek and 9,836.9 Trikafta."""
    aly = F.build(_franchise())
    tri = F.build(_franchise(share_now=1 - 0.075136, share_plateau=0.10))
    assert aly["franchise"]["revenue"][0] == pytest.approx(12145.7, abs=0.5)
    assert aly["revenue"][0] == pytest.approx(2308.8, abs=1.0)
    assert tri["revenue"][0] == pytest.approx(9836.9, abs=1.0)


def test_the_taker_overtakes_the_giver():
    aly = F.build(_franchise())["revenue"]
    tri = F.build(_franchise(share_now=1 - 0.075136, share_plateau=0.10))["revenue"]
    crossed = [i for i in range(len(aly)) if aly[i] > tri[i]]
    assert crossed, "Alyftrek should pass Trikafta inside the horizon"
    assert crossed[0] == 4                              # 2030 on a 2026 start


def test_franchise_mode_names_what_it_is_missing():
    with pytest.raises(F.ForecastError) as raised:
        F.build({"scalars": {"therapy_mode": "franchise", "wacc": 0.085},
                 "indications": []})
    named = " ".join(raised.value.missing)
    for key in ("franchise_revenue", "franchise_growth_pct", "share_now",
                "share_plateau", "share_ramp_pct"):
        assert key in named


def test_franchise_mode_never_asks_for_a_price():
    """It is anchored on a pool, so a price per patient is the wrong question, exactly as
    it is for a marketed product."""
    assert F.build(_franchise())["rnpv"] > 0


def test_the_other_modes_carry_no_franchise():
    assert F.build(_marketed())["franchise"] is None


# --- A placeholder curve, so a blocked asset draws --------------------------------
#
# Six of eight pipeline assets were blocked on the two uptake numbers no source settles,
# the peak share of the pool and the midpoint of the ramp, and drew nothing. A placeholder
# from data/curve_defaults.csv lets them draw a curve to be argued with. It is labelled
# on the result, and the rollup leaves such an asset out of the per-share number.

PLACEHOLDER = {"chronic": {"penetration_peak_pct": 0.05, "ramp_midpoint_year": 4,
                           "source": "test placeholder", "note": ""}}


def _pool(**over):
    ind = {"name": "Obesity", "scalars": {
        "prevalence": 1_000_000, "eligible_pct": 0.5, "incidence": 50_000,
        "ramp_steepness": 1.2}, "series": {}}
    ind["scalars"].update(over)
    scalars = {"therapy_mode": "chronic", "net_price_per_patient": 0.01,
               "discontinuation_pct": 0.3, "wacc": 0.09, "forecast_start_year": 2027,
               "forecast_years": 8, "cogs_pct": 0.1, "sga_pct": 0.1, "rd_pct": 0.1,
               "tax_rate": 0.2, "pos": 0.5}
    return {"scalars": scalars, "indications": [ind], "curve_defaults": PLACEHOLDER}


def test_the_placeholder_fills_only_the_two_judgements():
    got = F.build(_pool())
    assert got["curve_basis"].startswith("placeholder curve")
    assert got["revenue"][0] > 0
    assert any("placeholder curve" in n for n in got["notes"])


def test_a_stated_curve_is_not_overridden():
    got = F.build(_pool(penetration_peak_pct=0.30, ramp_midpoint_year=3))
    assert got["curve_basis"] == "stated"
    assert not any("placeholder" in n for n in got["notes"])


def test_the_placeholder_does_not_invent_epidemiology():
    """A pool missing eligible_pct is missing a fact, not a judgement, and stays blocked
    rather than being drawn on a made-up share."""
    inputs = _pool()
    del inputs["indications"][0]["scalars"]["eligible_pct"]
    with pytest.raises(F.ForecastError):
        F.build(inputs)


def test_no_defaults_means_the_old_refusal():
    inputs = _pool()
    inputs.pop("curve_defaults")
    with pytest.raises(F.ForecastError):
        F.build(inputs)


def test_the_pnl_carries_every_line():
    row = F.build(_marketed())["pnl"][0]
    for key in ("revenue", "cogs", "sga", "rd", "ebit", "tax", "fcff"):
        assert key in row
    assert row["ebit"] == pytest.approx(row["revenue"] - row["cogs"] - row["sga"]
                                        - row["rd"])


def test_other_costs_are_a_line_of_their_own():
    """Cost of sales, SG&A and R&D are the only expenses the data sets tag, and for a
    company that bought its pipeline they are not most of its costs. Pfizer's three lines
    leave a 33.8% cash margin against the 12.8% it has earned since the COVID years."""
    plain = F.build(_marketed())
    charged = F.build(_marketed(other_costs_pct=0.2218))
    assert charged["pnl"][0]["other"] == pytest.approx(
        plain["pnl"][0]["revenue"] * 0.2218)
    assert charged["pnl"][0]["ebit"] < plain["pnl"][0]["ebit"]
    assert charged["rnpv"] < plain["rnpv"]


def test_no_other_costs_leaves_the_p_and_l_as_it_was():
    row = F.build(_marketed())["pnl"][0]
    assert row["other"] == 0.0
    assert row["ebit"] == pytest.approx(row["revenue"] - row["cogs"] - row["sga"] - row["rd"])


def test_a_net_price_can_fall_and_holds_flat_when_it_is_not_set():
    """Revenue built from patients times a price was charged one price for the whole
    horizon, so a twenty-year forecast billed 2046 at 2027's price. Lilly reports its US
    realised price falling while volume rises, and there was no input for it."""
    from forecast import _price_factor

    assert _price_factor({}, 9) == 1.0
    assert _price_factor({"net_price_decline_pct": 0.0}, 9) == 1.0
    assert _price_factor({"net_price_decline_pct": 0.03}, 0) == 1.0
    assert round(_price_factor({"net_price_decline_pct": 0.03}, 8), 4) == 0.7837


def test_a_later_launch_is_discounted_for_the_wait():
    """Discounting by position values a first year the same whenever it falls, so an
    asset whose phase 3 trials read out in 2028 and which cannot sell until 2029 was
    worth what it would be worth selling next year. Every pipeline asset was priced
    that way; a marketed product opening the year after the last reported one is
    unaffected, which is why nothing else moves."""
    from forecast import periods_from

    assert periods_from([2026, 2027, 2028], 2025) == [0.5, 1.5, 2.5]
    assert periods_from([2029, 2030], 2025) == [3.5, 4.5]


def test_without_a_valuation_year_the_periods_are_positional():
    """The old behaviour, kept so a caller that supplies no anchor is unchanged."""
    from forecast import discount

    assert discount([100, 100], 0.1) == discount([100, 100], 0.1, periods=[0.5, 1.5])


def _marketed_db(tmp_path):
    """A company with one product anchored on reported revenue, LOE on file through a
    scalar, and two years of actuals: the shape 297 of the 323 forecasts have."""
    import db
    import assumptions as A
    path = str(tmp_path / "mk.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AZN', 'Astra')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed,"
                 " modality) VALUES (1, 1, 'Tagrisso', 1, 'small molecule')")
    for year, value in ((2024, 6580e6), (2025, 7254e6)):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value,"
                     " source) VALUES (1, ?, 'FY', ?, 't')", (year, value))
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("base_revenue", 7254.0), ("revenue_growth_pct", 0.10),
        ("terminal_growth_pct", 0.0), ("growth_fade_years", 5),
        ("cogs_pct", 0.18), ("sga_pct", 0.34), ("rd_pct", 0.24),
        ("tax_rate", 0.14), ("wacc", 0.073), ("pos", 1.0),
        ("forecast_start_year", 2026), ("forecast_years", 12),
        ("loe_year", 2032))]
    rows.append({"key": "therapy_mode", "text_value": "marketed", "source": "t"})
    A.save(conn, 1, rows)
    conn.commit(); conn.close()
    return path


def test_whatif_moves_the_levers_a_marketed_product_has(tmp_path):
    """Growth, the long-run rate, the LOE year and year-one erosion each change the
    answer on a revenue-anchored product, and volume does not: there is no patient
    curve for it to scale."""
    import forecast_view as V
    path = _marketed_db(tmp_path)
    same = V.whatif(path, "AZN", 1)
    assert same["base"]["rnpv"] == same["varied"]["rnpv"]
    assert same["base"]["loe_year"] == 2032
    assert same["base"]["pv_fcff"] + same["base"]["terminal_pv"] == pytest.approx(
        same["base"]["npv"])

    assert V.whatif(path, "AZN", 1, volume=0.5)["varied"]["rnpv"] == pytest.approx(
        same["base"]["rnpv"])
    faster = V.whatif(path, "AZN", 1, growth=0.20)
    assert faster["varied"]["rnpv"] > faster["base"]["rnpv"]
    assert faster["varied"]["revenue"][0] == pytest.approx(7254.0 * 1.2)
    later = V.whatif(path, "AZN", 1, loe_year=2036)
    assert later["varied"]["rnpv"] > later["base"]["rnpv"]
    assert later["varied"]["loe_year"] == 2036
    # Before the cliff the two paths agree; after it the later LOE keeps more.
    assert later["varied"]["revenue"][:6] == pytest.approx(later["base"]["revenue"][:6])
    assert later["varied"]["revenue"][8] > later["base"]["revenue"][8]
    harsher = V.whatif(path, "AZN", 1, erosion=0.9)
    assert harsher["varied"]["rnpv"] < harsher["base"]["rnpv"]
    slower_tail = V.whatif(path, "AZN", 1, terminal_growth=-0.05)
    assert slower_tail["varied"]["rnpv"] < slower_tail["base"]["rnpv"]


def test_levers_follow_the_mode(tmp_path):
    """A marketed product's tornado ranks growth, LOE and erosion, not a net price it
    does not have, and leaves out a PoS that is already one. A date is pushed two years
    either way rather than by a fifth, and says so."""
    import forecast_view as V
    path = _marketed_db(tmp_path)
    v = V.verdict(path, "AZN", 1)
    keys = {l["key"]: l for l in v["levers"]}
    assert {"wacc", "revenue_growth_pct", "loe_year", "erosion_year1_pct"} <= set(keys)
    assert "net_price_per_patient" not in keys and "pos" not in keys
    assert "terminal_growth_pct" not in keys           # zero cannot be scaled
    assert keys["loe_year"]["step"] == "two years either way"
    assert keys["wacc"]["step"] == "a fifth either way"
    assert keys["loe_year"]["down"] < 0 < keys["loe_year"]["up"]
    assert v["levers"] == sorted(v["levers"], key=lambda l: -abs(l["span"]))
    # The written line reads the step off the lever rather than assuming a fifth.
    import forecast_note
    body = " ".join(forecast_note.write(v)["body"])
    top = v["levers"][0]
    assert top["step"] in body


def test_sensitivity_draws_a_grid_for_a_product_with_no_price(tmp_path):
    """The workbook's WACC x net price grid raised on every revenue-anchored product,
    because there is no price to cross. Growth stands in, and the grid says so."""
    import forecast_view as V
    path = _marketed_db(tmp_path)
    grid = V.sensitivity(path, "AZN", 1, preset="price")
    assert grid["ok"] and grid["y_key"] == "revenue_growth_pct"
    assert grid["labels"] == {"x": "WACC", "y": "growth"}
    assert 0.10 in grid["y_values"]
    assert all(v is not None for row in grid["grid"] for v in row)
    # The middle cell is the live model, exactly, so the view can mark it.
    assert grid["grid"][2][2] == pytest.approx(V.verdict(path, "AZN", 1)["rnpv"])
    # Higher growth, higher value, along every column.
    for j in range(len(grid["x_values"])):
        column = [row[j] for row in grid["grid"]]
        assert column == sorted(column)
    loe = V.sensitivity(path, "AZN", 1, preset="loe")
    assert loe["ok"] and loe["labels"]["x"] == "LOE year"


def test_the_asset_payload_carries_its_history_and_the_rollup_its_facts(tmp_path):
    """The path is drawn from the reported years, so they travel with the forecast in
    the engine's millions; the book reads mode, PoS, LOE and peak off each line."""
    import forecast_view as V
    path = _marketed_db(tmp_path)
    state = V.asset_forecast(path, "AZN", 1)
    assert state["actuals"] == [{"fiscal_year": 2024, "value": 6580.0},
                                {"fiscal_year": 2025, "value": 7254.0}]
    line = V.company_rollup(path, "AZN")["lines"][0]
    assert line["mode"] == "marketed" and line["pos"] == 1.0
    assert line["loe_year"] == 2032
    assert line["peak_revenue"] == max(line["revenue_share"])
    assert line["peak_year"] == line["years"][line["revenue_share"].index(
        line["peak_revenue"])]


def test_the_company_call_names_a_line_modelled_under_two_assets(tmp_path):
    """Fiasp Penfill carried Fiasp's whole model and the sum of the parts added both.
    Which row is the copy is the analyst's call, so the pair is named, not chosen."""
    import assumptions as A
    import db
    import forecast_view as V
    path = _marketed_db(tmp_path)
    assert V.company_rollup(path, "AZN")["shared_lines"] == []
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed,"
                 " modality) VALUES (2, 1, 'Tagrisso Penfill', 1, 'small molecule')")
    A.save(conn, 2, [{k: row[k] for k in ("key", "value", "text_value", "source")}
                     for row in A.rows(conn, 1)])
    conn.commit(); conn.close()
    shared = V.company_rollup(path, "AZN")["shared_lines"]
    assert [(s["kind"], s["asset_id"], s["other_id"], s["periods"]) for s in shared] == [
        ("base_revenue", 2, 1, [(2025, "FY")])]
    assert V.company_verdict(path, "AZN")["shared_lines"] == shared


def test_build_states_the_erosion_pair_and_the_price_in_force():
    got = F.build(casgevy_inputs())
    assert got["net_price"] == F.net_price(casgevy_inputs()["scalars"])
    inputs = casgevy_inputs()
    inputs["modality"] = "biologic"
    inputs["erosion_defaults"] = {"biologic": {"year1_pct": 0.3, "decay_pct": 0.1,
                                               "source": "t"}}
    inputs["scalars"]["loe_year"] = 2028
    got = F.build(inputs)
    assert (got["erosion_year1_pct"], got["erosion_decay_pct"]) == (0.3, 0.1)


# --- loss of exclusivity: what the engine does with what is on file ------------------

def test_an_loe_already_in_the_base_is_not_eroded_again():
    """Cerezyme lost exclusivity in 2006. Its reported revenue was earned after that and
    its growth rate carries the trend, so eroding it from year one counted the cliff
    twice. The year-one drop still lands where the cliff falls inside the window."""
    inputs = casgevy_inputs()
    inputs["modality"] = "biologic"
    inputs["erosion_defaults"] = {"biologic": {"year1_pct": 0.3, "decay_pct": 0.2,
                                               "source": "t"}}
    inputs["loe"] = {"year": 2006, "basis": "reference product exclusivity (12y)"}
    got = F.build(inputs)
    assert got["loe_in_base"] is True
    assert got["revenue_after_loe"] == got["revenue"]
    assert any("in the base" in n for n in got["notes"])
    # The cliff one year before the window still takes its year-one drop in year one.
    inputs["loe"] = {"year": got["years"][0] - 1, "basis": "patent"}
    again = F.build(inputs)
    assert again["loe_in_base"] is False
    assert again["revenue_after_loe"][0] == pytest.approx(again["revenue"][0] * 0.7)


def test_an_unlaunched_product_takes_the_statutory_default_loe():
    """A pipeline asset has no patent in either book, so it ran to the horizon and into
    a perpetuity. The default counts the statute from the launch year, says so, and
    steps aside for anything on file."""
    inputs = casgevy_inputs()
    inputs["is_marketed"] = False
    inputs["modality"] = "biologic"
    inputs["loe"] = None
    inputs["loe_defaults"] = {
        "biologic": {"years_from_launch": 12, "source": "42 U.S.C. 262(k)(7)(A)"},
        "unknown": {"years_from_launch": 12, "source": "the shorter term"}}
    got = F.build(inputs)
    start = int(inputs["scalars"]["forecast_start_year"])
    assert got["loe_year"] == start + 12
    assert got["loe_basis"].startswith("default: 12 years from launch")
    # Something on file wins over the default.
    inputs["loe"] = {"year": start + 9, "basis": "patent"}
    assert F.build(inputs)["loe_year"] == start + 9
    # A marketed product never takes it: its exclusivity is a fact to be found, not
    # a term to be assumed.
    inputs["loe"] = None
    inputs["is_marketed"] = True
    assert F.build(inputs)["loe_year"] is None


def test_the_engine_reads_the_valuation_loe_rule(tmp_path, monkeypatch):
    """An orphan exclusivity holds one indication, not the molecule, and is left out of
    the engine's LOE as it is left out of the cliff. A biologic with only a statutory
    floor on file and no book row still has an LOE."""
    import db
    import assumptions as A
    import loe
    # The real curated file dates Novartis's own Kesimpta, and this fixture reuses the name.
    monkeypatch.setattr(loe, "CURATED_DISCLOSED", tmp_path / "none.csv")
    path = str(tmp_path / "loe.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NVS', 'Novartis')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed,"
                 " modality) VALUES (1, 1, 'Kesimpta', 1, 'biologic'),"
                 " (2, 1, 'Tepezza', 1, 'biologic')")
    conn.execute("INSERT INTO exclusivities (asset_id, region, protection_type,"
                 " identifier, expiry_date, source) VALUES"
                 " (1, 'US', 'orphan exclusivity', 'orphan', '2023-08-20', 't')")
    conn.execute("INSERT INTO biologic_loe (asset_id, loe_year, loe_date, basis,"
                 " floor_year) VALUES (2, 2032, '2032-06-30', 'statutory floor', 2032)")
    conn.commit()
    assert A.load(conn, 1)["loe"] is None
    # The date goes with the year, so the cliff falls on its day (forecast.cliff_instant).
    assert A.load(conn, 2)["loe"] == {"year": 2032, "date": "2032-12-31",
                                      "basis": "statutory floor (12y)"}
    conn.close()


# --- the sum of the parts ----------------------------------------------------------

def _sotp_db(tmp_path):
    """One marketed product, one pipeline asset at 50% PoS, cash, debt, a dividend and
    the CAPM components a company carries."""
    import db
    import assumptions as A
    path = str(tmp_path / "sotp.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'TST', 'Test Pharma', 'USD')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed,"
                 " modality) VALUES (1, 1, 'Tagrisso', 1, 'small molecule'),"
                 " (2, 1, 'AZD1', 0, 'biologic')")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'X')")
    capm = (("risk_free", 0.04), ("beta", 1.0), ("erp", 0.05), ("cost_of_debt", 0.05),
            ("debt_weight", 0.0), ("tax_rate", 0.2))
    common = (("cogs_pct", 0.2), ("sga_pct", 0.3), ("rd_pct", 0.2), ("other_costs_pct", 0.0),
              ("forecast_start_year", 2026), ("forecast_years", 5)) + capm
    rows = [{"key": k, "value": v, "source": "t"} for k, v in common + (
        ("base_revenue", 1000.0), ("revenue_growth_pct", 0.0), ("pos", 1.0),
        ("loe_year", 2040))]
    rows.append({"key": "therapy_mode", "text_value": "marketed", "source": "t"})
    A.save(conn, 1, rows)
    rows = [{"key": k, "value": v, "source": "t"} for k, v in common + (
        ("net_price_per_patient", 0.1), ("pos", 0.5), ("loe_year", 2040))]
    rows.append({"key": "therapy_mode", "text_value": "one_time", "source": "t"})
    for year in range(2026, 2031):
        rows.append({"key": "new_patients", "indication_id": 1, "year": year,
                     "value": 1000.0, "source": "t"})
    A.save(conn, 2, rows)
    fin = (("Revenues", "FY", 2025, "2025-12-31", 1000e6),
           ("WeightedAverageDilutedShares", "FY", 2025, "2025-12-31", 100e6),
           ("CashAndEquivalents", "instant", 2025, "2025-12-31", 300e6),
           ("TotalDebt", "instant", 2025, "2025-12-31", 100e6),
           ("DividendsPaid", "FY", 2025, "2025-12-31", -50e6),
           ("CashFlowOperating", "FY", 2025, "2025-12-31", 200e6),
           ("NetIncomeLoss", "FY", 2025, "2025-12-31", 100e6))
    for metric, ptype, fy, end, value in fin:
        conn.execute("INSERT INTO financials (company_id, metric, period_type,"
                     " fiscal_year, period_end, value, unit) VALUES (1, ?, ?, ?, ?, ?, 'USD')",
                     (metric, ptype, fy, end, value))
    conn.execute("INSERT INTO prices (company_id, interval, as_of, close)"
                 " VALUES (1, '1d', '2026-09-10', 20.0)")
    conn.commit(); conn.close()
    return path


def test_the_sum_of_the_parts_adds_up_and_rolls_forward(tmp_path):
    import forecast_view as V
    v = V.company_verdict(_sotp_db(tmp_path), "TST")
    s = v["sotp"]
    assert s["marketed"]["n"] == 1 and s["pipeline"]["n"] == 1
    # The pipeline counts after its probability, and the unrisked figure is kept.
    assert s["pipeline"]["rnpv"] == pytest.approx(s["pipeline"]["npv"] * 0.5)
    assert s["enterprise"] == pytest.approx(s["marketed"]["rnpv"] + s["pipeline"]["rnpv"])
    # Cash 300 less debt 100 is 200mm of net cash, over 100mm shares.
    assert s["net_cash"] == pytest.approx(200.0)
    assert s["net_cash_per_share"] == pytest.approx(2.0)
    # The rNPV stands at 2025-12-31 and the close is 2026-09-10: the enterprise value
    # is carried across those 0.69 years at the parts' 9% rate (all equity, beta 1)
    # before net cash. The balance sheet is the anchor's own, so none of the model's
    # cash flow is in it yet and nothing is taken off for it.
    assert s["valuation_anchor"] == "2025-12-31" and s["price_date"] == "2026-09-10"
    assert s["years_to_price"] == pytest.approx(253 / 365.25)
    assert s["realised_since_anchor"] == 0.0 and s["years_to_balance_sheet"] == 0.0
    assert s["enterprise_today"] == pytest.approx(
        s["enterprise"] * 1.09 ** (253 / 365.25))
    assert s["carry"] == pytest.approx(s["enterprise_today"] - s["enterprise"])
    # The 50mm a year of dividends paid since that balance sheet has left the company.
    assert s["paid_out_since_balance_sheet"] == pytest.approx(50.0 * 253 / 365.25)
    assert s["equity"] == pytest.approx(s["enterprise_today"] + 200.0
                                        - 50.0 * 253 / 365.25)
    assert s["equity_per_share"] == pytest.approx(s["equity"] * 1e6 / 100e6)
    assert s["cost_of_equity"] == pytest.approx(0.09)     # 4% + 1.0 x 5%
    assert s["dps"] == pytest.approx(0.5)                 # the outflow's magnitude
    assert s["forward_12m"] == pytest.approx(s["equity_per_share"] * 1.09 - 0.5)
    assert s["upside"] == pytest.approx(s["forward_12m"] / 20.0 - 1.0)
    assert s["balance_sheet_as_of"] == "2025-12-31"
    # No product revenue is seeded, so there is no launch record to value future
    # launches from, and the gap is named rather than filled.
    assert s["missing"] == ["future pipeline: no pooled launch productivity on file"]
    assert s["future"]["per_share"] is None
    # Revenue by year, split, with the pipeline before and after its probability.
    path = s["revenue_path"]
    assert [r["year"] for r in path] == [2026, 2027, 2028]
    assert path[0]["marketed"] == pytest.approx(1000.0)
    assert path[0]["pipeline"] == pytest.approx(100.0)
    assert path[0]["pipeline_risked"] == pytest.approx(50.0)
    assert path[0]["total_risked"] == pytest.approx(1050.0)
    # The written company call leads with the whole.
    import forecast_note
    note = forecast_note.write_company(v)
    assert note["headline"].startswith("On the model, TST's equity is worth $")
    # The candidate is a one-time course with no cost per patient, so it is costed at the
    # company's 20% cost of sales: a 30% margin rather than the 50% it had when the
    # missing cost read as nil, and $0.49 rather than $0.81. 86% since 2026-12-22, when
    # the dividends paid after the balance sheet came off the equity it is a share of.
    assert ("The single product already on the market supplies 86% of that value and "
            "net cash 8%.") in note["headline"]
    assert ("The single candidate in development adds $0.49 once weighted by its chance "
            "of approval.") in note["headline"]
    body = " ".join(note["body"])
    assert "risk-adjusted value" in body and "cost of equity" in body


def test_the_sum_names_what_it_cannot_do(tmp_path):
    import forecast_view as V
    path = _sotp_db(tmp_path)
    import db
    conn = db.get_connection(path)
    # No debt line leaves the sum at enterprise value and names the gap; the cash
    # on hand is still reported so the reader sees what is there.
    conn.execute("DELETE FROM financials WHERE metric IN ('TotalDebt', 'DividendsPaid')")
    conn.commit(); conn.close()
    s = V.company_verdict(path, "TST")["sotp"]
    assert s["net_cash"] is None and s["equity_per_share"] is None
    assert s["cash"] == pytest.approx(300.0) and s["cash_per_share"] == pytest.approx(3.0)
    assert s["forward_12m"] is None and s["dps"] is None
    assert s["enterprise_per_share"] is not None
    assert any("no debt line filed" in m for m in s["missing"])
    import forecast_note
    line = forecast_note.write_company(V.company_verdict(path, "TST"))["headline"]
    assert line.startswith("On the model, TST's enterprise value is $")
    assert "a share of cash; no debt figure is on file." in line


def test_a_launch_window_runs_through_its_loe_and_the_erosion_after_it():
    """A ten-year window from launch with a twelve-year exclusivity put the cliff past
    the end and capitalised the peak. The window stretches to cover the tail; a
    marketed product's horizon is left as the analyst set it."""
    inputs = casgevy_inputs()
    inputs["is_marketed"] = False
    inputs["modality"] = "biologic"
    inputs["loe"] = None
    inputs["loe_defaults"] = {"biologic": {"years_from_launch": 12, "source": "s"}}
    inputs["scalars"]["forecast_years"] = 10
    got = F.build(inputs)
    start = int(inputs["scalars"]["forecast_start_year"])
    assert got["loe_year"] == start + 12
    assert got["dcf_years"][-1] == start + 12 + F.LOE_TAIL_YEARS
    assert any("horizon stretched" in n for n in got["notes"])
    # The erosion is inside the window now: the last year is well under the peak.
    assert got["revenue_after_loe"][-1] < 0.5 * max(got["revenue_after_loe"])
    inputs["is_marketed"] = True
    inputs["loe"] = {"year": start + 12, "basis": "patent"}
    assert F.build(inputs)["dcf_years"][-1] == start + 9


def test_a_dateless_past_loss_is_in_the_base_and_takes_no_default():
    inputs = casgevy_inputs()
    inputs["loe"] = {"year": None, "basis": "lapsed", "in_base": True}
    inputs["is_marketed"] = False
    inputs["loe_defaults"] = {"unknown": {"years_from_launch": 12, "source": "s"}}
    got = F.build(inputs)
    assert got["loe_in_base"] is True and got["loe_year"] is None
    assert got["revenue_after_loe"] == got["revenue"]


def test_erosion_falls_back_when_no_modality_is_on_file():
    """Gardasil had an LOE inside the window and no modality, and ran flat through it."""
    inputs = casgevy_inputs()
    inputs["modality"] = None
    inputs["erosion_defaults"] = {"unknown": {"year1_pct": 0.25, "decay_pct": 0.2,
                                              "source": "s"}}
    first = inputs["scalars"]["forecast_start_year"]
    inputs["loe"] = {"year": int(first) + 1, "basis": "patent"}
    got = F.build(inputs)
    assert got["erosion_year1_pct"] == 0.25
    assert "modality not on file" in got["erosion_basis"]
    assert got["revenue_after_loe"][-1] < got["revenue"][-1]


def test_the_sum_buckets_on_approval_and_bounds_the_dividend(tmp_path):
    import db
    import forecast_view as V
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    # The patient-built asset is approved: it belongs with the marketed book.
    conn.execute("UPDATE assets SET is_marketed = 1 WHERE id = 2")
    # A dividend nine years old is not taken off.
    conn.execute("UPDATE financials SET fiscal_year = 2016 WHERE metric = 'DividendsPaid'")
    conn.commit(); conn.close()
    v = V.company_verdict(path, "TST")
    s = v["sotp"]
    assert s["marketed"]["n"] == 2 and s["pipeline"]["n"] == 0
    assert s["dps"] is None
    assert any(m.startswith("dividend") for m in s["missing"])
    # The growth base is the modelled book's own revenue, not the company total.
    assert "last_modelled" in s and s["last_modelled"] is None   # no product rows seeded


def test_future_launches_enter_the_sum_from_the_books_own_rd(tmp_path, monkeypatch):
    """With a launch record on file the book's R&D buys a value, the enterprise value
    carries it, and the run-off figure without it stays readable."""
    import forecast_view as V
    import future_pipeline as FP
    path = _sotp_db(tmp_path)
    before = V.company_verdict(path, "TST")["sotp"]
    monkeypatch.setattr(FP, "pooled", lambda db_path=None, refresh=False: {
        "rate": 0.3, "n": 14, "credibility": {"k": 6.0},
        "filers": [{"ticker": "TST", "rate": 0.5, "counted": True, "rd_years": 10,
                    "revenue": 1e10, "launch_count": 6, "blended": 0.4,
                    "credibility": 0.5}]})
    s = V.company_verdict(path, "TST")["sotp"]
    f = s["future"]
    assert f["value"] > 0 and f["rate"] == 0.3 and f["own_rate"] == 0.5
    # The blend is what the simulation runs on, not the pool.
    assert f["rate_used"] == 0.4 and f["credibility"] == 0.5 and f["own_launches"] == 6
    assert f["first_launch_year"] == 2026 + int(FP.defaults()["lag_years"]["value"])
    assert s["enterprise"] == pytest.approx(before["enterprise"] + f["value"])
    assert s["enterprise_book_only"] == pytest.approx(before["enterprise"])
    assert not any(m.startswith("future pipeline") for m in s["missing"])
    import forecast_note
    note = forecast_note.write_company(V.company_verdict(path, "TST"))
    assert "aunches beyond the modelled pipeline" in note["headline"]
    body = " ".join(note["body"])
    assert "at 0.40 of annual revenue" in body
    assert "TST earns 0.50 on 6 launches" in body and "50% weight" in body


def test_a_ceiling_never_sits_below_the_latest_run_rate():
    """Mounjaro's stated $38bn sat under its Q2 2026 annualised, which flattened it from
    year one. The latest quarter annualised is the floor, and a half counts where no
    quarter is on file."""
    assert F.latest_run_rate([{"fiscal_year": 2026, "period": "Q1", "value": 8662.0},
                              {"fiscal_year": 2026, "period": "Q2", "value": 9943.0},
                              {"fiscal_year": 2025, "period": "FY", "value": 22966.0}]
                             )[0] == pytest.approx(39772.0)
    assert F.latest_run_rate([{"fiscal_year": 2026, "period": "H1", "value": 100.0}]
                             )[0] == pytest.approx(200.0)
    assert F.latest_run_rate([{"fiscal_year": 2025, "period": "FY", "value": 1.0}]) == (None, None)
    inputs = {"scalars": {"therapy_mode": "marketed", "base_revenue": 22966.0,
                          "revenue_growth_pct": 1.0, "revenue_ceiling_musd": 38000.0,
                          "wacc": 0.08, "pos": 1.0, "forecast_start_year": 2026,
                          "forecast_years": 3},
              "actuals": [{"fiscal_year": 2026, "period": "Q2", "value": 9943.0}]}
    got = F.build(inputs)
    assert max(got["revenue"]) == pytest.approx(39772.0)
    assert any("below the latest run rate" in n for n in got["notes"])
    inputs["actuals"] = [{"fiscal_year": 2026, "period": "Q2", "value": 5000.0}]
    assert max(F.build(inputs)["revenue"]) == pytest.approx(38000.0)


def _regional(regions, loe=2031, **over):
    inputs = _marketed(**over)
    inputs["modality"] = "small_molecule"
    inputs["erosion_defaults"] = {"small_molecule": {"year1_pct": 0.5, "decay_pct": 0.2,
                                                     "source": "t"}}
    inputs["loe"] = {"year": loe, "basis": "compound patent"}
    inputs["regions"] = regions
    return inputs


def test_each_region_loses_exclusivity_on_its_own_date():
    """Semaglutide opened in China in 2026 and runs to 2031 in the US. Eroding the whole
    line on the US date kept China's share at full price for five years it no longer
    had; eroding it on China's date takes that share down from 2027."""
    whole = F.build(_regional([]))
    split = F.build(_regional([{"region": "CN", "label": "China", "share": 0.1,
                                "share_basis": "filed", "year": 2026, "basis": "patent lapsed"}]))
    years = split["years"]
    assert split["us_share"] == pytest.approx(0.9)
    at = years.index(2027)
    assert split["revenue_after_loe"][at] == pytest.approx(
        split["revenue"][at] * 0.9 + split["revenue"][at] * 0.1 * 0.5)
    # China's LOE year itself takes half the year-one drop: a bare year falls at its middle
    # (forecast.cliff_instant), where the year used to be kept whole (audit W3-14).
    assert split["revenue_after_loe"][years.index(2026)] == pytest.approx(
        split["revenue"][0] * 0.9 + split["revenue"][0] * 0.1 * (0.5 + 0.5 * 0.5))
    # From the US cliff on, both parts are eroded and the difference is China's head start.
    assert split["npv"] < whole["npv"]
    assert split["regions"][0]["loe_year"] == 2026 and not split["regions"][0]["in_base"]
    assert any("China: 10% of revenue" in n and "2026" in n for n in split["notes"])


def test_a_region_already_past_is_in_the_base_and_one_without_a_date_keeps_the_us_date():
    got = F.build(_regional([
        {"region": "EU", "label": "Europe", "share": 0.3, "year": 2020, "basis": "SPC expired"},
        {"region": "JP", "label": "Japan", "share": 0.1, "year": None}]))
    eu, jp = got["regions"]
    assert eu["in_base"] is True and eu["revenue_after_loe"] == pytest.approx([v * 0.3 for v in got["revenue"]])
    assert jp["loe_year"] == 2031 and "US date" in jp["loe_basis"]
    whole = F.build(_regional([]))
    # Japan on the US date and Europe with no cliff ahead: only the US and Japan erode.
    last = -1
    assert got["revenue_after_loe"][last] == pytest.approx(
        whole["revenue_after_loe"][last] * 0.7 + got["revenue"][last] * 0.3)


def test_shares_that_do_not_add_up_are_refused_rather_than_scaled():
    regions, us = F.regional_split([{"share": 0.7}, {"share": 0.6}])
    assert regions == [] and us == 1.0
    regions, us = F.regional_split([{"share": None}, {"share": 0.25}])
    assert len(regions) == 1 and us == pytest.approx(0.75)
    got = F.build(_regional([{"share": 0.7, "year": 2026}, {"share": 0.6, "year": 2026}]))
    assert got["regions"] == [] and got["revenue_after_loe"] == F.build(_regional([]))["revenue_after_loe"]


def test_a_region_without_a_date_keeps_the_us_date_unless_its_statutory_floor_is_later():
    """No European date disclosed: Europe follows the US, except where its ten years of
    data and market protection run past the US date. A floor is only a lower bound, so
    with no US date at all it sets nothing."""
    later = F.build(_regional([{"region": "EU", "share": 0.4, "year": None, "floor_year": 2033,
                                "floor_basis": "EU data protection"}], loe=2029))
    assert later["regions"][0]["loe_year"] == 2033 and later["regions"][0]["loe_basis"] == "EU data protection"
    earlier = F.build(_regional([{"region": "EU", "share": 0.4, "year": None, "floor_year": 2027}], loe=2029))
    assert earlier["regions"][0]["loe_year"] == 2029
    inputs = _regional([{"region": "EU", "share": 0.4, "year": None, "floor_year": 2033}])
    inputs["loe"] = None
    assert F.build(inputs)["regions"][0]["loe_year"] is None


# --- the terminal value past a loss of exclusivity ---------------------------

def test_the_terminal_multiple_follows_the_products_own_cliff():
    r = 0.07
    assert F.terminal_multiple(0.0, r, 2035) == pytest.approx(1 / r)
    assert F.terminal_multiple(0.0, r, 2035, 2020, in_base=True, year1_pct=0.25,
                               decay_pct=0.2) == pytest.approx(1 / r)
    # Seven years into a 20% decay: the tail keeps decaying rather than holding flat.
    assert F.terminal_multiple(0.0, r, 2035, 2028, False, 0.25, 0.2) == pytest.approx(
        0.8 / 0.27)
    # A cliff two years past the horizon: two flat years, the drop, then the decay.
    flat_two = 1 / 1.07 + 1 / 1.07 ** 2
    assert F.terminal_multiple(0.0, r, 2035, 2037, False, 0.25, 0.2) == pytest.approx(
        flat_two + 0.75 / 1.07 ** 2 / 0.27)
    # No erosion shape, nothing to follow.
    assert F.terminal_multiple(0.0, r, 2035, 2028, False, None, None) == pytest.approx(1 / r)


def test_a_horizon_ending_inside_erosion_no_longer_capitalises_the_tail_flat():
    flat = F.build(casgevy_inputs())
    eroding = F.build(casgevy_inputs(
        scalars={"erosion_year1_pct": 0.25, "erosion_decay_pct": 0.2},
        loe={"year": 2031, "basis": "test"}))
    assert eroding["terminal_pv"] < flat["terminal_pv"] * 0.5
    assert any("terminal value follows the loss of exclusivity" in n
               for n in eroding["notes"])


def test_the_placement_rides_along_whatever_governs_and_moves_nothing():
    """pos_placement carries pos_granular's placement even where stated factors
    outrank it, so a view can read the gate; no computed value changes."""
    granular = {"pos": 0.5, "basis": "at the NDA/BLA gate: a test", "stage": "positive"}
    bare = F.build(casgevy_inputs())
    placed = F.build(casgevy_inputs(pos_granular=granular))
    assert bare["pos_placement"] is None
    assert placed["pos_placement"] == granular and placed["pos_granular"] is None
    for key in ("rnpv", "npv", "pos", "pos_basis", "owner_rnpv", "revenue_after_loe"):
        assert placed[key] == bare[key], key
    factors = {k: None for k in ("pos_regulatory", "pos_launch", "pos_reimbursement",
                                 "pos_durability")}
    governs = F.build(casgevy_inputs(scalars=factors, pos_granular=granular))
    assert governs["pos_granular"] == governs["pos_placement"] == granular
    assert governs["rnpv"] == governs["npv"] * 0.5


@pytest.mark.parametrize("growth, rate, last, loe, in_base, year1, decay, late, late_from", [
    (0.02, 0.08, 2035, None, True, 0.6, 0.3, None, None),       # no cliff: a perpetuity
    (0.0, 0.08, 2035, 2040, False, 0.59, 0.34, None, None),     # LOE after the horizon
    (0.0, 0.08, 2035, 2040, False, 0.59, 0.34, 0.1, 4),         # ... with a late rate
    (0.01, 0.075, 2035, 2041, False, 0.8, 0.3, 0.12, 5),        # ... growing to it
    (0.0, 0.08, 2043, 2040, False, 0.59, 0.34, None, None),     # already eroding
    (0.0, 0.08, 2043, 2040, False, 0.59, 0.34, 0.1, 4),         # ... on the late rate now
    (0.0, 0.08, 2043, 2040, False, 0.59, 0.34, 0.1, 6),         # ... still on the early
    (0.0, 0.08, 2043, 2043, False, 0.59, 0.34, 0.1, 6),         # LOE on the last year
])
def test_the_terminal_path_is_the_stream_the_terminal_multiple_discounts(
        growth, rate, last, loe, in_base, year1, decay, late, late_from):
    multiple = F.terminal_multiple(growth, rate, last, loe, in_base, year1, decay, late,
                                   late_from)
    path = F.terminal_path(growth, last, loe, in_base, year1, decay, late, late_from,
                           list(range(last + 1, last + 2000)))
    assert sum(v / (1 + rate) ** (y - last) for y, v in path.items()) == \
        pytest.approx(multiple, rel=1e-9)


def test_a_build_exposes_the_revenue_its_terminal_value_carries():
    got = F.build(_marketed(loe_year=2038, erosion_year1_pct=0.6, erosion_decay_pct=0.3))
    tail = got["terminal_tail"]
    assert tail and tail["end"] == got["dcf_years"][-1]
    assert sum(share for share, *_ in tail["parts"]) == pytest.approx(1.0)
    assert F.build(_marketed(terminal_mode="none"))["terminal_tail"] is None


@pytest.mark.parametrize("last, loe, late, late_from", [
    (2035, 2033, 0.10, 4),     # ends on the early rate, the switch two years ahead
    (2034, 2033, 0.10, 4),     # ... three years ahead
    (2035, 2032, 0.10, 4),     # ends the year before the switch
    (2036, 2032, 0.10, 4),     # ends on the switch
    (2040, 2032, 0.10, 4),     # long past it
    (2035, 2038, 0.10, 4),     # the cliff still ahead
    (2035, 2033, None, None),  # one rate for ever
])
def test_the_terminal_path_is_erode_run_on_past_the_horizon(last, loe, late, late_from):
    years = list(range(2026, last + 40))
    flat = F.erode([1.0] * len(years), years, loe, 0.6, 0.35, late, late_from)
    at_end = flat[years.index(last)]
    path = F.terminal_path(0.0, last, loe, False, 0.6, 0.35, late, late_from, years)
    for y in range(last + 1, last + 30):
        assert path[y] == pytest.approx(flat[years.index(y)] / at_end, rel=1e-12), y


def test_a_one_time_course_with_no_cost_per_patient_is_costed_at_cost_of_sales():
    """Thirteen seeds (mRNA-1403, Menquadfi, Fluzone, bepirovirsen among them) ran one_time
    with no cogs_per_patient and were costed at nil, a 100% gross margin."""
    import forecast
    rows = forecast.fcff([100.0], [10.0], {"cogs_pct": 0.25, "sga_pct": 0.0, "rd_pct": 0.0,
                                         "tax_rate": 0.0}, "one_time")
    assert rows[0]["cogs"] == pytest.approx(25.0)
    rows = forecast.fcff([100.0], [10.0], {"cogs_pct": 0.25, "cogs_per_patient": 0.5,
                                         "sga_pct": 0.0, "rd_pct": 0.0, "tax_rate": 0.0},
                        "one_time")
    assert rows[0]["cogs"] == pytest.approx(5.0)
