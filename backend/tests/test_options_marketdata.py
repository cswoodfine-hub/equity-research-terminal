"""The documented options source: MarketData.app's chain read into the book's own parser.

The two fixtures are the provider's answers for its open demo symbol, read 2026-12-01
with no account: the expiry list, and a chain asked for with ``strikeLimit=2``.
"""

import datetime as dt
import json
import pathlib

import pytest

import db
import event_moves
import implied_record as IR
import options_marketdata as M

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def _fixture(name):
    return json.loads((FIXTURES / name).read_text())


def _serve(log, cost=None):
    """A stand-in for the HTTP read that serves the two saved answers."""
    def get(path, params=None):
        log.append((path, dict(params or {})))
        if path.startswith("expirations/"):
            return _fixture("marketdata_expirations_aapl.json"), cost
        return _fixture("marketdata_chain_aapl.json"), cost
    return get


def test_the_expiry_list_is_read_as_dates_in_order():
    got = M.parse_expirations(_fixture("marketdata_expirations_aapl.json"))
    assert got[0] == dt.date(2026, 12, 2) and got == sorted(got)
    assert dt.date(2027, 3, 19) in got
    assert M.parse_expirations({"s": "no_data"}) == []
    assert M.parse_expirations(None) == []


def test_the_chain_is_read_by_the_parser_cboe_s_chain_was_read_by():
    payload = _fixture("marketdata_chain_aapl.json")
    chain = event_moves.parse_chain(M.as_cboe(payload), "AAPL")
    march = [e for e in chain["expiries"] if e["expiry"] == dt.date(2027, 3, 19)][0]
    # 350 and 360 sit either side of 358.78; each strike is the mean of its call and put
    low, high = (0.2698 + 0.273) / 2, (0.2622 + 0.2656) / 2
    want = low + (358.78 - 350) / 10 * (high - low)
    assert march["iv"] == pytest.approx(want, abs=1e-9)
    assert march["strikes"] == (350, 360) and march["quotes"] == 4
    assert chain["spot"] == 358.78
    # the quote is the provider's own stamp, a day delayed, on New York's clock
    stamp = max(payload["updated"])
    utc = dt.datetime.fromtimestamp(stamp, dt.timezone.utc)
    assert chain["as_of"].date() in (utc.date(), utc.date() - dt.timedelta(days=1))
    assert chain["as_of"].tzinfo is None
    assert 0 < march["t"] < 1


def test_an_answer_that_is_not_ok_or_carries_no_price_is_no_chain():
    assert M.as_cboe({"s": "no_data"}) is None
    assert M.as_cboe(None) is None
    bare = dict(_fixture("marketdata_chain_aapl.json"), underlyingPrice=[])
    assert M.as_cboe(bare) is None
    assert event_moves.parse_chain(M.as_cboe({"s": "error"}), "AAPL") is None


def test_one_expiry_is_asked_for_once_and_costs_four_contracts():
    log = []
    got = M.read([("AAPL", "2027-03-10"), ("AAPL", "2027-03-01")], get=_serve(log))
    assert [path for path, _ in log] == ["expirations/AAPL/", "chain/AAPL/"]
    assert log[1][1] == {"expiration": "2027-03-19", "strikeLimit": M.STRIKES}
    assert got["credits"] == M.EXPIRY_CREDITS + 2 * M.STRIKES and got["left"] == 0
    first, second = got["moves"][("AAPL", "2027-03-01")], got["moves"][("AAPL", "2027-03-10")]
    assert first == second and first["expiry"] == "2027-03-19"
    assert first["source"] == "marketdata" and first["quoted_at"]
    assert first["move"] == pytest.approx(first["iv"] * first["years"] ** 0.5)


def test_the_provider_s_own_count_of_credits_is_the_one_kept():
    got = M.read([("AAPL", "2027-03-01")], get=_serve([], cost=7))
    assert got["credits"] == 14


def test_an_event_the_budget_does_not_reach_is_counted_and_not_estimated():
    log = []
    got = M.read([("AAPL", "2027-03-01"), ("AAPL", "2027-07-01")], get=_serve(log),
                 budget=M.EXPIRY_CREDITS + 2 * M.STRIKES)
    assert got["moves"][("AAPL", "2027-03-01")] is not None      # the sooner one is read
    assert got["moves"][("AAPL", "2027-07-01")] is None and got["left"] == 1
    assert len(log) == 2


def test_an_event_later_than_any_listed_expiry_has_no_figure():
    log = []
    got = M.read([("AAPL", "2031-01-01")], get=_serve(log))
    assert got["moves"] == {("AAPL", "2031-01-01"): None} and got["left"] == 0
    assert len(log) == 1                                         # no chain was asked for


def test_a_refusal_stops_the_read_and_says_why():
    calls = []

    def get(path, params=None):
        calls.append(path)
        raise M.Refused("HTTP 429")
    got = M.read([("AAA", "2027-01-01"), ("BBB", "2027-02-01")], get=get)
    assert got["refused"] == "HTTP 429" and got["left"] == 2 and len(calls) == 1
    assert set(got["moves"].values()) == {None}


def test_with_no_token_nothing_is_asked(monkeypatch):
    monkeypatch.delenv(M.TOKEN_ENV, raising=False)
    monkeypatch.setattr(M, "_get", lambda *a, **k: pytest.fail("a request was made"))
    got = M.read([("AAA", "2027-01-01")])
    assert got["refused"] == "MARKETDATA_TOKEN is not set" and got["left"] == 1
    assert got["moves"] == {("AAA", "2027-01-01"): None}


def test_the_token_goes_in_a_header_and_never_in_the_address(monkeypatch):
    seen = {}

    class Answer:
        headers = {"x-api-ratelimit-consumed": "4"}

        def read(self):
            return b'{"s": "ok", "expirations": []}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(request, timeout=None):
        seen["url"], seen["auth"] = request.full_url, request.get_header("Authorization")
        return Answer()
    monkeypatch.setattr(M.urllib.request, "urlopen", urlopen)
    payload, cost = M._get("expirations/AAA/", {"x": 1}, "secret-token")
    assert "secret-token" not in seen["url"] and seen["auth"] == "Bearer secret-token"
    assert payload == {"s": "ok", "expirations": []} and cost == 4


def _calendar(tmp_path):
    path = str(tmp_path / "m.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAPL', 'A')")
    conn.execute("INSERT INTO catalysts (company_id, title, catalyst_type, expected_date,"
                 " status, is_curated) VALUES (1, 'Wonderdrug decision', 'PDUFA',"
                 " '2027-03-01', 'pending', 1)")
    conn.commit()
    conn.close()
    return path


def test_the_record_says_which_source_and_when_the_quote_was_made(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: "t")
    real = M.read
    monkeypatch.setattr(M, "read",
                        lambda requests, **kw: real(requests, get=_serve([]), **kw))
    got = IR.record(path, today=dt.date(2026, 12, 1))
    assert got["source"] == "marketdata" and got["written"] == 1
    assert got["credits"] == 5 and got["left_for_budget"] == 0 and "note" not in got
    conn = db.get_connection(path)
    try:
        row = conn.execute("SELECT * FROM implied_moves").fetchone()
        assert row["source"] == "marketdata" and row["expiry"] == "2027-03-19"
        assert row["quoted_at"] < "2026-12-01" <= row["as_of"]
    finally:
        conn.close()


def test_with_neither_source_the_record_says_what_to_set(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: None)
    import market_reads
    monkeypatch.setattr(market_reads, "implied_moves",
                        lambda requests: {tuple(r): None for r in requests})
    got = IR.record(path, today=dt.date(2026, 12, 1))
    assert got["source"] == "cboe" and got["written"] == 0
    assert "MARKETDATA_TOKEN" in got["note"]


def test_a_refused_token_is_in_the_record_s_note(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: "t")
    monkeypatch.setattr(M, "read", lambda requests, **kw: {
        "moves": {tuple(r): None for r in requests}, "credits": 0, "left": 1,
        "refused": "HTTP 401", "source": "marketdata"})
    got = IR.record(path, today=dt.date(2026, 12, 1))
    assert got["refused"] == "HTTP 401" and "HTTP 401" in got["note"]


def test_the_universe_tab_shows_a_recent_recorded_move_and_not_an_old_one(tmp_path):
    import universe_command
    path = _calendar(tmp_path)
    conn = db.get_connection(path)
    row = ("INSERT INTO implied_moves (as_of, ticker, symbol, title, options_from, expiry,"
           " iv, years, move, spot, source) VALUES (?, 'AAPL', 'AAPL', ?, '2027-03-01',"
           " '2027-03-19', 0.3, 0.25, 0.15, 100, 'marketdata')")
    conn.execute(row, ("2026-11-30", "Wonderdrug decision"))
    conn.execute(row, ("2026-10-01", "An older event"))      # past the longest turn
    conn.commit()
    conn.close()
    got = universe_command._recorded_moves(path, dt.date(2026, 12, 1))
    assert list(got) == [("AAPL", "Wonderdrug decision")]
    assert got[("AAPL", "Wonderdrug decision")]["recorded"] == "2026-11-30"
    assert got[("AAPL", "Wonderdrug decision")]["move"] == 0.15


def test_a_read_in_the_caller_s_order_says_which_events_it_reached():
    asked = []
    got = M.read([("BBB", "2027-03-01"), ("AAPL", "2027-03-01"), ("CCC", "2027-03-01")],
                 get=_serve(asked), budget=10, ordered=True)
    # Two events fit ten credits, and they are the first two given, not the first two
    # by name; the third was not asked for and is not in the list of those that were.
    assert got["reached"] == [("BBB", "2027-03-01"), ("AAPL", "2027-03-01")]
    assert got["left"] == 1 and got["credits"] == 10
    assert not any("CCC" in path for path, _ in asked)


def _events(*rows):
    return [{"ticker": t, "symbol": t, "title": f"{t} event", "expected_date": day,
             "options_from": day} for t, day in rows]


def test_half_the_credits_go_to_the_nearest_events_and_the_rest_to_the_longest_unread():
    today = dt.date(2026, 12, 1)
    events = _events(("AAA", "2026-12-03"), ("BBB", "2026-12-10"), ("CCC", "2027-01-15"),
                     ("DDD", "2027-03-01"), ("EEE", "2027-05-01"))
    last = {("AAA", "AAA event", "2026-12-03"): "2026-11-30",
            ("BBB", "BBB event", "2026-12-10"): "2026-11-30",
            ("CCC", "CCC event", "2027-01-15"): "2026-11-30",    # a day ago, wants six
            ("DDD", "DDD event", "2027-03-01"): "2026-10-01"}    # 61 days ago, wants 12
    got = IR.order(events, last, today, budget=20)
    # Ten credits reach the two nearest. Then the one never asked for, then the one
    # most overdue for its distance, and last the one read yesterday.
    assert [s for s, _ in got] == ["AAA", "BBB", "EEE", "DDD", "CCC"]


def test_an_event_whose_chain_gave_nothing_has_still_had_its_turn(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: "t")
    monkeypatch.setattr(M, "read", lambda requests, **kw: {
        "moves": {tuple(r): None for r in requests}, "credits": 1, "left": 0,
        "refused": None, "source": "marketdata", "reached": [tuple(r) for r in requests]})
    got = IR.record(path, today=dt.date(2026, 12, 1))
    assert got["written"] == 0 and got["no_chain"] == 1
    conn = db.get_connection(path)
    try:
        row = conn.execute("SELECT * FROM implied_asks").fetchone()
        assert (row["as_of"], row["outcome"], row["source"]) == ("2026-12-01", "none",
                                                                 "marketdata")
        assert IR.asked(conn) == {("AAPL", "Wonderdrug decision", "2027-03-01"):
                                  "2026-12-01"}
    finally:
        conn.close()


def test_an_event_the_budget_did_not_reach_was_not_asked_for(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: "t")
    monkeypatch.setattr(M, "read", lambda requests, **kw: {
        "moves": {tuple(r): None for r in requests}, "credits": 90, "left": 1,
        "refused": None, "source": "marketdata", "reached": []})
    IR.record(path, today=dt.date(2026, 12, 1))
    conn = db.get_connection(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM implied_asks").fetchone()[0] == 0
    finally:
        conn.close()


def test_a_second_run_the_same_day_spends_nothing(tmp_path, monkeypatch):
    path = _calendar(tmp_path)
    monkeypatch.setattr(M, "token", lambda: "t")
    real = M.read
    monkeypatch.setattr(M, "read",
                        lambda requests, **kw: real(requests, get=_serve([]), **kw))
    first = IR.record(path, today=dt.date(2026, 12, 1))
    assert first["written"] == 1 and first["asked_today"] == 0
    monkeypatch.setattr(M, "read", lambda *a, **k: pytest.fail("the chain was paid for twice"))
    again = IR.record(path, today=dt.date(2026, 12, 1))
    assert again["asked_today"] == 1 and again["written"] == 0 and "note" not in again
    # The next day it is asked for again. The provider's answer is the quote already on file,
    # so it is counted and not filed as another day's read.
    monkeypatch.setattr(M, "read",
                        lambda requests, **kw: real(requests, get=_serve([]), **kw))
    next_day = IR.record(path, today=dt.date(2026, 12, 2))
    assert (next_day["asked_today"], next_day["written"], next_day["repeated"]) == (0, 0, 1)


def _moves(path, *rows):
    conn = db.get_connection(path)
    for as_of, title, move, quoted in rows:
        conn.execute(
            "INSERT INTO implied_moves (as_of, ticker, symbol, title, catalyst_type,"
            " expected_date, options_from, expiry, iv, years, move, spot, source, quoted_at)"
            " VALUES (?, 'AAPL', 'AAPL', ?, 'PDUFA', '2027-03-01', '2027-03-01',"
            " '2027-03-19', 0.4, 0.25, ?, 100, 'marketdata', ?)",
            (as_of, title, move, quoted))
    conn.commit()
    conn.close()


def test_a_move_read_three_weeks_ago_is_still_shown_with_the_day_it_was_quoted(tmp_path):
    import universe_command
    path = _calendar(tmp_path)
    _moves(path, ("2026-11-10", "Wonderdrug decision", 0.2, "2026-11-06T16:00:00"))
    got = universe_command._recorded_moves(path, dt.date(2026, 12, 1))
    move = got[("AAPL", "Wonderdrug decision")]
    assert move["recorded"] == "2026-11-10" and move["quoted_at"].startswith("2026-11-06")
    assert universe_command._quoted(move) == "2026-11-06"
    assert universe_command._quoted({"move": 0.2}) is None       # a live read has no lag


def test_a_company_s_series_is_each_event_s_reads_in_day_order(tmp_path):
    path = _calendar(tmp_path)
    _moves(path, ("2026-11-20", "Wonderdrug decision", 0.25, "2026-11-18T16:00:00"),
           ("2026-11-10", "Wonderdrug decision", 0.20, "2026-11-06T16:00:00"),
           ("2026-11-12", "Another readout", 0.10, None))
    conn = db.get_connection(path)
    try:
        got = IR.series(conn, "AAPL")
        assert IR.series(conn, "NONE") == []
    finally:
        conn.close()
    by = {e["title"]: e for e in got}
    assert [r["as_of"] for r in by["Wonderdrug decision"]["rows"]] == ["2026-11-10",
                                                                      "2026-11-20"]
    assert [r["move"] for r in by["Wonderdrug decision"]["rows"]] == [0.20, 0.25]
    assert len(by["Another readout"]["rows"]) == 1


def test_coverage_counts_what_has_a_figure_and_what_has_never_been_asked_for(tmp_path):
    path = _calendar(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO catalysts (company_id, title, catalyst_type, expected_date,"
                 " status, is_curated) VALUES (1, 'Second decision', 'PDUFA',"
                 " '2027-04-01', 'pending', 1)")
    conn.execute("INSERT INTO implied_asks (as_of, ticker, symbol, title, options_from,"
                 " source, outcome) VALUES ('2026-11-30', 'AAPL', 'AAPL',"
                 " 'Wonderdrug decision', '2027-03-01', 'marketdata', 'move')")
    conn.commit()
    conn.close()
    _moves(path, ("2026-11-30", "Wonderdrug decision", 0.2, "2026-11-27T13:00:00"))
    conn = db.get_connection(path)
    try:
        got = IR.coverage(conn, dt.date(2026, 12, 1))
    finally:
        conn.close()
    assert (got["events"], got["with_figure"]) == (2, 1)
    assert [e["name"] for e in got["never_asked"]] == ["Second decision"]
    assert (got["last_day"], got["asked"], got["figures"]) == ("2026-11-30", 1, 1)


def test_the_options_tile_is_amber_once_the_record_has_stopped(tmp_path):
    import book_data
    path = _calendar(tmp_path)
    conn = db.get_connection(path)
    try:
        empty = book_data._options_tile(conn, dt.date(2026, 12, 1))
        assert empty["state"] == "warn" and "MARKETDATA_TOKEN" in empty["note"]
        conn.execute("INSERT INTO implied_asks (as_of, ticker, symbol, title, options_from,"
                     " source, outcome) VALUES ('2026-11-30', 'AAPL', 'AAPL',"
                     " 'Wonderdrug decision', '2027-03-01', 'marketdata', 'none')")
        conn.commit()
        fresh = book_data._options_tile(conn, dt.date(2026, 12, 1))
        assert fresh["state"] == "ok" and (fresh["count"], fresh["whole"]) == (0, 1)
        assert "1 asked for, 0 with a figure" in fresh["note"]
        stale = book_data._options_tile(conn, dt.date(2026, 12, 9))
        assert stale["state"] == "warn" and "no read in 9 days" in stale["note"]
    finally:
        conn.close()


def test_positioning_falls_back_to_the_record_where_the_chain_gives_nothing(tmp_path,
                                                                           monkeypatch):
    import event_moves
    import positioning
    path = _calendar(tmp_path)
    monkeypatch.setattr(event_moves, "company", lambda db_path, ticker: {
        "ok": False, "reason": "no listed options on Cboe for the US listing"})
    bare = positioning._options(path, "AAPL")
    assert bare["ok"] is False and bare["recorded"]["ok"] is False
    _moves(path, ("2026-11-30", "Wonderdrug decision", 0.2, "2026-11-27T13:00:00"))
    got = positioning._options(path, "AAPL")
    assert got["ok"] is False                                  # the live read still failed
    row = got["recorded"]["rows"][0]
    assert (row["event"], row["implied_move"], row["read"]) == ("Wonderdrug decision", 0.2,
                                                                 "2026-11-30")
    assert row["quoted_at"].startswith("2026-11-27") and "not read now" in got["recorded"]["note"]
