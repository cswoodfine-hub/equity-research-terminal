"""Steps 5 and 10b score a forecast only where it was logged before the day of the event.

    cd backend && ER_TOOL_WATCH_MINUTES=0 .venv/bin/python -m pytest ../research/edge/test_scorers_cut.py
"""

import importlib.util
import json
import pathlib
import sys

import pytest

import db

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def _load(name):
    spec = importlib.util.spec_from_file_location(f"edge_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IO = _load("ledger_io")
F = _load("forecast_set")


@pytest.fixture
def book(tmp_path, monkeypatch):
    """Three catalysts. 1: a Phase 3 that read out on 10 December and that the book
    resolved on the 14th. 2: an FDA decision on 2 November 2024 that the book only
    resolved on 12 December 2026. 3: still pending."""
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A Inc')")
    for cid, kind, expected, status in ((1, "data readout", "2026-12-20", "met"),
                                        (2, "PDUFA", "2024-11-02", "missed"),
                                        (3, "data readout", "2027-03-31", "pending")):
        conn.execute(
            "INSERT INTO catalysts (id, company_id, catalyst_type, title, expected_date,"
            " status, updated_at) VALUES (?, 1, ?, ?, ?, ?, '2026-12-22 09:00:00')",
            (cid, kind, f"catalyst {cid}", expected, status))
    for cid, outcome, event, resolved in ((1, "met", "2026-12-10", "2026-12-14 07:20:00"),
                                          (2, "missed", "2024-11-02", "2026-12-12 07:20:00")):
        conn.execute(
            "INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
            " source, dedupe) VALUES (?, ?, ?, ?, 'announced', ?)",
            (cid, outcome, event, resolved, f"k{cid}"))
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", pathlib.Path(path))
    return path


def test_the_day_of_the_event_is_the_cut_and_not_the_day_the_book_caught_up(book):
    conn = db.get_connection(book)
    try:
        outcomes = IO.outcomes(conn)
    finally:
        conn.close()
    assert set(outcomes) == {1, 2}
    assert (outcomes[1]["date"], outcomes[1]["passed"]) == ("2026-12-10", True)
    rows = [{"run": "2026-12-08", "p": 0.60},       # before the result: a forecast
            {"run": "2026-12-10", "p": 0.70},       # the day of the result: not one
            {"run": "2026-12-12", "p": 0.95}]       # after it, before the book resolved it
    assert IO.in_force(rows, outcomes[1])["p"] == 0.60
    assert IO.in_force(rows[1:], outcomes[1]) is None
    # A decision of 2024 the book resolved in December 2026: no December row forecast it.
    assert IO.in_force(rows, outcomes[2]) is None


def _ledger(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def test_step_10b_scores_the_row_before_the_event(book, tmp_path, monkeypatch):
    """The old cut was the catalyst's last change (22 December here), which took the
    newest row of all: one logged twelve days after the result."""
    def row(run, cid, p):
        return {"run": run, "key": f"{cid}:AAA", "catalyst_id": cid, "ticker": "AAA",
                "p_book": p, "p_s0": None, "p_e1": None}
    monkeypatch.setattr(F, "LEDGER", _ledger(tmp_path / "f.ndjson", [
        row("2026-12-08", 1, 0.60), row("2026-12-12", 1, 0.95), row("2026-12-21", 1, 0.99),
        row("2026-12-08", 2, 0.50), row("2026-12-08", 3, 0.40)]))
    monkeypatch.setattr(F, "LSE_LEDGER", tmp_path / "none.ndjson")
    got = F.score()
    assert (got["logged"], got["resolved"], got["logged_too_late"]) == (3, 1, 1)
    assert got["p_book"] == {"n": 1, "brier": pytest.approx((0.60 - 1) ** 2),
                             "log_loss": pytest.approx(0.5108, abs=1e-4)}


def test_step_5_counts_a_gate_only_on_a_row_logged_before_its_event(book, tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    try:
        S = _load("shadow_step5")
    except Exception as exc:                                   # noqa: BLE001
        pytest.skip(f"the registry model's modules are not importable here: {exc}")

    def row(run, cid):
        return {"run": run, "catalyst_id": cid, "gate": "p3_to_nda", "book_p": 0.6}
    monkeypatch.setattr(S, "LEDGER", _ledger(tmp_path / "s.ndjson", [
        row("2026-12-08", 1), row("2026-12-12", 1),
        row("2026-12-08", 2),             # the 2024 decision, resolved after the registration
        row("2026-12-08", 3)]))
    got = S.score()
    # Catalyst 2's event predates the registration, so it is no forward gate at all; the
    # old cut, the resolution's time, counted it on the 8 December row.
    assert (got["resolved"], got["phase3_resolved"], got["logged_too_late"]) == (1, 1, 0)
    # Only rows after the result: counted as logged too late, never scored.
    monkeypatch.setattr(S, "LEDGER", _ledger(tmp_path / "s2.ndjson", [row("2026-12-12", 1)]))
    got = S.score()
    assert (got["resolved"], got["logged_too_late"]) == (0, 1)
