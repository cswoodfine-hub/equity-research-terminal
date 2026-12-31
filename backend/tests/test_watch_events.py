"""The weekly task's rows for events no feed carries: what is refused, that the register is
only added to, and that Reverse gives the row before it back (watch_events.py)."""
import datetime as dt
import json

import pytest

import company_events
import db
import news_value
import one_writer
import review
import watch_dates as W
import watch_events as WE

TODAY = dt.date(2026, 12, 23)
PAGE = ("BMS announced that it will present at the J.P. Morgan Healthcare Conference on "
        "Monday, January 11, 2027, at 9:00 a.m. PT.")
DRAFT = {"ticker": "BMY", "signal": "Management", "kind": "conference", "date": "2027-01-11",
         "firm": "firm day", "what": "Presents at the J.P. Morgan Healthcare Conference",
         "why": "First guidance for the year", "source_url": "https://x.test/bmy",
         "review_by": "2027-01-08", "quote": PAGE[20:110], "second_read": {"agree": True}}


@pytest.fixture
def book(tmp_path):
    path, root = str(tmp_path / "w.db"), tmp_path / "data"
    root.mkdir()
    (root / WE.REGISTER).write_text(
        "ticker,signal,kind,date,width,end,firm,what,why,match,source_url,checked_on,"
        "review_by,outcome,happened_on,reviewed\n")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BMY', 'Bristol')")
    conn.commit()
    yield path, root, conn
    conn.close()


def _add(book, today=TODAY, page=PAGE, **change):
    path, root, _ = book
    return WE.add({**DRAFT, **change}, path, today, get=lambda url: page, root=root)


def _shown(book, today=TODAY):
    return W.no_feed(today, book[1] / WE.REGISTER, book[2])


@pytest.mark.parametrize("change, why", [
    ({"ticker": "XXXX"}, "not a covered company"),
    ({"kind": "PDUFA"}, "a register of its own"),
    ({"firm": "certain"}, "firm must be one of"),
    ({"date": "Q1 2027"}, "not a day"),
    ({"date": "2031-01-01"}, "three years"),
    ({"source_url": ""}, "no https source"),
    ({"review_by": "2027-06-01"}, "within 60 days"),
    ({"quote": "BMS will present at the conference on January 12, 2027"}, "not on the page"),
    ({"second_read": {"agree": False, "why": "the day is the 12th"}}, "the day is the 12th"),
    ({"outcome": "held", "happened_on": "2027-01-11"}, "not after today"),
    ({"why": "First guidance \u2014 for the year"}, "em dash"),
])
def test_a_draft_that_fails_a_check_writes_nothing(book, change, why):
    got = _add(book, **change)
    assert got["status"] == "refused" and why in got["why"]
    assert _shown(book) == [] and review.unreviewed(book[2]) == []


def test_a_row_is_shown_at_once_and_marked_until_a_person_reads_it(book):
    path, root, conn = book
    assert _add(book)["status"] == "written"
    (row,) = _shown(book)
    assert row["unreviewed"] is True and row["date"] == "2027-01-11"
    (item,) = review.unreviewed(conn)
    assert item["ticker"] == "BMY" and "J.P. Morgan" in item["what"]
    news_value.act(item["key"], "stands", "analyst", None, path)
    assert _shown(book)[0]["unreviewed"] is False
    assert _add(book)["status"] == "held"                       # the same day, the same row


def test_a_later_row_replaces_the_one_before_and_reverse_gives_it_back(book):
    path, root, conn = book
    _add(book)
    later = dt.date(2027, 1, 12)
    assert _add(book, today=later, outcome="presented", happened_on="2027-01-11")[
        "status"] == "written"
    (row,) = _shown(book, later)
    assert (row["status"], row["outcome"]) == ("landed", "presented")
    assert len(company_events.register_rows(WE.REGISTER, root)) == 2
    item = next(i for i in review.unreviewed(conn) if "presented" in i["what"])
    news_value.act(item["key"], "reverse", "analyst", "it was moved", path, root=root)
    assert [r["status"] for r in _shown(book, later)] == ["ahead"]


def test_a_second_look_that_finds_nothing_new_asks_for_no_review(book):
    _add(book)
    later = dt.date(2027, 1, 4)
    assert [r["what"] for r in WE.due(dt.date(2027, 1, 9), book[1])] == [DRAFT["what"]]
    assert _add(book, today=later, review_by="2027-01-20")["status"] == "checked"
    (row,) = _shown(book, dt.date(2027, 1, 9))
    assert row["checked_on"] == "2027-01-04" and "unchecked_since" not in row
    assert len(review.unreviewed(book[2])) == 1
    assert WE.due(dt.date(2027, 1, 9), book[1]) == []


def test_the_macs_rows_reach_the_published_book_once(book, tmp_path):
    path, root, conn = book
    _add(book)
    folder = tmp_path / "mac"
    folder.mkdir()
    (folder / "local_registers.ndjson").write_text(
        "".join(json.dumps(r) + "\n" for r in one_writer.registers(conn)))
    there, other = tmp_path / "there", str(tmp_path / "other.db")
    there.mkdir()
    (there / WE.REGISTER).write_text((root / WE.REGISTER).read_text().splitlines()[0] + "\n")
    db.init(other)
    their = db.get_connection(other)
    assert one_writer.apply(their, folder, there)["registers"] == 1
    assert one_writer.apply(their, folder, there)["registers"] == 0
    assert (there / WE.REGISTER).read_text() == (root / WE.REGISTER).read_text()
    their.close()
