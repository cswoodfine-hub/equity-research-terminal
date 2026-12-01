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
    assert work["counts"] == {"lapsed": 1, "never": 1, "claims": 1}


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
