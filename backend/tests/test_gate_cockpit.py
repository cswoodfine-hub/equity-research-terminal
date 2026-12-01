"""The gate cockpit (gate_cockpit.py): the breakeven odds, what the price needs, and the
levers the tornado moves.

What can go wrong: a breakeven that disagrees with the gate odds it is the same number as,
a lever applied to a model that does not read it, a launch moved without its patient
curve, or a setting that asks the engine for nonsense.
"""

import pytest

import gate_cockpit as C
import gate_odds


def test_the_breakeven_is_the_odds_the_price_pays_for():
    price, fair, now, success, failure = 16.41, 14.03, 3.49, 4.0, 0.0
    got = gate_odds.invert(price, fair, now, success, failure)
    rest = fair - now
    assert C.breakeven(price, rest, failure, success) == pytest.approx(got["p_mkt"])
    # moving the legs by a ratio moves the breakeven as the identity says
    assert C.breakeven(price, rest, failure, success, 2.0) == pytest.approx(
        (price - rest) / (success * 2.0))
    assert C.breakeven(price, rest, failure, success, 0) is None
    assert C.breakeven(None, rest, failure, success) is None


def test_outside_the_legs_the_price_needs_a_payoff_not_odds():
    above = C._needs(16.41, 10.54, 0.0, 4.0)
    assert above["kind"] == "above success"
    assert above["multiple"] == pytest.approx((16.41 - 10.54) / 4.0)
    below = C._needs(9.0, 10.0, 0.5, 4.0)
    assert below == {"kind": "below failure", "gap": pytest.approx(-1.5)}
    assert C._needs(12.0, 10.0, 0.5, 4.0) == {"kind": "odds"}


def _inputs():
    return {"scalars": {"forecast_start_year": 2028, "net_price_per_patient": 100.0,
                        "peak_revenue_musd": 500.0, "wacc": 0.1},
            "indications": [{"name": "x", "scalars": {"penetration_peak_pct": 0.2},
                             "series": {"new_patients": {2028: 10.0, 2029: 20.0}}}],
            "is_marketed": False}


def test_each_lever_moves_only_a_model_that_reads_it_and_says_so_otherwise():
    inputs = _inputs()
    out, skipped = C.vary(inputs, "launch", {"peak": 1.2, "price": 1.2})
    assert out["scalars"]["peak_revenue_musd"] == pytest.approx(600.0)
    assert "price" in skipped and out["scalars"]["net_price_per_patient"] == 100.0
    out, skipped = C.vary(inputs, "chronic", {"peak": 0.5, "price": 0.8})
    assert out["indications"][0]["series"]["new_patients"] == {2028: 5.0, 2029: 10.0}
    assert out["indications"][0]["scalars"]["penetration_peak_pct"] == pytest.approx(0.1)
    assert out["scalars"]["net_price_per_patient"] == pytest.approx(80.0)
    assert not skipped
    _, skipped = C.vary(inputs, "marketed", {"peak": 1.2})
    assert "peak" in skipped
    # the caller's inputs are never changed
    assert inputs["scalars"]["peak_revenue_musd"] == 500.0


def test_a_later_launch_moves_the_patient_curve_with_it_and_a_launched_product_cannot():
    out, skipped = C.vary(_inputs(), "chronic", {"launch": 2})
    assert out["scalars"]["forecast_start_year"] == 2030
    assert out["indications"][0]["series"]["new_patients"] == {2030: 10.0, 2031: 20.0}
    _, skipped = C.vary(dict(_inputs(), is_marketed=True), "chronic", {"launch": 1})
    assert skipped["launch"] == "the product is already on sale"


def test_a_setting_outside_its_bounds_is_refused():
    with pytest.raises(C.CockpitError):
        C._settings({"peak": 50}, 2028, 0.1)
    with pytest.raises(C.CockpitError):
        C._settings({"launch": 2040}, 2028, 0.1)
    with pytest.raises(C.CockpitError):
        C._settings({"wacc": 0.9}, 2028, 0.1)
    assert C._settings({"launch": 2029, "peak": 1.1}, 2028, 0.1) == {
        "launch": 1, "peak": 1.1, "wacc": 0.1}


def test_a_patient_built_model_is_not_said_to_move_peak_sales():
    assert C.label("peak", "chronic") == "Peak share of patients"
    assert C.label("peak", "launch") == "Peak sales"
    assert C.label("wacc", "chronic") == "Discount rate"


def test_the_cockpit_saves_nothing():
    import inspect
    source = inspect.getsource(C)
    for word in ("INSERT", "UPDATE ", "DELETE", "commit(", ".write("):
        assert word not in source
