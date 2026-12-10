"""A ceiling sized on the approved business alone does not hold the indication layers
(forecast.CEILING_SCOPES, 2026-12-10). Jemperli's ceiling is endometrial cancer and nothing
else, and taking its layers out of it valued every expansion at nothing."""
import copy

import pytest

import forecast


def _marketed(scope=None, ceiling=1000.0):
    scalars = {"therapy_mode": "marketed", "base_revenue": 900.0, "revenue_growth_pct": 0.2,
               "growth_fade_years": 3, "revenue_ceiling_musd": ceiling,
               "list_price_per_patient": 0.1, "gross_to_net_pct": 0.0,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
               "wacc": 0.08, "forecast_start_year": 2026, "forecast_years": 10, "pos": 1.0}
    if scope:
        scalars["revenue_ceiling_scope"] = scope
    return scalars


def test_the_default_scope_is_the_franchise_and_must_be_one_of_two():
    assert forecast.CEILING_SCOPES == ("franchise", "approved")


def test_a_scope_outside_the_two_is_refused(monkeypatch):
    calls = {}
    monkeypatch.setattr(forecast, "_indication_layers",
                        lambda inputs, years, scalars, price: ({"x": [50.0] * len(years)}, []))
    with pytest.raises(forecast.ForecastError, match="revenue_ceiling_scope"):
        forecast.build({"scalars": _marketed("everything")})


@pytest.mark.parametrize("scope, peak", [(None, 1000.0), ("franchise", 1000.0), ("approved", 1050.0)])
def test_layers_sit_inside_a_franchise_ceiling_and_on_top_of_an_approved_one(monkeypatch, scope, peak):
    monkeypatch.setattr(forecast, "_indication_layers",
                        lambda inputs, years, scalars, price: ({"x": [50.0] * len(years)}, []))
    out = forecast.build({"scalars": _marketed(scope)})
    assert max(out["revenue"]) == pytest.approx(peak)


def test_a_franchise_member_carries_its_own_unapproved_indications(monkeypatch):
    monkeypatch.setattr(forecast, "_indication_layers",
                        lambda inputs, years, scalars, price: ({"x": [40.0] * len(years)}, ["layer"]))
    scalars = {"therapy_mode": "franchise", "franchise_revenue": 1000.0, "franchise_growth_pct": 0.0,
               "share_now": 0.5, "share_plateau": 0.5, "share_ramp_pct": 0.2, "pos": 1.0,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2, "wacc": 0.08,
               "forecast_start_year": 2026, "forecast_years": 5}
    out = forecast.build({"scalars": scalars})
    assert out["revenue"][0] == pytest.approx(540.0)


def test_a_franchise_ceiling_gives_way_to_a_layer_only_as_the_layer_grows(monkeypatch):
    """Jaypirca: a first-line layer peaking a decade out took its whole peak off the
    ceiling from year one, cutting the relapsed line for revenue that did not exist yet."""
    ramp = [0.0, 0.0, 100.0, 200.0, 300.0, 300.0, 300.0, 300.0, 300.0, 300.0]
    monkeypatch.setattr(forecast, "_indication_layers",
                        lambda inputs, years, scalars, price: ({"x": ramp[:len(years)]}, []))
    out = forecast.build({"scalars": _marketed("franchise")})
    assert out["revenue"][0] == pytest.approx(1000.0)          # base at the full ceiling
    assert max(out["revenue"]) == pytest.approx(1000.0)        # never past it together
    assert out["revenue"][-1] == pytest.approx(1000.0)
