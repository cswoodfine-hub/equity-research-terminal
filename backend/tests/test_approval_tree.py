"""The approval tree in the value (roadmap R7 of the 2026-12-18 audit, W2-06, W7-11).

An unlaunched drug's NPV is the expectation over approval on the first cycle, at the
launch the forecast gives, and after a complete response letter, later; and over its
next readout slipping a year. The eventual probability is unchanged. The audit's tree
(W2_decision_tree.py) is the specification; the parameters were chosen with the analyst
on 2026-12-24 (approval_tree.py, data/readout_slips.csv)."""
import copy
import math

import pytest

import approval_tree as T
import assumptions
import db
import dev_costs
import forecast

RAMP = [(0.0, 0.056), (0.25, 0.347), (0.5, 0.611), (0.75, 0.848), (1.0, 1.0)]


def _inputs(**over):
    scalars = {"therapy_mode": "launch", "peak_revenue_musd": 2000.0,
               "forecast_start_year": 2028, "forecast_years": 14, "years_to_peak": 4,
               "cogs_pct": 0.2, "sga_pct": 0.2, "tax_rate": 0.2, "wacc": 0.08,
               "terminal_growth_pct": 0.0, "pos": 0.867, "loe_year": 2038}
    scalars.update(over.pop("scalars", {}))
    out = {"scalars": scalars, "indications": [], "loe": None, "actuals": [],
           "launch_ramp": {"curve": RAMP, "products": 41, "years_to_peak": 9},
           "is_marketed": False, "phase": "Phase 3", "therapeutic_area": "Neuroscience",
           "pos_by_area": assumptions.pos_by_area(),
           "loe_defaults": assumptions.loe_defaults(),
           "erosion_defaults": assumptions.erosion_defaults(), "valuation_year": 2025,
           "development": dev_costs.inputs_for("Neuroscience", "Phase 3"), "usd_per_unit": 1.0}
    out.update(over)
    return out


def _first_cycle_only(inputs):
    return forecast._build_one(copy.deepcopy(inputs))


def test_the_tree_keeps_the_eventual_odds_and_moves_only_the_timing():
    got = forecast.build(_inputs())
    base = _first_cycle_only(_inputs())
    tree = got["approval_tree"]
    s = T.FIRST_CYCLE_SHARE
    assert got["pos"] == base["pos"] == 0.867
    assert tree["first_cycle_share"] == pytest.approx(193 / 238)
    assert got["npv_first_cycle"] == pytest.approx(base["npv"])
    # A letter's approvals come 1.28 years later: between the builds one and two years on.
    one = forecast._build_one(forecast._shifted(_inputs(), 1))["npv"]
    two = forecast._build_one(forecast._shifted(_inputs(), 2))["npv"]
    after = one * 0.72 + two * 0.28
    assert tree["npv_after_crl"] == pytest.approx(after)
    assert got["npv"] == pytest.approx(s * base["npv"] + (1 - s) * after)
    assert got["npv"] < base["npv"]
    # The rNPV is the expectation less the development and the letter's extra cycle.
    assert got["rnpv"] == pytest.approx(got["npv"] * 0.867 - got["development"]["pv"])
    assert got["development"]["pv"] == pytest.approx(
        base["development"]["pv"] + tree["extra_cycle_pv"])
    assert tree["extra_cycle_pv"] > 0
    # The revenue shown is the seeded path; the cash flows carry the expectation.
    assert got["revenue"] == base["revenue"]
    assert sum(r["revenue"] for r in got["pnl"]) < sum(r["revenue"] for r in base["pnl"])


def test_the_weights_cover_every_path_once():
    w = forecast.approval_weights(0.8, 1.28, 0.1)
    assert sum(w.values()) == pytest.approx(1.0)
    assert w[0] == pytest.approx(0.9 * 0.8)
    assert w[1] == pytest.approx(0.9 * 0.2 * 0.72 + 0.1 * 0.8)
    assert w[2] == pytest.approx(0.9 * 0.2 * 0.28 + 0.1 * 0.2 * 0.72)
    assert w[3] == pytest.approx(0.1 * 0.2 * 0.28)
    assert forecast.approval_weights(1.0, 1.28, 0.0) == {0: 1.0}


def test_a_delay_inside_the_tree_never_reaches_the_same_calendar_uptake_sooner():
    """W7-11: a ramp midpoint written as a calendar year moves with the launch in every
    branch, so a later path is never worth more than the first cycle's."""
    ind = {"name": "x", "scalars": {"prevalence": 100000, "incidence": 0, "eligible_pct": 0.5,
                                     "penetration_peak_pct": 0.2, "ramp_midpoint_year": 2031,
                                     "ramp_steepness": 1.0}}
    inputs = _inputs(scalars={"therapy_mode": "chronic", "net_price_per_patient": 0.05,
                              "discontinuation_pct": 0.2, "loe_year": None},
                     indications=[ind],
                     loe_defaults={"small molecule": {"years_from_launch": 14},
                                   "unknown": {"years_from_launch": 14}},
                     modality="small molecule")
    shifted = forecast._shifted(inputs, 2)
    assert shifted["indications"][0]["scalars"]["ramp_midpoint_year"] == 2033
    assert inputs["indications"][0]["scalars"]["ramp_midpoint_year"] == 2031
    got = forecast.build(inputs)
    assert got["approval_tree"]["npv_after_crl"] <= got["npv_first_cycle"] + 1e-9
    assert got["npv"] <= got["npv_first_cycle"] + 1e-9


def test_a_readout_slips_a_year_with_the_measured_chance():
    rates = assumptions.readout_slips()
    assert rates["Phase 3"] == pytest.approx(0.0672) and rates["Phase 2"] == pytest.approx(0.0786)
    # Before its Phase 3 reads out: the area's Phase 3 rate to approval (0.531 x 0.867).
    before = {"pos": 0.46}
    inputs = _inputs(scalars=before, readout_due="2027-12-31", as_of="2026-12-31",
                     slip_rates=rates)
    chance, years = forecast.readout_slip(inputs)
    assert years == pytest.approx(365 / 365.25)
    assert chance == pytest.approx(1 - math.exp(-0.0672 * years))
    got = forecast.build(inputs)
    assert got["approval_tree"]["slip_chance"] == pytest.approx(chance)
    without = forecast.build(_inputs(scalars=before))
    assert got["npv"] < without["npv"]
    # A drug past its readout, or with no date, takes no slip.
    assert forecast.readout_slip(_inputs(readout_due=None, as_of="2026-12-31",
                                         slip_rates=rates))[0] == 0.0
    # Nor does a drug with only the review left (at the NDA rate): its launch waits on
    # the decision, not on a study still running elsewhere.
    filed = forecast.build(_inputs(readout_due="2027-12-31", as_of="2026-12-31",
                                   slip_rates=rates))
    assert filed["development"]["stages"][0]["stage"] == "the review"
    assert filed["approval_tree"]["slip_chance"] == 0.0


def test_a_decision_on_another_use_is_not_what_the_launch_waits_on(tmp_path):
    """Regeneron's odronextamab: the FDA decides on relapsed lymphoma in February 2027, and
    the forecast is first-line lymphoma from 2030, which waits on a readout in 2028."""
    path = str(tmp_path / "t.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.executescript("""
        INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA');
        INSERT INTO assets (id, owner_company_id, generic_name, is_marketed) VALUES (10, 1, 'odronextamab', 0);
        INSERT INTO catalysts (company_id, asset_id, catalyst_type, expected_date, title, status)
            VALUES (1, 10, 'data readout', '2028-02-29', 'Phase 3, odronextamab', 'pending');""")
    due = lambda first: assumptions._readout_due(conn, 10, "2026-12-30", first)  # noqa: E731
    assert due(2030) == due(2027) == "2028-02-29"
    conn.execute("INSERT INTO catalysts (company_id, asset_id, catalyst_type, expected_date, title, status)"
                 " VALUES (1, 10, 'PDUFA', '2027-02-28', 'Odronextamab PDUFA, relapsed lymphoma', 'pending')")
    assert due(2030) == "2028-02-29"
    # Within two calendar years, or with no year to set it against, the launch waits on it.
    assert due(2029) is None and due(2027) is None and due(None) is None
    conn.close()


def test_no_tree_for_a_product_on_sale_an_approved_drug_or_a_branch_build():
    assert "approval_tree" not in forecast.build(_inputs(is_marketed=True))
    assert "approval_tree" not in forecast.build(_inputs(decided={"outcome": "met"}))
    assert "approval_tree" not in forecast.build(_inputs(_branch=True))
    assert "approval_tree" not in forecast.build(_inputs(scalars={"first_cycle_pct": 1.0}))
    # Odds of one on a drug not yet on sale: the approval has come (Zenddmya's accelerated
    # approval of 2026-12-22, before the calendar caught up).
    assert "approval_tree" not in forecast.build(_inputs(scalars={"pos": 1.0}))


def test_after_a_letter_the_launch_carries_the_delay_and_no_second_letter_is_priced():
    got = forecast.build(_inputs(decided={"outcome": "missed", "day": "2026-12-16"}))
    assert "approval_tree" not in got
    # A letter that asks for another study: the readout ahead can still slip.
    slipping = forecast.build(_inputs(scalars={"pos": 0.46}, decided={"outcome": "missed"},
                                      readout_due="2027-06-30", as_of="2026-12-31",
                                      slip_rates=assumptions.readout_slips()))
    tree = slipping["approval_tree"]
    assert tree["first_cycle_share"] == 1.0 and tree["extra_cycle_pv"] == 0.0
    assert tree["slip_chance"] > 0


def test_a_decision_gates_legs_average_back_to_the_rnpv_at_its_own_odds():
    """A filed drug's PDUFA: approval on the first cycle (odds one, the seeded launch)
    against a letter (the chance of approval after one, the delayed launch and the extra
    cycle), at the gate's own odds pos x s. Nil is no longer the failure leg (R7)."""
    inputs = _inputs(scalars={"forecast_start_year": 2027})
    got = forecast.build(inputs)
    pos, s = got["pos"], got["approval_tree"]["first_cycle_share"]
    failure = T.after_crl(pos, s)
    p_gate = (pos - failure) / (1.0 - failure)
    assert p_gate == pytest.approx(pos * s)
    up = forecast.leg_value(got, 1.0, decision=True, letter=False)
    down = forecast.leg_value(got, failure, decision=True, letter=True)
    assert p_gate * up + (1 - p_gate) * down == pytest.approx(got["rnpv"], rel=1e-9)
    assert up > got["rnpv"] > down > 0
    # A readout gate's legs still average back on the expected NPV.
    q_s, q_f, p = 0.95, 0.4, (0.867 - 0.4) / (0.95 - 0.4)
    assert (p * forecast.leg_value(got, q_s) + (1 - p) * forecast.leg_value(got, q_f)
            == pytest.approx(got["rnpv"], rel=1e-9))


# --- on the built book -----------------------------------------------------------

@pytest.fixture(scope="module")
def unlaunched():
    """Every unlaunched asset the book builds, with its build, read once."""
    import sqlite3
    import db
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        ids = [r[0] for r in conn.execute(
            "SELECT DISTINCT a.id FROM assets a JOIN assumptions s ON s.asset_id = a.id"
            " WHERE COALESCE(a.is_marketed, 0) = 0 AND s.scenario = 'base'")]
    except sqlite3.OperationalError:
        ids = []
    out = []
    try:
        for asset_id in ids:
            try:
                inputs = assumptions.load(conn, asset_id)
                out.append((asset_id, inputs, forecast.build(inputs)))
            except forecast.ForecastError:
                continue
    finally:
        conn.close()
    if not out:
        pytest.skip("no unlaunched asset builds in this book")
    return out


def test_on_the_book_no_path_through_the_tree_is_worth_more_than_the_first_cycle(unlaunched):
    """A later launch is never worth more (audit W7-11), and the tree's expectation sits
    at or below the first cycle's NPV for every unlaunched asset."""
    bad = [(a, round(b["npv"], 1), round(b["npv_first_cycle"], 1))
           for a, _i, b in unlaunched if b.get("approval_tree")
           and (b["npv"] > b["npv_first_cycle"] * (1 + 1e-9) + 1e-6
                or b["approval_tree"]["npv_after_crl"]
                > b["npv_first_cycle"] * (1 + 1e-9) + 1e-6)]
    assert not bad, bad[:20]
    assert sum(1 for _a, _i, b in unlaunched if b.get("approval_tree")) > 100


def test_on_the_book_a_decision_gates_legs_average_back_to_the_rnpv(unlaunched):
    """Every drug at the regulator's decision (the review is all its development has
    left): the first cycle against a letter averages back to the value it books."""
    checked = 0
    for asset_id, _inputs, built in unlaunched:
        tree = built.get("approval_tree")
        stages = [s["stage"] for s in (built.get("development") or {}).get("stages") or []]
        if (not tree or tree["first_cycle_share"] >= 1.0 or not built["pos"]
                or stages not in ([], ["the review"])):
            continue
        pos = built["pos"]
        failure = T.after_crl(pos, tree["first_cycle_share"])
        p_gate = pos * tree["first_cycle_share"]
        value = (p_gate * forecast.leg_value(built, 1.0, decision=True, letter=False)
                 + (1 - p_gate) * forecast.leg_value(built, failure, decision=True,
                                                     letter=True))
        if tree["slip_chance"] == 0.0:
            assert value == pytest.approx(built["rnpv"], rel=1e-7, abs=1e-6), asset_id
            checked += 1
    assert checked > 10
