"""The step each close owes the model, whoever closed it (stepper.py)."""
import datetime as dt

import catalyst_outcomes as CO
import db
import stepper
from test_catalyst_outcomes import _book, _catalyst


def _close(conn, cid, kind, basis, resolved_at="2026-12-09", source="approvals"):
    _catalyst(conn, cid, kind, "2026-12-01", f"{kind} {cid}")
    conn.execute("UPDATE catalysts SET status = 'met' WHERE id = ?", (cid,))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, dedupe) VALUES (?, 'met',"
                 " '2026-12-04', ?, ?, ?, ?, ?)",
                 (cid, resolved_at, source, f"ev {cid}", basis, f"ev {cid}"))
    conn.commit()


def test_a_regulatory_close_is_stepped_once_and_a_refusal_is_a_recorded_nil(tmp_path, monkeypatch):
    import forecast_view
    path, conn = _book(tmp_path)
    _close(conn, 1, "PDUFA", "an approval row for the asset")
    _close(conn, 2, "data readout", "an announced result that names this study")
    _close(conn, 3, "data readout", "an announced result for the same company, phase "
           "and drug inside the window", source="trial_readouts")     # window: never
    _close(conn, 4, "PDUFA", "an approval row", resolved_at="2026-11-01")   # the past
    asked = []

    def resolve(db_path, ticker, catalyst_id, outcome, **kw):
        asked.append((catalyst_id, kw["already_closed"], kw["rule_id"]))
        if catalyst_id == 2:
            raise ValueError("this catalyst is not the event the stated legs price")
        return {"pos_before": 0.9, "pos_applied": 1.0}
    monkeypatch.setattr(forecast_view, "resolve_catalyst", resolve)
    got = stepper.run(path)
    assert sorted(a[0] for a in asked) == [1, 2]
    assert all(a[1] is True and a[2] == "legs_step" for a in asked)
    assert got["stepped"] == 1 and got["nil"] == 1
    rows = {r["catalyst_id"]: dict(r) for r in conn.execute("SELECT * FROM input_changes")}
    assert rows[1]["status"] == "applied" and rows[1]["new_value"] == 1.0
    assert rows[2]["status"] == "nil" and "stated legs" in rows[2]["reason"]
    # Restartable and never twice.
    asked.clear()
    assert stepper.run(path) == {"stepped": 0, "nil": 0, "lines": []} and asked == []


def test_a_build_that_fails_decides_nothing_so_the_next_pass_asks_again(tmp_path, monkeypatch):
    import forecast_view
    path, conn = _book(tmp_path)
    _close(conn, 1, "PDUFA", "an approval row for the asset")
    monkeypatch.setattr(forecast_view, "resolve_catalyst",
                        lambda *a, **k: (_ for _ in ()).throw(KeyError("no forecast")))
    got = stepper.run(path)
    assert got["stepped"] == 0 and got["nil"] == 0 and got["lines"]
    assert conn.execute("SELECT COUNT(*) FROM input_changes").fetchone()[0] == 0


def test_a_rule_write_out_of_range_or_against_the_disease_count_is_refused(tmp_path):
    import pytest
    import assumptions
    import validate
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Breast Neoplasms')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (11, 1, 'other', 0)")
    assumptions.save(conn, 11, [{"key": "prevalence", "indication_id": 1, "value": 108519}],
                     reason="initial_seed")
    with pytest.raises(validate.Refused, match="between 0 and 1"):
        assumptions.save(conn, 10, [{"key": "pos", "value": 1.2}], reason="readout",
                         rule_id="legs_step")
    with pytest.raises(validate.Refused, match="one count"):
        assumptions.save(conn, 10, [{"key": "prevalence", "indication_id": 1,
                                     "value": 160000}], reason="correction", rule_id="x")
    # A person's write is not refused here.
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.5}], reason="correction")


def test_an_automatic_write_waits_for_a_person_and_reversals_demote_the_rule(tmp_path, monkeypatch):
    import forecast_view
    import review
    path, conn = _book(tmp_path)
    for cid in (1, 2, 3):
        _close(conn, cid, "PDUFA", "an approval row for the asset")
    monkeypatch.setattr(forecast_view, "resolve_catalyst",
                        lambda *a, **k: {"pos_before": 0.9, "pos_applied": 1.0})
    stepper.run(path)
    items = review.unreviewed(conn)
    steps = [i for i in items if i["kind"] == "step"]
    assert len(steps) == 3 and sum(i["kind"] == "close" for i in items) == 3
    for item in steps[:2]:
        review.mark(conn, item["key"], "reversed", by="analyst")
    conn.commit()
    assert review.record(conn)["legs_step"]["demoted"] is True
    assert sum(i["kind"] == "step" for i in review.unreviewed(conn)) == 1
    # A demoted rule's next write is held, not applied.
    _close(conn, 4, "PDUFA", "an approval row for the asset")
    stepper.run(path)
    assert conn.execute("SELECT status FROM input_changes WHERE catalyst_id = 4").fetchone()[0] == "held"
