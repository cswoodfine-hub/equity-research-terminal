"""A company is valued at its own balance-sheet date, not at the anchor and the sheet both.

The audit of 2026-12-18 (roadmap R1) found four ways the dates in the sum of the parts
disagreed: the model's own 2026 cash counted in the carried enterprise value and again in
a September balance sheet (W1-01, W4-06, W6-04, W7-06), a trailing four-quarter base grown
a whole year into 2026 (W1-03, W6-02), company lines discounted by position (W1-04), and
deferred deal payments taken at face (W1-11).
"""
import pytest

from test_forecast import _sotp_db


def _sheet(path, on: str, cash_musd: float, debt_musd: float = 100.0):
    """A later balance sheet: cash and debt at ``on``."""
    import db
    conn = db.get_connection(path)
    for metric, value in (("CashAndEquivalents", cash_musd), ("TotalDebt", debt_musd)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'instant', 2026, ?, ?, 'USD')",
                     (metric, on, value * 1e6))
    conn.commit()
    conn.close()
    return path


def _flow_2026(verdict) -> float:
    """The model's own risked 2026 cash flow, over every counted part."""
    total = 0.0
    for line in verdict["modelled"]:
        if not line.get("counted", True):
            continue
        rows = dict(zip(line.get("dcf_years") or [], line.get("pnl_share") or []))
        if 2026 in rows:
            odds = line["pos"] if line.get("pos") is not None else 1.0
            total += (rows[2026].get("fcff") or 0.0) * odds
    return total


def test_a_later_balance_sheet_holding_the_models_own_cash_leaves_the_value(tmp_path):
    """W1-01 and W6-04's invariant: move the balance sheet from the anchor to 30 June
    2026 and raise its cash by the cash flow the model puts in those six months, net of
    the dividends paid in them, and the value a share barely moves. Before, it rose by
    the whole of that cash, counted a second time."""
    import forecast_view as V
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    at_anchor = V.company_verdict(_sotp_db(tmp_path / "a"), "TST")
    gap = 181 / 365                                   # 2026-01-01 to 2026-06-30
    earned = _flow_2026(at_anchor) * gap
    assert earned > 0
    later = V.company_verdict(
        _sheet(_sotp_db(tmp_path / "b"), "2026-06-30", 300.0 + earned - 50.0 * gap),
        "TST")
    a, b = at_anchor["sotp"], later["sotp"]
    assert a["balance_sheet_as_of"] == "2025-12-31"
    assert b["balance_sheet_as_of"] == "2026-06-30"
    # What is left is the return the cash does not earn at the parts' rate between the
    # middle of the gap and the close: a few per cent of it, not the whole of it.
    assert abs(b["equity"] - a["equity"]) < 0.05 * earned
    assert a["realised_since_anchor"] == 0.0
    assert b["realised_since_anchor"] == pytest.approx(earned, rel=0.06)


def test_the_bridge_still_ends_on_the_equity(tmp_path):
    import forecast_view as V
    s = V.company_verdict(_sheet(_sotp_db(tmp_path), "2026-06-30", 400.0), "TST")["sotp"]
    assert s["realised_since_anchor"] > 0
    assert s["realised_per_share"] == pytest.approx(-s["realised_since_anchor"] / 100.0)
    assert s["enterprise_today"] == pytest.approx(
        s["enterprise_rolled"] - s["realised_since_anchor"])
    assert s["equity"] == pytest.approx(
        s["enterprise_today"] + s["net_cash"] - s["paid_out_since_balance_sheet"])
    # Dividends from 30 June to the 10 September close, at 50mm a year.
    assert s["paid_out_since_balance_sheet"] == pytest.approx(50.0 * 72 / 365.25)


def test_the_break_points_book_rebuilds_the_same_equity(tmp_path):
    """The what-if engine scales the roll and takes the cash already held off as a fixed
    amount, so an untouched trial lands on the headline."""
    import breakpoints as B
    import forecast_view as V
    path = _sheet(_sotp_db(tmp_path), "2026-06-30", 400.0)
    s = V.company_verdict(path, "TST")["sotp"]
    book = B.Book(path, "TST")
    assert book.ok
    assert book.price_gap(book.book, book.parts) == pytest.approx(
        s["equity_per_share"] - 20.0, abs=1e-6)


def test_a_trailing_base_is_grown_only_from_where_it_stands():
    """W1-03 and W6-02: four quarters to 30 September 2026 stand a quarter of a year
    before the middle of 2026, so 2026 is the base grown a quarter of a year."""
    import forecast as F
    step = F.first_growth_step("2026-09-30", 2026)
    assert step == pytest.approx(2027 - (2026 + 273 / 365))
    assert F.first_growth_step("2025-12-31", 2026) == 1.0
    assert F.first_growth_step(None, 2026) == 1.0
    assert F.first_growth_step("2024-12-31", 2026) == 1.0    # an older base: once, as before
    path = F.grown_revenue(1000.0, 0.2, 3, first_step=step)
    assert path[0] == pytest.approx(1000.0 * 1.2 ** step)
    assert path[1] == pytest.approx(path[0] * 1.2)


def test_the_base_end_reaches_the_engine(tmp_path):
    import assumptions as A
    import db
    import forecast as F
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    try:
        A.save(conn, 1, [
            {"key": "base_revenue", "value": 1000.0,
             "source": "trailing four quarters as filed, Q4 2025 to Q3 2026"},
            {"key": "revenue_growth_pct", "value": 0.2, "source": "t"}])
        inputs = A.load(conn, 1)
    finally:
        conn.close()
    assert inputs["base_period_end"] == "2026-09-30"
    built = F.build(inputs)
    first = dict(zip(built["years"], built["revenue"]))[2026]
    assert first == pytest.approx(1000.0 * 1.2 ** F.first_growth_step("2026-09-30", 2026))


def test_a_line_opening_in_2027_is_discounted_from_2027():
    """W1-04: a line is discounted from the year the book stands at, like an asset."""
    import company_lines
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0,
               "revenue_growth_pct": 0.0, "forecast_start_year": 2027, "forecast_years": 1,
               "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
               "wacc": 0.08, "terminal_mode": "none"}
    dated = company_lines.build({"line": "L", "scalars": scalars, "valuation_year": 2025})
    flow = dated["result"]["pnl"][0]["fcff"]
    assert dated["result"]["npv"] == pytest.approx(flow / 1.08 ** 1.5)


def test_a_deferred_payment_is_discounted_and_a_past_one_is_not_owed():
    """W1-11."""
    import deal_owed
    lines = {7: {"wacc": 0.10}}
    owed = deal_owed.value_tranche({"kind": "deferred", "amount_musd": 100.0,
                                    "deadline": "2028-06-30", "asset_id": 7}, lines, 2025)
    assert owed["status"] == "owed"
    assert owed["pv_musd"] == pytest.approx(100.0 / 1.1 ** 2.5)
    past = deal_owed.value_tranche({"kind": "deferred", "amount_musd": 100.0,
                                    "deadline": "2025-09-30", "asset_id": 7}, lines, 2025)
    assert past["status"] == "paid or due" and past["pv_musd"] is None
    unmodelled = deal_owed.value_tranche({"kind": "deferred", "amount_musd": 100.0,
                                          "deadline": "2028-06-30"}, {}, 2025)
    assert unmodelled["pv_musd"] == 100.0                     # no rate to use: at face
