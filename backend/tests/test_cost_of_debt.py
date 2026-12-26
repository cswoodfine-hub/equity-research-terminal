"""The cost of debt an issuer pays, where it pays more than single-A (roadmap R9, W1-09).

Every issuer took the single-A US yield. The filer's own interest paid over its average
debt is a book rate, so it may only raise that: never below single-A, never above the
issuer's own cost of equity, and only where debt is at least 5% of the capital.
"""

import pytest

import assumptions
import company_lines
import cost_of_debt
import db
import forecast
from fetchers import rates_fred

SINGLE_A = 0.058


def _db(tmp_path, currency="USD", interest=1698e6, debt=(40811e6, 37579e6), year=2025,
        metric="InterestPaidFinancing", weight=0.4646, rates=True, oecd=True):
    """Bayer's 2025 as its annual report gives it: EUR 1,698mm of interest paid, debt of
    EUR 40,811mm and 37,579mm at the two year ends (bayer.py, financials_ir)."""
    path = str(tmp_path / "kd.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'BAYN', 'Bayer', ?)", (currency,))
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Kerendia', 1)")
    assumptions.save(conn, 1, [
        {"key": k, "value": v, "text_value": None, "source": s}
        for k, v, s in (("risk_free", 0.0466, "FRED DGS10, 2026-08-01"),
                        ("erp", 0.0414, "Damodaran, 2026-09-01"),
                        ("beta", 0.68, "measured"),
                        ("cost_of_debt", 0.054, "FRED BAMLC0A3CAEY, 2026-08-01"),
                        ("debt_weight", weight, "filed"), ("tax_rate", 0.2, "filed"))])
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                 " period_end, value, unit) VALUES (1, 'Revenues', 'FY', 2025,"
                 " '2025-12-31', 45000e6, ?)", (currency,))
    if interest is not None:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'FY', ?, ?, ?, ?)",
                     (metric, year, f"{year}-12-31", interest, currency))
    for end, value in zip((f"{year - 1}-12-31", f"{year}-12-31"), debt):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, 'TotalDebt', 'instant', ?, ?, ?,"
                     " ?)", (int(end[:4]), end, value, currency))
    rows = []
    if rates:
        rows += [("DGS10", "2026-12-22", 0.0502), ("BAMLC0A3CAEY", "2026-12-22", SINGLE_A)]
    if oecd:
        rows += [(rates_fred.TEN_YEAR["USD"], "2026-11-01", 0.0497),
                 (rates_fred.TEN_YEAR["EUR"], "2026-11-01", 0.032955)]
    for series, as_of, value in rows:
        conn.execute("INSERT INTO market_rates (series, as_of, value, source)"
                     " VALUES (?, ?, ?, 'fred')", (series, as_of, value))
    conn.commit()
    rates_fred.clear_cache()
    return conn


def test_the_measure_is_interest_paid_over_the_average_of_two_year_ends(tmp_path):
    conn = _db(tmp_path, currency="EUR")
    got = cost_of_debt.measure(conn, 1)
    conn.close()
    assert got["rate"] == pytest.approx(1698 / ((40811 + 37579) / 2))     # 4.33%
    assert (got["fiscal_year"], got["period_end"], got["unit"]) == (2025, "2025-12-31", "EUR")


def test_a_euro_issuer_is_put_in_dollars_and_raised_above_single_a(tmp_path):
    """Bayer pays 4.33% in euros. At a German ten-year of 3.30% against the US 4.97%, one
    month and one source, that is 6.02% in dollars, above the 5.80% single-A yield."""
    conn = _db(tmp_path, currency="EUR")
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    own = 1698 / ((40811 + 37579) / 2)
    in_dollars = (1 + own) * (1.0497 / 1.032955) - 1
    assert in_dollars == pytest.approx(0.0602, abs=5e-5)
    assert scalars["cost_of_debt"] == pytest.approx(in_dollars)
    assert scalars["cost_of_debt_single_a"] == pytest.approx(SINGLE_A)
    assert scalars["cost_of_debt_series"] == cost_of_debt.SERIES
    assert "cost of debt interest paid over average debt 2025-12-31" in forecast.wacc(scalars)[1]


def test_without_both_ten_years_a_foreign_issuer_keeps_single_a(tmp_path):
    conn = _db(tmp_path, currency="EUR", oecd=False)
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert scalars["cost_of_debt"] == pytest.approx(SINGLE_A)
    assert scalars["cost_of_debt_series"] == cost_of_debt.SINGLE_A


def test_a_book_rate_below_single_a_never_lowers_the_cost_of_debt(tmp_path):
    """Pfizer paid 4.24% on its 2025 debt: coupons set when rates were lower. New debt
    does not cost less for it."""
    conn = _db(tmp_path, interest=2739e6, debt=(64351e6, 64795e6),
               metric="InterestPaidOperating", weight=0.2797)
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert scalars["cost_of_debt"] == pytest.approx(SINGLE_A)
    assert "cost_of_debt_single_a" not in scalars


def test_the_cost_of_equity_caps_it(tmp_path):
    """Debt ranks ahead of equity, so it cannot cost more: a 12% book rate is held at the
    issuer's own 7.84% cost of equity."""
    conn = _db(tmp_path, interest=4800e6, debt=(40000e6, 40000e6),
               metric="InterestPaidOperating")
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert scalars["cost_of_debt"] == pytest.approx(0.0502 + 0.68 * 0.0414)


def test_only_where_debt_matters(tmp_path):
    """Below a 5% debt weight a point of cost of debt moves the rate by under four basis
    points, and a small loan's ratio says little (uniQure's was 36% in 2025)."""
    conn = _db(tmp_path, interest=4800e6, debt=(40000e6, 40000e6),
               metric="InterestPaidOperating", weight=0.03)
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert scalars["cost_of_debt"] == pytest.approx(SINGLE_A)


def test_a_seeded_leg_stands_where_no_yield_was_fetched(tmp_path):
    """The floor is the fetched single-A yield. With none fetched the seed is the leg,
    as it always was, and nothing here replaces it."""
    conn = _db(tmp_path, interest=4800e6, debt=(40000e6, 40000e6),
               metric="InterestPaidOperating", rates=False)
    scalars = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert scalars["cost_of_debt"] == pytest.approx(0.054)


def test_an_old_year_or_a_missing_year_end_reads_nothing(tmp_path):
    conn = _db(tmp_path, interest=4800e6, year=2018, metric="InterestPaidOperating")
    assert cost_of_debt.measure(conn, 1)["rate"] is None
    conn.close()
    (tmp_path / "b").mkdir()
    conn = _db(tmp_path / "b", interest=4800e6, metric="InterestPaidOperating",
               debt=(None, 40000e6))
    assert cost_of_debt.measure(conn, 1)["rate"] is None
    conn.close()


def test_a_line_carries_the_rate_its_products_do(tmp_path):
    conn = _db(tmp_path, currency="EUR")
    for key, value in (("risk_free", 0.0466), ("cost_of_debt", 0.054), ("erp", 0.0414),
                       ("beta", 0.68), ("debt_weight", 0.4646)):
        conn.execute("INSERT INTO company_lines (company_id, line, scenario, key, value,"
                     " source) VALUES (1, 'Crop Science', 'base', ?, ?, 'seeded')",
                     (key, value))
    conn.commit()
    line = company_lines.load(conn, 1)[0]
    product = assumptions.load(conn, 1)["scalars"]
    conn.close()
    assert line["scalars"]["cost_of_debt"] == pytest.approx(product["cost_of_debt"])
    assert line["scalars"]["cost_of_debt"] > SINGLE_A
