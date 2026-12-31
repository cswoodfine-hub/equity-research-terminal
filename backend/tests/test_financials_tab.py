"""The Financials tab's own read (backend/financials_tab.py): products by period, the year so
far, the filing behind each period and the guidance readings, on a small made-up filer."""

from __future__ import annotations

import pytest

import db
import financials_tab as FT


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "book.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'Alpha')")
    for asset, brand, generic in ((1, "Onedrug", "one"), (2, None, "twomab")):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name) VALUES (?, 1, ?, ?)",
                     (asset, brand, generic))
    conn.commit()
    yield path
    conn.close()


def sold(path, *rows):
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value, unit, source)"
                     " VALUES (?, ?, ?, ?, ?, ?, 'earnings_exhibit')", rows)
    conn.commit()
    return conn


def revenue(path, *rows):
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO financials (company_id, metric, period_end, period_type, fiscal_period,"
                     " fiscal_year, value, unit) VALUES (1, 'Revenues', ?, ?, ?, ?, ?, 'USD')", rows)
    conn.commit()
    return conn


def test_a_product_is_set_beside_the_same_quarter_a_year_before(path):
    conn = sold(path, (1, 2025, "Q3", "2025-09-30", 10.0, "USD"), (1, 2026, "Q3", "2026-09-30", 15.0, "USD"),
                (2, 2026, "Q3", "2026-09-30", 40.0, "USD"), (2, 2026, "Q2", "2026-06-30", 30.0, "USD"))
    held = FT.products(conn, 1)["Q"]
    assert (held["label"], held["prev"], held["end"]) == ("Q3 26", "Q3 25", "2026-09-30")
    assert [(r["name"], r["value"], r["was"]) for r in held["rows"]] == [
        ("twomab", 40.0, None), ("Onedrug", 15.0, 10.0)]
    assert held["rows"][0]["run"] == [None, 30.0, 40.0]      # a quarter with none on file is a gap


def test_a_product_with_no_figure_for_the_newest_quarter_is_not_carried_forward(path):
    conn = sold(path, (1, 2026, "Q2", "2026-06-30", 10.0, "USD"), (2, 2026, "Q3", "2026-09-30", 40.0, "USD"))
    assert [r["name"] for r in FT.products(conn, 1)["Q"]["rows"]] == ["twomab"]


def test_two_currencies_are_never_compared(path):
    conn = sold(path, (1, 2025, "Q3", "2025-09-30", 10.0, "EUR"), (1, 2026, "Q3", "2026-09-30", 15.0, "USD"))
    assert FT.products(conn, 1)["Q"]["rows"][0]["was"] is None


def test_a_full_year_is_known_by_its_year_because_it_carries_no_end_date(path):
    conn = sold(path, (1, 2024, "FY", None, 90.0, "USD"), (1, 2025, "FY", None, 100.0, "USD"))
    held = FT.products(conn, 1)["A"]
    assert (held["label"], held["prev"], held["end"], held["columns"]) == ("FY25", "FY24", None, ["FY24", "FY25"])
    assert held["rows"][0]["was"] == 90.0


def test_the_year_so_far_reads_the_filed_year_to_date(path):
    conn = revenue(path, ("2025-12-31", "FY", "FY", 2025, 400.0), ("2025-06-30", "YTD", "6M", 2025, 190.0),
                   ("2026-03-31", "Q", "3M", 2026, 100.0), ("2026-06-30", "Q", "3M", 2026, 120.0),
                   ("2026-06-30", "YTD", "6M", 2026, 221.0))
    held = FT.year_so_far(conn, 1)
    assert (held["full"]["value"], held["now"]["value"], held["ago"]["value"]) == (400.0, 221.0, 190.0)
    assert held["quarters"] == [100.0, 120.0]


def test_a_later_quarter_alone_is_not_a_year_to_date(path):
    conn = revenue(path, ("2025-12-31", "FY", "FY", 2025, 400.0), ("2026-09-30", "Q", "3M", 2026, 120.0))
    assert "now" not in FT.year_so_far(conn, 1)


def test_a_first_quarter_alone_is_the_year_to_date(path):
    conn = revenue(path, ("2025-12-31", "FY", "FY", 2025, 400.0), ("2026-03-31", "Q", "3M", 2026, 90.0))
    assert FT.year_so_far(conn, 1)["now"]["value"] == 90.0
    assert FT.year_so_far(conn, 1)["ago"] is None


def test_a_period_links_to_the_first_report_filed_after_it(path):
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO filings (company_id, form_type, filed_date, accession, url) VALUES (1, ?, ?, ?, ?)",
                     [("10-Q", "2026-08-05", "a", "https://sec.example/a"), ("10-Q", "2026-11-04", "b", "https://sec.example/b"),
                      ("8-K", "2026-10-02", "c", "https://sec.example/c")])
    held = FT.reports(conn, 1, {"2026-06-30", "2026-09-30", "2020-12-31"})
    assert {end: row["url"][-1] for end, row in held.items()} == {"2026-06-30": "a", "2026-09-30": "b"}


def test_analysts_eps_is_the_newest_reading_from_the_preferred_source(path):
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO consensus_estimates (company_id, metric, period, value, currency, source, as_of)"
                     " VALUES (1, ?, 'FY2026', ?, 'USD', ?, ?)",
                     [("EPS", 1.0, "nasdaq", "2026-10-01"), ("EPS", 1.2, "nasdaq", "2026-12-01"),
                      ("EPS", 9.0, "guidance", "2026-12-02"), ("Revenue", 5.0, "nasdaq", "2026-12-01")])
    assert [(e["period"], e["value"]) for e in FT.expected_eps(conn, 1)] == [("FY2026", 1.2)]


def test_a_ticker_the_book_does_not_hold_is_nothing(path):
    assert FT.build(path, "ZZZ") is None


def test_a_company_with_nothing_on_file_still_builds(path):
    held = FT.build(path, "aaa")
    assert held["products"] == {} and held["year"] is None and held["reports"] == {}
    assert held["group"]["count"] == 1


def test_the_route_answers_and_refuses_a_ticker_it_does_not_cover(path, monkeypatch):
    from fastapi import HTTPException

    import main
    monkeypatch.setattr(db, "DB_PATH", path)
    assert main.company_financials_tab("AAA")["name"] == "Alpha"
    with pytest.raises(HTTPException) as refused:
        main.company_financials_tab("ZZZ")
    assert refused.value.status_code == 404


def test_every_company_on_the_book_adds_up(book):
    """On the built book: no product passes its own row, and a year to date matches the
    quarters under it where all of them are on file."""
    for row in book.execute("SELECT id, ticker FROM companies").fetchall():
        for block in FT.products(book, row["id"]).values():
            assert all(r["run"][-1] == r["value"] for r in block["rows"]), row["ticker"]
            assert len({r["name"] for r in block["rows"]}) <= len(block["rows"])
