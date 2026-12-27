"""The curated balance sheet rows a new quarter overtakes are named the day it happens."""

import json

import db
import register_renewal as RR
import run_health


def _book(tmp_path):
    path = str(tmp_path / "r.db")
    db.init(path)
    conn = db.get_connection(path)
    for cid, ticker in ((1, "AAA"), (2, "BBB"), (3, "CCC"), (4, "DDD")):
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     (cid, ticker, ticker))
        conn.execute("INSERT INTO financials (company_id, metric, value, unit, period_end,"
                     " period_type, fiscal_year) VALUES (?, 'CashAndEquivalents', 100, 'USD',"
                     " '2026-09-30', 'instant', 2026)", (cid,))
    # DDD files a debt line, so it needs no row
    conn.execute("INSERT INTO financials (company_id, metric, value, unit, period_end,"
                 " period_type, fiscal_year) VALUES (4, 'TotalDebt', 50, 'USD',"
                 " '2026-09-30', 'instant', 2026)")
    filing = ("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
              " VALUES (?, ?, ?, ?, ?)")
    conn.execute(filing, (1, "8-K", "2026-10-02", "a-8k", "u-8k"))
    conn.execute(filing, (1, "10-Q", "2026-11-04", "a-10q", "u-10q"))
    conn.execute(filing, (1, "10-Q", "2026-08-04", "a-old", "u-old"))
    conn.commit()
    conn.close()
    register = tmp_path / "no_borrowings.csv"
    register.write_text(
        "# a comment\nticker,as_of,accession,quote,note\n"
        "AAA,2026-06-30,x,q,n\n"           # lapsed: the September sheet has no row
        "BBB,2026-06-30,x,q,n\nBBB,2026-09-30,x,q,n\n",   # current
        encoding="utf-8")
    claims = tmp_path / "other_claims.csv"
    claims.write_text(
        "ticker,item,label,kind,value,as_of,source,note\n"
        "BBB,warrant_liability,warrants,liability,12.5,2026-06-30,s,n\n"
        "BBB,voucher_sale,voucher,asset,100,2026-10-30,s,n\n", encoding="utf-8")
    return path, register, claims


def test_a_row_the_new_quarter_overtook_is_named_with_the_filing_to_read(tmp_path):
    path, register, claims = _book(tmp_path)
    work = RR.worklist(path, register, claims)
    by = {b["ticker"]: b for b in work["borrowings"]}
    assert set(by) == {"AAA", "CCC"}                  # BBB has its row, DDD files debt
    assert by["AAA"]["state"] == "lapsed" and by["AAA"]["last_row"] == "2026-06-30"
    # the first periodic report on or after the balance sheet, never an 8-K before it
    assert by["AAA"]["filing"]["accession"] == "a-10q"
    assert by["CCC"]["state"] == "never" and by["CCC"]["filing"] is None
    assert work["lapsed"] == ["AAA"]
    assert {k: v for k, v in work["counts"].items() if k != "stale_sheets"} == {
        "lapsed": 1, "never": 1, "claims": 1, "stale_debt": 0, "open_issues": 0}
    assert work["stale_debt"] == []                   # DDD's debt is its balance sheet's


def test_a_debt_line_more_than_a_quarter_older_than_the_cash_is_named(tmp_path):
    """Ionis repaid $432.5mm of notes in April 2026 and its newest debt line, dated
    2025-12-31, stood against its 2026-09-30 cash (audit BS-1). The line still counts,
    and the worklist says which report to read for the newer one."""
    path, register, claims = _book(tmp_path)
    conn = db.get_connection(path)
    conn.execute("UPDATE financials SET period_end = '2025-12-31', fiscal_year = 2025"
                 " WHERE company_id = 4 AND metric = 'TotalDebt'")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
                 " VALUES (4, '10-Q', '2026-11-09', 'd-10q', 'u-d')")
    conn.commit()
    conn.close()
    work = RR.worklist(path, register, claims)
    (row,) = work["stale_debt"]
    assert (row["ticker"], row["debt_as_of"], row["balance_date"], row["days"]) == (
        "DDD", "2025-12-31", "2026-09-30", 273)
    assert row["filing"]["accession"] == "d-10q"
    assert work["counts"]["stale_debt"] == 1
    assert "DDD" not in {b["ticker"] for b in work["borrowings"]}   # it still has a line
    assert RR.health(path)["stale_debt"] == ["DDD"]
    # A quarter old is one report behind, and is not named.
    conn = db.get_connection(path)
    conn.execute("UPDATE financials SET period_end = '2026-06-30', fiscal_year = 2026"
                 " WHERE company_id = 4 AND metric = 'TotalDebt'")
    conn.commit()
    conn.close()
    assert RR.worklist(path, register, claims)["stale_debt"] == []


def test_a_claim_dated_before_the_balance_sheet_is_to_be_read_again(tmp_path):
    path, register, claims = _book(tmp_path)
    got = RR.worklist(path, register, claims)["claims"]
    assert [(c["ticker"], c["item"], c["value"]) for c in got] == [
        ("BBB", "warrant_liability", -12.5)]          # the October sale is after the sheet


def test_the_check_reads_and_changes_nothing(tmp_path):
    path, register, claims = _book(tmp_path)
    before = (register.read_bytes(), claims.read_bytes())
    RR.worklist(path, register, claims)
    assert (register.read_bytes(), claims.read_bytes()) == before


def test_only_a_newly_lapsed_row_makes_a_run_abnormal(tmp_path, monkeypatch):
    path, register, claims = _book(tmp_path)
    monkeypatch.setattr(RR.cashflow, "NO_BORROWINGS", register)
    monkeypatch.setattr(RR.other_claims, "CURATED", claims)
    first = RR.health(path)
    assert first["lapsed"] == ["AAA"] and first["new"] == ["AAA"]
    summary = run_health.summarise("2026-12-01 06:00:00", [], model="anthropic",
                                   registers=first)
    assert summary["abnormal"] and "AAA" in summary["reasons"][0]
    assert "register rows lapsed: 1" in summary["line"]
    # the run records what it saw; the next one does not raise the same row again
    conn = db.get_connection(path)
    conn.execute("INSERT INTO refresh_runs (finished_at, status, detail) VALUES"
                 " (datetime('now'), 'complete', ?)", (json.dumps({"health": summary}),))
    conn.commit()
    conn.close()
    second = RR.health(path)
    assert second["lapsed"] == ["AAA"] and second["new"] == []
    again = run_health.summarise("2026-12-02 06:00:00", [], model="anthropic",
                                 registers=second)
    assert not again["abnormal"] and "register rows lapsed: 1" in again["line"]


def test_a_summary_with_no_register_check_reads_as_it_always_did():
    summary = run_health.summarise("2026-12-01 06:00:00", [], model="anthropic")
    assert "register" not in summary["line"] and "registers" not in summary


def test_a_book_that_cannot_be_read_costs_the_run_nothing(tmp_path):
    assert RR.health(str(tmp_path / "missing" / "nowhere.db")) is None


def test_a_share_row_with_no_end_is_named_once_a_report_is_filed_after_it(tmp_path):
    """Vor's 2025 Warrants are counted as shares with no in_count_from, and 14.7mm of them
    were exercised in nine months: the number left is each report's to state (audit BS-8).
    A row is named when a periodic report has been filed after the filing it quotes."""
    path, register, claims = _book(tmp_path)
    issues = tmp_path / "issued.csv"
    head = "ticker,security,closed,proceeds_usd,common_shares,in_count_from,source,quote,note\n"
    issues.write_text(
        head + 'AAA,penny warrants,2025-06-27,,31172260,,a-old,"exercise price of $0.002",\n'
        'BBB,common stock,2026-10-09,5,100,2026-10-09,x,"closed",\n'          # dated: has an end
        'DDD,convertible preferred,2026-10-05,5,100,,d-none,"closed",\n',      # no report since
        encoding="utf-8")
    work = RR.worklist(path, register, claims, issues)
    (row,) = work["open_issues"]
    # AAA's row quotes the August 10-Q; its November 10-Q is the one to read
    assert (row["ticker"], row["read_from"], row["read_on"]) == ("AAA", "a-old", "2026-08-04")
    assert row["filing"]["accession"] == "a-10q" and row["common_shares"] == 31172260
    assert work["counts"]["open_issues"] == 1


def test_a_balance_sheet_a_later_report_has_overtaken_is_named(tmp_path):
    """Nine companies with a third of the book's equity were valued on balance sheets six to
    twelve months old on 2026-12-26 and nothing said so (audit FR-2, BS-3). A sheet is
    overtaken when a 10-Q, 10-K or 20-F was filed more than 100 days after it (the
    report of the sheet itself comes sooner), or when it is more than 240 days old."""
    import datetime as dt
    path, register, claims = _book(tmp_path)
    conn = db.get_connection(path)
    # BBB: valued on its 2025 year end; its third-quarter 10-Q is on file
    conn.execute("UPDATE financials SET period_end = '2025-12-31' WHERE company_id = 2"
                 " AND metric = 'CashAndEquivalents'")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
                 " VALUES (2, '10-K', '2026-02-20', 'b-10k', 'u-b10k')")   # the sheet's own
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
                 " VALUES (2, '10-Q', '2026-11-05', 'b-10q', 'u-b10q')")
    # CCC: a 20-F filer valued on its year end with only 6-Ks since
    conn.execute("UPDATE financials SET period_end = '2025-12-31' WHERE company_id = 3"
                 " AND metric = 'CashAndEquivalents'")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
                 " VALUES (3, '6-K', '2026-07-29', 'c-6k', 'u-c6k')")
    conn.commit()
    conn.close()
    sheets = {s["ticker"]: s for s in RR.worklist(
        path, register, claims, today=dt.date(2026, 12, 27))["stale_sheets"]}
    assert set(sheets) == {"BBB", "CCC"}       # AAA and DDD stand on their September sheets
    assert sheets["BBB"]["filing"]["accession"] == "b-10q"
    assert "later period" in sheets["BBB"]["why"]
    assert sheets["CCC"]["filing"] is None and sheets["CCC"]["days"] == 361
    # Seven months on, with no later report, a year-end sheet is not yet called stale.
    early = RR.worklist(path, register, claims, today=dt.date(2026, 7, 20))["stale_sheets"]
    assert [s["ticker"] for s in early] == []
    # and a report filed in the last fifteen days is not yet expected to have been read:
    # a week after the 10-Q, BBB is named for its age, not for the report
    week = {s["ticker"]: s for s in RR.worklist(
        path, register, claims, today=dt.date(2026, 11, 12))["stale_sheets"]}
    assert week["BBB"]["filing"] is None and week["BBB"]["why"].startswith("the balance sheet is")
