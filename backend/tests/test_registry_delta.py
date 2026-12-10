"""The registry's daily changes against the studies the book waits on (registry_delta.py)."""
import datetime as dt

import db
import registry_delta as RD
import watch
from test_catalyst_outcomes import _book, _catalyst


def _study(nct, status, why=None):
    return {"protocolSection": {"identificationModule": {"nctId": nct},
                                "statusModule": {"overallStatus": status, "whyStopped": why,
                                                 "lastUpdatePostDateStruct": {"date": "2026-12-08"}}}}


def test_a_study_stopped_before_its_readout_is_due_is_read_the_same_day(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(tmp_path / "watch.ndjson"))
    path, conn = _book(tmp_path)
    _catalyst(conn, 1, "data readout", "2027-09-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("UPDATE catalysts SET is_curated = 0")
    conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, phase, overall_status)"
                 " VALUES ('NCT00000001', 1, 10, 'Phase 3', 'Recruiting')")
    conn.commit()

    def get(url, params=None):
        if url == RD.VERSION_URL:
            return {"dataTimestamp": "2026-12-08T10:00:05"}
        return {"studies": [_study("NCT00000001", "TERMINATED", "futility at the interim"),
                            _study("NCT09999999", "COMPLETED")]}
    got = RD.run(path, today=dt.date(2026, 12, 8), get=get)
    assert got["ours"] == 1 and got["negative"] == 1 and got["trials_updated"] == 1
    assert conn.execute("SELECT outcome, nct_id FROM trial_readouts").fetchone()[:] == (
        "negative", "NCT00000001")
    # The same publication is not read twice.
    assert RD.run(path, today=dt.date(2026, 12, 8), get=get)["status"] == "unchanged"


def test_the_schedule_looks_in_full_then_trips_on_a_covered_filing(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", "")
    passes = []
    monkeypatch.setattr(watch, "run_once", lambda db_path=None, **kw: passes.append(kw) or
                        {"skipped": "test"})
    import edgar_feed
    monkeypatch.setattr(edgar_feed, "tripped", lambda conn, entries: {"JNJ": ["a"]})
    path, conn = _book(tmp_path)
    state = {}
    tue = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)
    watch.tick(path, state, now=tue, feed=lambda: [], delta=lambda p: {"status": "unchanged"})
    assert passes == [{}]                                   # the first tick looks in full
    watch.tick(path, state, now=tue + dt.timedelta(minutes=1), feed=lambda: [],
               delta=lambda p: {"status": "unchanged"})
    assert passes[1] == {"only": {"JNJ"}, "deals_too": False}
    # Fifteen minutes later in the busy window, the full look again.
    watch.tick(path, state, now=tue + dt.timedelta(minutes=15), feed=lambda: [],
               delta=lambda p: {"status": "unchanged"})
    assert passes[2] == {}
    assert watch.full_every(dt.datetime(2026, 12, 8, 3, 0, tzinfo=dt.timezone.utc)) == 60
