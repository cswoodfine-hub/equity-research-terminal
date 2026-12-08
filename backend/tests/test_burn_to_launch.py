"""The cash a clinical-stage company spends before its first launch, and the cost of
raising what its net cash does not cover (forecast_view._burn_to_launch).

A pipeline product's cash flows start in its launch year, so until 2026-12-07 the spend
getting there was charged nowhere: Vaxcyte, burning $962mm a year for three years before
its first launch, was valued as if it reached market for free."""

import math

import pytest

import forecast_view as V
import runway


def _part(first_sale):
    return {"dcf_years": [2027, 2028, 2029, 2030],
            "pnl_share": [{"revenue": 0.0 if y < first_sale else 100.0}
                          for y in (2027, 2028, 2029, 2030)]}


@pytest.fixture
def clinical(monkeypatch):
    monkeypatch.setattr(runway, "stage", lambda conn, cid: runway.CLINICAL)
    monkeypatch.setattr(runway, "trailing_burn",
                        lambda conn, cid: {"burn": -100e6, "basis": "trailing twelve months"})


def test_the_spend_runs_from_the_balance_sheet_to_the_first_sale(clinical):
    balance = {"net_cash": 500.0, "as_of": "2026-01-01", "currency": "USD"}
    got = V._burn_to_launch(None, 1, [], [_part(2029), _part(2030)], balance, 0.10,
                            "2026-01-01")
    years = (V._signed_years("2026-01-01", "2029-01-01"))
    g = math.log(1.1)
    assert got["launch_year"] == 2029
    assert got["value"] == pytest.approx(100.0 * (1 - math.exp(-g * years)) / g)
    assert got["cash_needed"] == pytest.approx(100.0 * years)
    # $300mm to launch against $500mm of cash: nothing to raise.
    assert got["shortfall"] == 0.0 and got["issue_cost"] == 0.0


def test_a_shortfall_is_raised_at_the_issue_cost_when_the_cash_runs_out(clinical):
    balance = {"net_cash": 100.0, "as_of": "2026-01-01", "currency": "USD"}
    got = V._burn_to_launch(None, 1, [], [_part(2030)], balance, 0.10, "2026-01-01")
    short = got["cash_needed"] - 100.0
    assert got["shortfall"] == pytest.approx(short)
    c = V.ISSUE_COST
    # Cash runs out one year in, so the cost is discounted one year.
    assert got["issue_cost"] == pytest.approx(short * c / (1 - c) / 1.1)


def test_only_a_clinical_dollar_filer_with_a_launch_to_spend_towards(clinical, monkeypatch):
    balance = {"net_cash": 500.0, "as_of": "2026-01-01", "currency": "USD"}
    assert V._burn_to_launch(None, 1, [{"x": 1}], [_part(2029)], balance, 0.1,
                             "2026-01-01")["value"] == 0.0
    assert V._burn_to_launch(None, 1, [], [], balance, 0.1, "2026-01-01")["reason"] == (
        "no modelled launch to spend towards")
    assert V._burn_to_launch(None, 1, [], [_part(2029)], {**balance, "currency": "EUR"},
                             0.1, "2026-01-01")["value"] == 0.0
    monkeypatch.setattr(runway, "trailing_burn", lambda conn, cid: {"burn": 5e6})
    assert V._burn_to_launch(None, 1, [], [_part(2029)], balance, 0.1,
                             "2026-01-01")["value"] == 0.0
    monkeypatch.setattr(runway, "stage", lambda conn, cid: runway.COMMERCIAL)
    assert V._burn_to_launch(None, 1, [], [_part(2029)], balance, 0.1,
                             "2026-01-01")["reason"] == "the filings show product sales"


def test_every_trial_on_the_book_takes_the_spend_off_too():
    """The Sanofi lesson: the break-points and lenses rebuild equity from the parts, so a
    step the company sum takes off has to be carried there or every trial moves by it."""
    import breakpoints
    import db
    book = breakpoints.Book(str(db.DB_PATH), "PCVX")
    if not book.ok or not book.sotp.get("burn_to_launch"):
        pytest.skip("the book on this machine holds no Vaxcyte sum with a spend to launch")
    unchanged = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert unchanged == pytest.approx(book.equity, abs=1e-6)
