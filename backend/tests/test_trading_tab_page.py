"""The Trading board's Streamlit side (frontend/trading_tab_page.py): what it hands the
frame, what it reads and when, what it does with what the reader did, and when it gives way
to the older page. Offline, with the API's answers stood in."""

from __future__ import annotations

import pathlib
import sys
import types

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONTEND))

import trading_tab_page as page        # noqa: E402

CO = {t: {"n": t + " Inc", "e": "pharma", "v": 1, "px": 1, "mv": None, "c": None} for t in ("AAA", "BBB", "CCC")}


class Stop(Exception):
    """What a rerun does to a script: ends it."""


@pytest.fixture
def desk(monkeypatch):
    """A Streamlit with a session, a store of boards and a record of every read made."""
    d = types.SimpleNamespace(state={}, asked=[], sent=[], drawn=[], broken=set(), timers=[],
                              kept={"boards": {}, "problem": ""}, complete=True, asks=[])

    def fetch(_base, path, _timeout):
        d.asked.append(path)
        if any(b in path for b in d.broken):
            raise OSError("no answer")
        if path == "/trading/opportunities":
            return {"co": CO, "complete": d.complete, "cnt": [3, 0, 0, 0, 0, 0]}
        if path == "/trading/universe":
            return {"co": CO, "complete": True, "days": []}
        if path == "/ask/status":
            return {"ready": True, "model": "stand-in"}
        return {}
    fetch.clear = lambda *a: d.asked.append(("again", a[1]))

    def send(_base, method, path, body=None):
        d.sent.append((method, path, body))
        if d.broken & {"boards"}:
            raise OSError("disk full")
        return {"boards": {}, "problem": ""}

    class St:
        session_state = d.state

        @staticmethod
        def fragment(run_every=None):
            d.timers.append(run_every)
            return lambda f: f

        @staticmethod
        def rerun():
            raise Stop

        class container:
            def __init__(self, key=None): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False

    monkeypatch.setattr(page, "st", St)
    monkeypatch.setattr(page.TP, "_fetch", fetch)
    monkeypatch.setattr(page.TP, "_send", send)
    monkeypatch.setattr(page.TP, "boards", lambda _base: d.kept)
    monkeypatch.setattr(page.tradingboard, "show", lambda payload, *, key: d.drawn.append(payload))
    d.kit = types.SimpleNamespace(comps=lambda _base: {"companies": []}, events_ahead=lambda *a: [],
                                  expiries=lambda *a: [], ask_send=lambda *a, **k: d.asks.append(a))
    d.go = lambda: page.render("http://api", "AAA", "Alpha", d.kit, tickers=["AAA", "BBB", "CCC"])
    return d


def test_a_board_nobody_has_looked_at_costs_its_shared_reads_and_no_company(desk):
    assert desk.go()
    assert desk.drawn[0]["co"] == {} and desk.drawn[0]["ticker"] == "AAA"
    assert not [p for p in desk.asked if str(p).startswith("/companies/")]
    assert desk.timers == [None]


def test_an_open_board_reads_its_company_and_each_one_pinned_up_to_the_most(desk):
    desk.state[page.KEY] = {"open": True, "need": {"all": ["BBB", "ZZZ"], "price": ["CCC", "BBB"]}}
    desk.go()
    co = desk.drawn[0]["co"]
    assert list(co) == ["AAA", "BBB", "CCC"]                    # a company not covered is not read
    assert co["BBB"]["whole"] and not co["CCC"]["whole"]
    assert "/companies/CCC/prices" in desk.asked and "/companies/CCC/holders" not in desk.asked


def test_a_failed_read_is_named_on_its_own_panel(desk):
    desk.broken = {"/holders"}
    desk.state[page.KEY] = {"open": True}
    desk.go()
    assert desk.drawn[0]["co"]["AAA"]["off"] == {"owners": "failed"}


def test_with_no_funnel_or_no_universe_the_older_page_is_drawn(desk):
    desk.broken = {"/trading/universe"}
    assert desk.go() is False and desk.drawn == []


def test_an_incomplete_funnel_is_said_and_asked_for_afresh_when_the_frame_asks_again(desk):
    desk.complete = False
    desk.go()
    assert desk.drawn[0]["part"] is True
    desk.state[page.KEY] = {"open": True, "acts": [{"id": 1, "again": True}]}
    desk.go()
    assert ("again", "/trading/opportunities") in desk.asked


def test_an_act_is_done_once_however_often_the_page_reruns(desk):
    desk.state[page.KEY] = {"open": True, "acts": [
        {"id": 1, "save": {"name": "Mine", "tree": {"p": "price", "c": None, "o": {}}}}]}
    desk.go()
    desk.go()
    assert [s[:2] for s in desk.sent] == [("PUT", page.TP.BOARDS_PATH)]
    assert desk.sent[0][2]["layout"]["tree"] == {"p": "price", "c": None, "o": {}}
    assert desk.drawn[-1]["done"] == 1


def test_a_board_that_could_not_be_saved_says_so(desk):
    desk.broken = {"boards"}
    desk.state[page.KEY] = {"open": True, "acts": [{"id": 1, "save": {"name": "Mine", "tree": {"p": "ask"}}}]}
    desk.go()
    assert desk.drawn[0]["said"] == "The board was not saved: disk full."


def test_going_to_a_company_moves_the_top_bar_and_a_stranger_moves_nothing(desk):
    desk.state[page.KEY] = {"open": True, "acts": [{"id": 1, "go": "ZZZ"}]}
    assert desk.go() and "_uv_goto" not in desk.state
    desk.state[page.KEY] = {"open": True, "acts": [{"id": 2, "go": "BBB"}]}
    with pytest.raises(Stop):
        desk.go()
    assert desk.state["_uv_goto"] == {"ticker": "BBB", "tab": "Trading"}


def test_a_question_is_sent_with_the_names_of_the_panels_open_and_no_figure(desk):
    desk.state[page.KEY] = {"open": True, "showing": [{"p": "news", "c": None}, {"p": "funnel"}],
                            "acts": [{"id": 1, "ask": "What was filed?"}]}
    desk.go()
    assert desk.asks[0][4] == "What was filed?"
    assert desk.state[page.TP.SHOWING_KEY] == [{"panel": "news", "ticker": "AAA"}]


def test_the_older_page_is_a_switch_away(monkeypatch):
    assert page.on()
    monkeypatch.setenv("ER_TRADING_BOARD", "0")
    assert not page.on()
