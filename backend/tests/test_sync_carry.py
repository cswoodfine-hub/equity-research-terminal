"""The daily sync keeps the Mac's work instead of refusing the published book for it
(deploy/sync_book.py ``_carry``, backend/local_edits.py ``carry``).

On 2026-12-08 two hand edits waiting on a pull request (PepGen's odds after a wrong
readout was reopened, and a Pfizer prevalence) made the sync refuse both of the day's
books, so the terminal stayed on the 7th through a refresh and a pulse. What can go
wrong: the edit lost in the swap; the published book's other values overwritten by the
Mac's; a carried edit that the next sync no longer guards or the export no longer sees;
a reopened readout closed again by the swap.
"""

import importlib.util
import pathlib
import sys

import assumptions
import db
import local_edits as L

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sync_book", ROOT / "deploy" / "sync_book.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


def _book(path, status="met"):
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'PEPG', 'PepGen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES (7, 1, 'PGN-EDODM1')")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, status) VALUES (9, 1, 7, 'data readout', '2027-03', 'Phase 2, FREEDOM2', ?)",
                 (status,))
    assumptions.save(conn, 7, [{"key": "pos", "value": 0.460377, "source": "catalyst 9 resolved met"},
                               {"key": "cogs_pct", "value": 0.2, "source": "seed"}],
                     reason="initial_seed")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (9, 'met', '2026-11-10', '2026-11-24',"
                 " 'posted:filing', 'one dose cohort', 'b', 'one dose cohort')")
    conn.commit()
    return conn


def _no_api(body, log):
    return None


def _pos(path, key="pos"):
    conn = db.get_connection(path)
    try:
        return conn.execute("SELECT value FROM assumptions WHERE asset_id = 7 AND key = ?",
                            (key,)).fetchone()["value"]
    finally:
        conn.close()


def test_the_sync_carries_the_macs_edit_and_reopening_onto_the_new_book(tmp_path):
    mac, new = str(tmp_path / "mac.db"), str(tmp_path / "new.db.part")
    conn = _book(mac)
    assumptions.save(conn, 7, [{"key": "pos", "value": 0.123381, "source": "seed chain"}],
                     changed_by="analyst", reason="correction", rationale="reopened")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (9, 'reopened', '2026-11-10',"
                 " '2026-12-08', 'hand', 'a cohort, not the study', 'b', 'a cohort, not the study')")
    conn.execute("UPDATE catalysts SET status = 'pending' WHERE id = 9")
    conn.commit()
    conn.close()
    pub = _book(new)
    # The published book moved a value of its own that the Mac never touched.
    assumptions.save(pub, 7, [{"key": "cogs_pct", "value": 0.25, "source": "seed"}],
                     reason="seed_correction")
    pub.commit()
    pub.close()

    missing = S._unpublished(mac, new)
    assert [(a, k) for a, k, _t in missing] == [("PGN-EDODM1", "pos")]
    lines = []
    got = S._carry(mac, new, missing, lines.append, python=sys.executable, ask=_no_api)
    assert got["edits"]["written"] == 1 and got["resolutions"]["reopened"] == 1
    assert "1 hand edit(s) written" in lines[-1]
    # Nothing left for the guard to refuse, and the published book's own value stands.
    assert S._unpublished(mac, new) == []
    assert _pos(new) == 0.123381 and _pos(new, "cogs_pct") == 0.25
    conn = db.get_connection(new)
    assert conn.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()["status"] == "pending"
    # Still a hand edit there, so a later sync guards it and the export carries it up.
    assert [r["key"] for r in L.hand_edits(conn)] == ["pos"]
    conn.close()
    # The write-ahead log is folded in, so the rename moves the whole book.
    assert not pathlib.Path(new + "-wal").exists() or pathlib.Path(new + "-wal").stat().st_size == 0


def test_with_no_interpreter_the_guard_decides_as_before(tmp_path):
    lines = []
    assert S._carry("a", "b", [], lines.append, python=str(tmp_path / "none"),
                    ask=_no_api) is None
    assert "cannot be carried" in lines[0]


def test_the_running_api_carries_first_so_the_background_job_needs_no_icloud(tmp_path):
    # 2026-12-09: the launchd sync could not read the backend's interpreter in iCloud
    # Drive, so it asks the API, which runs under the app's job. No interpreter is needed.
    asked, lines = [], []

    def api(body, log):
        asked.append(body)
        return {"edits": {"written": 7, "same": 0}, "resolutions": {"closed": 1}}
    got = S._carry("/b/current.db", "/b/new.db.part", [("Wilserdly", "pos", "t")],
                   lines.append, python=str(tmp_path / "none"), ask=api)
    assert got["edits"]["written"] == 7 and "7 hand edit(s) written" in lines[-1]
    assert asked == [{"local": "/b/current.db", "new": "/b/new.db.part",
                      "pairs": [("Wilserdly", "pos")]}]


def test_the_api_carries_only_between_books_in_the_book_folder(tmp_path):
    import pytest
    books = tmp_path / "book"
    books.mkdir()
    mac, new = books / "mac.db", books / "new.db.part"
    conn = _book(str(mac))
    assumptions.save(conn, 7, [{"key": "pos", "value": 0.2, "source": "x"}],
                     changed_by="analyst", reason="correction", rationale="r")
    conn.commit()
    conn.close()
    _book(str(new)).close()
    outside = tmp_path / "other.db"
    _book(str(outside)).close()
    with pytest.raises(ValueError):
        L.carry_asked({"local": str(mac), "new": str(outside), "pairs": []}, books)
    with pytest.raises(ValueError):
        L.carry_asked({"local": str(books / "missing.db"), "new": str(new), "pairs": []}, books)
    got = L.carry_asked({"local": str(mac), "new": str(new), "pairs": [["PGN-EDODM1", "pos"]]},
                        books)
    assert got["edits"]["written"] == 1 and _pos(str(new)) == 0.2


def test_after_a_swap_every_company_is_valued_again_on_the_running_api(tmp_path):
    book = str(tmp_path / "new.db")
    _book(book).close()
    asked, lines = [], []

    def fetch(url, timeout=900):
        asked.append(url)
        return b"{}"

    assert S._rewarm(book, lines.append, fetch=fetch) == 1
    assert asked[0].endswith("/health")
    assert asked[1].endswith("/companies/PEPG/fair-value")
    assert "recomputed 1 of 1" in lines[-1]


def test_with_the_api_down_nothing_is_asked_after_the_health_check(tmp_path):
    def down(url, timeout=900):
        raise OSError("connection refused")

    assert S._rewarm(str(tmp_path / "x.db"), print, fetch=down) is None


def test_the_swap_waits_for_a_watch_pass_and_gives_up_in_time(tmp_path):
    import fcntl
    lock = tmp_path / "watch.lock"
    said = []
    held = S._watch_lock(said.append, lock, wait_s=1)
    assert held is not None                      # free: taken at once
    other = S._watch_lock(said.append, lock, wait_s=0)
    assert other is None and "without it" in said[-1]
    held.close()
    with open(lock, "a") as again:
        fcntl.flock(again, fcntl.LOCK_EX | fcntl.LOCK_NB)   # released when held closed


def test_each_sync_leaves_its_outcome_for_book_and_data(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(S, "BOOK_DIR", tmp_path)
    monkeypatch.setattr(S, "LAST", tmp_path / "sync_last.json")
    monkeypatch.setattr(S, "main", lambda argv, out=print: (out("x sync: not swapped: 1 hand edit"), 7)[1])
    assert S.record(["--kind", "pulse"], out=lambda m: None) == 7
    got = json.loads((tmp_path / "sync_last.json").read_text())
    assert got["kind"] == "pulse" and got["code"] == 7 and got["swapped"] is False
    assert "not swapped" in got["line"]


def test_the_swap_keeps_what_the_mac_read_and_the_log_says_so(tmp_path, monkeypatch):
    """Readout timing's documents and statements and the Mac's own model reads go with the
    edits, by the route the sync falls back to (the backend's interpreter), and the line
    the sync writes says how many."""
    monkeypatch.setattr(S, "BOOK_DIR", tmp_path)          # the carry's working files
    mac, new = str(tmp_path / "mac.db"), str(tmp_path / "new.db.part")
    conn = _book(mac)
    conn.execute("INSERT INTO readout_timing_docs (doc_key, ticker, source_url, source_date,"
                 " kind, items, read_at) VALUES ('d1', 'PEPG', 'edgar:1', '2026-11-10',"
                 " '10-Q mdna', 1, '2026-12-25T10:26:38Z')")
    conn.execute("INSERT INTO readout_timing (read_key, ticker, doc_key, status, reason,"
                 " read_at) VALUES ('s1', 'PEPG', 'd1', 'held', 'an interim', '2026-12-25T10:27:13Z')")
    conn.execute("INSERT INTO model_reads (at, reader, model_asked, prompt_hash, doc_hash, reply,"
                 " latency_ms) VALUES ('2026-12-25T10:26:38Z', 'readout_timing', 'm', 'p', 'd',"
                 " '{\"items\": []}', 1200)")
    conn.commit()
    conn.close()
    _book(new).close()
    lines = []
    got = S._carry(mac, new, [], lines.append, python=sys.executable, ask=_no_api)
    assert (got["timing"]["docs"], got["timing"]["statements"], got["model_reads"]) == (1, 1, 1)
    assert ("1 document(s) already read for readout timing and 1 statement(s) kept"
            in lines[-1]) and "; 1 model read(s) kept" in lines[-1]
    conn = db.get_connection(new)
    try:
        assert conn.execute("SELECT read_at FROM readout_timing_docs WHERE doc_key = 'd1'"
                            ).fetchone()["read_at"] == "2026-12-25T10:26:38Z"
        assert conn.execute("SELECT status FROM readout_timing WHERE read_key = 's1'"
                            ).fetchone()["status"] == "held"
        assert conn.execute("SELECT COUNT(*) FROM model_reads").fetchone()[0] == 1
    finally:
        conn.close()


def test_an_api_that_carries_no_reading_logs_the_line_as_before(tmp_path):
    lines = []
    S._carry("/b/current.db", "/b/new.db.part", [], lines.append,
             python=str(tmp_path / "none"),
             ask=lambda body, log: {"edits": {}, "resolutions": {"closed": 12}})
    assert lines[-1].endswith("0 news event(s) kept by first sight")


def test_the_swap_keeps_the_fda_items_the_watch_read_and_the_line_counts_them(tmp_path,
                                                                               monkeypatch):
    """2026-12-25: the published book lacked the FDA items the Mac's watch had read (the
    run's own read of FDA's feeds stored nothing from 2026-12-10), so the first pass after
    each swap found 29 of them new and ran every reader. The carry takes them across
    (news_fda.carry_feeds) and the sync's line in trigger.log says how many."""
    monkeypatch.setattr(S, "BOOK_DIR", tmp_path)       # the carry's own files stay here
    mac, new = str(tmp_path / "mac.db"), str(tmp_path / "new.db.part")
    conn = _book(mac)
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'fda_drugs', 'FDA approves PepGen drug', 'https://fda.test/pgn',"
                 " '2026-12-22')")
    conn.commit()
    conn.close()
    _book(new).close()

    lines = []
    got = S._carry(mac, new, [], lines.append, python=sys.executable, ask=_no_api)
    assert got["feeds"] == 1
    assert lines[-1].endswith("; 1 item(s) from FDA's and EMA's feeds kept")
    conn = db.get_connection(new)
    try:
        assert conn.execute("SELECT company_id FROM news WHERE url = 'https://fda.test/pgn'"
                            ).fetchone()["company_id"] == 1
    finally:
        conn.close()
    # An API still on the code before this one names no feeds, and the line is as it was.
    lines = []
    S._carry(mac, new, [], lines.append,
             ask=lambda body, log: {"edits": {}, "resolutions": {}, "events": {"merged": 0}})
    assert lines[-1].endswith("0 news event(s) kept by first sight")
