"""A muted source is asked for a few companies on each run, then for all or for none.

From 2026-12-18 two Nasdaq pages timed out for all 76 companies on every run, 96 seconds
each: about 59 minutes of each run's wall time, for two sources no value reads.
"""

import datetime as dt
import threading
import time

import refresh
from fetchers.base import RefreshResult

UNTIL = dt.date(2027, 1, 31)


class _Stub:
    """A fetcher that records each company it is asked for and answers as told."""

    def __init__(self, source, ticker, asked, answer):
        self.source, self.ticker, self._asked, self._answer = source, ticker, asked, answer
        self.snapshots = 0

    def run(self):
        self._asked.append(self.ticker)
        return self._answer(self.ticker)

    def _snapshot_cache(self):
        self.snapshots += 1


DEAD = lambda t: RefreshResult("nasdaq", 0, [f"{t}: timed out"], False, 96000)      # noqa: E731
LIVE = lambda t: RefreshResult("nasdaq", 4, [], False, 300)                         # noqa: E731


def _run(answer, tickers, probes=3):
    asked, gates = [], {"nasdaq": refresh._Muted(UNTIL, probes)}
    stubs = [_Stub("nasdaq", t, asked, answer) for t in tickers]
    return asked, stubs, [refresh._fetch(s, gates) for s in stubs]


def test_a_source_that_is_still_dead_is_asked_for_three_companies_and_no_more():
    asked, stubs, results = _run(DEAD, list("ABCDEFG"))
    assert asked == ["A", "B", "C"]
    assert [bool(r.errors) for r in results] == [True, True, True, False, False, False, False]
    for result, stub in zip(results[3:], stubs[3:]):
        # Not asked is recorded as a skip, with a continuity snapshot and the reason.
        assert result.skipped_ttl and result.rows_fetched == 0 and stub.snapshots == 1
        assert result.notes == ["not asked: muted until 2027-01-31 and the 3 companies asked"
                                " on this run got no answer"]


def test_a_source_that_answers_again_is_asked_for_every_company():
    answers = {"A": DEAD, "B": LIVE}
    asked, _, results = _run(lambda t: answers.get(t, LIVE)(t), list("ABCDEFG"))
    assert asked == list("ABCDEFG") and sum(r.rows_fetched for r in results) == 24


def test_an_answer_with_no_rows_and_no_error_is_still_an_answer():
    asked, _, _ = _run(lambda t: RefreshResult("nasdaq", 0, [], False, 200), list("ABCDE"))
    assert asked == list("ABCDE")


def test_a_fetch_that_skipped_on_its_ttl_proved_nothing_and_gives_its_turn_back():
    skipped = lambda t: RefreshResult("nasdaq", 0, [], True, 5)                       # noqa: E731
    answers = {"A": skipped, "B": skipped}
    asked, _, _ = _run(lambda t: answers.get(t, DEAD)(t), list("ABCDEFG"))
    assert asked == list("ABCDE")                   # A and B did not ask; C, D and E probed


def test_a_source_that_is_not_muted_is_never_held_back():
    asked = []
    stubs = [_Stub("prices", t, asked, lambda t: RefreshResult("prices", 0, ["down"], False, 9))
             for t in "ABCDE"]
    for stub in stubs:
        refresh._fetch(stub, {"nasdaq": refresh._Muted(UNTIL)})
    assert asked == list("ABCDE")


def test_a_worker_that_arrives_while_the_probes_are_out_waits_for_what_they_find():
    gate = refresh._Muted(UNTIL, probes=1)
    assert gate.ask() is True                       # the probe is out
    verdict = []
    waiter = threading.Thread(target=lambda: verdict.append(gate.ask()))
    waiter.start()
    time.sleep(0.05)
    assert verdict == []                            # still waiting
    gate.answered(DEAD("A"))
    waiter.join(timeout=5)
    assert verdict == [False]


def test_a_worker_does_not_wait_for_ever_on_a_probe_that_never_comes_back():
    gate = refresh._Muted(UNTIL, probes=1, wait_s=0.05)
    assert gate.ask() is True
    assert gate.ask() is False


def test_only_the_mutes_in_force_hold_a_source_back(monkeypatch):
    import freshness
    monkeypatch.setattr(freshness, "muted", lambda day=None: {
        "nasdaq": {"until": UNTIL, "why": "", "lapsed": False},
        "old": {"until": dt.date(2026, 1, 1), "why": "", "lapsed": True}})
    assert sorted(refresh._muted_gates()) == ["nasdaq"]
