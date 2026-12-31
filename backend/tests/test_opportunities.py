"""The Trading tab's funnel (backend/opportunities.py) on a small book built here: one
company per way of falling out of it, and one that comes through. The reads a value comes
from are stood in, so nothing here needs a refresh or a network."""

from __future__ import annotations

import datetime as dt

import pytest

import db
import opportunities as O

N = 170                                   # sessions in the small book
START = dt.date(2026, 1, 5)
HIT = N - 6                               # the session of the news


def _days(n=N):
    out, d = [], START
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


DAYS = _days()
TODAY = dt.date.fromisoformat(DAYS[-1]) + dt.timedelta(days=1)


def _closes(move, after=0.0):
    """A share that wobbles 0.5% a day, moves on ``HIT`` and then drifts by ``after``."""
    out, x = [], 100.0
    for i in range(N):
        if i == HIT:
            x *= 1 + move
        elif i > HIT:
            x *= 1 + after
        out.append(x * (1.0025 if i % 2 and i < HIT - 1 else 1.0))
    return out


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "funnel.db")
    db.init(path)
    conn = db.get_connection(path)
    for symbol in ("XLV", "XBI"):
        for d in DAYS:
            conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES (?, ?, 100)",
                         (symbol, d))
    conn.commit()
    yield path, conn
    conn.close()


def _company(conn, ticker, move, *, story="{t} drug Zanterol fails a Phase 3 trial",
             before=None, after=0.0):
    cid = conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)",
                       (ticker, ticker + " Inc")).lastrowid
    closes = _closes(move, after)
    for d, c in zip(DAYS, closes):
        conn.execute("INSERT INTO prices (company_id, as_of, interval, open, high, low, close)"
                     " VALUES (?, ?, '1d', ?, ?, ?, ?)", (cid, d, c, c, c, c))
    asset = conn.execute("INSERT INTO assets (owner_company_id, generic_name, is_marketed)"
                         " VALUES (?, 'zanterol', 0)", (cid,)).lastrowid
    if story:
        conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                     " VALUES (?, 'press_ir', ?, 'https://example.com/a', ?)",
                     (cid, story.format(t=ticker), DAYS[HIT]))
    if before is not None:
        conn.execute("INSERT INTO model_calls (ticker, as_of, price_date, price, fair_value)"
                     " VALUES (?, ?, ?, ?, ?)",
                     (ticker, DAYS[HIT - 1], DAYS[HIT - 1], closes[HIT - 1], before))
    conn.commit()
    return cid, asset


def _reader(values, worth=None, cold=()):
    """The API's held reads, stood in: ``values`` a share by ticker, ``worth`` the per-share
    value of the drug the news names, by (ticker, asset)."""
    worth = worth or {}

    def read(path, query=""):
        if path == "/comps/valuation":
            return {"companies": []}
        ticker, what = path.split("/")[2:4]
        if ticker in cold:
            return None
        if what == "fair-value":
            v = values.get(ticker)
            return {"rating": {"value_today": v, "low_today": v and v * 0.9,
                               "high_today": v and v * 1.1, "rating": "Buy", "rated": v is not None,
                               "not_rated": None}}
        if what == "forecast-board":
            return {"assets": [{"asset_id": a, "name": "Zanterol", "per_share": x, "counted": True}
                               for (t, a), x in worth.items() if t == ticker]}
        return {"sotp": None}
    return read


def _build(path, reader):
    return O.build(path, today=TODAY, reader=reader)


def test_a_fall_larger_than_the_whole_drug_with_our_value_above_is_a_buy(book):
    path, conn = book
    _, asset = _company(conn, "BMY", -0.20, before=130.0)
    out = _build(path, _reader({"BMY": 125.0}, {("BMY", asset): 4.0}))
    c = out["co"]["BMY"]
    assert out["cnt"] == [1, 1, 1, 1, 1, 1] and out["complete"]
    assert (c["mv"]["side"], c["mv"]["st"], c["mv"]["stop"]) == ("buy", 5, None)
    assert c["c"]["worth"] == 4.0 and c["c"]["ds"] == pytest.approx(-20, abs=0.3)
    assert "Our whole value for Zanterol is $4.00 a share." == c["c"]["wt"]
    assert len(c["bars"]) == O.BARS


def test_a_rise_past_our_value_is_a_sell_and_words_stay_on_its_side(book):
    path, conn = book
    _, asset = _company(conn, "BIIB", 0.25, before=70.0,
                        story="{t} drug Zanterol wins FDA approval")
    c = _build(path, _reader({"BIIB": 72.0}, {("BIIB", asset): 3.0}))["co"]["BIIB"]
    assert c["mv"]["side"] == "sell" and c["mv"]["st"] == 5
    assert any("top of our range" in p for p in c["c"]["pro"])


@pytest.mark.parametrize("case, step, words", [
    ({"story": None}, 1, "no news on file"),
    ({"value": None}, 2, "no value for this company"),
    ({"value": -5.0}, 2, "below nil"),
    ({"value": 85.0}, 3, "within 15%"),
    ({"value": 60.0}, 3, "still 25% lower"),
    ({"before": None}, 3, "no value on file from before"),
    ({"before": 82.0}, 3, "before the news did not agree"),
    ({"worth": 30.0}, 4, "we carry $30.00 for Zanterol"),
    ({"after": 0.05}, 4, "already gone back"),
    ({"story": "{t} names a study it will run"}, 4, "names no drug"),
])
def test_each_step_drops_what_fails_it_and_says_why(book, case, step, words):
    path, conn = book
    case = {"value": 125.0, "before": 130.0, "worth": 4.0, "after": 0.0,
            "story": "{t} drug Zanterol fails a Phase 3 trial", **case}
    if case["after"]:
        case["value"] = 200.0
    _, asset = _company(conn, "BMY", -0.20, story=case["story"], before=case["before"],
                        after=case["after"])
    out = _build(path, _reader({"BMY": case["value"]}, {("BMY", asset): case["worth"]}))
    mv = out["co"]["BMY"]["mv"]
    assert mv["st"] == step and words in mv["stop"]
    assert out["cnt"] == [1] + [1 if step >= k else 0 for k in range(1, 6)]
    assert out["co"]["BMY"]["c"] is None


def test_a_quiet_company_has_no_move_and_shows_the_nearest_it_came(book):
    path, conn = book
    _company(conn, "BMY", -0.01)
    c = _build(path, _reader({"BMY": 101.0}))["co"]["BMY"]
    assert c["mv"] is None and c["big"][0] == DAYS[HIT] and abs(c["big"][1]) < c["big"][2]


def test_the_value_before_the_news_is_the_first_call_of_the_day_it_was_priced_on(book):
    """A run made again on the same price can already know the news. Gilead's value for the
    21st was made again on the 23rd, after an approval on the 22nd, and turned a rise the
    book had agreed with into a selling opportunity."""
    path, conn = book
    _, asset = _company(conn, "BMY", -0.20, before=82.0)
    conn.execute("INSERT INTO model_calls (ticker, as_of, price_date, price, fair_value)"
                 " VALUES ('BMY', ?, ?, 100, 130)", (DAYS[HIT + 1], DAYS[HIT - 1]))
    conn.commit()
    mv = _build(path, _reader({"BMY": 125.0}, {("BMY", asset): 4.0}))["co"]["BMY"]["mv"]
    assert mv["bef"] == 82.0 and mv["st"] == 3


def test_a_value_not_worked_out_yet_uses_the_last_call_and_says_it_is_not_complete(book):
    path, conn = book
    _company(conn, "BMY", -0.20, before=130.0)
    out = _build(path, _reader({}, cold=("BMY",)))
    assert out["complete"] is False and out["co"]["BMY"]["v"] == 130.0


def test_a_company_far_from_our_value_with_no_news_waits(book):
    path, conn = book
    _company(conn, "BMY", -0.01, story=None)
    out = _build(path, _reader({"BMY": 150.0}))
    assert [(w["t"], w["side"]) for w in out["wait"]] == [("BMY", "buy")]


def test_a_big_move_is_measured_against_the_sessions_before_it_only():
    sector = {d: 100.0 for d in DAYS}
    found = O.big_moves(DAYS, _closes(-0.20), sector)
    assert [(i, round(m, 2)) for i, m, _, _ in found] == [(HIT, -0.2)]
    # The sector falling as far is not the share's own move.
    fell = {d: (80.0 if i >= HIT else 100.0) for i, d in enumerate(DAYS)}
    assert HIT not in [i for i, *_ in O.big_moves(DAYS, _closes(-0.20), fell)]


def test_routine_notices_are_not_news_and_an_evening_release_moves_the_next_day():
    item = {"day": "2026-12-01", "source": "press_ir", "ts": None}
    assert O.news_for([{**item, "title": "Alpha to present at a conference"}],
                      "2026-11-30", "2026-12-01") is None
    late = {**item, "title": "Alpha drug fails", "day": "2026-11-30", "ts": "2026-11-30T21:30:00Z"}
    early = {**late, "ts": "2026-11-30T14:00:00Z"}
    assert O.news_for([late], "2026-11-30", "2026-12-01") is late
    assert O.news_for([early], "2026-11-30", "2026-12-01") is None


def test_a_drug_is_found_by_whole_names_and_the_longer_one_wins():
    names = {"zanterol": [1], "zanterol citrate": [2]}
    assert O.find_drugs("Zanterol citrate misses", names) == [("zanterol citrate", [2])]
    assert O.find_drugs("Prozanterol misses", names) == []
    assert O.find_drugs("FDA approves anito-cel", {"anitocabtagene autoleucel": [3]}) == \
        [("anitocabtagene autoleucel", [3])]


def test_the_price_must_stand_off_the_value_on_the_side_of_the_trade():
    assert O.off_value("buy", 85, 100) and not O.off_value("buy", 86, 100)
    assert O.off_value("sell", 115, 100) and not O.off_value("sell", 114, 100)
    assert not O.off_value("buy", 1, -5) and not O.off_value("buy", None, 100)


def test_the_four_rules_are_on_the_register_and_the_harness_reads_them(book):
    import signal_test
    path, conn = book
    _company(conn, "BMY", -0.20, before=130.0)
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession)"
                 " VALUES (1, '8-K', ?, 'a-1')", (DAYS[HIT],))
    # The move is the event, so the call that prices it is the one made on that close.
    conn.execute("INSERT INTO model_calls (ticker, as_of, price_date, price, fair_value)"
                 " VALUES ('BMY', ?, ?, 80, 130)", (DAYS[HIT], DAYS[HIT]))
    conn.commit()
    ids = {s["name"] for s in signal_test.register()}
    assert {kind for kind, _ in O.RULES} <= ids
    fell = [{"company_id": 1, "day": DAYS[HIT]}]
    assert O.events(conn, "news_fall") == fell and O.events(conn, "priced_news_fall") == fell
    assert O.events(conn, "news_rise") == [] and O.events(conn, "priced_news_rise") == []
