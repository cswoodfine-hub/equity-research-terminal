"""The model's calls, recorded as made and scored as the market answers (call_log.py)."""

import datetime as dt

import pytest

import call_log
import db
import history

TICKERS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    path = str(tmp_path / "calls.db")
    db.init(path)
    conn = db.get_connection(path)
    for t in TICKERS:
        conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)", (t, t + " Inc"))
    conn.commit()
    conn.close()
    return path


def _fair(price, upside, target=None):
    return {"ok": True, "equity_per_share": price * (1 + upside), "price_date": "2026-01-02",
            "rating": {"ok": True, "close": price, "value_today": price * (1 + upside),
                       "forward_12m": price * (1 + upside), "upside_12m": upside,
                       "rating": "Buy" if upside > 0 else "Sell"},
            "lenses": [{"key": "targets", "low": target, "mid": target, "high": target}]
            if target else []}


def _stakes(p_gate):
    # Legs in $ millions, 100 million diluted shares: the stake's own swing a share is $8.
    return {"diluted_shares": 100e6, "priced": [
        {"priced": True, "id": 7, "asset_id": 70, "asset_name": "Drugx", "gate": "p3_to_nda",
         "gate_label": "Phase 3 readout", "gate_trial": "NCT1", "expected_date": "2026-06",
         "p_gate": p_gate, "rnpv_now": 500.0, "rnpv_success": 800.0, "rnpv_failure": 0.0,
         "per_share": 8.0, "swing": 800.0}]}


def test_a_day_is_recorded_once_and_never_rewritten(book):
    out = call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                          fair_fn=lambda t: _fair(100.0, 0.2, 120.0),
                          stakes_fn=lambda t: _stakes(0.6))
    assert (out["calls"], out["gates"], out["kept"]) == (1, 1, 0)
    again = call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                            fair_fn=lambda t: _fair(100.0, -0.5), stakes_fn=lambda t: _stakes(0.1))
    assert (again["calls"], again["gates"], again["kept"]) == (0, 0, 1)
    call = call_log.history(book, "AAA")[0]
    assert call["upside_12m"] == 0.2 and call["target_mid"] == 120.0 and call["rating"] == "Buy"
    conn = db.get_connection(book)
    gate = dict(conn.execute("SELECT * FROM gate_calls").fetchone())
    conn.close()
    assert gate["p_gate"] == 0.6 and gate["per_share_now"] == 5.0 \
        and gate["per_share_success"] == 8.0


REFUSED = {"ok": False, "ticker": "BBB", "tier": None,
           "reason": "no value against a price: enterprise value is not on file"}


def test_a_company_the_model_cannot_value_is_a_refusal_with_its_reason(book):
    """No value on the page is a refusal on the record, not a missing row: 69 of 76 were
    on the record on 2026-12-26, and a company the run missed read the same as one it
    refused. ``model_calls`` still holds valued calls and nothing else."""
    out = call_log.record(book, as_of="2026-01-02", tickers=["AAA", "BBB"],
                          fair_fn=lambda t: REFUSED if t == "BBB" else _fair(10.0, 0.1),
                          stakes_fn=lambda t: _stakes(0.6))
    assert (out["calls"], out["refused"], out["errors"]) == (1, 1, [])
    assert call_log.history(book, "BBB") == []
    (refusal,) = call_log.refusals(book, "2026-01-02")
    assert (refusal["ticker"], refusal["reason"]) == ("BBB", REFUSED["reason"])
    assert refusal["source"] == "scheduled" and refusal["price"] is None
    assert refusal["code_fingerprint"] is not None
    conn = db.get_connection(book)
    try:
        # A refused company prices no gate that day.
        assert {r[0] for r in conn.execute("SELECT ticker FROM gate_calls")} == {"AAA"}
    finally:
        conn.close()


def test_a_refusal_is_written_once_a_day_like_a_call(book):
    for reason in ("first", "second"):
        out = call_log.record(book, as_of="2026-01-02", tickers=["BBB"],
                              fair_fn=lambda t, r=reason: {"ok": False, "reason": r},
                              stakes_fn=lambda t: {})
    assert out["refused"] == 0
    assert [r["reason"] for r in call_log.refusals(book)] == ["first"]
    call_log.record(book, as_of="2026-01-03", tickers=["BBB"],
                    fair_fn=lambda t: {"ok": False, "reason": "third", "close": 2.5,
                                       "price_date": "2026-01-02"},
                    stakes_fn=lambda t: {})
    (newest,) = call_log.refusals(book)
    assert (newest["as_of"], newest["reason"], newest["price"], newest["price_date"]) == (
        "2026-01-03", "third", 2.5, "2026-01-02")


def test_the_day_asks_every_company_the_book_covers(book):
    """One the model values makes a call, one it does not makes a refusal, and a ticker
    the book does not hold makes neither. Five of the 76 had no modelled asset on
    2026-12-27 and were never asked."""
    asked = []

    def fair(ticker):
        asked.append(ticker)
        return REFUSED if ticker in ("BBB", "EEE") else _fair(10.0, 0.1)

    out = call_log.record(book, as_of="2026-01-02", fair_fn=fair, stakes_fn=lambda t: {})
    assert asked == TICKERS
    assert (out["calls"], out["refused"]) == (4, 2)
    assert [r["ticker"] for r in call_log.refusals(book)] == ["BBB", "EEE"]
    out = call_log.record(book, as_of="2026-01-03", tickers=["ZZZ"],
                          fair_fn=lambda t: None, stakes_fn=lambda t: {})
    assert (out["calls"], out["refused"]) == (0, 0)


def test_off_when_the_environment_says_so(book, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "0")
    assert call_log.record(book, tickers=["AAA"]) == {"skipped": "ER_TOOL_CALL_LOG=0"}


def _prices(conn, ticker, rows):
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()[0]
    for day, close in rows:
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval) VALUES"
                     " (?, ?, ?, '1d')", (cid, day, close))


def test_upside_that_ranks_the_returns_scores_one_and_a_reversed_street_minus_one(book):
    # Six calls on one day; each stock's return over the month is its upside, XBI flat.
    upsides = [-0.3, -0.1, 0.05, 0.1, 0.2, 0.4]
    for t, up in zip(TICKERS, upsides):
        call_log.record(book, as_of="2026-01-02", tickers=[t],
                        fair_fn=lambda _t, up=up: _fair(100.0, up, 100.0 * (1 - up)),
                        stakes_fn=lambda _t: {})
    conn = db.get_connection(book)
    for t, up in zip(TICKERS, upsides):
        _prices(conn, t, [("2026-01-02", 100.0), ("2026-02-01", 100.0 * (1 + up))])
    for day in ("2026-01-02", "2026-02-01"):
        conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES ('XBI', ?, 50)",
                     (day,))
    conn.commit()
    conn.close()
    out = call_log.score(book, today=dt.date(2026, 3, 1))
    month = out["horizons"]["1m"]
    assert month["model"]["ic"] == pytest.approx(1.0)
    assert month["street"]["ic"] == pytest.approx(-1.0)
    assert month["model"]["hit_rate"] == 1.0 and month["model"]["top_minus_bottom"] > 0
    # A horizon not yet passed is not scored, and says when it will be.
    year = out["horizons"]["12m"]
    assert year["model"]["ic"] is None and year["first_scored"] == "2027-01-02"


def test_a_window_with_no_close_near_its_end_is_not_scored(book):
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2), stakes_fn=lambda t: {})
    conn = db.get_connection(book)
    _prices(conn, "AAA", [("2026-01-02", 100.0), ("2026-01-10", 130.0)])
    conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES ('XBI', '2026-01-02', 50)")
    conn.commit()
    conn.close()
    out = call_log.score(book, today=dt.date(2026, 3, 1))
    assert out["horizons"]["1m"]["model"]["calls"] == 0


def test_a_gate_is_scored_on_the_last_call_before_its_readout(book):
    for day, p in (("2026-01-02", 0.5), ("2026-02-02", 0.9)):
        call_log.record(book, as_of=day, tickers=["AAA"],
                        fair_fn=lambda t: _fair(100.0, 0.1), stakes_fn=lambda t, p=p: _stakes(p))
    conn = db.get_connection(book)
    cid = conn.execute("SELECT id FROM companies WHERE ticker = 'AAA'").fetchone()[0]
    # A result read under the drug's name is not the gate's outcome: until 2026-12-24 the
    # score matched it by company, drug and phase and credited gates with other studies'
    # readouts (audit W7-04). It scores nothing now.
    conn.execute("INSERT INTO trial_readouts (company_id, drug, phase, outcome, event_date)"
                 " VALUES (?, 'Drugx', 3, 'positive', '2026-03-01')", (cid,))
    conn.commit()
    assert call_log.score(book, today=dt.date(2026, 4, 1))["gates"]["resolved"] == 0
    # The gate's own catalyst resolving is: the figure the drug-name route gave, kept.
    conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date,"
                 " status, updated_at) VALUES (7, ?, 'data readout', '2026-06', 'met',"
                 " '2026-03-20')", (cid,))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source)"
                 " VALUES (7, 'met', '2026-03-01', 'hand')")
    conn.commit()
    conn.close()
    gates = call_log.score(book, today=dt.date(2026, 4, 1))["gates"]
    assert gates["resolved"] == 1 and gates["brier"] == pytest.approx((0.9 - 1) ** 2)
    band = [b for b in gates["bands"] if b["gates"]][0]
    assert band["odds"] == "80% to 100%" and band["passed"] == 1.0


def test_the_history_export_carries_the_calls(book, tmp_path):
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2), stakes_fn=lambda t: _stakes(0.6))
    written = history.export(book, tmp_path / "hist")
    assert written["model_calls"] == 1 and written["gate_calls"] == 1


def test_without_the_stakes_own_figure_the_legs_are_millions_over_the_shares(book):
    stakes = _stakes(0.6)
    for key in ("per_share", "swing"):
        stakes["priced"][0].pop(key)
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2), stakes_fn=lambda t: stakes)
    conn = db.get_connection(book)
    gate = dict(conn.execute("SELECT * FROM gate_calls").fetchone())
    conn.close()
    assert gate["per_share_now"] == 5.0 and gate["per_share_success"] == 8.0



# --- where a call came from ----------------------------------------------------------

def test_a_recorded_call_says_this_database_computed_it(book):
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2, 120.0),
                    stakes_fn=lambda t: _stakes(0.6))
    conn = db.get_connection(book)
    call = conn.execute("SELECT source FROM model_calls").fetchone()["source"]
    gate = conn.execute("SELECT source FROM gate_calls").fetchone()["source"]
    conn.close()
    assert call == "scheduled" and gate == "scheduled"


def test_a_call_brought_in_from_another_book_says_so(book):
    """A row loaded from an exported history is not a call this database made on the day,
    and the table has to be able to say which is which."""
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2, 120.0),
                    stakes_fn=lambda t: _stakes(0.6), source="backfill")
    conn = db.get_connection(book)
    assert conn.execute("SELECT source FROM model_calls").fetchone()["source"] == "backfill"
    conn.close()


def test_the_source_survives_an_export_and_a_rebuild(book, tmp_path):
    """Provenance that is lost at the first hop is not provenance."""
    call_log.record(book, as_of="2026-01-02", tickers=["AAA"],
                    fair_fn=lambda t: _fair(100.0, 0.2, 120.0),
                    stakes_fn=lambda t: _stakes(0.6), source="backfill")
    out = tmp_path / "hist"
    history.export(book, out)
    rebuilt = str(tmp_path / "again.db")
    history.rebuild(rebuilt, out)
    conn = db.get_connection(rebuilt)
    assert conn.execute("SELECT source FROM model_calls").fetchone()["source"] == "backfill"
    conn.close()


# --- the odds the model had, named or not --------------------------------------------

def _gate_row(book, **fields):
    conn = db.get_connection(book)
    cols = ["as_of", "ticker"] + list(fields)
    vals = ["2026-01-02", "AAA"] + list(fields.values())
    conn.execute(f"INSERT INTO gate_calls ({', '.join(cols)}) "
                 f"VALUES ({', '.join('?' * len(cols))})", vals)
    conn.commit()
    row = conn.execute("SELECT * FROM gate_calls ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return row


def test_a_named_transition_keeps_its_published_odds(book):
    row = _gate_row(book, catalyst_id=1, p_gate=0.58, pos_now=0.5,
                    pos_success=0.9, pos_failure=0.0)
    assert call_log.p_in_force(row) == 0.58


def test_a_stated_legs_gate_has_its_odds_read_off_its_legs(book):
    """No named transition, so p_gate is null, but the odds are in the legs:
    pos_now = p * met + (1 - p) * missed."""
    row = _gate_row(book, catalyst_id=2, p_gate=None, pos_now=0.867,
                    pos_success=1.0, pos_failure=0.0)
    assert call_log.p_in_force(row) == pytest.approx(0.867)


def test_odds_are_read_off_legs_that_do_not_start_at_zero(book):
    row = _gate_row(book, catalyst_id=3, p_gate=None, pos_now=0.6888,
                    pos_success=1.0, pos_failure=0.2221)
    assert call_log.p_in_force(row) == pytest.approx(0.5999, abs=1e-4)


def test_a_gate_whose_legs_are_equal_decides_nothing_and_scores_nothing(book):
    row = _gate_row(book, catalyst_id=4, p_gate=None, pos_now=0.5,
                    pos_success=0.5, pos_failure=0.5)
    assert call_log.p_in_force(row) is None


def test_legs_that_imply_an_impossible_probability_are_refused(book):
    row = _gate_row(book, catalyst_id=5, p_gate=None, pos_now=0.95,
                    pos_success=0.5, pos_failure=0.0)
    assert call_log.p_in_force(row) is None, "1.9 is not a probability"


def test_a_gate_missing_a_leg_scores_nothing(book):
    row = _gate_row(book, catalyst_id=6, p_gate=None, pos_now=0.5,
                    pos_success=None, pos_failure=0.0)
    assert call_log.p_in_force(row) is None


def test_a_registry_dated_resolution_scores_only_calls_made_before_the_due_date(tmp_path):
    """The registry records a futility stop weeks after it happened. A call made between
    the stop and the registry's update was made after the fact, so the latest day a call
    counts as a prediction is the trial's own due date."""
    import datetime as dt
    import db as _db
    import call_log as CL
    path = str(tmp_path / "c.db")
    _db.init(path)
    conn = _db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA')")
    conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date, date_confidence, title,"
                 " status, updated_at) VALUES (1, 1, 'data readout', '2026-08-01', 'estimated', 'Phase 3, X', 'missed', '2026-09-15')")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source, evidence, basis, dedupe)"
                 " VALUES (1, 'missed', '2026-09-15', 'trial_readouts:registry', 'e', 'b', 'e')")
    cols = "as_of, ticker, catalyst_id, gate, p_gate, price"
    conn.execute(f"INSERT INTO gate_calls ({cols}) VALUES ('2026-07-01', 'AAA', 1, 'p3_to_nda', 0.6, 10)")   # before due: counts
    conn.execute(f"INSERT INTO gate_calls ({cols}) VALUES ('2026-08-20', 'AAA', 1, 'p3_to_nda', 0.9, 10)")   # after due, before the registry: not a prediction
    conn.commit()
    conn.close()
    got = CL.score(path)
    assert got["gates"]["resolved"] == 1
    assert abs(got["gates"]["brier"] - (0.6 - 0.0) ** 2) < 1e-9
