"""The model sizes a move and the code checks it (sizer.py), with a stand-in model."""
import json

import pytest

import assumptions
import db
import sizer
from test_catalyst_outcomes import _book, _catalyst

QUOTE = "The Phase 3 REMIX-1 study met its primary endpoint with a hazard ratio of 0.62."


def _setup(tmp_path, monkeypatch):
    path, conn = _book(tmp_path)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.55, "source": "seed"}],
                     reason="initial_seed")
    _catalyst(conn, 1, "data readout", "2026-12-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("UPDATE catalysts SET status = 'met' WHERE id = 1")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('A-1', 1, 'remibrutinib', 3, 'positive',"
                 " '2026-12-08', ?)", (QUOTE,))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (1, 'met', '2026-12-08', '2026-12-08',"
                 " 'trial_readouts', 'readout A-1: met', 'names this study', 'readout A-1: met')")
    conn.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, catalyst_id,"
                 " key, status, created_at) VALUES ('x|legs_step', 'resolution:1', 'legs_step',"
                 " 'AAA', 1, 'pos', 'nil', '2026-12-08')")
    conn.commit()
    import forecast_view

    def save(db_path, ticker, asset_id, rows, **kw):
        c = db.get_connection(db_path)
        assumptions.save(c, asset_id, rows, reason=kw["reason"], rationale=kw["rationale"],
                         trigger_ref=kw["trigger_ref"], changed_by=kw["changed_by"],
                         event_id=kw["event_id"], rule_id=kw["rule_id"])
        c.commit()
        c.close()
        return {"rnpv_before": 100.0, "rnpv_after": 140.0}
    monkeypatch.setattr(forecast_view, "save_assumptions", save)
    return path, conn


def _ask(proposals, agree=True, nil=None):
    calls = []

    def ask(system, user, schema, model=None):
        calls.append(model)
        if "agree" in json.dumps(schema):
            return json.dumps({"agree": agree, "why": "checked"})
        return json.dumps({"proposals": proposals, "nil_reason": nil})
    ask.calls = calls
    return ask


def _p(value, rests=("hazard ratio of 0.62",)):
    return {"key": "pos", "indication": None, "new_value": value, "rests_on": list(rests),
            "reasoning": "A clean Phase 3 win on the primary endpoint."}


def test_a_closed_readout_with_no_legs_is_sized_checked_and_written(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    ask = _ask([_p(0.85)])
    got = sizer.run(path, ask=ask)
    assert got["events"] == 1 and got["applied"] == 1 and len(ask.calls) == 2
    row = conn.execute("SELECT value FROM assumptions WHERE asset_id = 10 AND key = 'pos'").fetchone()
    assert row[0] == 0.85
    edit = conn.execute("SELECT origin, rule_id, event_id FROM assumption_edits"
                        " ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(edit) == ("rule", "sizer:readout_final", "resolution:1")
    applied = conn.execute("SELECT old_value, new_value, reason FROM input_changes"
                           " WHERE status = 'applied'").fetchone()
    assert applied[0] == 0.55 and applied[1] == 0.85 and "rNPV" in applied[2]
    # Decided once: the next pass asks nothing.
    again = _ask([_p(0.9)])
    sizer.run(path, ask=again)
    assert again.calls == []


@pytest.mark.parametrize("proposal, word", [
    (_p(0.30), "cannot move"),                                  # a win never lowers the odds
    (_p(0.85, ("a hazard ratio of 0.40",)), "neither"),          # cites a figure not there
])
def test_a_proposal_the_code_cannot_check_is_refused(tmp_path, monkeypatch, proposal, word):
    path, conn = _setup(tmp_path, monkeypatch)
    sizer.run(path, ask=_ask([proposal]))
    assert conn.execute("SELECT value FROM assumptions WHERE key = 'pos'").fetchone()[0] == 0.55
    why = conn.execute("SELECT reason FROM input_changes WHERE key = 'pos' AND rule_id LIKE 'sizer%'"
                       ).fetchone()[0]
    assert word in why


def test_disagreement_or_a_step_past_its_bound_waits_for_a_person(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    sizer.run(path, ask=_ask([_p(0.85)], agree=False))
    held = conn.execute("SELECT status, reason FROM input_changes WHERE key = 'pos'"
                        " AND rule_id LIKE 'sizer%'").fetchone()
    assert held[0] == "held" and "second read disagreed" in held[1]
    assert conn.execute("SELECT value FROM assumptions WHERE key = 'pos'").fetchone()[0] == 0.55
    # A partial result may move the odds 15 points alone.
    event = {"event_id": "url:x", "kind": "readout_partial", "ticker": "AAA", "asset_id": 10,
             "outcome": "positive", "quote": QUOTE, "document": QUOTE}
    got = sizer.size(path, event, ask=_ask([_p(0.85)]))
    assert got["held"] and "past the 0.15" in got["held"][0]["why"]


def test_no_basis_is_a_recorded_nil_never_an_estimate(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    got = sizer.run(path, ask=_ask([], nil="the release states no result for the primary"))
    assert got["nil"] == 1
    assert conn.execute("SELECT status FROM input_changes WHERE key = '*'").fetchone()[0] == "nil"


def test_a_result_held_for_its_kind_goes_to_the_sizer_and_one_held_for_identity_does_not(tmp_path, monkeypatch):
    import sizer_events
    path, conn = _setup(tmp_path, monkeypatch)
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT00000002")
    for cid, why in ((2, "the reader reports an interim analysis, not the study's final result"),
                     (2, "the announcement names another study of the company (REMIX-2)")):
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                     " resolved_at, source, evidence, basis, dedupe) VALUES (?, 'held',"
                     " '2026-12-08', '2026-12-08', 'trial_readouts', ?, 'b', ?)",
                     (cid, f"readout A-1: met, held: {why}", why))
    conn.commit()
    kinds = [e["kind"] for e in sizer_events.pending(conn, "2026-12-08")]
    assert kinds.count("readout_partial") == 1


def test_a_held_proposal_and_a_write_on_one_key_are_both_recorded(tmp_path, monkeypatch):
    """Wilserdly, 2026-12-08: the proposal that named no indication was held, the one that
    named the breast-cancer row was written, and only the held one was on record."""
    path, conn = _setup(tmp_path, monkeypatch)
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Urticaria'), (2, 'Asthma')")
    for ind in (1, 2):
        assumptions.save(conn, 10, [{"key": "pos", "value": 0.55, "source": "seed",
                                     "indication_id": ind}], reason="initial_seed")
    conn.commit()
    named = {**_p(0.85), "indication": "Urticaria"}
    sizer.run(path, ask=_ask([_p(0.85), named]))
    got = sorted(r[0] for r in conn.execute(
        "SELECT status FROM input_changes WHERE key = 'pos' AND rule_id LIKE 'sizer%'"))
    assert got == ["applied", "held"]


def test_reads_keeps_only_the_rows_the_valuation_moves_on(monkeypatch):
    """Wilserdly: the launch build reads the drug's own odds, not the indication's."""
    import assumptions as A
    import forecast
    monkeypatch.setattr(A, "load", lambda conn, asset_id: {
        "scalars": {"pos": 0.92}, "indications": [{"indication_id": 140, "scalars": {"pos": 1.0}}]})
    monkeypatch.setattr(forecast, "build", lambda inp: {"rnpv": 1000 * inp["scalars"]["pos"]})
    rows = [{"key": "pos", "indication_id": None, "value": 0.92, "year": None},
            {"key": "pos", "indication_id": 140, "value": 1.0, "year": None}]
    assert [r["indication_id"] for r in sizer.reads(None, 4272, rows)] == [None]


def test_reads_keeps_every_row_when_the_build_cannot_run(monkeypatch):
    import assumptions as A
    monkeypatch.setattr(A, "load", lambda conn, asset_id: (_ for _ in ()).throw(ValueError("x")))
    rows = [{"key": "pos", "indication_id": 1, "value": 0.5, "year": None}]
    assert sizer.reads(None, 1, rows) == rows


def test_a_held_release_is_sized_from_its_own_quote_whatever_its_colon(tmp_path, monkeypatch):
    """A release's accession carries a colon ("news:7"). Read to the first colon it was
    "news", so the sizer found no stored result and sized the evidence line instead of
    the release's quote."""
    import sizer_events
    path, conn = _setup(tmp_path, monkeypatch)
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT00000002")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('news:7', 1, 'remibrutinib', 3, 'positive',"
                 " '2026-12-08', ?)", (QUOTE,))
    why = "the reader reports an interim analysis, not the study's final result"
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, dedupe) VALUES (2, 'held',"
                 " '2026-12-08', '2026-12-08', 'trial_readouts', ?, 'b', ?)",
                 (f"readout news:7: met, held: {why}", why))
    conn.commit()
    assert sizer_events._REF.match("readout news:7: met").group(1) == "news:7"
    [got] = [e for e in sizer_events.pending(conn, "2026-12-08") if e["kind"] == "readout_partial"]
    assert got["quote"] == QUOTE and got["outcome"] == "positive"


def test_the_second_read_is_asked_with_the_book_free(tmp_path, monkeypatch):
    """A refused proposal's record was written before the next proposal's second read and
    left uncommitted, so the second read ran with the book's write lock held, and the model
    log's own write waited 30 seconds behind it. The records go in after the reads."""
    from lockcheck import free
    path, conn = _setup(tmp_path, monkeypatch)
    seen = []
    proposals = [_p(0.9, rests=("words the release never used",)), _p(0.85)]

    def ask(system, user, schema, model=None):
        seen.append(free(path))
        if "agree" in json.dumps(schema):
            return json.dumps({"agree": True, "why": "checked"})
        return json.dumps({"proposals": proposals, "nil_reason": None})

    got = sizer.run(path, ask=ask)
    assert got["applied"] == 1 and len(seen) == 2       # the proposals, one second read
    assert all(seen), seen
    statuses = sorted(r[0] for r in conn.execute(
        "SELECT status FROM input_changes WHERE rule_id LIKE 'sizer:%'"))
    assert statuses == ["applied", "nil", "sized"]
    assert free(path)
