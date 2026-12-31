"""A balance sheet the filer has published that EDGAR's structured data does not carry."""

import pytest

import balance_updates
import db

HEADER = "ticker,period_end,metric,value_musd,unit,accession,caption,quote\n"


def _file(tmp_path, body):
    path = tmp_path / "updates.csv"
    path.write_text("# a comment\n" + HEADER + body, encoding="utf-8")
    return path


def _db(tmp_path):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'Biogen')")
    conn.commit()
    return conn


def test_a_published_line_is_written_in_units(tmp_path):
    conn = _db(tmp_path)
    path = _file(tmp_path, "BIIB,2026-06-30,TotalDebt,8090.3,USD,0000875045-26-000075,Total borrowings,\"quote\"\n")
    assert balance_updates.load(conn, path) == {"written": 1, "skipped": 0}
    row = conn.execute("SELECT * FROM financials WHERE metric = 'TotalDebt'").fetchone()
    assert row["value"] == pytest.approx(8090.3e6)
    assert (row["period_type"], row["fiscal_year"], row["source"]) == ("instant", 2026, "filing")
    assert row["accession"] == "0000875045-26-000075"
    conn.close()


def test_the_filers_own_tagged_data_is_never_overwritten(tmp_path):
    conn = _db(tmp_path)
    conn.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value,"
                 " unit, fiscal_year, source) VALUES (1, '2026-06-30', 'instant', 'TotalDebt',"
                 " 1.0, 'USD', 2026, 'edgar_companyfacts')")
    conn.commit()
    path = _file(tmp_path, "BIIB,2026-06-30,TotalDebt,8090.3,USD,0000875045-26-000075,Total borrowings,\"quote\"\n")
    assert balance_updates.load(conn, path) == {"written": 0, "skipped": 1}
    assert conn.execute("SELECT value FROM financials").fetchone()["value"] == 1.0
    conn.close()


def test_an_unknown_ticker_and_an_empty_row_are_skipped(tmp_path):
    conn = _db(tmp_path)
    path = _file(tmp_path, "ZZZZ,2026-06-30,TotalDebt,1.0,USD,acc,cap,q\n"
                           "BIIB,2026-06-30,TotalDebt,,USD,acc,cap,q\n")
    assert balance_updates.load(conn, path) == {"written": 0, "skipped": 1}
    assert conn.execute("SELECT COUNT(*) FROM financials").fetchone()[0] == 0
    conn.close()


def test_no_file_is_no_rows(tmp_path):
    assert balance_updates.rows(tmp_path / "missing.csv") == []


# --- dividends no structured source carries ------------------------------------------------
DIVIDEND_HEADER = "ticker,period_end,value_m,unit,source,caption,quote\n"


def _dividends(tmp_path, body):
    path = tmp_path / "dividends.csv"
    path.write_text("# a comment\n" + DIVIDEND_HEADER + body, encoding="utf-8")
    return path


def test_a_years_dividends_are_written_as_the_dividends_paid_line(tmp_path):
    """Roche's workbook has no dividends line, so its CHF 7,731mm of 2025 stayed in a value
    struck on its year-end balance sheet (audit BS-2). The row is read as the full year's
    DividendsPaid, a positive outflow, which is what forecast_view._dividends reads."""
    conn = _db(tmp_path)
    path = _dividends(tmp_path, "BIIB,2025-12-31,7731,CHF,\"Half-Year Report 2026, page 70\","
                                "Dividends to Roche shareholders,\"quote\"\n")
    assert balance_updates.load_dividends(conn, path) == {"written": 1, "skipped": 0}
    row = conn.execute("SELECT * FROM financials WHERE metric = 'DividendsPaid'").fetchone()
    assert row["value"] == pytest.approx(7731e6) and row["unit"] == "CHF"
    assert (row["period_type"], row["fiscal_year"], row["fiscal_period"]) == ("FY", 2025, "12M")
    assert (row["source"], row["accession"]) == ("filing", "Half-Year Report 2026, page 70")
    import forecast_view
    assert forecast_view._dividends(conn, 1) == (None, None)     # no revenue year on file
    conn.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value,"
                 " unit, fiscal_year, source) VALUES (1, '2025-12-31', 'FY', 'Revenues', 1e9,"
                 " 'CHF', 2025, 'x')")
    assert forecast_view._dividends(conn, 1) == (pytest.approx(7731.0), 2025)
    conn.close()


def test_a_dividend_a_fetcher_carries_is_never_overwritten(tmp_path):
    conn = _db(tmp_path)
    conn.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value,"
                 " unit, fiscal_year, source) VALUES (1, '2025-12-31', 'FY', 'DividendsPaid',"
                 " 5.0, 'USD', 2025, 'edgar_companyfacts')")
    conn.commit()
    path = _dividends(tmp_path, "BIIB,2025-12-31,7731,CHF,s,c,q\nZZZZ,2025-12-31,1,USD,s,c,q\n"
                                "BIIB,2024-12-31,,CHF,s,c,q\n")
    assert balance_updates.load_dividends(conn, path) == {"written": 0, "skipped": 2}
    assert conn.execute("SELECT value FROM financials").fetchone()["value"] == 5.0
    conn.close()


def test_a_refresh_loads_both_registers_and_a_named_file_only_itself(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    monkeypatch.setattr(balance_updates, "DATA", _file(
        tmp_path, "BIIB,2026-06-30,TotalDebt,8090.3,USD,acc,Total borrowings,\"q\"\n"))
    monkeypatch.setattr(balance_updates, "DIVIDENDS", _dividends(
        tmp_path, "BIIB,2025-12-31,7731,CHF,s,c,q\n"))
    assert balance_updates.load(conn, balance_updates.DATA) == {"written": 1, "skipped": 0}
    assert conn.execute("SELECT COUNT(*) FROM financials").fetchone()[0] == 1
    assert balance_updates.load(conn) == {"written": 1, "skipped": 1}   # the dividend, new
    assert conn.execute("SELECT COUNT(*) FROM financials").fetchone()[0] == 2
    conn.close()


def test_every_curated_dividend_names_a_company_a_year_end_and_its_source():
    """The register itself: each row a full year's end, a positive amount, the document and
    the words that state it."""
    rows = balance_updates.dividend_rows()
    assert rows, "data/dividends_paid.csv has no rows"
    import datetime as dt
    for row in rows:
        dt.date.fromisoformat(row["period_end"])              # a day, not a bare year
        assert row["value"] > 0 and row["unit"] in ("USD", "EUR", "GBP", "CHF", "DKK")
        assert row["source"] and row["caption"] and row["quote"]
    assert ("ROG", "2025-12-31") in {(r["ticker"], r["period_end"]) for r in rows}


def test_a_quarters_share_count_is_written_as_the_quarters_figure(tmp_path):
    """BioNTech's interim reports carry no XBRL, so its newest diluted count on file was
    2025's average, which holds few of the shares it issued for CureVac. Its third quarter's
    weighted average is read off its results: a figure for the three months, not an
    instant."""
    conn = _db(tmp_path)
    path = tmp_path / "updates.csv"
    path.write_text("# a comment\nticker,period_end,metric,value_musd,unit,accession,caption,"
                    "quote,period\n"
                    "BIIB,2026-09-30,WeightedAverageDilutedShares,251,shares,acc,cap,q,3M\n"
                    "BIIB,2026-09-30,TotalDebt,168.2,EUR,acc,cap,q,\n"
                    "BIIB,2026-09-30,TotalDebt,1,EUR,acc,cap,q,2W\n", encoding="utf-8")
    assert balance_updates.load(conn, path) == {"written": 2, "skipped": 0}
    rows = {r["metric"]: r for r in conn.execute(
        "SELECT metric, period_type, fiscal_period, value FROM financials")}
    assert (rows["WeightedAverageDilutedShares"]["period_type"],
            rows["WeightedAverageDilutedShares"]["fiscal_period"],
            rows["WeightedAverageDilutedShares"]["value"]) == ("Q", "3M", 251e6)
    assert rows["TotalDebt"]["period_type"] == "instant"      # the span it cannot read: out
    conn.close()
