"""When each company reports next: its own release's day, else Nasdaq's, marked projected
where Nasdaq projects it (fetchers/results_dates_nasdaq.py, watch_dates.results_days).

The Nasdaq fixture is the live payload captured for Lilly before its Q3 2026 report."""
import datetime as dt
import json
import pathlib

import pytest

import db
import watch_dates as W
from fetchers.results_dates_nasdaq import ResultsDatesNasdaqFetcher

LLY = (pathlib.Path(__file__).parent / "fixtures" / "nasdaq_earnings_date_lly.json").read_text()
TODAY = dt.date(2026, 12, 23)


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "r.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, us_adr_ticker) VALUES"
                 " (1, 'LLY', 'Eli Lilly', NULL), (2, 'BMY', 'Bristol Myers Squibb', NULL),"
                 " (3, 'ROG', 'Roche', 'RHHBY')")
    conn.commit()
    yield path, conn
    conn.close()


def _release(conn, company, title, day="2026-12-17", source="press_ir"):
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (?, ?, ?, ?, ?)", (company, source, title,
                                             f"https://x.test/{hash((title, day))}", day))
    conn.commit()


def test_nasdaqs_asterisk_is_a_projection_and_a_changed_date_is_a_new_row(book):
    path, conn = book
    f = ResultsDatesNasdaqFetcher("LLY", path, get=lambda url: LLY)
    raw = f.fetch()
    rows = f.normalise(raw)
    f.snapshot(rows)
    f.upsert(rows)
    f.upsert(rows)
    (row,) = conn.execute("SELECT * FROM results_dates").fetchall()
    assert (row["results_date"], row["projected"]) == ("2026-10-29", 1)
    raw["payload"]["data"]["announcement"] = "Earnings announcement for LLY: Oct 30, 2026"
    raw["payload"]["data"]["reportText"] = ("Eli Lilly and Company Common Stock is estimated to "
                                            "report earnings on  10/30/2026.")
    f.upsert(f.normalise(raw))
    assert conn.execute("SELECT COUNT(*) FROM results_dates").fetchone()[0] == 2
    snap = conn.execute("SELECT payload FROM snapshots WHERE source = 'results_dates_nasdaq'"
                        ).fetchone()
    assert json.loads(snap["payload"])["results_date"] == "2026-10-29"


def test_the_fetcher_asks_for_the_adr_and_a_page_with_no_date_writes_nothing(book):
    path, conn = book
    asked = []
    f = ResultsDatesNasdaqFetcher("ROG", path, get=lambda url: asked.append(url) or
                                  json.dumps({"data": None}))
    assert f.normalise(f.fetch()) == [] and "RHHBY" in asked[0]


def test_a_refusal_is_a_soft_error(book):
    path, _ = book

    def refused(url):
        raise OSError("timed out")
    got = ResultsDatesNasdaqFetcher("LLY", path, get=refused).run()
    assert got.rows_fetched == 0 and got.errors


def test_the_companys_own_day_stands_ahead_of_nasdaqs(book):
    path, conn = book
    conn.execute("INSERT INTO results_dates (company_id, results_date, projected, said,"
                 " first_seen, last_seen) VALUES"
                 " (1, '2027-02-03', 1, 'projected', '2026-12-22', '2026-12-22'),"
                 " (2, '2027-02-04', 1, 'projected', '2026-12-22', '2026-12-22')")
    _release(conn, 2, "Bristol Myers Squibb to Report Results for Fourth Quarter 2026 on"
                      " February 2, 2027")
    got = {r["ticker"]: r for r in W.results_days(conn, TODAY)}
    assert (got["BMY"]["date"], got["BMY"]["firm"]) == ("2027-02-02", W.FIRM_DAY)
    assert got["BMY"]["what"] == "Fourth quarter 2026 results"
    assert (got["LLY"]["date"], got["LLY"]["firm"]) == ("2027-02-03", W.PROJECTED)
    assert got["LLY"]["source_url"].endswith("/lly/earnings")


@pytest.mark.parametrize("title, day", [
    ("Biogen to Report Fourth Quarter and Full Year 2026 Financial Results February 4, 2027",
     "2027-02-04"),
    # No year: the first such day on or after the release.
    ("Vaxcyte to Report Fourth Quarter Financial Results on February 24", "2027-02-24"),
    # A clinical result is not a results day, and two days name neither.
    ("Krystal Biotech to Announce Clinical Results from HALITE-1 Study on January 5", None),
    ("Acme to Report Fourth Quarter Results February 4 and Host a Call February 5", None),
    ("Acme Reports Fourth Quarter 2026 Results", None),
])
def test_a_results_day_is_read_only_from_a_headline_that_gives_one(book, title, day):
    path, conn = book
    _release(conn, 2, title)
    assert [r["date"] for r in W.results_days(conn, TODAY)] == ([day] if day else [])


def test_a_conference_slot_takes_the_headlines_day_or_the_meetings_days(book):
    path, conn = book
    meeting = {"kind": "conference", "ticker": None, "date": "2027-01-11", "match": "J.P. Morgan",
               "what": "J.P. Morgan Healthcare Conference", "firm": W.STATED,
               "source_url": "https://x.test/jpm", "window": ["2027-01-11", "2027-01-14"]}
    mine = {"kind": "conference", "ticker": "LLY", "match": "J.P. Morgan"}
    _release(conn, 1, "Lilly to Present at the J.P. Morgan Healthcare Conference")
    _release(conn, 2, "Bristol to Present at the J.P. Morgan 2027 Healthcare Conference on"
                      " January 12")
    _release(conn, 3, "Roche to Present at the J.P. Morgan Healthcare Conference")
    _release(conn, 3, "Roche to Present at the J.P. Morgan Healthcare Conference", "2025-12-20")
    got = {r["ticker"]: r for r in W.conferences(conn, TODAY, [meeting, mine])}
    assert set(got) == {"BMY", "ROG"}                 # LLY has a row of its own
    assert got["BMY"]["window"] == ["2027-01-12"] * 2 and got["BMY"]["firm"] == W.FIRM_DAY
    assert got["ROG"]["window"] == meeting["window"] and got["ROG"]["firm"] == W.STATED
