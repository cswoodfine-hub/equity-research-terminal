"""One identity for each piece of news, and the times it was published and first seen.

Stage 1 of docs/plans/2026-12-08-backend-for-news-pipeline.md. The cases: the same story
keyed the same in two books; first sight kept, never moved later; the Mac's ledger
merged into the published book at the swap instead of being dropped; a rule's step that
crossed books still found, and undone, by the event it acted on.
"""
import datetime as dt

import assumptions
import catalyst_outcomes as CO
import db
import events as E
import local_edits as L
from test_reopen import SENTENCE, TODAY, _book, _pos


def test_the_same_story_has_the_same_key_whatever_book_or_address_form():
    a = E.event_id(url="https://IR.Example.com/news/123/?utm_source=x#top")
    b = E.event_id(url="https://ir.example.com/news/123")
    assert a == b and a.startswith("url:")
    assert E.event_id(accession="0001-26-1") == "filing:0001-26-1"
    # A press reader's row number is never a key.
    assert E.event_id(accession="news:42", url=None) is None


def test_first_sight_is_written_once_and_the_earlier_sight_wins_a_merge(tmp_path):
    one, two = str(tmp_path / "mac.db"), str(tmp_path / "pub.db")
    db.init(one), db.init(two)
    mac, pub = db.get_connection(one), db.get_connection(two)
    key = E.observe(mac, kind="filing", source="edgar", ticker="AAA", accession="A-1",
                    published_at="2026-12-08T12:04:46Z", seen_by="watch@mac",
                    seen_at="2026-12-08T12:06:00Z")
    E.observe(mac, kind="filing", source="edgar", accession="A-1", seen_by="refresh@mac",
              seen_at="2026-12-09T06:08:00Z")                     # later: changes nothing
    E.observe(pub, kind="filing", source="edgar", accession="A-1", seen_by="refresh@runner",
              seen_at="2026-12-09T06:08:00Z")
    E.mark_read(pub, key, "2026-12-09T06:17:00Z")
    assert E.merge(mac, pub) == 1
    row = pub.execute("SELECT * FROM news_events WHERE event_id = ?", (key,)).fetchone()
    assert row["first_seen_at"] == "2026-12-08T12:06:00Z" and row["seen_by"] == "watch@mac"
    assert row["read_at"] == "2026-12-09T06:17:00Z"          # a blank is filled, never moved
    assert E.merge(mac, pub) == 0                              # idempotent
    got = E.latency(pub, "2026-12-01")["filing"]
    assert got["published_to_seen"]["n"] == 1 and got["published_to_seen"]["median_h"] < 0.1


def test_a_release_keeps_its_time_of_day():
    import press_releases
    assert press_releases.as_timestamp("Wed, 02 Dec 26 07:30:00 -0500") == \
        "2026-12-02T07:30:00-05:00"
    assert press_releases.as_timestamp("2026-12-02") is None   # a day is not a moment


def test_a_rule_step_carried_to_the_other_book_is_undone_by_its_event(tmp_path):
    """The PepGen round trip. The Mac steps the odds on an event, the step travels in the
    edit files, the published book takes it, and a reopening there finds the step by
    the event and puts the odds back. Until 2026-12-08 the trip dropped trigger_ref and
    the reopening left the odds stepped."""
    key = E.event_id(url="https://sec.gov/x.htm")
    mac_path = str(tmp_path / "mac.db")
    mac = _book(mac_path, stepped=False)
    assumptions.save(mac, 7, [{"key": "pos", "value": 0.460377,
                               "source": "catalyst 9 resolved met"}],
                     reason="readout", trigger_ref="catalyst:9", event_id=key,
                     rule_id="readout_step", rationale="stepped to pos_success on resolution")
    mac.execute("UPDATE catalyst_resolutions SET event_id = ? WHERE catalyst_id = 9", (key,))
    mac.commit()
    edit = mac.execute("SELECT origin, rule_id FROM assumption_edits WHERE reason = 'readout'"
                       ).fetchone()
    assert (edit["origin"], edit["rule_id"]) == ("rule", "readout_step")
    mac.close()
    edits, res = tmp_path / "edits.csv", tmp_path / "res.csv"
    L.export(mac_path, edits, res)
    text = edits.read_text()
    assert "catalyst:9" in text and key in text and "readout_step" in text

    pub_path = str(tmp_path / "pub.db")
    pub = _book(pub_path, status="pending", stepped=False)
    L.apply(pub, edits, res)
    pub.commit()
    assert pub.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()[0] == "met"
    assert _pos(pub) == 0.460377
    carried = pub.execute("SELECT trigger_ref, event_id, origin FROM assumption_edits"
                          " WHERE reason = 'readout' ORDER BY id DESC").fetchone()
    assert tuple(carried) == ("catalyst:9", key, "rule")
    pub.close()
    got = CO.reopen(pub_path, 9, "a cohort, not the study", changed_by="analyst", today=TODAY)
    assert got["pos"] == {"from": 0.460377, "to": 0.123381}


def test_an_unknown_row_does_not_close_a_catalyst_met(tmp_path):
    """The carry wrote the Mac's status, not the row's outcome: an unknown row for a
    catalyst later met on the Mac closed it met with no met resolution behind it."""
    pub = _book(str(tmp_path / "pub.db"), status="pending", stepped=False)
    res = tmp_path / "res.csv"
    # A stopped study's "unknown": the calendar's own is no longer carried onto a readout
    # the book holds open (local_edits.AUTOMATIC_UNKNOWN, SM-7).
    L._write(res, L.RES_FIELDS, [{"ticker": "PEPG", "title": "Phase 2, FREEDOM2",
                                   "expected_date": "2027-03", "outcome": "unknown",
                                   "status": "met", "resolved_at": "2026-11-09",
                                   "source": "registry:stopped"}])
    L._write(tmp_path / "edits.csv", L.EDIT_FIELDS, [])
    L.apply(pub, tmp_path / "edits.csv", res)
    assert pub.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()[0] == "unknown"


def test_a_watch_pass_stamps_its_sightings_as_the_watch():
    with E.passing("watch"):
        assert E.seen_by().startswith("watch@")
    assert E.seen_by().startswith("refresh@")


def test_a_reader_row_stamps_its_event_read(tmp_path):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA')")
    conn.execute("INSERT INTO news (id, company_id, source, title, url, published_at)"
                 " VALUES (5, 1, 'press_ir', 't', 'https://ir.example.com/r/5', '2026-12-08')")
    E.observe(conn, kind="filing", source="edgar", accession="A-9", seen_at="2026-12-08T12:00:00Z")
    E.observe(conn, kind="release", source="press_ir", url="https://ir.example.com/r/5",
              seen_at="2026-12-08T12:01:00Z")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, outcome, event_date,"
                 " fetched_at) VALUES ('A-9', 1, 'none', '2026-12-08', datetime('now'))")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, outcome, event_date,"
                 " fetched_at) VALUES ('news:5', 1, 'positive', '2026-12-08', datetime('now'))")
    assert E.sweep_read(conn) == 2
    assert conn.execute("SELECT COUNT(*) FROM news_events WHERE read_at IS NOT NULL"
                        ).fetchone()[0] == 2
    assert E.sweep_read(conn) == 0
