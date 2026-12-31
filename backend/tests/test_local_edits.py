"""The route up from the Mac to the published book (backend/local_edits.py).

What can go wrong: a hand edit or a resolved readout that never leaves the Mac, so the
published book prices BEACON as pending after Beam reported it met; a seed load carried
as if it were a hand edit; an apply that writes again on every run; a slip carried as a
closure.
"""

import db
import assumptions
import local_edits as L


def _book(path, value=None, status="pending"):
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BEAM', 'Beam')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES (7, 1, 'BEAM-101')")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, status) VALUES (9, 1, 7, 'data readout', '2028-02', 'Phase 1/2, BEACON', ?)",
                 (status,))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, status) VALUES (10, 1, 7, 'data readout', '2027-05', 'Phase 1, ESCAPE',"
                 " 'pending')")
    if value is not None:
        assumptions.save(conn, 7, [{"key": "pos", "value": value, "source": "published chain"}],
                         reason="initial_seed")
    conn.commit()
    return conn


def test_a_hand_edit_and_a_closed_readout_reach_the_other_book_once(tmp_path):
    mac = _book(str(tmp_path / "mac.db"), value=0.715)
    assumptions.save(mac, 7, [{"key": "pos", "value": 0.931, "source": "catalyst 9 resolved met"}],
                     changed_by="analyst", reason="readout", rationale="stepped on resolution")
    # A seed load is not a hand edit: the seed files carry it already.
    assumptions.save(mac, 7, [{"key": "cogs_pct", "value": 0.2, "source": "seed"}],
                     reason="initial_seed")
    mac.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                " source, evidence, basis, dedupe) VALUES (9, 'met', '2026-11-10', '2026-11-23',"
                " 'posted:press', 'BEACON achieved the primary efficacy endpoint', 'press', 'x')")
    mac.execute("UPDATE catalysts SET status = 'met' WHERE id = 9")
    # A slip leaves its catalyst pending: it is not a closure.
    mac.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                " source, evidence, basis, dedupe) VALUES (10, 'slipped', NULL, '2026-11-20',"
                " 'registry', 'date moved', 'registry', 'y')")
    mac.commit()
    edits, res = tmp_path / "edits.csv", tmp_path / "res.csv"
    mac.close()
    got = L.export(str(tmp_path / "mac.db"), edits, res)
    assert got == {"edits": 1, "resolutions": 2, "events": 0}
    text = edits.read_text()
    assert "BEAM-101" in text and "readout" in text and "cogs_pct" not in text

    pub = _book(str(tmp_path / "pub.db"), value=0.715)
    first = L.apply(pub, edits, res)
    pub.commit()
    assert first["edits"] == {"written": 1, "same": 0, "missing": 0}
    assert first["resolutions"]["closed"] == 1
    assert pub.execute("SELECT value FROM assumptions WHERE asset_id = 7 AND key = 'pos'"
                       ).fetchone()["value"] == 0.931
    assert pub.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()["status"] == "met"
    assert pub.execute("SELECT status FROM catalysts WHERE id = 10").fetchone()["status"] == "pending"
    # The ledger records who made it and that it came up from the Mac.
    edit = pub.execute("SELECT changed_by, reason, rationale FROM assumption_edits"
                       " WHERE asset_id = 7 AND key = 'pos' ORDER BY id DESC").fetchone()
    assert edit["changed_by"] == "analyst" and edit["reason"] == "readout"
    assert edit["rationale"].startswith("from data/local_edits.csv")
    # Idempotent: a second run writes and closes nothing.
    again = L.apply(pub, edits, res)
    assert again["edits"] == {"written": 0, "same": 1, "missing": 0}
    assert again["resolutions"]["closed"] == 0
    pub.close()


def test_a_row_the_book_does_not_hold_is_skipped_not_guessed(tmp_path):
    edits = tmp_path / "edits.csv"
    edits.write_text(",".join(L.EDIT_FIELDS) + "\n"
                     "BEAM,BEAM-999,,US,base,pos,,0.5,,,s,,correction,a,2026-12-01,r\n"
                     "BEAM,BEAM-101,No Such Disease,US,base,pos,,0.5,,,s,,correction,a,2026-12-01,r\n")
    pub = _book(str(tmp_path / "pub.db"), value=0.715)
    got = L.apply_edits(pub, edits)
    assert got == {"written": 0, "same": 0, "missing": 2}
    assert L.apply_resolutions(pub, tmp_path / "absent.csv") == {"closed": 0, "already": 0, "reopened": 0,
                                                                 "missing": 0, "unbacked": 0}
    pub.close()


def test_a_status_no_resolution_backs_is_put_back_so_the_result_can_close_it(tmp_path):
    """argenx's EMPASSION stood met from 2026-11-16 with only unknown resolutions behind
    it (a carry before 2026-12-08 wrote the Mac's status), so its result of 2026-12-02
    could close nothing. Put back to unknown, the carried met lands with its resolution.
    A status a person set in the terminal carries its note and is left alone."""
    pub = _book(str(tmp_path / "pub.db"), status="met")
    pub.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, resolved_at, source,"
                " dedupe) VALUES (9, 'unknown', '2026-11-16', 'calendar', 'u')")
    pub.execute("UPDATE catalysts SET status = 'missed', description = 'NCT1 | resolved missed,"
                " pos -> 0' WHERE id = 10")
    pub.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, resolved_at, source,"
                " dedupe) VALUES (10, 'unknown', '2026-11-16', 'calendar', 'v')")
    pub.commit()
    res = tmp_path / "res.csv"
    res.write_text("ticker,title,expected_date,outcome,status,event_date,resolved_at,source,"
                   "evidence,basis\nBEAM,\"Phase 1/2, BEACON\",2028-02,met,met,2026-12-02,"
                   "2026-12-04,trial_readouts,readout r1: met,named\n")
    got = L.apply_resolutions(pub, res)
    assert got["unbacked"] == 1 and got["closed"] == 1
    assert [r[0] for r in pub.execute("SELECT outcome FROM catalyst_resolutions WHERE"
                                      " catalyst_id = 9 ORDER BY id")] == ["unknown", "met"]
    assert pub.execute("SELECT status FROM catalysts WHERE id = 10").fetchone()[0] == "missed"
    assert L.apply_resolutions(pub, res)["unbacked"] == 0
    pub.close()


def test_the_calendars_own_unknown_does_not_close_a_readout_the_book_holds_open(tmp_path):
    """SM-7: the run reopened 12 readouts whose dates had moved, and every morning the
    Mac's carry closed them again with the calendar's old "unknown", and its travel did
    the same on the runner. The calendar reads the same dates on both writers, so where
    a book holds the readout open, its own dates stand."""
    mac = _book(str(tmp_path / "mac.db"))
    mac.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                " title, status) VALUES (11, 1, 7, 'data readout', '2027-08', 'Phase 2, HELD',"
                " 'pending')")
    for cat, source in ((9, "calendar"), (10, "trial_readouts"), (11, "phase1:held")):
        mac.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                    " resolved_at, source, evidence, basis, dedupe) VALUES (?, 'unknown', NULL,"
                    " '2026-12-20', ?, 'no announced result and no registry move', 'calendar',"
                    " ?)", (cat, source, f"d{cat}"))
        mac.execute("UPDATE catalysts SET status = 'unknown' WHERE id = ?", (cat,))
    mac.commit()
    edits, res = tmp_path / "edits.csv", tmp_path / "res.csv"
    mac.close()
    L.export(str(tmp_path / "mac.db"), edits, res)
    # The published book holds both open: the run reopened them when their dates moved.
    pub = _book(str(tmp_path / "pub.db"))
    pub.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                " title, status) VALUES (11, 1, 7, 'data readout', '2027-08', 'Phase 2, HELD',"
                " 'pending')")
    got = L.apply(pub, edits, res)
    pub.commit()
    status = dict(pub.execute("SELECT id, status FROM catalysts").fetchall())
    pub.close()
    # The calendar's and the backfill hold's are not carried; a reader's close still is.
    assert status == {9: "pending", 10: "unknown", 11: "pending"}
    assert got["resolutions"]["closed"] == 1 and got["resolutions"]["already"] == 2
