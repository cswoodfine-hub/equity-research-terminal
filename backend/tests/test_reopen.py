"""A resolution a person found wrong, reopened without rewriting the ledger.

The case is PepGen's FREEDOM2-DM1: an 8-K of 2026-11-10 reported one dose cohort of the
ongoing Phase 2, named the study, and closed its 2027 readout as met, stepping the drug
to its success odds. What can go wrong: the wrong row deleted (the history refuses a book
that lost one); the odds left at the success leg; the same announcement closing the
readout again on the next run; a reopening that stays on the Mac.
"""

import datetime as dt

import pytest

import assumptions
import catalyst_outcomes as CO
import db
import local_edits as L

TODAY = dt.date(2026, 12, 8)
SENTENCE = ("PepGen also released today positive topline results from the 10 mg/kg "
            "multiple ascending dose cohort of the ongoing Phase 2 FREEDOM2-DM1 trial")


def _book(path, status="met", stepped=True):
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'PEPG', 'PepGen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (7, 1, 'PGN-EDODM1', 0)")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " date_confidence, title, description, status) VALUES (9, 1, 7, 'data readout',"
                 " '2027-03', 'estimated', 'Phase 2, FREEDOM2', ?, ?)",
                 ("NCT06667453 | resolved met, pos -> 0.460377" if status == "met"
                  else "NCT06667453", status))
    assumptions.save(conn, 7, [{"key": "pos", "value": 0.123381, "source": "seed chain"}],
                     reason="initial_seed")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('0001-26-454469', 1, 'PGN-EDODM1', 2,"
                 " 'positive', '2026-11-10', ?)", (SENTENCE,))
    if status == "met":
        if stepped:
            assumptions.save(conn, 7, [{"key": "pos", "value": 0.460377,
                                        "source": "catalyst 9 resolved met"}],
                             reason="readout", trigger_ref="catalyst:9",
                             rationale="stepped to pos_success on resolution")
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                     " resolved_at, source, evidence, basis, dedupe) VALUES (9, 'met',"
                     " '2026-11-10', '2026-11-24', 'posted:filing', ?, 'b', ?)",
                     ("https://sec.gov/x.htm: " + SENTENCE,) * 2)
    conn.commit()
    return conn


def _pos(conn):
    return conn.execute("SELECT value FROM assumptions WHERE asset_id = 7 AND key = 'pos'"
                        ).fetchone()["value"]


def test_a_cohort_of_an_ongoing_study_is_not_the_study():
    assert CO.COHORT.search(SENTENCE)
    assert not CO.COHORT.search("FREEDOM2-DM1 met its primary endpoint")
    assert not CO.COHORT.search("the study is ongoing in Europe and Japan")


def test_reopening_appends_restores_the_odds_and_puts_the_readout_back(tmp_path):
    path = str(tmp_path / "mac.db")
    _book(path).close()
    got = CO.reopen(path, 9, "one dose cohort of a study running to March 2027",
                    changed_by="analyst", today=TODAY)
    assert got["pos"] == {"from": 0.460377, "to": 0.123381}
    conn = db.get_connection(path)
    cat = conn.execute("SELECT status, description FROM catalysts WHERE id = 9").fetchone()
    assert cat["status"] == "pending" and cat["description"] == "NCT06667453"
    # Nothing is deleted: the met stays, overturned, beside the reopening.
    rows = [r["outcome"] for r in conn.execute(
        "SELECT outcome FROM catalyst_resolutions WHERE catalyst_id = 9 ORDER BY id")]
    assert rows == ["met", "reopened"]
    assert conn.execute(f"SELECT COUNT(*) FROM catalyst_resolutions res WHERE outcome = 'met'"
                        f" AND {CO.standing()}").fetchone()[0] == 0
    assert _pos(conn) == 0.123381
    edit = conn.execute("SELECT reason, changed_by FROM assumption_edits WHERE asset_id = 7"
                        " AND key = 'pos' ORDER BY id DESC").fetchone()
    assert edit["reason"] == "correction" and edit["changed_by"] == "analyst"
    conn.close()
    with pytest.raises(ValueError):
        CO.reopen(path, 9, "again", today=TODAY)


def test_the_resolver_does_not_close_it_again_on_the_same_result(tmp_path):
    path = str(tmp_path / "mac.db")
    _book(path).close()
    CO.reopen(path, 9, "a cohort, not the study", today=TODAY)
    # Past the window, so the resolver reads the readout; the cohort result is in it.
    later = dt.date(2027, 6, 1)
    CO.resolve(path, today=later, fetch=False)
    conn = db.get_connection(path)
    assert conn.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()["status"] != "met"
    # A result announced after the one overturned still closes it.
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, nct_id) VALUES ('0001-27-1', 1, 'PGN-EDODM1', 2, 'negative',"
                 " '2027-04-02', 'FREEDOM2-DM1 did not meet its primary endpoint', 'NCT06667453')")
    conn.execute("UPDATE catalysts SET status = 'pending' WHERE id = 9")
    conn.commit()
    conn.close()
    CO.resolve(path, today=later, fetch=False)
    conn = db.get_connection(path)
    assert conn.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()["status"] == "missed"
    conn.close()


def test_a_reopening_reaches_the_published_book_once(tmp_path):
    mac_path = str(tmp_path / "mac.db")
    _book(mac_path).close()
    CO.reopen(mac_path, 9, "a cohort, not the study", changed_by="analyst", today=TODAY)
    edits, res = tmp_path / "edits.csv", tmp_path / "res.csv"
    L.export(mac_path, edits, res)
    assert "reopened" in res.read_text()
    # The committed file was exported before the reopening, so its met row says met.
    res.write_text(res.read_text().replace(",met,pending,", ",met,met,"))

    pub = _book(str(tmp_path / "pub.db"), status="pending", stepped=False)
    first = L.apply(pub, edits, res)
    pub.commit()
    assert first["resolutions"]["closed"] == 1 and first["resolutions"]["reopened"] == 1
    assert pub.execute("SELECT status FROM catalysts WHERE id = 9").fetchone()["status"] == "pending"
    assert _pos(pub) == 0.123381
    again = L.apply(pub, edits, res)
    assert again["resolutions"]["reopened"] == 0 and again["resolutions"]["closed"] == 0
    pub.close()


def test_only_a_met_or_missed_is_reopened_and_a_reason_is_required(tmp_path):
    path = str(tmp_path / "mac.db")
    _book(path, status="pending").close()
    with pytest.raises(ValueError):
        CO.reopen(path, 9, "wrong", today=TODAY)
    path2 = str(tmp_path / "b.db")
    _book(path2).close()
    with pytest.raises(ValueError):
        CO.reopen(path2, 9, "  ", today=TODAY)
