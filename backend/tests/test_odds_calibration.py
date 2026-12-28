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
    # A decision resolves on its first cycle: 0.906 at CDER's 193 of 238 (audit OG-5).
    ({"gate": None, "catalyst_type": "PDUFA", "p": 0.12}, 0.906 * 193 / 238,
     "FDA decision, first cycle"),
    ({"gate": "nda_to_approval", "catalyst_type": "regulatory decision", "p": 0.7},
     0.906 * 193 / 238, "FDA decision, first cycle"),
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


# --- by basis, and the windows that closed with nothing seen (audit OG-5) ------------------

def _honest_book(path):
    """Seven scored gates of four kinds (the seventh closed silent and then met, so it is
    scored and not silent), and three called gates whose window closed silent, one of
    them on an extension study."""
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 3, 'Onsale', 1), (2, 3, 'Pipeline', 0)")
    scored = [  # id, kind, asset, p_gate (None: stated legs), outcome
        (1, "PDUFA", 2, 0.72, "met"), (2, "PDUFA", 2, 0.72, "missed"),
        (3, "data readout", 2, None, "met"),
        (4, "data readout", 1, 0.578, "met"), (5, "data readout", 1, 0.65, "met"),
        (6, "data readout", 2, 0.45, "missed")]
    for cid, kind, asset, p, outcome in scored:
        _catalyst(conn, cid, 3, f"NCT000000{cid:02d}", status=outcome, kind=kind,
                  title="Phase 3, X")
        conn.execute("UPDATE catalysts SET asset_id = ? WHERE id = ?", (asset, cid))
        _resolve(conn, cid, outcome, "2026-12-10")
        if p is None:
            conn.execute("INSERT INTO gate_calls (as_of, ticker, catalyst_id, asset_name,"
                         " pos_now, pos_success, pos_failure, price) VALUES"
                         " ('2026-12-01', 'AAA', ?, 'Drug', 0.6, 0.9, 0.1, 10)", (cid,))
        else:
            _call(conn, "2026-12-01", "AAA", cid, f"NCT000000{cid:02d}", p,
                  gate="nda_to_approval" if kind == "PDUFA" else "p3_to_nda")
    silent = [(7, "A Study of the Efficacy and Safety of X", "calendar"),
              (8, "A Study of the Efficacy of X", "phase1:held"),
              (9, "A Long-term Extension Study of X", "calendar")]
    for cid, title, source in silent:
        nct = f"NCT000000{cid:02d}"
        _catalyst(conn, cid, 3, nct, status="unknown", title="Phase 3, X")
        conn.execute("UPDATE catalysts SET asset_id = 2 WHERE id = ?", (cid,))
        conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                     " primary_outcome) VALUES (?, 2, 3, ?, 'Phase 3', 'A response')",
                     (nct, title))
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, resolved_at,"
                     " source, dedupe) VALUES (?, 'unknown', '2026-12-09 06:00:00', ?, ?)",
                     (cid, source, f"u{cid}"))
        _call(conn, "2026-12-01", "AAA", cid, nct, 0.6)
        _call(conn, "2026-12-09", "AAA", cid, nct, 0.1)     # on the closing day: too late
    # Called, closed silent, then met after all: scored, and nowhere as silent.
    _catalyst(conn, 10, 3, "NCT00000010", status="unknown", title="Phase 3, X")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, resolved_at,"
                 " source, dedupe) VALUES (10, 'unknown', '2026-12-09', 'calendar', 'u10')")
    _resolve(conn, 10, "met", "2026-12-12")
    _call(conn, "2026-12-01", "AAA", 10, "NCT00000010", 0.6)
    conn.commit()
    conn.close()


def test_the_report_splits_the_score_by_what_the_odds_rest_on(book):
    _honest_book(book)
    got = OC.report(book)
    assert got["n"] == 7
    by = got["by_basis"]
    assert {k: v["n"] for k, v in by.items()} == {"decision": 2, "stated": 1, "layer": 2,
                                                  "derived": 2}
    assert by["decision"]["passed"] == 1 and by["layer"]["pass_rate"] == 1.0
    assert by["layer"]["brier"]["book"] == pytest.approx(((1 - 0.578) ** 2 + 0.35 ** 2) / 2)
    # A layer gate at the all-indications rate is the table against itself.
    assert by["layer"]["table_equal"] == 1 and by["derived"]["table_equal"] == 0
    rows = {r["gate_catalyst_id"]: r for r in got["rows"]}
    assert rows[4]["basis"] == "layer" and rows[4]["table_equal"] is True
    assert rows[3]["basis"] == "stated" and rows[6]["basis"] == "derived"
    # A decision is set against the table's first-cycle odds, not the eventual rate.
    assert rows[1]["table_odds"] == pytest.approx(0.906 * 193 / 238)
    assert got["table_basis"]["FDA decision, first cycle"] == 2
    assert "sampling error" in got["interval_basis"]


def test_called_gates_that_closed_with_nothing_seen_are_counted_and_scored_both_ways(book):
    """Failures are announced less often than wins, so a score over announced outcomes
    alone flatters the odds. Fourteen Phase 3 windows closed silent between 2026-10-09
    and 2026-12-26 against thirty-two announced."""
    _honest_book(book)
    got = OC.report(book)
    quiet = got["silent"]
    assert (quiet["n"], quiet["not_registrational"], quiet["counted"]) == (3, 1, 2)
    assert {r["gate_catalyst_id"]: r["registrational"] for r in quiet["rows"]} == {
        7: True, 8: True, 9: False}
    # On the last call before the day the window closed, never the one made on it.
    assert all(r["called_on"] == "2026-12-01" and r["p"] == pytest.approx(0.6)
               for r in quiet["rows"])
    failed, passed = quiet["if_all_failed"], quiet["if_all_passed"]
    assert failed["n"] == passed["n"] == 9
    assert failed["pass_rate"] == pytest.approx(5 / 9)
    assert passed["pass_rate"] == pytest.approx(7 / 9)
    assert failed["brier"]["book"] > got["brier"]["book"] > passed["brier"]["book"]
    assert failed["brier"]["constant"] == pytest.approx(5 / 9 * 4 / 9)
    assert got["line"].endswith("2 more called gates closed with nothing seen and are not "
                                "in the score.")
    assert OC.summary(book)["line"] == got["line"]


def test_an_edge_must_hold_whichever_way_the_silent_windows_went():
    shown = {"n": 40, "brier": {"book": 0.10, "constant": 0.20},
             "difference": {"constant": {"low": -0.15, "high": -0.05}}}
    assert OC.edge_shown(shown) is True
    both = {"if_all_failed": {"brier": {"book": 0.15, "constant": 0.22}},
            "if_all_passed": {"brier": {"book": 0.12, "constant": 0.18}}}
    assert OC.edge_shown({**shown, "silent": both}) is True
    one = {**both, "if_all_failed": {"brier": {"book": 0.26, "constant": 0.24}}}
    assert OC.edge_shown({**shown, "silent": one}) is False
    assert OC.edge_shown({**shown, "silent": {"if_all_failed": None,
                                              "if_all_passed": None}}) is True
