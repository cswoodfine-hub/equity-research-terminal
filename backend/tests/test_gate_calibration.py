"""The gate calibration (gate_calibration.py) and the implied move record
(implied_record.py).

What can go wrong: a stake read from a call made after the readout, a readout matched to
a gate on another drug, a reaction called explained when no odds could reach it, an
event with no stake dropped from the count, an implied move rewritten on a second run or
invented where no chain answered.
"""

import datetime as dt

import pytest

import db
import gate_calibration as G
import history
import implied_record as IR
import universe_command


# --- the pure parts ---------------------------------------------------------------------
def test_a_drug_field_is_every_name_it_carries():
    assert G.drug_names("Rhapsido (remibrutinib)") == ["rhapsido", "remibrutinib"]
    assert G.same_drug("Rhapsido (remibrutinib)", "Remibrutinib")
    assert G.same_drug("ivonescimab", "X", ["Ivonescimab"])
    assert not G.same_drug("ivonescimab", "Keytruda", ["pembrolizumab"])
    assert not G.same_drug("abc", "abc")                  # under four characters decides nothing
    assert G.in_title("ivonescimab", "Ivonescimab HARMONi-3 squamous cohort primary PFS")
    assert not G.in_title("ivonescimab", "Phase 3, Keytruda")


def test_a_stake_is_the_leg_less_the_risked_value_and_the_ceiling_is_certainty():
    call = {"price": 10.0, "per_share_now": 1.0, "per_share_success": 1.2,
            "per_share_failure": 0.9, "pos_now": 0.4}
    up = G.stake(call, "positive")
    assert up["move"] == pytest.approx(0.02) and up["weight"] == pytest.approx(0.1)
    assert up["ceiling"] == pytest.approx((1.0 / 0.4 - 1.0) / 10.0)   # the odds taken to one
    assert up["step"] == pytest.approx(0.2)
    down = G.stake(call, "negative")
    assert down["move"] == pytest.approx(-0.01) and down["ceiling"] == pytest.approx(-0.1)
    assert G.stake({"price": None, "per_share_now": 1.0}, "positive")["move"] is None


def test_the_verdict_says_whether_the_legs_could_have_carried_the_reaction():
    assert G.verdict(0.01, 0.02, 0.15) == "within"
    assert G.verdict(0.10, 0.02, 0.15) == "legs"          # beyond the stake, inside the ceiling
    assert G.verdict(0.90, 0.02, 0.15) == "size"          # no odds reach it
    assert G.verdict(-0.05, 0.02, 0.15) == "wrong way"
    assert G.verdict(-0.30, -0.01, -0.10) == "size"
    assert G.verdict(None, 0.02, 0.15) is None and G.verdict(0.1, None, None) is None


# --- the build ----------------------------------------------------------------------------
def _days(start: dt.date, n: int) -> list:
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day.isoformat())
        day += dt.timedelta(days=1)
    return out


def _book(tmp_path):
    """Two companies. AAA: a gate priced on its drug before a readout that doubled the
    share. BBB: valued, a readout on a drug with no gate. A third readout is older than
    the call log."""
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'BBB')")
    days = _days(dt.date(2026, 9, 1), 60)
    event = days[40]
    for i, day in enumerate(days):
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                     " VALUES (1, ?, ?, '1d', 'test')", (day, 20.0 if i >= 40 else 10.0))
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                     " VALUES (2, ?, 50, '1d', 'test')", (day,))
        conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES ('XBI', ?, 100)",
                     (day,))
    before, after = days[38], days[45]
    for ticker, price in (("AAA", 10.0), ("BBB", 50.0)):
        for as_of in (days[30], before, after):
            conn.execute("INSERT INTO model_calls (as_of, ticker, cohort, price, price_date,"
                         " fair_value) VALUES (?, ?, 'biotech', ?, ?, 12)",
                         (as_of, ticker, price, as_of))
    gate = ("INSERT INTO gate_calls (as_of, ticker, catalyst_id, asset_name, expected_date,"
            " pos_now, pos_success, pos_failure, per_share_now, per_share_success,"
            " per_share_failure, price) VALUES (?, 'AAA', 7, 'Wonderdrug', ?, 0.4, 0.5, 0.3,"
            " 1.0, ?, 0.75, ?)")
    conn.execute(gate, (before, event, 1.25, 10.0))
    # A call made after the readout, with a far larger stake: it must never be the one read.
    conn.execute(gate, (after, event, 9.0, 20.0))
    readout = ("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
               " event_date, quote, source_url) VALUES (?, ?, ?, 3, ?, ?, 'q', 'u')")
    conn.execute(readout, ("a-1", 1, "wonderdrug", "positive", event))
    conn.execute(readout, ("a-1-press", 1, "Wonderdrug", "positive", event))   # the same event
    conn.execute(readout, ("b-1", 2, "otherdrug", "positive", event))
    conn.execute(readout, ("a-0", 1, "wonderdrug", "negative", days[5]))       # before the log
    conn.commit()
    conn.close()
    return path, event, before


def test_a_readout_is_set_against_the_stake_recorded_before_it(tmp_path, monkeypatch):
    path, event, before = _book(tmp_path)
    monkeypatch.setattr(G.engines, "home", lambda db_path=None: {"AAA": "biotech",
                                                                 "BBB": "biotech"})
    got = G.build(path, since="2026-01-01")
    rows = {(r["ticker"], r["event_date"], r["outcome"]): r for r in got["rows"]}
    assert len(got["rows"]) == 3                       # the press copy is the same event
    aaa = rows[("AAA", event, "positive")]
    assert aaa["state"] == "priced" and aaa["call_date"] == before
    assert aaa["book_move"] == pytest.approx(0.025)    # (1.25 - 1.0) / 10, not the later call's
    assert aaa["reaction"] == pytest.approx(1.0)       # 10 to 20 against a flat benchmark
    assert aaa["ceiling"] == pytest.approx(0.15) and aaa["verdict"] == "size"
    assert rows[("BBB", event, "positive")]["state"] == "no_gate"
    old = [r for r in got["rows"] if r["outcome"] == "negative"][0]
    assert old["state"] == "before_log" and old["book_move"] is None
    s = got["summary"]
    assert s["states"]["priced"]["events"] == 1 and s["states"]["no_gate"]["events"] == 1
    assert s["priced"]["verdicts"] == {"size": 1}
    assert s["priced"]["median_abs_book_move"] == pytest.approx(0.025)


def test_the_book_today_counts_who_carries_a_gate_at_all(tmp_path, monkeypatch):
    path, _event, _before = _book(tmp_path)
    monkeypatch.setattr(G.engines, "home", lambda db_path=None: {"AAA": "biotech",
                                                                 "BBB": "biotech"})
    today = G.build(path, since="2026-01-01")["book_today"]
    biotech = [e for e in today["by_engine"] if e["engine"] == "biotech"][0]
    assert biotech["companies"] == 2 and biotech["companies_valued"] == 2
    assert biotech["companies_with_gates"] == 1 and biotech["gates"] == 1


# --- the implied move record --------------------------------------------------------------
def _calendar(tmp_path):
    path = str(tmp_path / "i.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA')")
    cat = ("INSERT INTO catalysts (company_id, catalyst_type, expected_date,"
           " date_confidence, title, status, is_curated) VALUES (1, ?, ?, 'estimated', ?, ?, ?)")
    conn.execute(cat, ("data readout", "2026-12-15", "Wonderdrug Phase 3 topline", "pending", 1))
    conn.execute(cat, ("data readout", "2026-12-20", "Phase 3, Wonderdrug registry", "pending", 0))
    conn.execute(cat, ("PDUFA", "2028-06-01", "Wonderdrug PDUFA", "pending", 1))     # too far
    conn.execute(cat, ("data readout", "2026-12-10", "Wonderdrug old", "met", 1))    # closed
    conn.commit()
    conn.close()
    return path


def test_the_record_appends_once_a_day_and_invents_nothing(tmp_path):
    path = _calendar(tmp_path)
    today = dt.date(2026, 12, 1)
    asked = []

    def moves(requests):
        asked.extend(requests)
        # the curated event's chain answers; the registry one has no expiry late enough
        return {("AAA", "2026-12-15"): {"expiry": "2026-12-18", "iv": 1.2, "years": 0.05,
                                        "move": 0.27, "spot": 10.0}}

    got = IR.record(path, today=today, moves_fn=moves)
    lag = (dt.date(2026, 12, 20) + dt.timedelta(days=IR.REGISTRY_LAG_DAYS)).isoformat()
    assert sorted(asked) == [("AAA", "2026-12-15"), ("AAA", lag)]   # registry dates lag
    assert got == {"as_of": "2026-12-01", "events": 2, "written": 1, "kept": 0, "no_chain": 1,
                   "asked_today": 0, "repeated": 0, "left_out": 0}
    again = IR.record(path, today=today, moves_fn=lambda r: {
        ("AAA", "2026-12-15"): {"expiry": "2026-12-18", "iv": 9.9, "years": 0.05,
                                "move": 2.2, "spot": 10.0}})
    # The day's row is on file, so the event is not asked for again, and the figure a
    # second read would have brought is not written over the first.
    assert again["written"] == 0 and again["asked_today"] == 1
    conn = db.get_connection(path)
    try:
        rows = conn.execute("SELECT move, title FROM implied_moves").fetchall()
        assert [(r["move"], r["title"]) for r in rows] == [(0.27, "Wonderdrug Phase 3 topline")]
        assert IR.before(conn, "AAA", "2026-12-02")[0]["move"] == 0.27
        assert IR.before(conn, "AAA", "2026-12-01") == []          # the same day is not before
        assert ("AAA", "Wonderdrug Phase 3 topline") in IR.latest(conn)
    finally:
        conn.close()


def test_a_day_on_which_no_chain_answers_says_so(tmp_path):
    path = _calendar(tmp_path)
    got = IR.record(path, today=dt.date(2026, 12, 1), moves_fn=lambda requests: {})
    assert got["written"] == 0 and got["no_chain"] == 2
    assert "no chain answered for any of the day's events" in got["note"]


def test_the_market_list_is_ordered_by_the_priced_move_and_says_what_the_book_holds(tmp_path):
    path = _calendar(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'BBB')")
    add = ("INSERT INTO implied_moves (as_of, ticker, symbol, title, expected_date,"
           " options_from, expiry, iv, years, move) VALUES ('2026-12-01', ?, ?, ?, ?, ?,"
           " '2026-12-18', 1.0, 0.05, ?)")
    conn.execute(add, ("AAA", "AAA", "Wonderdrug Phase 3 topline", "2026-12-15",
                       "2026-12-15", 0.30))
    conn.execute(add, ("BBB", "BBB", "Otherdrug Phase 3", "2026-12-16", "2026-12-16", 0.60))
    conn.execute("INSERT INTO model_calls (as_of, ticker, cohort, price, price_date,"
                 " fair_value) VALUES ('2026-12-01', 'AAA', 'biotech', 10, '2026-11-30', 12)")
    conn.execute("INSERT INTO gate_calls (as_of, ticker, catalyst_id, asset_id, asset_name,"
                 " expected_date, pos_now, pos_success, pos_failure, per_share_now,"
                 " per_share_success, per_share_failure, price) VALUES ('2026-12-01', 'AAA',"
                 " 7, 3, 'Wonderdrug', '2026-12-15', 0.4, 0.5, 0.3, 1.0, 1.25, 0.75, 10)")
    conn.commit()
    got = G.market(conn, today=dt.date(2026, 12, 2))
    conn.close()
    # No price series: no event move is read, and the whole move orders the rest.
    assert [r["ticker"] for r in got["rows"]] == ["BBB", "AAA"]
    bbb, aaa = got["rows"]
    assert bbb["state"] == "not_valued" and bbb["book_up"] is None
    assert aaa["state"] == "priced" and aaa["asset_id"] == 3
    assert aaa["event_move"] is None and "closes" in aaa["event_why"]
    assert aaa["book_up"] == pytest.approx(0.025) and aaa["ratio"] is None
    assert aaa["date_confidence"] is None      # no catalyst number, so no precision


# --- the event's own move --------------------------------------------------------------------
def _walk(n, step, start=100.0):
    """Closes alternating up and down by ``step`` in logs: a daily spread of about ``step``."""
    import math
    out, c = [], start
    for i, day in enumerate(_days(dt.date(2026, 4, 1), n)):
        c *= math.exp(step if i % 2 else -step)
        out.append((day, c))
    return out


def test_the_event_move_is_the_whole_variance_less_the_ordinary_days():
    import math
    series = _walk(140, 0.02)
    day = series[-1][0]
    expiry = (dt.date.fromisoformat(day) + dt.timedelta(days=28)).isoformat()   # 20 sessions
    sd = IR.ordinary_spread(series, day)
    assert sd == pytest.approx(0.02, rel=0.01)
    whole = {"as_of": day, "iv": 0.6, "years": 28 / 365, "expiry": expiry}
    got = IR.event_only(whole, series)
    assert got["sessions"] == 20
    assert got["event_move"] == pytest.approx(math.sqrt(0.36 * 28 / 365 - sd * sd * 20))
    assert got["ordinary_vol"] == pytest.approx(sd * math.sqrt(252))
    # An expiry priced at no more than the ordinary days leaves nothing for the event.
    assert IR.event_only({**whole, "iv": 0.2}, series)["event_move"] == 0.0
    # Too few closes, or a read with no volatility, is said and not guessed.
    short = IR.event_only(whole, series[:30])
    assert short["event_move"] is None and "closes" in short["why"]
    assert IR.event_only({**whole, "iv": None}, series)["why"]


def test_a_distant_event_does_not_rank_above_a_near_one_for_its_ordinary_days(tmp_path):
    """The whole move to a far expiry is larger for the ordinary days alone; the list is
    ordered by the event's share."""
    path = _calendar(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'BBB')")
    for cid in (1, 2):
        for day, close in _walk(140, 0.03):
            conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                         " VALUES (?, ?, ?, '1d', 'test')", (cid, day, close))
    last = _walk(140, 0.03)[-1][0]
    add = ("INSERT INTO implied_moves (as_of, ticker, symbol, title, expected_date,"
           " options_from, expiry, iv, years, move) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
    near_exp = (dt.date.fromisoformat(last) + dt.timedelta(days=9)).isoformat()
    far_exp = (dt.date.fromisoformat(last) + dt.timedelta(days=150)).isoformat()
    # AAA: a week off, 1.0 volatility. BBB: five months off, 0.5: the larger whole move,
    # nearly all of it the share's ordinary days.
    conn.execute(add, (last, "AAA", "AAA", "Near Phase 3", near_exp, near_exp, near_exp,
                       1.0, 9 / 365, (9 / 365) ** 0.5))
    conn.execute(add, (last, "BBB", "BBB", "Far Phase 3", far_exp, far_exp, far_exp,
                       0.5, 150 / 365, 0.5 * (150 / 365) ** 0.5))
    conn.commit()
    got = G.market(conn, today=dt.date.fromisoformat(last))
    conn.close()
    near, far = {r["ticker"]: r for r in got["rows"]}["AAA"], {r["ticker"]: r for r in got["rows"]}["BBB"]
    assert far["implied_move"] > near["implied_move"]
    assert near["event_move"] > far["event_move"]
    assert [r["ticker"] for r in got["rows"]] == ["AAA", "BBB"]


def test_the_record_travels_with_the_history_and_keeps_the_tab_s_lag():
    assert "implied_moves" in history.HISTORY_TABLES
    assert history.SAME_ROW["implied_moves"] == (
        ("as_of", "ticker", "title", "options_from"), True)
    # The tab reads the live chain from the day the record does, by the record's own rule.
    assert not hasattr(universe_command, "TOPLINE_LAG_DAYS")


# --- which contract is read (2026-12-28) ----------------------------------------------------
def test_an_expiry_is_sought_from_the_day_the_result_is_likely_not_months_after():
    """Until 2026-12-28 every registry date was read 120 days on, so nine reads in ten priced
    an expiry a median 134 sessions out. The middle result of 229 came 59 days after."""
    today, day = dt.date(2026, 12, 28), dt.date(2027, 2, 1)
    assert IR.options_from(day, False, today) == day                     # a stated day is the day
    assert IR.options_from(day, True, today) == dt.date(2027, 4, 2)      # the registry's, 60 on
    late = dt.date(2026, 10, 1)                                          # 88 days past completion
    assert IR.options_from(late, True, today) == late + dt.timedelta(days=120)
    assert IR.options_from(dt.date(2026, 8, 1), True, today) is None     # past every window
    assert IR.options_from(dt.date(2026, 12, 27), False, today) is None


def _studies(tmp_path):
    path = str(tmp_path / "s.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'AAA', 'AAA', 'USD')")
    trial = ("INSERT INTO trials (nct_id, title, phase, primary_outcome) VALUES (?, ?, ?, ?)")
    conn.execute(trial, ("NCT00000001", "Wonderdrug in Asthma", "Phase 3", "FEV1 at week 52"))
    conn.execute(trial, ("NCT00000002", "Long-term Extension of Wonderdrug", "Phase 3",
                         "Number of participants with adverse events"))
    conn.execute(trial, ("NCT00000003", "Wonderdrug Dose Finding", "Phase 1", "Safety"))
    cat = ("INSERT INTO catalysts (company_id, catalyst_type, expected_date, guided_date,"
           " date_confidence, title, description, status, is_curated)"
           " VALUES (1, 'data readout', ?, ?, 'estimated', ?, ?, 'pending', 0)")
    conn.execute(cat, ("2027-02-01", "2027-06-30", "Phase 3, Asthma", "NCT00000001"))
    conn.execute(cat, ("2027-02-01", None, "Phase 3, Extension", "NCT00000002"))
    conn.execute(cat, ("2027-02-01", None, "Phase 1, Dose", "NCT00000003"))
    conn.commit()
    return conn


def test_the_company_s_date_is_used_and_studies_that_move_no_share_are_left_out(tmp_path):
    conn = _studies(tmp_path)
    events, left = IR.calendar(conn, dt.date(2026, 12, 28))
    conn.close()
    assert [(e["title"], e["expected_date"], e["options_from"]) for e in events] == [
        ("Phase 3, Asthma", "2027-06-30", "2027-06-30")]
    assert left == {"an extension, follow-up or safety study": 1, "a Phase 1 or Phase 4 study": 1}


def test_a_registry_date_is_not_read_at_a_large_company(tmp_path, monkeypatch):
    import readout_moves
    path = _calendar(tmp_path)
    monkeypatch.setattr(readout_moves, "company_inputs",
                        lambda conn, cid, ticker: {"market_cap_musd": 90_000.0})
    conn = db.get_connection(path)
    events, left = IR.calendar(conn, dt.date(2026, 12, 1))
    conn.close()
    assert [e["title"] for e in events] == ["Wonderdrug Phase 3 topline"]     # the curated day
    assert left == {"a registry date at a company of $25bn or more": 1}


def test_a_quote_already_on_file_is_not_filed_again_as_another_day_s(tmp_path):
    path = _calendar(tmp_path)
    chain = {("AAA", "2026-12-15"): {"expiry": "2026-12-18", "iv": 1.2, "years": 0.05,
                                     "move": 0.27, "spot": 10.0,
                                     "quoted_at": "2026-11-27T16:00:00"}}
    first = IR.record(path, today=dt.date(2026, 11, 29), moves_fn=lambda r: chain)
    second = IR.record(path, today=dt.date(2026, 11, 30), moves_fn=lambda r: chain)
    assert (first["written"], second["written"], second["repeated"]) == (1, 0, 1)
    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM implied_moves").fetchone()[0] == 1
    conn.close()


def test_a_stale_read_or_a_closed_event_is_not_what_the_market_prices_now(tmp_path):
    conn = db.get_connection(_calendar(tmp_path))
    add = ("INSERT INTO implied_moves (as_of, ticker, symbol, title, catalyst_id, expected_date,"
           " options_from, expiry, iv, years, move, quoted_at) VALUES (?, 'AAA', 'AAA', ?, ?, ?,"
           " ?, ?, 1.0, 0.05, 0.3, '2026-12-01')")
    done = conn.execute("SELECT id FROM catalysts WHERE status = 'met'").fetchone()[0]
    ahead = "2027-01-10"
    conn.execute(add, ("2026-12-01", "One", None, ahead, ahead, "2027-01-15"))
    conn.execute(add, ("2026-12-01", "Two", None, ahead, ahead, "2027-01-15"))
    conn.execute(add, ("2026-10-01", "Stale", None, ahead, ahead, "2027-01-15"))
    conn.execute(add, ("2026-12-01", "Closed", done, ahead, ahead, "2027-01-15"))
    conn.execute(add, ("2026-12-01", "Past", None, "2026-12-01", "2026-12-01", "2026-12-04"))
    conn.commit()
    got = G.market(conn, today=dt.date(2026, 12, 5))["rows"]
    price = IR.nearest_price(conn, "AAA", dt.date(2026, 12, 5))
    conn.close()
    assert {r["title"] for r in got} == {"One", "Two"}
    assert {r["shared"] for r in got} == {2}            # the one price, said on both lines
    assert price["events"] == 2 and price["expiry"] == "2027-01-15"


def test_a_price_that_expires_before_the_company_s_own_date_is_not_shown(tmp_path):
    """Elsunersen, 28 December 2026: read to 21 May 2027 on the registry's date, for a result
    Praxis puts in 2027."""
    conn = db.get_connection(_calendar(tmp_path))
    cid = conn.execute("SELECT id FROM catalysts WHERE COALESCE(status, 'pending') = 'pending'").fetchone()[0]
    conn.execute("INSERT INTO implied_moves (as_of, ticker, symbol, title, catalyst_id, expected_date,"
                 " options_from, expiry, iv, years, move, quoted_at) VALUES ('2026-12-01', 'AAA', 'AAA',"
                 " 'Moved', ?, '2026-12', '2027-04-30', '2027-05-21', 1.0, 0.05, 0.3, '2026-12-01')", (cid,))
    today = dt.date(2026, 12, 5)
    conn.execute("UPDATE catalysts SET guided_date = '2027-03-31' WHERE id = ?", (cid,))
    assert [m["title"] for m in IR.current(conn, today, "AAA")] == ["Moved"]
    conn.execute("UPDATE catalysts SET guided_date = '2027-12-31' WHERE id = ?", (cid,))
    assert IR.current(conn, today, "AAA") == []
    conn.close()
