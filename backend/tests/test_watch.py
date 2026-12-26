"""The watch: a look at press feeds and filing lists between refreshes.

What has to hold: a quiet hour writes nothing, something new is written and then read,
a source that fails costs only itself, the pass stands aside for a refresh, and what
the regulators' feeds gave the Mac is not new again after the morning swap.
"""

import datetime as dt

import pytest

import db
import watch
from fetchers.news_fda import NewsFdaFetcher, carry_feeds

TODAY = dt.date(2026, 11, 23)


class Feed:
    """A stand-in fetcher: answers from a list and records what it was asked to write."""

    written = []

    def __init__(self, rows, kind, ticker, db_path, fail=None):
        self.rows, self.kind, self.ticker, self.db_path, self.fail = rows, kind, ticker, db_path, fail

    def fetch(self):
        if self.fail:
            raise self.fail
        return self.rows

    def normalise(self, raw):
        return list(raw)

    def snapshot(self, rows):
        Feed.written.append(("snapshot", self.ticker, self.kind, len(rows)))

    def upsert(self, rows):
        conn = db.get_connection(self.db_path)
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?", (self.ticker,)).fetchone()[0]
        for r in rows:
            if self.kind == "press":
                conn.execute("INSERT OR IGNORE INTO news (company_id, source, title, url, published_at)"
                             " VALUES (?, 'press_ir', ?, ?, ?)", (company, r["title"], r["url"], r["published"]))
            else:
                conn.execute("INSERT OR IGNORE INTO filings (company_id, form_type, filed_date, accession,"
                             " title, url) VALUES (?, '8-K', ?, ?, 'Other events', 'u')",
                             (company, r["filed_date"], r["accession"]))
        conn.commit()
        conn.close()
        Feed.written.append(("upsert", self.ticker, self.kind, len(rows)))


@pytest.fixture
def book(tmp_path):
    Feed.written = []
    path = str(tmp_path / "w.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, cik, is_sec_filer, ir_rss_url)"
                 " VALUES (1, 'AAA', 'Aaa', '0000000001', 1, 'https://example.test/rss')")
    conn.execute("INSERT INTO companies (id, ticker, name, cik, is_sec_filer, ir_rss_url)"
                 " VALUES (2, 'BBB', 'Bbb', NULL, 0, NULL)")
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'Old release', 'https://example.test/old', '2026-11-01')")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title, url)"
                 " VALUES (1, '8-K', '2026-11-01', '0001-26-000001', 'Other events', 'u')")
    conn.commit()
    conn.close()
    return path


def _maker(answers, fail=None):
    def make(factory, ticker, db_path):
        kind = ("fda" if ticker == "FDA" else "ema" if ticker == "EMA" else
                "press" if factory.__name__ == "PressIrFetcher" else "filings")
        return Feed(answers.get((ticker, kind), []), kind, ticker, db_path,
                    fail=(fail or {}).get((ticker, kind)))
    return make


OLD_PRESS = {"company_id": 1, "title": "Old release", "url": "https://example.test/old",
             "published": "2026-11-01"}
OLD_FILING = {"accession": "0001-26-000001", "filed_date": "2026-11-01"}


def test_only_a_company_with_a_feed_or_a_filing_list_is_asked(book):
    conn = db.get_connection(book)
    got = [(t, k) for t, k, _f in watch.sources(conn)]
    conn.close()
    # FDA's own feeds once for the whole book, then each company's (stage 3).
    assert got == [("FDA", "fda"), ("EMA", "ema"), ("AAA", "press"), ("AAA", "filings")]


def test_a_quiet_hour_writes_nothing_and_reads_nothing(book, monkeypatch):
    """Most hours. The feed and the filing list answer with what the book already holds,
    so nothing is snapshotted, nothing upserted, and the readers are not run."""
    monkeypatch.setattr(watch, "read", lambda *a, **k: pytest.fail("the readers ran"))
    answers = {("AAA", "press"): [OLD_PRESS], ("AAA", "filings"): [OLD_FILING]}
    out = watch.run(book, today=TODAY, make=_maker(answers), pause=0,
                    refresh_in_flight=lambda: False)
    assert out["look"]["asked"] == 4 and out["look"]["new"] == {"press": 0, "filings": 0}
    assert Feed.written == [] and "read" not in out
    assert "nothing new" in watch.sentence(out)


def test_something_new_is_written_and_then_read(book, monkeypatch):
    seen = {}
    monkeypatch.setattr(watch, "read", lambda db_path, today=None: seen.setdefault(
        "read", {"errors": []}))
    new = {"company_id": 1, "title": "AAA drug meets its primary endpoint",
           "url": "https://example.test/new", "published": "2026-11-23"}
    answers = {("AAA", "press"): [OLD_PRESS, new], ("AAA", "filings"): [OLD_FILING]}
    out = watch.run(book, today=TODAY, make=_maker(answers), pause=0,
                    refresh_in_flight=lambda: False)
    assert out["look"]["new"] == {"press": 1, "filings": 0}
    assert out["look"]["by_company"] == {"AAA": {"press": 1}}
    # The whole answer goes to the fetcher's own write path; the filing list is untouched.
    assert Feed.written == [("snapshot", "AAA", "press", 2), ("upsert", "AAA", "press", 2)]
    assert "read" in seen and "1 new releases and 0 new filings" in watch.sentence(out)
    # And the next look finds it on file.
    Feed.written = []
    again = watch.look(book, make=_maker(answers), pause=0)
    assert again["new"] == {"press": 0, "filings": 0} and Feed.written == []


def test_a_release_listed_at_a_second_address_is_not_new(book, monkeypatch):
    """AstraZeneca's feed lists a release and its social card as two items. The write
    path keeps one, so asked by address alone the other looked new on every pass, and
    every pass wrote a snapshot and ran every reader over a feed that had not moved."""
    monkeypatch.setattr(watch, "read", lambda *a, **k: pytest.fail("the readers ran"))
    card = {"company_id": 1, "title": "Old release", "url": "https://example.test/old-social",
            "published": "2026-11-02"}
    answers = {("AAA", "press"): [OLD_PRESS, card], ("AAA", "filings"): [OLD_FILING]}
    out = watch.run(book, today=TODAY, make=_maker(answers), pause=0,
                    refresh_in_flight=lambda: False)
    assert out["look"]["new"] == {"press": 0, "filings": 0} and Feed.written == []


def test_the_pass_reports_what_it_closed_and_nothing_the_morning_did(book, monkeypatch):
    """A resolution is dated by the day, and the refresh that ran this morning shares
    the day. Reported by date, a pass that closed one gate claimed all of the morning's."""
    conn = db.get_connection(book)
    for cid, title in ((1, "Morning readout"), (2, "Afternoon readout")):
        conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date,"
                     " date_confidence, title, status) VALUES (?, 1, 'data readout',"
                     " '2026-11-20', 'confirmed', ?, 'pending')", (cid, title))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source,"
                 " resolved_at) VALUES (1, 'met', '2026-11-20', 'hand', '2026-11-23')")
    conn.commit()
    conn.close()

    def reading(db_path, today=None):
        c = db.get_connection(db_path)
        c.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source,"
                  " resolved_at) VALUES (2, 'missed', '2026-11-23', 'posted:press', '2026-11-23')")
        c.commit()
        c.close()
        return {"errors": []}
    monkeypatch.setattr(watch, "read", reading)
    new = {"accession": "0001-26-000003", "filed_date": "2026-11-23"}
    out = watch.run(book, today=TODAY, pause=0, refresh_in_flight=lambda: False,
                    make=_maker({("AAA", "press"): [OLD_PRESS], ("AAA", "filings"): [OLD_FILING, new]}))
    assert [(c["title"], c["outcome"]) for c in out["closed"]] == [("Afternoon readout", "missed")]
    assert watch.sentence(out).endswith("closed AAA data readout missed")


def test_a_source_that_fails_costs_only_itself(book, monkeypatch):
    monkeypatch.setattr(watch, "read", lambda db_path, today=None: {"errors": []})
    new = {"accession": "0001-26-000002", "filed_date": "2026-11-23"}
    answers = {("AAA", "filings"): [OLD_FILING, new]}
    out = watch.run(book, today=TODAY, pause=0, refresh_in_flight=lambda: False,
                    make=_maker(answers, fail={("AAA", "press"): OSError("feed refused")}))
    assert out["look"]["new"] == {"press": 0, "filings": 1}
    assert out["look"]["errors"] == ["AAA press: OSError: feed refused"]
    assert "1 steps did not answer" in watch.sentence(out)


def test_the_watch_stands_aside_for_a_refresh(book):
    out = watch.run(book, today=TODAY, pause=0, refresh_in_flight=lambda: True,
                    make=lambda *a: pytest.fail("a source was asked during a refresh"))
    assert "a refresh is running" in out["skipped"] and "look" not in out
    assert watch.sentence(out).startswith("watch stood aside")


def test_a_reader_that_fails_costs_only_its_own_step(book, monkeypatch):
    import catalyst_outcomes
    import landed_readouts
    import pdufa
    import press_readouts
    import submissions
    import trial_readouts
    calls = []

    def ok(name, value=None):
        def step(*a, **k):
            calls.append(name)
            return value if value is not None else {"found": 0}
        return step

    def broken(*a, **k):
        raise RuntimeError("no model key")
    monkeypatch.setattr(trial_readouts, "extract", broken)
    monkeypatch.setattr(press_readouts, "extract", ok("press"))
    monkeypatch.setattr(landed_readouts, "run", ok("landed", {"landed": 1, "note": "x"}))
    monkeypatch.setattr(catalyst_outcomes, "resolve", ok("resolve", {"met": 1, "open": 3}))
    monkeypatch.setattr(pdufa, "extract", ok("pdufa"))
    monkeypatch.setattr(submissions, "derive", ok("submissions"))
    out = watch.read(book, today=TODAY)
    assert out["errors"] == ["trial_readouts: RuntimeError: no model key"]
    # The resolver runs again once the decision dates are read: an acceptance closes a
    # filing gate and is on file only after pdufa has read the filing.
    assert calls == ["press", "landed", "resolve", "pdufa", "resolve", "submissions"]
    assert out["landed_readouts"] == {"landed": 1} and out["catalyst_outcomes"] == {"met": 1, "open": 3}


def test_the_timer_is_off_at_nought_and_under_the_suite(monkeypatch):
    assert watch.minutes() == 0 and watch.start() is False        # conftest switches it off
    monkeypatch.setenv("ER_TOOL_WATCH_MINUTES", "30")
    assert watch.minutes() == 30
    monkeypatch.setenv("ER_TOOL_WATCH_MINUTES", "soon")
    assert watch.minutes() == watch.DEFAULT_MINUTES
    assert watch.status()["last"] is None or isinstance(watch.status()["last"], dict)


# --- the watch as a process of its own (2026-12-08) ---------------------------------
def test_each_pass_is_logged_outside_the_book_and_status_reads_it(book, monkeypatch, tmp_path):
    log = tmp_path / "logs" / "watch.ndjson"
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(log))
    monkeypatch.setattr(watch, "run", lambda db_path=None: {
        "started_at": "2026-12-08T14:00:00Z", "skipped": None, "seconds": 1.0,
        "look": {"asked": 2, "new": {"press": 0, "filings": 0}, "errors": []}})
    watch._state["last"] = None
    watch.run_once(book)
    watch._state["last"] = None              # as another process sees it: memory empty
    got = watch.status()
    assert got["last_logged"]["asked"] == 2 and "nothing new" in got["last_sentence"]
    assert got["minutes_since_last"] is not None and got["minutes_since_last"] < 5
    assert len(log.read_text().splitlines()) == 1


def test_a_second_process_stands_aside_while_a_pass_holds_the_lock(book, monkeypatch, tmp_path):
    import fcntl
    log = tmp_path / "watch.ndjson"
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(log))
    monkeypatch.setattr(watch, "run", lambda db_path=None: pytest.fail("ran under the lock"))
    with open(tmp_path / "watch.lock", "a") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        out = watch.run_once(book)
    assert "another process" in out["skipped"]


def test_a_pass_that_died_before_reading_is_read_by_the_next(book, monkeypatch, tmp_path):
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(tmp_path / "watch.ndjson"))
    (tmp_path / "watch.unread").write_text("2026-12-08T13:12:09Z")
    seen = {}
    monkeypatch.setattr(watch, "read", lambda db_path, today=None: seen.setdefault(
        "read", {"errors": []}))
    answers = {("AAA", "press"): [OLD_PRESS], ("AAA", "filings"): [OLD_FILING]}
    out = watch.run(book, today=TODAY, make=_maker(answers), pause=0,
                    refresh_in_flight=lambda: False)
    assert "read" in seen and out["carried_over"] is True
    assert not (tmp_path / "watch.unread").exists()


def test_the_api_timer_stays_off_when_the_watch_runs_apart(monkeypatch):
    monkeypatch.setenv("ER_TOOL_WATCH_MINUTES", "30")
    monkeypatch.setenv("ER_TOOL_WATCH_EXTERNAL", "1")
    assert watch.start() is False


def test_loop_stops_between_passes_when_the_code_changes(monkeypatch):
    import watch
    passes = []
    monkeypatch.setattr(watch, "tick", lambda db_path, state: passes.append(1) or [])
    monkeypatch.setattr(watch, "TICK_S", 0)
    stamps = iter([1.0, 1.0, 2.0])
    monkeypatch.setattr(watch, "code_stamp", lambda root=None: next(stamps))
    assert watch.loop(ticks=5) == watch.CODE_CHANGED
    assert len(passes) == 2          # the pass under way finished first


def test_loop_runs_on_while_the_code_stands(monkeypatch):
    import watch
    monkeypatch.setattr(watch, "tick", lambda db_path, state: [])
    monkeypatch.setattr(watch, "TICK_S", 0)
    monkeypatch.setattr(watch, "code_stamp", lambda root=None: 1.0)
    assert watch.loop(ticks=3) == 0


def test_code_stamp_reads_the_newest_module(tmp_path):
    import os
    import watch
    (tmp_path / "fetchers").mkdir()
    old, new = tmp_path / "a.py", tmp_path / "fetchers" / "b.py"
    old.write_text("")
    new.write_text("")
    os.utime(old, (100, 100))
    os.utime(new, (200, 200))
    (tmp_path / "notes.txt").write_text("")
    os.utime(tmp_path / "notes.txt", (900, 900))
    assert watch.code_stamp(tmp_path) == 200


def test_a_release_held_undated_is_handed_back_to_be_dated(book):
    """A release the book holds with no date, which the feed now dates, goes to the write
    path, which dates it (press_releases.record); dated, it is old news again."""
    conn = db.get_connection(book)
    conn.execute("UPDATE news SET published_at = NULL WHERE url = 'https://example.test/old'")
    assert watch._unseen(conn, "press", [OLD_PRESS]) == [OLD_PRESS]
    assert watch._unseen(conn, "press", [{**OLD_PRESS, "published": None}]) == []
    conn.execute("UPDATE news SET published_at = '2026-11-01'"
                 " WHERE url = 'https://example.test/old'")
    assert watch._unseen(conn, "press", [OLD_PRESS]) == []
    conn.close()


# --- what the watch read survives the morning swap (news_fda.carry_feeds) --------------

class FdaFeed(NewsFdaFetcher):
    """FDA's own fetcher, its feeds answering from a list: the real normalise, snapshot
    and write path, so what the Mac's watch writes is what the carry has to take across."""

    def __init__(self, db_path, items):
        super().__init__(db_path)
        self.items = items

    def fetch(self):
        return [dict(i) for i in self.items]


FDA_ITEMS = [
    {"title": "FDA approves Aaadrug for adults with a rare disease", "summary": "",
     "url": "https://www.fda.gov/news-events/aaadrug", "published": "2026-12-22",
     "feed": "fda_press"},
    {"title": "Drug Safety Communication on an older medicine", "summary": "",
     "url": "https://www.fda.gov/drugs/safety-notice", "published": "2026-12-21",
     "feed": "fda_safety"},
    {"title": "Novel Drug Approvals for 2026", "summary": "",
     "url": "https://www.fda.gov/drugs/novel-approvals", "published": "2026-12-18",
     "feed": "fda_drugs"},
]


def _fda(items=FDA_ITEMS):
    return lambda factory, ticker, db_path: FdaFeed(db_path, items)


def _regulator_book(path, ids=(("AAA", 1),)):
    db.init(path)
    conn = db.get_connection(path)
    for ticker, cid in ids:
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     (cid, ticker, ticker.title() + "drug Inc"))
    conn.commit()
    conn.close()
    return path


def _carry(local_path, new_path) -> int:
    local, new = db.get_connection(local_path), db.get_connection(new_path)
    try:
        got = carry_feeds(local, new)
        new.commit()
        return got
    finally:
        local.close()
        new.close()


def _bytes(path) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


def test_after_a_swap_the_fda_items_the_mac_read_are_not_new_again(tmp_path, monkeypatch):
    """2026-12-25. The published book held none of the FDA items the Mac's watch had read,
    since the run's own read of FDA's feeds stored nothing from 2026-12-10, and the swap
    carried their sightings but not their rows. The watch asks the rows, so the first pass
    after each swap found 29 items new, wrote them again and ran every reader."""
    mac = _regulator_book(str(tmp_path / "mac.db"))
    published = _regulator_book(str(tmp_path / "published.db"))
    # The Mac's watch reads FDA's feeds through FDA's own write path.
    assert watch.look(mac, make=_fda(), pause=0, only={"FDA"})["new"]["fda"] == 3
    # The swap as it was: the published book in place, and the first pass finds all three.
    before = str(tmp_path / "before.db")
    with open(before, "wb") as handle:
        handle.write(_bytes(published))
    assert watch.look(before, make=_fda(), pause=0, only={"FDA"})["new"]["fda"] == 3
    # With the carry the first pass finds nothing, reads nothing and leaves the book as it was.
    assert _carry(mac, published) == 3
    monkeypatch.setattr(watch, "read", lambda *a, **k: pytest.fail("the readers ran"))
    untouched = _bytes(published)
    out = watch.run(published, make=_fda(), pause=0, only={"FDA"}, deals_too=False,
                    refresh_in_flight=lambda: False)
    assert out["look"]["new"] == {"press": 0, "filings": 0} and "read" not in out
    assert _bytes(published) == untouched
    # A second carry adds nothing.
    assert _carry(mac, published) == 0


def test_the_carry_takes_only_the_regulators_rows_the_new_book_lacks(tmp_path):
    """FDA's and EMA's rows go across as written; the company by its ticker, since each
    book numbers its own; the new book's row stands where both hold the address; a
    company's release stays behind, for the watch's own write to file its change."""
    mac = _regulator_book(str(tmp_path / "mac.db"), ids=(("AAA", 1), ("ZZZ", 3)))
    published = _regulator_book(str(tmp_path / "published.db"), ids=(("AAA", 7),))
    conn = db.get_connection(mac)
    rows = [(1, "fda_drugs", "Aaadrug approved", "https://fda.test/a", "2026-12-22"),
            (None, "fda_safety", "Safety notice", "https://fda.test/b", "2026-12-21"),
            (3, "ema", "Zzzdrug: positive CHMP opinion", "https://ema.test/c", "2026-12-12"),
            (1, "press_ir", "Aaa announces results", "https://aaa.test/d", "2026-12-23"),
            (None, "fda_press", "The Mac's title", "https://fda.test/e", "2026-12-20")]
    conn.executemany("INSERT INTO news (company_id, source, title, url, published_at,"
                     " fetched_at) VALUES (?, ?, ?, ?, ?, '2026-12-22 10:25:05')", rows)
    conn.commit()
    conn.close()
    conn = db.get_connection(published)
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (NULL, 'fda_press', 'The run''s title', 'https://fda.test/e',"
                 " '2026-12-20')")
    conn.commit()
    conn.close()

    assert _carry(mac, published) == 3
    conn = db.get_connection(published)
    got = {r["url"]: dict(r) for r in conn.execute(
        "SELECT company_id, source, title, url, published_at, fetched_at FROM news")}
    conn.close()
    assert got["https://fda.test/a"]["company_id"] == 7
    assert got["https://fda.test/a"]["fetched_at"] == "2026-12-22 10:25:05"
    assert got["https://fda.test/b"]["company_id"] is None
    assert got["https://ema.test/c"]["company_id"] is None      # no ZZZ in the new book
    assert "https://aaa.test/d" not in got
    assert got["https://fda.test/e"]["title"] == "The run's title"


def test_a_book_without_the_news_table_carries_nothing(tmp_path):
    import sqlite3
    mac = _regulator_book(str(tmp_path / "mac.db"))
    bare = sqlite3.connect(str(tmp_path / "bare.db"))
    local = db.get_connection(mac)
    try:
        assert carry_feeds(local, bare) == 0
    finally:
        local.close()
        bare.close()
