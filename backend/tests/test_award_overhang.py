"""The share awards a loss-maker's own count leaves out are counted (roadmap R10b; audit
W1-15, W5-14). In a loss every option and unit is anti-dilutive, so the filer's diluted
count is its basic count; Praxis left 1.87mm options at $103.06 and 0.66mm units outside
its 29.18mm."""
import pytest

from test_forecast import _sotp_db


def _instant(end, val):
    return {"end": end, "val": val, "form": "10-Q", "filed": "2026-11-05"}


def test_award_counts_are_read_with_their_own_units():
    import companyfacts
    stem = "ShareBasedCompensationArrangementByShareBasedPaymentAward"
    payload = {"facts": {"us-gaap": {
        f"{stem}OptionsOutstandingNumber": {"units": {"shares": [
            _instant("2026-09-30", 1873889)]}},
        f"{stem}OptionsOutstandingWeightedAverageExercisePrice": {"units": {"USD/shares": [
            _instant("2026-09-30", 103.06)]}},
        f"{stem}EquityInstrumentsOtherThanOptionsNonvestedNumber": {"units": {"shares": [
            _instant("2026-09-30", 664323)]}},
    }}}
    rows = {r["metric"]: r for r in
            companyfacts.financial_rows(companyfacts.parse_statements(payload))}
    assert (rows["OptionsOutstanding"]["value"], rows["OptionsOutstanding"]["unit"],
            rows["OptionsOutstanding"]["period_type"],
            rows["OptionsOutstanding"]["period_end"]) == (1873889, "shares", "instant",
                                                          "2026-09-30")
    assert (rows["OptionsExercisePrice"]["value"],
            rows["OptionsExercisePrice"]["unit"]) == (103.06, "USD/shares")
    assert rows["UnvestedShareUnits"]["value"] == 664323


def test_the_treasury_method_in_closed_form():
    import forecast_view as V
    assert V.value_per_share(1000.0, 100e6) == pytest.approx(10.0)
    assert V.value_per_share(1000.0, 100e6, {"units": 25e6}) == pytest.approx(8.0)
    # In the money: exercised, the proceeds joining the equity.
    got = V.value_per_share(1000.0, 100e6, {"units": 0.0, "options": 20e6, "strike": 4.0})
    assert got == pytest.approx((1000e6 + 20e6 * 4.0) / 120e6)
    # Out of the money: left unexercised.
    assert V.value_per_share(1000.0, 100e6, {"options": 20e6, "strike": 12.0}) == \
        pytest.approx(10.0)
    assert V.value_per_share(None, 100e6) is None


def _loss_maker(tmp_path, income=-50e6, options=10e6, strike=5.0, units=2e6,
                awards_on="2026-06-30"):
    """The test book's company, valued on a quarter's diluted count in a loss quarter,
    with awards filed beside it."""
    import db
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    rows = [("WeightedAverageDilutedShares", "Q", "2026-06-30", 100e6, "shares"),
            ("NetIncomeLoss", "Q", "2026-06-30", income, "USD"),
            ("OptionsOutstanding", "instant", awards_on, options, "shares"),
            ("OptionsExercisePrice", "instant", awards_on, strike, "USD/shares"),
            ("UnvestedShareUnits", "instant", awards_on, units, "shares")]
    for metric, kind, end, value, unit in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, ?, ?, ?, ?, ?)",
                     (metric, kind, int(end[:4]), end, value, unit))
    conn.commit()
    conn.close()
    return path


def test_a_loss_makers_awards_are_counted(tmp_path):
    import forecast_view as V
    s = V.company_verdict(_loss_maker(tmp_path), "TST")["sotp"]
    awards = s["award_overhang"]
    assert (awards["options"], awards["strike"], awards["units"]) == (10e6, 5.0, 2e6)
    assert awards["exercised"]
    assert s["diluted_shares_filed"] == pytest.approx(100e6)
    expected = (s["equity"] * 1e6 + 10e6 * 5.0) / (100e6 + 2e6 + 10e6)
    assert s["equity_per_share"] == pytest.approx(expected)
    # The divisor every figure a share is read against puts the headline there.
    assert s["diluted_shares"] == pytest.approx(s["equity"] * 1e6 / expected)
    assert s["net_cash_per_share"] == pytest.approx(s["net_cash"] * 1e6 / s["diluted_shares"])


def test_awards_are_counted_in_the_shares_the_price_is_for(tmp_path):
    """Structure files for ordinary shares and trades as a share worth three of them. Its
    value a listed share is three times its value an ordinary share, options counted."""
    import db
    import forecast_view as V
    path = _loss_maker(tmp_path)
    ordinary = V.company_verdict(path, "TST")["sotp"]
    conn = db.get_connection(path)
    conn.execute("INSERT INTO adr_ratios (ticker, ordinary_per_adr) VALUES ('TST', 3.0)")
    conn.commit()
    conn.close()
    listed = V.company_verdict(path, "TST")["sotp"]
    awards = listed["award_overhang"]
    assert awards["options"] == pytest.approx(10e6 / 3)
    assert awards["strike"] == pytest.approx(15.0)
    assert awards["units"] == pytest.approx(2e6 / 3)
    assert awards["exercised"]
    assert listed["equity"] == pytest.approx(ordinary["equity"])
    assert listed["equity_per_share"] == pytest.approx(3 * ordinary["equity_per_share"])


def test_a_profitable_count_holds_its_awards_already(tmp_path):
    import forecast_view as V
    s = V.company_verdict(_loss_maker(tmp_path, income=50e6), "TST")["sotp"]
    assert s["award_overhang"] is None
    assert s["diluted_shares"] == s["diluted_shares_filed"] == pytest.approx(100e6)


def test_options_out_of_the_money_stay_out(tmp_path):
    import forecast_view as V
    s = V.company_verdict(_loss_maker(tmp_path, strike=1e6), "TST")["sotp"]
    assert s["award_overhang"]["exercised"] is False
    assert s["equity_per_share"] == pytest.approx(s["equity"] * 1e6 / (100e6 + 2e6))


def test_stale_awards_are_not_read(tmp_path):
    import forecast_view as V
    s = V.company_verdict(_loss_maker(tmp_path, awards_on="2025-03-31"), "TST")["sotp"]
    assert s["award_overhang"] is None


def test_the_break_points_book_counts_them_the_same_way(tmp_path):
    import breakpoints as B
    import forecast_view as V
    path = _loss_maker(tmp_path)
    s = V.company_verdict(path, "TST")["sotp"]
    book = B.Book(path, "TST")
    assert book.ok
    assert book.price_gap(book.book, book.parts) == pytest.approx(
        s["equity_per_share"] - 20.0, abs=1e-6)
