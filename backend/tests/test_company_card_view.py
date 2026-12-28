"""The company card's payload (frontend/company_card_view.py), on small reads made here in
the shapes the API answers with."""

from __future__ import annotations

import pathlib
import sys

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import company_card_view as CV  # noqa: E402

SOTP = {"equity_per_share": 50.0, "equity": 5000.0, "net_cash_per_share": -10.0,
        "marketed": {"per_share": 40.0, "rnpv": 4000.0},
        "pipeline": {"per_share": 25.0, "rnpv": 2500.0}, "research": {"value": 300.0}}
VERDICT = {"sotp": SOTP, "modelled": [
    {"counted": True, "name": "orencia", "asset_id": 1, "mode": "marketed", "rnpv_share": 1000.0,
     "peak_revenue": 4200, "peak_year": 2027, "loe_year": 2028},
    {"counted": True, "name": "milvexian", "asset_id": 2, "mode": "pipeline", "pos": .4,
     "rnpv_share": 2500.0, "peak_revenue": 5000, "peak_year": 2034, "loe_year": 2040,
     "phase": "Phase 3"},
    {"counted": False, "name": "left out", "asset_id": 3, "rnpv_share": 9e9}]}
FORECAST = {"lines": [
    {"counted": True, "asset_id": 1, "mode": "marketed", "years": [2027, 2028], "revenue_share": [4000, 3900]},
    {"counted": True, "asset_id": 2, "mode": "pipeline", "pos": .4, "years": [2027, 2028],
     "revenue_share": [0, 1000]}], "streams": [{"years": [2027], "revenue": [100]}]}


def _year(value, year, end=None, kind="FY"):
    return {"metric": "Revenues", "fiscal_year": year, "value": value, "period_type": kind,
            "period_end": end or f"{year}-12-31"}


def made(ticker="BMY", **got):
    """A whole card, with any read replaced or taken away."""
    focal = {
        "today": "2026-12-28",
        "companies": {ticker: {"model": {"value_today": 50.0}, "score": {"score": 39, "rank": 15, "ranked_of": 18},
                               "street": {"low": 40.0, "high": 80.0}, "loe": {"share_5y": .67},
                               "ira": {"selected": [{"brand": "ELIQUIS", "ipay": 2026}]}}},
        "focal": {"fair_value": {"rating": {"forward_low": 45.0, "forward_high": 62.0},
                                 "lenses": [{"key": "range", "low": 40.0, "mid": 50.0, "high": 60.0},
                                            {"key": "sotp_launch_record", "low": 1, "high": 2}]},
                  "pillars": {"Growth": {"score": 12, "median": 50}, "Profit": {"score": None}},
                  "positives": [{"text": "26.7% free cash flow margin", "source": "10-K"}],
                  "events": [{"date": "2027-03-11", "short": "Reblozyl", "regulatory": True, "id": 7},
                             {"date": "2027-06-30", "short": "Lupus", "short_basis": "condition",
                              "conditions": ["Lupus"], "phase": "p3", "id": 8}]}}
    reads = {"verdict": VERDICT, "forecast": FORECAST, "revenue": {"rows": [
        {"asset_id": 1, "fiscal_year": 2025, "value": 3.7e9, "unit": "USD"},
        {"asset_id": 1, "fiscal_year": 2024, "value": 3.6e9, "unit": "USD"}]},
        "financials": {"rows": [_year(48e9, 2025), _year(36e9, 2026, "2026-09-30", "YTD"),
                                _year(35e9, 2025, "2025-09-30", "YTD")]},
        "runway": {}, "at_risk": {"buckets": [{"year": 2028, "covered": [
            {"brand_name": "Eliquis", "loe": "2028-04-01", "revenue": 14.4e9}]}]}, **got}
    return CV.card(ticker, focal, reads)


def test_the_bridge_adds_up_to_the_value_a_share():
    x = made()
    assert x["worth"] == 50.0
    assert sum(v for _, v in x["bridge"]) == pytest.approx(x["worth"])
    assert dict(x["bridge"])["Net debt"] == -10.0


def test_drugs_run_largest_first_and_an_uncounted_line_is_out():
    x = made()
    assert [(d["n"], d["v"]) for d in x["drugs"]] == [("Milvexian", 25.0), ("Orencia", 10.0)]
    assert x["drugs"][1]["sales"] == [2025, 3700.0] and x["counted"] == 2


def test_pipeline_sales_are_shown_at_their_odds():
    by = {row[0]: row[1:] for row in made()["ahead"]}
    assert by[2027] == [4000.0, 0.0, 100.0]
    assert by[2028] == [3900.0, 400.0, 0.0]


def test_the_latest_twelve_months_are_the_year_less_its_part_plus_this_years():
    assert made()["latest"] == {"to": "Sep", "year": 2026, "v": 49000.0}
    rows = {"rows": [_year(48e9, 2025), _year(36e9, 2026, "2026-09-30", "YTD")]}
    assert made(financials=rows)["latest"] is None      # no comparative on file, none made up


def test_a_foreign_filers_sales_are_turned_into_dollars():
    verdict = {**VERDICT, "sotp": {**SOTP, "fx": {"rate": 1.25, "currency": "EUR"}}}
    x = made(verdict=verdict)
    assert x["converted"] == "EUR" and dict(x["filed"])[2025] == 60000.0
    assert x["worth"] == 50.0 and made()["converted"] is None


def test_a_company_with_no_value_shows_its_trials_and_no_value():
    x = made(verdict={}, forecast=None, trials=[
        {"asset_name": "KYV-101", "phase": "Phase 2", "conditions": ["Stiff person syndrome"],
         "primary_completion_date": "2026-12-01", "overall_status": "ACTIVE"}])
    assert x["worth"] is None and x["bridge"] == [] and x["drugs"] == []
    assert x["trials"] == [["KYV-101", "Ph 2", "Stiff person syndrome", "2026-12", "ACTIVE"]]


def test_a_clinical_company_shows_its_runway_in_place_of_cliffs():
    run = {"runway_months": 25, "stage": "clinical", "cash": 960e6, "burn_annual": -463e6,
           "cash_as_of": "2026-09-30"}
    x = made(runway=run)
    assert x["cliffs"] == [] and x["cash"] == {"v": 960.0, "asOf": "2026-09-30", "months": 25, "burn": 463.0}
    assert made()["cliffs"] == [[2028, [["Eliquis", 14400.0]]]]


def test_events_lenses_and_medicare_are_worded_for_a_reader():
    x = made()
    assert x["events"] == [["2027-03-11", "Reblozyl", "FDA", 7], ["2027-06-30", "Lupus study", "Ph 3", 8]]
    assert [row[1] for row in x["lenses"]] == ["52-week share price"]
    assert x["medicare"] == [["Eliquis", 2026]]
