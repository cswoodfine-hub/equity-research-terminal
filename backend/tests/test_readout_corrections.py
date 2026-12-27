"""A hit and a miss in one release, read as two hits, and the correction that follows.

Bristol's release of 2026-11-25 reported POETYK SLE-1 met its primary endpoint and POETYK
SLE-2 did not. The reader records one outcome a release and quoted the SLE-1 sentence;
the headline names both studies, so on 2026-11-26 both landed met, and the window rule
closed POETYK SjS-1, the Sjogren's study of the same drug and phase, met on the same
release. The rows are the published book's (``fixtures/readout_corrections/poetyk.json``).

What can go wrong: a release that reports two studies closing both with one outcome;
the correction rewriting the ledger, or reaching SLE-1, which shares SLE-2's title and
date; the corrected study closed again on the same release; the correction overturning a
later result of its own study; a carried reopening landing on the wrong study.
"""

import datetime as dt
import json
import pathlib

import catalyst_outcomes as CO
import db
import landed_readouts as L
import local_edits as LE
import readout_corrections as R

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "readout_corrections" / "poetyk.json"
TODAY = dt.date(2026, 12, 10)
SLE1, SLE2, SJS = 1374, 1377, 337
URL = ("https://investors.bms.com/iframes/press-releases/press-release-details/2026/"
       "Bristol-Myers-Squibb-Announces-Results-from-Phase-3-POETYK-SLE-1-and-POETYK-SLE-2-"
       "Trials-Evaluating-Sotyktu-deucravacitinib-in-Systemic-Lupus-Erythematosus/default.aspx")
MISSED = ("In the POETYK SLE-2 trial, Sotyktu demonstrated a level of response consistent "
          "with POETYK SLE-1; however, the primary endpoint was not met due to a higher "
          "placebo response than was seen in POETYK SLE-1.")
HEADER = "ticker,nct_id,overturns,outcome,event_date,quote,source_url,reason\n"


def _book(path, closed=True):
    """The published book's rows. ``closed``: as written on 2026-11-26, the three
    readouts met; otherwise pending, as the release found them."""
    f = json.loads(FIX.read_text())
    db.init(path)
    conn = db.get_connection(path)
    co = f["company"]
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                 (co["id"], co["ticker"], co["name"]))
    a = f["asset"]
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, brand_name,"
                 " internal_code, is_marketed) VALUES (?, ?, ?, ?, ?, ?)",
                 (a["id"], a["owner_company_id"], a["generic_name"], a["brand_name"],
                  a["internal_code"], a["is_marketed"]))
    for t in f["trials"]:
        conn.execute(f"INSERT INTO trials ({', '.join(t)}) VALUES ({', '.join('?' * len(t))})",
                     tuple(t.values()))
    for c in f["catalysts"]:
        c = {**c, "status": "met" if closed else "pending"}
        conn.execute(f"INSERT INTO catalysts ({', '.join(c)}) VALUES ({', '.join('?' * len(c))})",
                     tuple(c.values()))
    n = f["news"]
    conn.execute(f"INSERT INTO news ({', '.join(n)}) VALUES ({', '.join('?' * len(n))})",
                 tuple(n.values()))
    r = f["readout"]
    conn.execute(f"INSERT INTO trial_readouts ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})",
                 tuple(r.values()))
    if closed:
        for res in f["resolutions"]:
            conn.execute(f"INSERT INTO catalyst_resolutions ({', '.join(res)})"
                         f" VALUES ({', '.join('?' * len(res))})", tuple(res.values()))
        for rep in f["reports"]:
            conn.execute(f"INSERT INTO readout_reports ({', '.join(rep)})"
                         f" VALUES ({', '.join('?' * len(rep))})", tuple(rep.values()))
    conn.commit()
    return conn


def _file(tmp_path):
    path = tmp_path / "corrections.csv"
    path.write_text(
        "# a comment line\n" + HEADER
        + f'BMY,NCT05620407,met,missed,2026-11-25,"{MISSED}",{URL},"SLE-1 landed on SLE-2"\n'
        + f'BMY,NCT05946941,met,,2026-11-25,,{URL},"the Sjogren\'s study has not read out"\n',
        encoding="utf-8")
    return path


def _status(conn):
    return {r["id"]: r["status"] for r in conn.execute("SELECT id, status FROM catalysts")}


def _ledger(conn, cid):
    return [r["outcome"] for r in conn.execute(
        "SELECT outcome FROM catalyst_resolutions WHERE catalyst_id = ? ORDER BY id", (cid,))]


# ----------------------------------------------------------------------- the regression
def test_a_release_reporting_a_hit_and_a_miss_closes_neither_study_as_met(tmp_path):
    path = str(tmp_path / "book.db")
    conn = _book(path, closed=False)
    day = dt.date(2026, 11, 26)                       # the morning after the release
    L.run(path, today=day, step=False, set_aside_path="/nonexistent.csv")
    CO.resolve(path, today=day, fetch=False)
    status = _status(conn)
    assert status[SLE2] != "met" and status[SLE1] != "met"
    # Nor is the Sjogren's study of the same drug and phase closed on the lupus release.
    assert status[SJS] not in ("met", "missed")
    assert conn.execute("SELECT COUNT(*) FROM catalyst_resolutions WHERE outcome IN"
                        " ('met', 'missed')").fetchone()[0] == 0
    held = {r["nct_id"]: r for r in conn.execute(
        "SELECT nct_id, state, reason FROM readout_reports WHERE source_key = 'news:6756'")}
    assert {held["NCT05617677"]["state"], held["NCT05620407"]["state"]} == {"held"}
    assert "names 2 studies" in held["NCT05620407"]["reason"]


# ------------------------------------------------------------------------ the correction
def test_the_correction_appends_a_miss_for_sle_2_and_reopens_the_sjogren_s_study(tmp_path):
    path = str(tmp_path / "book.db")
    conn = _book(path)
    got = R.apply(conn, _file(tmp_path), today=TODAY)
    conn.commit()
    assert got == {"corrected": 1, "reopened": 1, "already": 0, "skipped": []}
    assert _status(conn) == {SLE1: "met", SLE2: "missed", SJS: "pending"}
    # Appended, never edited: the wrong met stays on the ledger, overturned.
    assert _ledger(conn, SLE2) == ["met", "reopened", "missed"]
    assert _ledger(conn, SJS) == ["met", "reopened"]
    assert _ledger(conn, SLE1) == ["met"]
    miss = conn.execute("SELECT * FROM catalyst_resolutions WHERE catalyst_id = ? AND"
                        " outcome = 'missed'", (SLE2,)).fetchone()
    assert miss["event_date"] == "2026-11-25" and miss["source"] == "hand"
    assert miss["automated"] == 0 and miss["evidence"] == f"{URL}: {MISSED}"
    assert conn.execute("SELECT updated_at FROM catalysts WHERE id = ?",
                        (SLE2,)).fetchone()["updated_at"] == "2026-11-25"
    feed = {r["entity_key"]: r["new_value"] for r in conn.execute(
        "SELECT entity_key, new_value FROM changes WHERE change_type = 'readout_corrected'")}
    assert feed["BMY|corrected:NCT05620407"].startswith(
        "Sotyktu: POETYK SLE-2 (NCT05620407) did not meet its primary endpoint, announced "
        "2026-11-25; corrected by hand")
    assert "POETYK SjS-1 (NCT05946941) has not read out" in feed["BMY|corrected:NCT05946941"]
    reports = {r["nct_id"]: r["state"] for r in conn.execute(
        "SELECT nct_id, state FROM readout_reports")}
    assert reports == {"NCT05617677": "landed", "NCT05620407": "set_aside"}

    again = R.apply(conn, _file(tmp_path), today=TODAY)
    conn.commit()
    assert again["corrected"] == again["reopened"] == 0 and again["already"] == 2
    assert _ledger(conn, SLE2) == ["met", "reopened", "missed"]
    assert conn.execute("SELECT COUNT(*) FROM changes WHERE change_type = 'readout_corrected'"
                        ).fetchone()[0] == 2


def test_the_rules_do_not_close_it_again_and_a_later_result_stands(tmp_path):
    path = str(tmp_path / "book.db")
    conn = _book(path)
    R.apply(conn, _file(tmp_path), today=TODAY)
    conn.commit()
    L.run(path, today=TODAY, step=False, set_aside_path="/nonexistent.csv")
    CO.resolve(path, today=TODAY, fetch=False)
    assert _status(conn) == {SLE1: "met", SLE2: "missed", SJS: "pending"}
    # The Sjogren's study reads out in 2027: that result closes it, and the correction,
    # keyed on the day of the result it overturned, leaves it alone.
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, source, nct_id) VALUES ('0001-27-1', 12, 'Sotyktu', 3,"
                 " 'positive', '2027-03-02', 'POETYK SjS-1 met its primary endpoint',"
                 " 'filing', 'NCT05946941')")
    conn.commit()
    CO.resolve(path, today=dt.date(2027, 3, 10), fetch=False)
    assert _status(conn)[SJS] == "met"
    R.apply(conn, _file(tmp_path), today=dt.date(2027, 3, 10))
    conn.commit()
    assert _status(conn)[SJS] == "met" and _ledger(conn, SJS) == ["met", "reopened", "met"]


def test_a_row_that_is_not_a_correction_is_skipped_and_said(tmp_path):
    conn = _book(str(tmp_path / "book.db"))
    path = tmp_path / "bad.csv"
    path.write_text(HEADER
                    + f"BMY,NCT05620407,met,met,2026-11-25,x,{URL},same\n"
                    + f"BMY,NCT05620407,met,missed,2026-11-25,,{URL},no sentence\n"
                    + f"BMY,NCT05620407,met,,2026-11-25,,{URL},\n"
                    + f"BMY,NCT00000001,met,,2026-11-25,,{URL},no such readout\n",
                    encoding="utf-8")
    got = R.apply(conn, path, today=TODAY)
    assert [s["nct_id"] for s in got["skipped"]] == ["NCT05620407"] * 3 + ["NCT00000001"]
    assert _status(conn) == {SLE1: "met", SLE2: "met", SJS: "met"}


def test_the_committed_file_reads_cleanly():
    rows = R.rows()
    assert rows and all(R.problem(r, TODAY) is None for r in rows)
    sle2 = next(r for r in rows if r["nct_id"] == "NCT05620407")
    assert (sle2["overturns"], sle2["outcome"], sle2["quote"]) == ("met", "missed", MISSED)


# ------------------------------------------------------------------ the route to the Mac
def test_a_carried_correction_reaches_its_own_study_and_not_its_twin(tmp_path):
    """SLE-1 and SLE-2 are both "Phase 3, Sotyktu" due 2026-10-19. Carried by title and
    date alone, the reopening of SLE-2 reached SLE-1."""
    mac = str(tmp_path / "mac.db")
    _book(mac).close()
    conn = db.get_connection(mac)
    R.apply(conn, _file(tmp_path), today=TODAY)
    conn.commit()
    conn.close()
    edits, res = tmp_path / "edits.csv", tmp_path / "res.csv"
    LE.export(mac, edits, res, tmp_path / "events.ndjson")
    pub = _book(str(tmp_path / "pub.db"))
    got = LE.apply_resolutions(pub, res)
    pub.commit()
    assert got["reopened"] == 2
    assert _status(pub) == {SLE1: "met", SLE2: "missed", SJS: "pending"}
    assert _ledger(pub, SLE1) == ["met"]
    # And the committed file, applied after it on the same refresh, finds nothing to do.
    assert R.apply(pub, _file(tmp_path), today=TODAY)["already"] == 2


def test_a_row_exported_before_the_registry_number_still_applies(tmp_path):
    pub = _book(str(tmp_path / "pub.db"), closed=False)
    res = tmp_path / "old.csv"
    # A stopped study's "unknown": the calendar's own is no longer carried onto a readout
    # the book holds open (local_edits.AUTOMATIC_UNKNOWN, SM-7).
    res.write_text("ticker,title,expected_date,outcome,status,event_date,resolved_at,source,"
                   "evidence,basis,event_id\n"
                   "BMY,\"Phase 3, Sotyktu\",2026-11-18,unknown,unknown,,2026-12-01,"
                   "registry:stopped,,b,\n",
                   encoding="utf-8")
    assert LE.apply_resolutions(pub, res)["closed"] == 1
    assert _status(pub)[SJS] == "unknown"


def test_a_hand_result_closes_a_reopened_readout(tmp_path):
    """held_open stops a rule closing a reopened readout on the result a person
    overturned; a person entering the outcome is not held by it."""
    import announced_readouts
    conn = _book(str(tmp_path / "book.db"))
    CO.reopen_row(conn, SLE2, "wrong study", "2026-11-25", TODAY)
    CO._close(conn, SLE2, "missed", "2026-11-25", TODAY)              # a rule: held
    assert _status(conn)[SLE2] == "pending"
    announced_readouts.record(conn, SLE2, "missed", "2026-11-25", f"{URL}: {MISSED}",
                              today=TODAY)
    assert _status(conn)[SLE2] == "missed"
