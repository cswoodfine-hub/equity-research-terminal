"""Class read-through (class_readthrough.py): one drug's result, sized on its class, with a
stand-in model. Nothing here calls a live model."""
import json

import pytest

import assumptions
import class_readthrough as CR
import db
import sizer
import sizer_events
from test_catalyst_outcomes import _book, _catalyst
from test_sizer import _ask

QUOTE = "The Phase 3 REMIX-1 study of remibrutinib met its primary endpoint, with UAS7 down 20.0 points."
MECH = "Tyrosine-protein kinase BTK inhibitor"
AREAS = {10: "Immunology and inflammation", 20: "Immunology and inflammation",
         30: "Immunology and inflammation", 40: "Immunology and inflammation",
         50: "Oncology", 60: "Immunology and inflammation", 70: "Immunology and inflammation"}


def _pharm(conn, asset_id, kind, value, ref=None):
    conn.execute("INSERT INTO asset_pharmacology (asset_id, kind, value, ref, source)"
                 " VALUES (?, ?, ?, ?, 'chembl')", (asset_id, kind, value, ref))


def _setup(tmp_path, monkeypatch, outcome="met"):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'BBB'), (3, 'CCC', 'CCC')")
    # 10 the source; 20 a rival of the same mechanism (the peer); 30 the same molecule sold
    # by another company; 40 another mechanism; 50 the same mechanism in another area; 60
    # the same mechanism with no stated odds; 70 a combination carrying the mechanism.
    for aid, company, name in ((20, 2, "fenebrutinib"), (30, 3, "remibrutinib"),
                               (40, 2, "otherumab"), (50, 3, "oncobrutinib"),
                               (60, 2, "unpricedbrutinib"), (70, 3, "combobrutinib")):
        conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                     " VALUES (?, ?, ?, 0)", (aid, company, name))
    for aid in (10, 20, 30, 50, 60, 70):
        _pharm(conn, aid, "mechanism", MECH)
    _pharm(conn, 40, "mechanism", "Interleukin-4 receptor antagonist")
    _pharm(conn, 10, "molecule", "REMIBRUTINIB", "CHEMBL1")
    _pharm(conn, 30, "molecule", "REMIBRUTINIB", "CHEMBL1")
    _pharm(conn, 20, "molecule", "FENEBRUTINIB", "CHEMBL2")
    _pharm(conn, 70, "molecule", "A", "CHEMBL7")
    _pharm(conn, 70, "molecule", "B", "CHEMBL8")
    for aid in (20, 30, 40, 50, 70):
        assumptions.save(conn, aid, [{"key": "pos", "value": 0.55, "source": "seed"}],
                         reason="initial_seed")
    _catalyst(conn, 1, "data readout", "2026-12-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("UPDATE catalysts SET status = ? WHERE id = 1", (outcome,))
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('A-1', 1, 'remibrutinib', 3, ?,"
                 " '2026-12-08', ?)", ("positive" if outcome == "met" else "negative", QUOTE))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (1, ?, '2026-12-08', '2026-12-08',"
                 " 'trial_readouts', ?, 'names this study', ?)",
                 (outcome, f"readout A-1: {outcome}", f"readout A-1: {outcome}"))
    conn.commit()
    import product_areas
    monkeypatch.setattr(product_areas, "area_for", lambda c, a: AREAS.get(a))
    import forecast_view

    def save(db_path, ticker, asset_id, rows, **kw):
        c = db.get_connection(db_path)
        assumptions.save(c, asset_id, rows, reason=kw["reason"], rationale=kw["rationale"],
                         trigger_ref=kw["trigger_ref"], changed_by=kw["changed_by"],
                         event_id=kw["event_id"], rule_id=kw["rule_id"])
        c.commit()
        c.close()
        return {"rnpv_before": 100.0, "rnpv_after": 103.0}
    monkeypatch.setattr(forecast_view, "save_assumptions", save)
    monkeypatch.delenv(CR.ENV, raising=False)
    return path, conn


def _p(value, rests=("UAS7 down 20.0 points",)):
    return {"key": "pos", "indication": None, "new_value": value, "rests_on": list(rests),
            "reasoning": "A Phase 3 win for the same mechanism raises the class's odds a little."}


def test_a_result_owes_its_class_a_decision_and_nobody_else(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    got = [e for e in sizer_events.pending(conn, sizer.STEP_FROM) if e["kind"] == "class"]
    assert [e["asset_id"] for e in got] == [20], (
        "not the drug itself, not its molecule under another company, not another"
        " mechanism, not another area, not a drug with no odds, not a combination")
    event = got[0]
    assert event["outcome"] == "positive" and event["catalyst_id"] is None
    assert event["read_through"]["asset_id"] == 10
    assert event["read_through"]["mechanisms"] == [MECH.lower()]
    assert event["quote"] == QUOTE


def test_the_switch_turns_it_off(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    monkeypatch.setenv(CR.ENV, "0")
    assert not [e for e in sizer_events.pending(conn, sizer.STEP_FROM) if e["kind"] == "class"]


def test_a_class_read_is_sized_through_the_sizer_with_its_checks_and_second_read(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    ask = _ask([_p(0.58)])
    got = sizer.run(path, ask=ask)
    assert got["applied"] == 1 and len(ask.calls) == 2, "a proposal and a second read"
    assert conn.execute("SELECT value FROM assumptions WHERE asset_id = 20 AND key = 'pos'"
                        ).fetchone()[0] == pytest.approx(0.58)
    edit = conn.execute("SELECT rule_id, event_id FROM assumption_edits WHERE asset_id = 20"
                        " ORDER BY id DESC LIMIT 1").fetchone()
    assert edit["rule_id"] == "sizer:class"
    # The source drug's own odds and every non-peer's are untouched.
    for aid in (30, 40, 50):
        assert conn.execute("SELECT value FROM assumptions WHERE asset_id = ? AND key = 'pos'",
                            (aid,)).fetchone()[0] == 0.55
    again = _ask([_p(0.60)])
    sizer.run(path, ask=again)
    assert again.calls == [], "decided once"


def test_a_step_past_five_points_waits_for_a_person(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    sizer.run(path, ask=_ask([_p(0.65)]))
    row = conn.execute("SELECT status, reason FROM input_changes WHERE rule_id = 'sizer:class'"
                       " AND key = 'pos'").fetchone()
    assert row["status"] == "held" and "past the 0.05" in row["reason"]
    assert conn.execute("SELECT value FROM assumptions WHERE asset_id = 20 AND key = 'pos'"
                        ).fetchone()[0] == 0.55


def test_a_miss_in_the_class_never_raises_a_rivals_odds(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch, outcome="missed")
    sizer.run(path, ask=_ask([_p(0.58)]))
    row = conn.execute("SELECT reason FROM input_changes WHERE rule_id = 'sizer:class'"
                       " AND key = 'pos'").fetchone()
    assert "cannot move" in row["reason"]
    assert sizer.DIRECTION[("class", "negative")] == {"pos": -1}
    assert sizer.DIRECTION[("class", "positive")] == {"pos": +1}


def test_the_prompt_says_it_is_a_read_through_and_others_are_unchanged(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    event = next(e for e in sizer_events.pending(conn, sizer.STEP_FROM) if e["kind"] == "class")
    text = sizer.prompt(conn, event)
    assert "READ-THROUGH" in text and "Rhapsido" in text and MECH.lower() in text
    plain = dict(event, kind="readout_final", read_through=None)
    assert "READ-THROUGH" not in sizer.prompt(conn, plain)
    assert sizer.prompt(conn, plain).startswith(
        "KIND: readout_final\nOUTCOME: positive\nALLOWED: pos, penetration_peak_pct\n\nNEWS SENTENCE: ")


def test_a_stored_result_tied_to_a_study_and_an_asset_also_lands(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    conn.execute("DELETE FROM catalyst_resolutions")
    conn.execute("UPDATE trial_readouts SET asset_id = 10, nct_id = 'NCT00000001',"
                 " analysis = 'final', endpoint_role = 'primary'")
    conn.commit()
    got = [e for e in sizer_events.pending(conn, sizer.STEP_FROM) if e["kind"] == "class"]
    assert [e["asset_id"] for e in got] == [20]
    # An interim look or a secondary endpoint is not a class result.
    conn.execute("UPDATE trial_readouts SET analysis = 'interim'")
    conn.commit()
    assert not [e for e in sizer_events.pending(conn, sizer.STEP_FROM) if e["kind"] == "class"]
