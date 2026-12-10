"""EDGAR's latest-filings feed as the watch's one-minute tripwire (edgar_feed.py)."""
import datetime as dt
import pathlib

import db
import edgar_feed as EF

FIX = pathlib.Path(__file__).parent / "fixtures" / "edgar_getcurrent_8k.xml"


def test_the_feed_gives_the_filer_the_accession_and_the_items():
    got = EF.parse(FIX.read_text(encoding="iso-8859-1"))
    assert [e["cik"] for e in got] == [1329842, 200406]
    jnj = got[1]
    assert jnj["accession"] == "0000200406-26-000099" and jnj["form"] == "8-K"
    assert jnj["items"] == ["8.01"] and jnj["updated"] == "2026-12-08T07:04:46-05:00"


def test_only_a_covered_filer_with_a_filing_the_book_lacks_trips_it(tmp_path):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, cik, is_sec_filer)"
                 " VALUES (1, 'JNJ', 'Johnson & Johnson', 200406, 1)")
    conn.commit()
    entries = EF.parse(FIX.read_text(encoding="iso-8859-1"))
    assert EF.tripped(conn, entries) == {"JNJ": ["0000200406-26-000099"]}
    conn.execute("INSERT INTO filings (company_id, form_type, accession, url, source)"
                 " VALUES (1, '8-K', '0000200406-26-000099', 'u', 'edgar')")
    assert EF.tripped(conn, entries) == {}


def test_edgar_is_open_on_weekdays_in_new_york_hours():
    utc = dt.timezone.utc
    assert EF.is_open(dt.datetime(2026, 12, 8, 13, 0, tzinfo=utc))        # Tue 08:00 ET
    assert not EF.is_open(dt.datetime(2026, 12, 8, 4, 0, tzinfo=utc))     # Mon 23:00 ET
    assert not EF.is_open(dt.datetime(2026, 12, 12, 15, 0, tzinfo=utc))   # Saturday
