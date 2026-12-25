"""Whether the gate odds are calibrated (odds_calibration.py) and how a gate's outcome is
attributed (call_log.scored_gates).

What can go wrong: a gate credited with another study's readout (the audit's Lilly and
Biogen cases), a call made after the result counted as a prediction of it, a baseline left
out so a Brier score reads as good on its own, or a stake called an edge on a record that
does not show one.
"""

import pytest

import call_log
import db
import odds_calibration as OC
import odds_display


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "gates.db")
    db.init(path)
    conn = db.get_connection(path)
    for cid, ticker in ((1, "LLY"), (2, "BIIB"), (3, "AAA")):
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     (cid, ticker, ticker))
    conn.commit()
    conn.close()
    return path


def _catalyst(conn, cid, company, study, status="pending", kind="data readout",
              title=None, updated="2026-12-24"):
    conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, title, description,"
                 " status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (cid, company, kind, title, study, status, updated))


def _resolve(conn, cid, outcome, day, source="hand"):
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source,"
                 " dedupe) VALUES (?, ?, ?, ?, ?)", (cid, outcome, day, source, f"{cid}{day}"))


def _call(conn, day, ticker, cid, trial, p, asset="Drug", gate="p3_to_nda"):
    conn.execute("INSERT INTO gate_calls (as_of, ticker, catalyst_id, asset_name, gate, trial,"
                 " p_gate, price) VALUES (?, ?, ?, ?, ?, ?, ?, 10)",
                 (day, ticker, cid, asset, gate, trial, p))


def _audit_cases(path):
    """The two cases audit W7-04 found, as they stand in the book of 2026-12-24.

    Lilly: catalysts 397 (called to 2026-10-31) and 396 (from 2026-11-01) were both
    priced on NCT06662383, whose readout closed catalyst 1428 met on 2026-12-07. Biogen:
    catalyst 326 (called to 2026-10-20) and 1361 were both priced on NCT04961567, and
    1361 closed missed on 2026-12-03 while another litifilimab readout was positive."""
    conn = db.get_connection(path)
    _catalyst(conn, 396, 1, "NCT07232719")
    _catalyst(conn, 397, 1, "NCT07232719")
    _catalyst(conn, 1428, 1, "NCT06662383", status="met")
    _resolve(conn, 1428, "met", "2026-12-07", "posted:press")
    _catalyst(conn, 326, 2, "NCT04961567")
    _catalyst(conn, 1361, 2, "NCT04961567", status="missed")
    _resolve(conn, 1361, "missed", "2026-12-03")
    _call(conn, "2026-10-31", "LLY", 397, "NCT06662383", 0.9791, "Retatrutide")
    _call(conn, "2026-11-24", "LLY", 396, "NCT06662383", 0.9791, "Retatrutide")
    _call(conn, "2026-10-20", "BIIB", 326, "NCT04961567", 0.6668, "Litifilimab")
    _call(conn, "2026-12-02", "BIIB", 1361, "NCT04961567", 0.6668, "Litifilimab")
    # After the result and before the row last changed: never a prediction of it.
    _call(conn, "2026-12-10", "BIIB", 1361, "NCT04961567", 0.05, "Litifilimab")
    # The readouts the old rule matched by company, drug and phase.
    for company, drug, day in ((1, "Retatrutide", "2026-12-07"), (2, "Litifilimab", "2026-12-03")):
        conn.execute("INSERT INTO trial_readouts (company_id, drug, phase, outcome, event_date)"
                     " VALUES (?, ?, 3, 'positive', ?)", (company, drug, day))
    conn.commit()
    conn.close()


def test_a_readout_of_another_study_of_the_same_drug_credits_no_gate(book):
    _audit_cases(book)
    conn = db.get_connection(book)
    try:
        scored = call_log.scored_gates(conn)
    finally:
        conn.close()
    got = {(r["ticker"], r["gate_catalyst_id"]): r for r in scored}
    # One readout, one gate: Lilly's 396 by its own study, never 397 as well.
    assert set(got) == {("LLY", 396), ("BIIB", 1361)}
    lilly = got[("LLY", 396)]
    assert lilly["attributed_by"] == "study" and lilly["passed"] is True
    assert (lilly["called_on"], lilly["event_date"]) == ("2026-11-24", "2026-12-07")
    # Biogen's is scored once, failed, on the call before the event, not the one after.
    biogen = got[("BIIB", 1361)]
    assert biogen["attributed_by"] == "catalyst" and biogen["passed"] is False
    assert biogen["called_on"] == "2026-12-02" and biogen["p"] == pytest.approx(0.6668)


def test_the_calibration_counts_the_audit_cases_once(book):
    _audit_cases(book)
    gates = call_log.score(book)["gates"]
    assert gates["resolved"] == 2
    assert gates["brier"] == pytest.approx(((0.9791 - 1) ** 2 + 0.6668 ** 2) / 2)


def test_a_resolution_with_no_event_day_scores_nothing(book):
    conn = db.get_connection(book)
    _catalyst(conn, 5, 3, "NCT00000005", status="met")
    _resolve(conn, 5, "met", None)
    _call(conn, "2026-11-01", "AAA", 5, "NCT00000005", 0.5)
    conn.commit()
    try:
        assert call_log.scored_gates(conn) == []
    finally:
        conn.close()


def test_a_reopened_resolution_is_not_an_outcome(book):
    conn = db.get_connection(book)
    _catalyst(conn, 6, 3, "NCT00000006")
    _resolve(conn, 6, "met", "2026-11-05")
    _resolve(conn, 6, "reopened", "2026-11-05")
    _call(conn, "2026-11-01", "AAA", 6, "NCT00000006", 0.5)
    conn.commit()
    try:
        assert call_log.scored_gates(conn) == []
    finally:
        conn.close()


def _synthetic(path, gates):
    """One resolved gate per (odds, passed), each called the day before its event."""
    conn = db.get_connection(path)
    for i, (p, passed) in enumerate(gates, start=100):
        _catalyst(conn, i, 3, f"NCT{i:08d}", status="met" if passed else "missed")
        _resolve(conn, i, "met" if passed else "missed", "2026-11-10")
        _call(conn, "2026-11-09", "AAA", i, f"NCT{i:08d}", p)
    conn.commit()
    conn.close()


def test_the_report_scores_the_book_against_a_constant_and_the_table(book):
    _synthetic(book, [(0.9, True), (0.8, False), (0.6, True), (0.3, False)])
    got = OC.report(book)
    assert got["n"] == 4 and got["passed"] == 2 and got["pass_rate"] == 0.5
    assert got["brier"]["book"] == pytest.approx((0.01 + 0.64 + 0.16 + 0.09) / 4)
    assert got["brier"]["constant"] == pytest.approx(0.25)
    table = odds_display.transitions()[("area", "All indications", "p3_to_nda")][0]
    assert got["brier"]["table"] == pytest.approx(
        ((table - 1) ** 2 * 2 + table ** 2 * 2) / 4)
    assert got["auc"] == pytest.approx(0.75)
    gap = got["difference"]["constant"]
    assert gap["point"] == pytest.approx(got["brier"]["book"] - 0.25, abs=1e-4)
    assert gap["low"] <= gap["point"] <= gap["high"]
    # Better than the constant on four gates is not an edge: too few, and the interval
    # crosses nought.
    assert got["edge_shown"] is False and OC.edge_shown(got) is False
    assert got["line"].startswith("Not an edge yet: on 4 resolved gates")


def test_no_edge_where_the_book_scores_worse_than_a_constant(book):
    _synthetic(book, [(0.9, False), (0.9, True), (0.9, True), (0.9, False)])
    got = OC.report(book)
    assert got["brier"]["book"] == pytest.approx(0.41)
    assert got["brier"]["constant"] == pytest.approx(0.25)
    assert got["auc"] == pytest.approx(0.5)
    assert got["edge_shown"] is False
    # Dated by the newest call on file, as a page prints it.
    assert got["line"] == ("Not an edge: on 4 resolved gates the book's gate odds scored "
                           "Brier 0.41 against 0.25 for a constant (2026-11-09).")


def test_an_edge_is_shown_only_on_a_record_that_shows_one(book):
    """Forty gates the odds call almost perfectly: the whole interval of the difference
    is below nought, so the report can say so."""
    _synthetic(book, [(0.95, True)] * 20 + [(0.05, False)] * 20)
    got = OC.report(book)
    assert got["difference"]["constant"]["high"] < 0
    assert got["edge_shown"] is True and got["line"].startswith("On 40 resolved gates")


def test_the_bootstrap_is_seeded(book):
    _synthetic(book, [(0.7, True), (0.4, False), (0.6, False), (0.8, True), (0.5, True)])
    conn = db.get_connection(book)
    try:
        assert OC.build(conn) == OC.build(conn)
    finally:
        conn.close()


def test_with_nothing_resolved_the_line_still_says_not_an_edge(book):
    got = OC.report(book)
    assert got["n"] == 0 and got["edge_shown"] is False
    assert got["line"].startswith("Not an edge: no resolved gate")
    assert OC.summary(book)["edge_shown"] is False


@pytest.mark.parametrize("row, odds, how", [
    ({"gate": "p2_to_p3", "p": 0.4}, 0.289, "named gate"),
    ({"gate": None, "catalyst_type": "PDUFA", "p": 0.12}, 0.906, "FDA decision"),
    ({"gate": None, "catalyst_type": "data readout", "title": "Phase 3, X", "p": 0.7},
     0.578, "phase in the title"),
    ({"gate": None, "catalyst_type": "data readout", "title": "Phase 1/2, X", "p": 0.7},
     0.7, "the book's own odds"),
])
def test_the_tables_odds_for_a_gate(row, odds, how):
    assert OC.table_odds(row, OC._table_rates()) == (pytest.approx(odds), how)


def test_the_scores_route_serves_the_report(book):
    _synthetic(book, [(0.9, True), (0.2, False)])
    out = call_log.score(book)
    assert out["odds_calibration"]["n"] == 2
    assert out["odds_calibration"]["edge_shown"] is False
