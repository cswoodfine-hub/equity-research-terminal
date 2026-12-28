"""The year-one check by line (S3 task 7, FC-1, 2026-12-28): each marketed line's first
forecast year against the year its own filed periods imply, at its own seasonality."""

from pathlib import Path

import pytest

import growth_check as G


def _rows(*items):
    return [{"fiscal_year": y, "period": p, "value": v} for y, p, v in items]


def test_nine_months_come_from_a_nine_month_row_three_quarters_or_a_half_and_a_quarter():
    assert G.span(_rows((2026, "9M", 90.0)), 2026, 9) == 90.0
    assert G.span(_rows((2026, "Q1", 20.0), (2026, "Q2", 30.0), (2026, "Q3", 40.0)), 2026, 9) == 90.0
    assert G.span(_rows((2026, "H1", 50.0), (2026, "Q3", 40.0)), 2026, 9) == 90.0
    assert G.span(_rows((2026, "Q1", 20.0), (2026, "Q2", 30.0)), 2026, 6) == 50.0
    assert G.span(_rows((2026, "Q1", 20.0), (2026, "Q2", 30.0)), 2026, 9) is None
    assert G.span(_rows((2025, "9M", 80.0)), 2026, 9) is None


def test_the_year_is_its_own_months_against_the_same_months_a_year_earlier():
    """A vaccine sells most in the autumn: its nine months are a smaller share of its year
    than a flat product's. Its own months a year earlier hold it to its own season."""
    rows = _rows((2025, "FY", 100.0), (2025, "9M", 60.0), (2026, "9M", 72.0))
    got = G.implied_year(rows, 2026, {9: 0.75})
    assert got["basis"] == "own" and got["months"] == 9
    assert got["value"] == pytest.approx(120.0)          # 100 x 72 / 60, not 72 / 0.75 = 96


def test_without_its_own_earlier_months_the_company_seasonality_carries_the_year():
    rows = _rows((2025, "FY", 100.0), (2026, "Q1", 20.0), (2026, "Q2", 25.0), (2026, "Q3", 27.0))
    got = G.implied_year(rows, 2026, {9: 0.72, 6: 0.48})
    assert got["basis"] == "company" and got["months"] == 9
    assert got["value"] == pytest.approx(100.0)
    # the longest span with a share is taken: no nine-month share, so the half
    got = G.implied_year(_rows((2026, "H1", 48.0), (2026, "Q3", 30.0)), 2026, {6: 0.48})
    assert got["months"] == 6 and got["value"] == pytest.approx(100.0)


def test_nothing_filed_or_no_seasonality_is_not_a_year():
    assert G.implied_year(_rows((2025, "FY", 100.0)), 2026, {9: 0.75}) is None
    assert G.implied_year(_rows((2026, "9M", 72.0)), 2026, {}) is None


def test_company_shares_are_the_earlier_year_spans_over_its_whole():
    to_date = {"ends": {2025: "12-31", 2026: "12-31"}, ("Revenues", 2025, 12): 1000.0,
               ("Revenues", 2025, 9): 740.0, ("Revenues", 2025, 6): 480.0,
               ("Revenues", 2025, 3): 10.0}
    got = G.company_shares(to_date, 2026)
    assert got == {9: pytest.approx(0.74), 6: pytest.approx(0.48)}   # 1% of a year is no share
    # a fiscal year that is not the calendar year the forecast reads gives nothing
    assert G.company_shares({**to_date, "ends": {2025: "06-30", 2026: "06-30"}}, 2026) == {}


def test_the_vintage_says_whether_the_seed_was_struck_on_the_year_itself():
    assert G.vintage("filed nine-month growth: 15,011.0mm in the nine months of 2026 against "
                     "11,467.5mm in the nine months of 2025, +30.90%", 2026).startswith(
        "struck on 2026's own periods")
    assert G.vintage("the same product axis a year earlier: $5,155mm in FY2025 against "
                     "$3,670mm in FY2024", 2026).startswith("set before 2026's quarters")


BOOK = Path(__file__).resolve().parent.parent / "er_tool.db"


@pytest.mark.skipif(not BOOK.exists(), reason="no book on this checkout")
def test_on_the_book_every_marketed_line_opening_in_2026_is_checked_or_says_why():
    import db

    conn = db.get_connection(BOOK)
    got = G.lines_off(conn)
    assert got["lines"], "no marketed line opens in 2026"
    for line in got["lines"]:
        assert line["checked"] or line["reason"]
        if line.get("checked"):
            assert line["implied"] > 0 and line["basis"] in ("own", "company")
            assert line["off"] == (abs(line["gap"]) > G.TOLERANCE)
    assert all(x["off"] for x in got["off"])
    assert "marketed lines checked" in G.summary_line(got)
