"""Cash is discounted in the currency it is earned in (roadmap R9, audit W1-06).

A product's share of revenue sold in Europe or Japan is discounted at the dollar rate
carried across by interest parity, which is what turning its cash into dollars at forward
rates and discounting at the dollar rate gives. The share sold in the United States, and
every region no one currency describes, stays at the dollar rate, and so does every product
with no split on file, whatever its owner reports in.
"""

import os
from pathlib import Path

import pytest

import assumptions
import breakpoints as B
import currency_rates
import db
import forecast
from fetchers import rates_fred

US, DE, JP, DK = (rates_fred.TEN_YEAR[c] for c in ("USD", "EUR", "JPY", "DKK"))
MONTH = "2026-11-01"
# The OECD's November 2026 averages as FRED published them on 2026-12-24.
YIELDS = {US: 0.0497, DE: 0.032955, JP: 0.0264, DK: 0.03228}

BOOK_COPY = os.environ.get("ER_TOOL_BOOK_COPY", "")
LIVE_BOOK = Path(__file__).resolve().parents[1] / "er_tool.db"


def _rates(conn, rows):
    for series, as_of, value in rows:
        conn.execute("INSERT INTO market_rates (series, as_of, value, source)"
                     " VALUES (?, ?, ?, 'fred')", (series, as_of, value))
    conn.commit()
    rates_fred.clear_cache()


def _all_rates(conn, month=MONTH):
    _rates(conn, [("DGS10", "2026-12-22", 0.0502), ("BAMLC0A3CAEY", "2026-12-22", 0.058)]
           + [(series, month, value) for series, value in YIELDS.items()])


def test_the_converted_rate_is_the_forward_rate_conversion():
    """The audit's own regression test (W1-06): a cash flow in another currency valued at
    the converted rate equals the same cash flow turned into dollars at forward rates and
    discounted at the dollar rate. Forward rates follow interest parity."""
    rate, i_usd, i_eur = 0.07, 0.0497, 0.032955
    factor = (1 + i_eur) / (1 + i_usd)
    flows = [(t + 0.5, 100.0 * 0.97 ** t) for t in range(30)]
    converted = forecast.by_currency(rate, [{"share": 1.0, "factor": factor}])
    in_euros = sum(cf / (1 + converted) ** t for t, cf in flows)
    forwards = sum(cf * ((1 + i_usd) / (1 + i_eur)) ** t / (1 + rate) ** t for t, cf in flows)
    assert in_euros == pytest.approx(forwards, rel=1e-12)
    # The euro rate is the lower one, by the gap between the two ten-years, scaled.
    assert converted == pytest.approx((1 + rate) * factor - 1, rel=1e-12)
    assert converted < rate


def test_the_dollar_share_keeps_the_dollar_rate():
    """Only the share sold in another currency moves; nothing given, nothing moves."""
    factor = (1 + 0.032955) / (1 + 0.0497)
    assert forecast.by_currency(0.07, None) == 0.07
    assert forecast.by_currency(0.07, []) == 0.07
    assert forecast.by_currency(None, [{"share": 0.5, "factor": factor}]) is None
    assert forecast.by_currency(0.07, [{"share": 0.0, "factor": factor}]) == 0.07
    got = forecast.by_currency(0.07, [{"share": 0.24, "factor": factor}])
    assert got == pytest.approx(0.76 * 0.07 + 0.24 * (1.07 * factor - 1), rel=1e-12)


def test_europe_takes_the_euro_and_japan_the_yen_and_the_rest_stays_in_dollars(tmp_path):
    path = str(tmp_path / "legs.db")
    db.init(path)
    conn = db.get_connection(path)
    _all_rates(conn)
    regions = [{"region": "EU", "share": 0.20}, {"region": "JP", "share": 0.05},
               {"region": "ROW", "share": 0.20}, {"region": "CN", "share": 0.04},
               {"region": "INTL", "share": 0.0}]
    legs = {leg["currency"]: leg for leg in currency_rates.legs(conn, regions)}
    conn.close()
    assert set(legs) == {"EUR", "JPY"}
    assert legs["EUR"]["share"] == pytest.approx(0.20)
    assert legs["EUR"]["factor"] == pytest.approx((1 + 0.032955) / (1 + 0.0497))
    assert legs["JPY"]["factor"] == pytest.approx((1 + 0.0264) / (1 + 0.0497))
    assert legs["EUR"]["month"] == MONTH


def test_the_gap_is_read_on_one_month_and_not_at_all_without_both(tmp_path):
    """Monthly averages, a month or two behind: the euro's November against the dollar's
    November, never a newer month of one against an older one of the other."""
    path = str(tmp_path / "month.db")
    db.init(path)
    conn = db.get_connection(path)
    _rates(conn, [(DE, "2026-11-01", 0.033), (US, "2026-10-01", 0.0513),
                  (US, "2026-11-01", 0.0497), (DE, "2026-10-01", 0.0342),
                  (US, "2026-12-01", 0.0490)])
    got = currency_rates.parity(conn, "EUR")
    assert got["month"] == "2026-11-01"
    assert got["factor"] == pytest.approx(1.033 / 1.0497)
    # No yen yield stored: Japan stays in dollars rather than being given a guess.
    assert currency_rates.parity(conn, "JPY") is None
    assert currency_rates.legs(conn, [{"region": "JP", "share": 0.1}]) == []
    assert currency_rates.parity(conn, "USD")["factor"] == 1.0
    assert currency_rates.parity(conn, "XYZ") is None
    conn.close()


def _company(path, currency="USD", ticker="TST", close=100.0, split=True):
    """A company selling one product, 60% in the United States, 25% in Europe and 15%
    elsewhere, on CAPM legs rather than a stated rate."""
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, ?, 'Test', ?)", (ticker, currency))
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Testamab', 1), (2, 1, 'Unsplitumab', 1)")
    rows = [("therapy_mode", None, "marketed", "approved and selling"),
            ("base_revenue", 3000, None, "filed"),
            ("revenue_growth_pct", 0.05, None, "filed"),
            ("terminal_growth_pct", 0.0, None, "convention: faded to flat"),
            ("forecast_start_year", 2026, None, "the year after the last full year"),
            ("forecast_years", 10, None, "convention"), ("pos", 1.0, None, "selling"),
            ("cogs_pct", 0.2, None, "filed"), ("sga_pct", 0.2, None, "filed"),
            ("tax_rate", 0.15, None, "filed"),
            ("risk_free", 0.0466, None, "FRED DGS10, 2026-08-01"),
            ("erp", 0.0414, None, "Damodaran implied US equity risk premium, 2026-09-01"),
            ("beta", 0.6, None, "measured"),
            ("cost_of_debt", 0.054, None, "FRED BAMLC0A3CAEY, 2026-08-01"),
            ("debt_weight", 0.1, None, "filed")]
    for asset_id in (1, 2):
        assumptions.save(conn, asset_id, [{"key": k, "value": v, "text_value": t,
                                           "source": s} for k, v, t, s in rows])
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit,"
                 " is_curated) VALUES (1, 2025, 'FY', 3000e6, ?, 0)", (currency,))
    if split:
        for member, region, value in (("US", "US", 1800e6), ("Europe", "EU", 750e6),
                                      ("RestOfWorld", "ROW", 450e6)):
            conn.execute("INSERT INTO asset_revenue_regions (asset_id, fiscal_year, member,"
                         " region, value, unit, source) VALUES (1, 2025, ?, ?, ?, ?,"
                         " 'sec_fsds')", (member, region, value, currency))
    for metric, value in (("Revenues", 6000e6), ("WeightedAverageDilutedShares", 100e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'FY', 2025, '2025-12-31', ?,"
                     " ?)", (metric, value, currency))
    for metric, value in (("CashAndEquivalents", 1000e6), ("TotalDebt", 3000e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'instant', 2025, '2025-12-31',"
                     " ?, ?)", (metric, value, currency))
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                 " VALUES (1, '2025-12-31', ?, '1d', 't')", (close,))
    conn.commit()
    return conn


def test_a_product_is_discounted_by_where_it_sells(tmp_path):
    path = str(tmp_path / "sold.db")
    conn = _company(path)
    _all_rates(conn)
    split = assumptions.load(conn, 1)["scalars"]
    unsplit = assumptions.load(conn, 2)["scalars"]
    conn.close()
    legs = split["currency_legs"]
    assert [(leg["currency"], round(leg["share"], 6)) for leg in legs] == [("EUR", 0.25)]
    dollar = 0.9 * (0.0502 + 0.6 * 0.0414) + 0.1 * 0.058 * 0.85
    factor = (1 + 0.032955) / (1 + 0.0497)
    rate, basis = forecast.wacc(split)
    assert rate == pytest.approx(dollar + 0.25 * (1 + dollar) * (factor - 1), rel=1e-12)
    assert "25% of revenue sold in euros at the forward rate (German ten-year 3.30% " \
           "against the US 4.97%, 2026-11)" in basis
    # The product with no split is all dollars: the euro series never reaches it.
    assert "currency_legs" not in unsplit
    assert forecast.wacc(unsplit) == (pytest.approx(dollar, rel=1e-12),
                                      forecast.wacc(unsplit)[1])
    assert "sold in" not in forecast.wacc(unsplit)[1]


def test_the_rate_follows_the_sale_not_the_report(tmp_path):
    """A krone filer's European sales take the euro's rate, and its own ten-year reaches
    nothing; a dollar filer with the same split reads exactly the same. Novo, Roche and
    GSK earn most of what the book models in dollars."""
    rates = {}
    for currency in ("DKK", "USD"):
        path = str(tmp_path / f"{currency}.db")
        conn = _company(path, currency=currency, ticker=f"T{currency}")
        _all_rates(conn)
        rates[currency] = forecast.wacc(assumptions.load(conn, 1)["scalars"])[0]
        legs = assumptions.load(conn, 1)["scalars"]["currency_legs"]
        conn.close()
        assert [leg["currency"] for leg in legs] == ["EUR"]
        assert all(leg["series"] != DK for leg in legs)
    assert rates["DKK"] == pytest.approx(rates["USD"], rel=1e-12)


def test_nothing_moves_where_no_yield_is_stored(tmp_path):
    """Every test database and a fresh install: no ten-year on file, so every product
    stays at the dollar rate it had."""
    path = str(tmp_path / "none.db")
    conn = _company(path)
    _rates(conn, [("DGS10", "2026-12-22", 0.0502), ("BAMLC0A3CAEY", "2026-12-22", 0.058)])
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert "currency_legs" not in scalars
    assert "sold in" not in forecast.wacc(scalars)[1]


def test_the_break_points_book_lands_on_the_headline_with_a_product_sold_abroad(tmp_path):
    """The identity of the whole engine, with a product read over two currencies: a trial
    that changes nothing reproduces the company's equity exactly, so every lever is
    searched from the headline and not from a different rate."""
    import forecast_view as V

    path = str(tmp_path / "bp.db")
    conn = _company(path)
    _all_rates(conn)
    conn.close()
    sotp = V.company_verdict(path, "TST")["sotp"]
    assert "sold in euros" in sotp["cost_of_equity_basis"]
    book = B.Book(path, "TST")
    assert book.ok, book.reason
    equity = sotp["equity_per_share"]
    assert book.equity_with(lambda part, inputs: None,
                            lambda part, scalars: None) == pytest.approx(equity, abs=1e-9)
    index = next(i for i, p in enumerate(book.parts) if p.get("asset_id") == 1)
    assert book.asset_gap(index, book.inputs_by_asset[1]) + book.close == pytest.approx(
        equity, abs=1e-9)
    assert book.equity_without([]) == pytest.approx(equity, abs=1e-9)


@pytest.mark.parametrize("ticker", ["GSK", "ROG", "NVO", "BAYN"])
def test_the_built_book_lands_on_its_headline(ticker):
    """The same identity on the real filers this changes, where the ten-year yields are
    stored: Europe and Japan at their own rates (GSK, Roche, Novo) and an issuer's own
    cost of debt (Bayer)."""
    if not BOOK_COPY or not os.path.exists(BOOK_COPY):
        pytest.skip(f"no copy of the built book at {BOOK_COPY}")
    if os.path.realpath(BOOK_COPY) == os.path.realpath(LIVE_BOOK):
        pytest.skip("the live book is never used here; point ER_TOOL_BOOK_COPY at a copy")
    book = B.Book(BOOK_COPY, ticker)
    assert book.ok, book.reason
    equity = book.equity
    assert book.equity_with(lambda part, inputs: None,
                            lambda part, scalars: None) == pytest.approx(equity, abs=1e-6)
    assert book.equity_without([]) == pytest.approx(equity, abs=1e-6)
    for part in sorted(book.counted, key=lambda l: -abs(l["rnpv_share"]))[:B.TOP_ASSETS]:
        index = book.parts.index(part)
        got = book.asset_gap(index, book.inputs_by_asset[part["asset_id"]]) + book.close
        assert got == pytest.approx(equity, abs=1e-6), part["name"]
