"""Short interest and the options-implied move, read for the catalyst focus list's week."""

import datetime as dt
import json
import pathlib

import pytest

import event_moves
import market_reads as mr

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def test_short_interest_parses_newest_first():
    rows = mr.parse_short_interest(json.loads(
        (FIXTURES / "nasdaq_short_interest_capr.json").read_text()))
    assert rows[0] == {"settlement": "2026-09-30", "shares": 18825352.0,
                       "avg_volume": 4165921.0, "days_to_cover": pytest.approx(4.518893)}
    assert [r["settlement"] for r in rows] == sorted((r["settlement"] for r in rows),
                                                     reverse=True)


def test_an_empty_or_refused_payload_reads_nothing():
    assert mr.parse_short_interest(None) == []
    assert mr.parse_short_interest({"data": None}) == []


def test_the_move_is_read_at_the_first_expiry_on_or_after_the_event():
    chain = event_moves.parse_chain(json.loads(
        (FIXTURES / "cboe_options_lly.json").read_text()), "LLY")
    first = chain["expiries"][2]
    got = mr.implied_move(chain, first["expiry"])
    assert got["expiry"] == first["expiry"].isoformat()
    assert got["move"] == pytest.approx(first["iv"] * first["t"] ** 0.5)
    assert mr.implied_move(chain, dt.date(2099, 1, 1)) is None
    assert mr.implied_move(None, dt.date(2026, 1, 1)) is None


def test_reads_are_cached_and_a_failure_is_soft(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, "CACHE_PATH", tmp_path / "reads.json")
    calls = []
    payload = json.loads((FIXTURES / "nasdaq_short_interest_capr.json").read_text())

    def get(url):
        calls.append(url)
        return payload if "CAPR" in url else None
    first = mr.short_interest(["CAPR", "XXXX"], get=get)
    again = mr.short_interest(["CAPR"], get=get)
    assert first["CAPR"][0]["shares"] == 18825352.0 and first["XXXX"] == []
    assert again["CAPR"] == first["CAPR"] and len(calls) == 2      # CAPR read once


# --- a host that stops answering, and reads that come back with nothing ----------------
import socket                                   # noqa: E402
import time                                     # noqa: E402
import urllib.error                             # noqa: E402
import urllib.request                           # noqa: E402

import host_breaker                             # noqa: E402


@pytest.fixture
def quiet(tmp_path, monkeypatch):
    """A scratch cache, no pauses and no host marked down; the pauses taken are listed."""
    monkeypatch.setattr(mr, "CACHE_PATH", tmp_path / "reads.json")
    pauses = []
    monkeypatch.setattr(mr.time, "sleep", pauses.append)
    host_breaker.clear()
    yield pauses
    host_breaker.clear()


def _stalls(calls):
    """urlopen as Nasdaq answered this machine from about 2026-12-16: nothing, then the
    timeout."""
    def urlopen(request, timeout=None):
        calls.append(request.full_url)
        raise urllib.error.URLError(socket.timeout("timed out"))
    return urlopen


def test_a_host_that_stops_answering_is_waited_on_once_not_once_a_company(quiet,
                                                                          monkeypatch):
    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", _stalls(calls))
    cohort = ["ARGX", "PRAX", "SRPT", "VKTX"]
    first = mr.short_interest(cohort)
    again = mr.short_interest(cohort)
    assert first == again == {s: [] for s in cohort}
    assert len(calls) == 1 and "/ARGX/" in calls[0]
    assert quiet == [mr.PAUSE_S]                    # a pause after the one request only


def test_a_read_that_came_back_with_nothing_is_not_asked_again_for_a_while(quiet,
                                                                          monkeypatch):
    calls = []

    def get(url):
        calls.append(url)
        return None
    assert mr.short_interest(["XXXX"], get=get) == {"XXXX": []}
    assert mr.short_interest(["XXXX"], get=get) == {"XXXX": []}
    assert len(calls) == 1
    later = time.time() + mr.MISS_HOURS * 3600 + 1
    monkeypatch.setattr(mr.time, "time", lambda: later)
    mr.short_interest(["XXXX"], get=get)
    assert len(calls) == 2
    kept = json.loads(mr.CACHE_PATH.read_text())
    assert list(kept) == ["miss:short:XXXX"] and kept["miss:short:XXXX"]["at"] == later


def test_an_event_with_no_move_is_not_asked_again_for_a_while(quiet):
    calls = []

    def fetch(symbol):
        calls.append(symbol)
        return None                                 # Cboe's 403: no chain
    events = [("ARGX", "2027-01-15"), ("ARGX", "2027-02-19")]
    first = mr.implied_moves(events, fetch=fetch)
    again = mr.implied_moves(events, fetch=fetch)
    assert first == again == {e: None for e in events}
    assert calls == ["ARGX"]                        # one chain for both events, then none


def test_no_chain_is_asked_while_cboe_is_down(quiet, monkeypatch):
    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", _stalls(calls))
    events = [("ARGX", "2027-01-15"), ("PRAX", "2027-01-15"), ("SRPT", "2027-03-01")]
    assert mr.implied_moves(events) == {e: None for e in events}
    assert len(calls) == 1 and "/ARGX.json" in calls[0]
    kept = json.loads(mr.CACHE_PATH.read_text())
    assert list(kept) == ["miss:move:ARGX:2027-01-15"]  # the two never asked keep nothing
