"""The valuation anchor is a decision, not the calendar.

Every rNPV is discounted to 31 December of the valuation year and carried from there to
the price date. The year was the latest full year of revenue on file before the current
calendar year, so on 1 January it moved by itself: a company on a broken fiscal year
(Arrowhead files its September year in November) has already filed the new year, the
anchor jumped a year with no new data, and every forecast opening in the old year was
discounted from minus a half. On the 2026-12-18 book that would have moved 67 companies, 18
by more than 5% overnight (Sarepta -11.9%, Pfizer -9.3%, Bristol -8.0%, AstraZeneca -5.0%).
"""
import datetime

import pytest

from test_forecast import _sotp_db


def _clock(monkeypatch, day: str):
    """Every ``dt.date.today()`` in the process reads ``day``."""
    real = datetime.date

    class _Day(real):
        @classmethod
        def today(cls):
            return real.fromisoformat(day)

    monkeypatch.setattr(datetime, "date", _Day)


def _with_broken_year_filer(path):
    """A second company that has already filed the fiscal year now ending."""
    import db
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (2, 'BRK', 'Broken Year Bio', 'USD')")
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                 " period_end, value, unit) VALUES (2, 'Revenues', 'FY', 2026,"
                 " '2026-09-30', 5e6, 'USD')")
    conn.commit()
    conn.close()
    return path


def test_the_anchor_is_the_pinned_year_not_the_calendar(tmp_path, monkeypatch):
    import assumptions as A
    import db
    import forecast_view as V
    path = _with_broken_year_filer(_sotp_db(tmp_path))
    conn = db.get_connection(path)
    try:
        for day in ("2026-12-18", "2027-01-02", "2028-06-30"):
            _clock(monkeypatch, day)
            assert A.valuation_year(conn) == 2025, day
            assert V._valuation_anchor(conn) == "2025-12-31", day
            assert A.load(conn, 1)["valuation_year"] == 2025, day
    finally:
        conn.close()


def test_a_value_does_not_move_across_new_year_with_nothing_else_changed(tmp_path,
                                                                         monkeypatch):
    import forecast_view as V
    path = _with_broken_year_filer(_sotp_db(tmp_path))
    _clock(monkeypatch, "2026-12-18")
    before = V.company_verdict(path, "TST")["sotp"]
    _clock(monkeypatch, "2027-01-02")
    after = V.company_verdict(path, "TST")["sotp"]
    assert after["valuation_anchor"] == before["valuation_anchor"] == "2025-12-31"
    assert after["equity_per_share"] == pytest.approx(before["equity_per_share"], rel=1e-12)
    assert after["enterprise"] == pytest.approx(before["enterprise"], rel=1e-12)


def test_rolling_the_anchor_is_a_deliberate_change(tmp_path, monkeypatch):
    """Moving ANCHOR_YEAR is how the book rolls forward, and then only to a year that
    is on file: a year nobody has filed yet leaves the anchor at the latest one that is."""
    import assumptions as A
    import db
    path = _with_broken_year_filer(_sotp_db(tmp_path))
    conn = db.get_connection(path)
    try:
        monkeypatch.setattr(A, "ANCHOR_YEAR", 2026)
        assert A.valuation_year(conn) == 2026
        monkeypatch.setattr(A, "ANCHOR_YEAR", 2027)
        assert A.valuation_year(conn) == 2026
        monkeypatch.setattr(A, "ANCHOR_YEAR", 2024)
        assert A.valuation_year(conn) is None
    finally:
        conn.close()
