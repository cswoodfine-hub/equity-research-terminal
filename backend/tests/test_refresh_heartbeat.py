"""A universe refresh says where it is while it runs.

The scheduled run printed one line when it began and nothing more until it ended. On
2026-12-27 its fetch stage was three and a half hours long, on ChEMBL answering in 18 to
48 seconds a call, and the job's page could not say which source it was on.
"""

import threading
import time

import pytest

import db
import refresh


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_the_line_names_what_each_worker_is_on_and_for_how_long():
    clock = _Clock()
    progress = refresh._Progress(clock)
    progress.fetching(76)
    progress.begin("AZN", "pharmacology")
    other = threading.Thread(target=lambda: progress.begin("BMY", "consensus_nasdaq"))
    clock.now = 400.0
    other.start()
    other.join()
    clock.now = 600.0
    line = progress.line()
    assert line.startswith("refresh: 10 min in; 0 of 76 companies fetched; in flight: ")
    # Longest first: the one to look at is the one that has been going longest.
    assert line.endswith("AZN pharmacology 600 s, BMY consensus_nasdaq 200 s")


def test_a_finished_company_is_counted_and_leaves_the_line():
    clock = _Clock()
    progress = refresh._Progress(clock)
    progress.fetching(2)
    progress.begin("AZN", "prices")
    progress.end(company=True)
    assert progress.line() == "refresh: 0 min in; 1 of 2 companies fetched; in flight: nothing"


def test_after_the_fetch_the_line_names_the_reader_that_is_running():
    clock = _Clock()
    progress = refresh._Progress(clock)
    progress.fetching(76)
    progress.begin("AZN", "prices")
    clock.now = 1800.0
    progress.fetched()
    clock.now = 2400.0
    assert progress.line() == ("refresh: 40 min in; all 76 companies fetched; 10 min after"
                               " the fetch, between readers (mapping, seeds, valuations)")
    progress.reading("readout_timing")
    clock.now = 3000.0
    assert progress.line() == ("refresh: 50 min in; all 76 companies fetched; 20 min after"
                               " the fetch, in the reader readout_timing for 10 min")
    progress.reading(None)
    assert "between readers" in progress.line()


def test_a_reader_is_named_only_while_it_runs():
    progress = refresh._Progress()
    progress.fetched()
    seen = []
    refresh._beat.progress = progress
    try:
        calls = {}
        assert refresh._read(calls, "sizer", lambda: seen.append(progress.line()) or 7) == 7
        with pytest.raises(RuntimeError):
            refresh._read(calls, "pdufa", lambda: (_ for _ in ()).throw(RuntimeError("no")))
    finally:
        refresh._beat.progress = None
    assert "in the reader sizer" in seen[0]
    assert "between readers" in progress.line()
    assert "sizer" in calls and "pdufa" not in calls


def test_the_heartbeat_speaks_every_interval_until_it_is_stopped():
    progress = refresh._Progress()
    progress.fetching(3)
    said, stop = [], threading.Event()
    beat = threading.Thread(target=refresh._heartbeat, args=(progress, stop, 0.01, said.append))
    beat.start()
    deadline = time.monotonic() + 5
    while len(said) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    stop.set()
    beat.join(timeout=5)
    assert not beat.is_alive()
    assert len(said) >= 2 and all(line.startswith("refresh: ") for line in said)


def test_a_line_that_cannot_be_printed_never_costs_the_run():
    stop = threading.Event()

    def broken(line):
        stop.set()
        raise OSError("stdout is gone")
    refresh._heartbeat(refresh._Progress(), stop, 0.01, broken)      # returns, does not raise


def _beats():
    return [t for t in threading.enumerate() if t.name == "refresh-heartbeat" and t.is_alive()]


def _settle():
    deadline = time.monotonic() + 5
    while _beats() and time.monotonic() < deadline:
        time.sleep(0.01)
    return _beats()


def test_a_universe_refresh_prints_where_it_is_and_stops_when_it_ends(tmp_path, monkeypatch,
                                                                      capsys):
    path = str(tmp_path / "beat.db")
    db.init(path)
    monkeypatch.setattr(refresh, "HEARTBEAT_S", 0.01)
    held = {}

    def the_run(db_path, force, run_id):
        held["progress"] = refresh._beat.progress
        held["progress"].fetching(76)
        held["progress"].begin("AZN", "pharmacology")
        time.sleep(0.15)
        return {"id": run_id, "status": "complete", "detail": {}}
    monkeypatch.setattr(refresh, "_run_refresh_all", the_run)

    assert refresh.run_refresh_all(path)["status"] == "complete"

    assert isinstance(held["progress"], refresh._Progress)
    assert refresh._beat.progress is None and not _settle()
    out = capsys.readouterr().out
    assert " UTC  refresh: 0 min in; 0 of 76 companies fetched; in flight: AZN pharmacology" in out


def test_the_heartbeat_stops_when_the_run_crashes(tmp_path, monkeypatch):
    path = str(tmp_path / "beat.db")
    db.init(path)
    monkeypatch.setattr(refresh, "HEARTBEAT_S", 0.01)

    def crash(db_path, force, run_id):
        raise RuntimeError("the run fell over")
    monkeypatch.setattr(refresh, "_run_refresh_all", crash)
    with pytest.raises(RuntimeError):
        refresh.run_refresh_all(path)
    assert refresh._beat.progress is None and not _settle()


def test_a_short_run_prints_nothing_new(tmp_path, monkeypatch, capsys):
    path = str(tmp_path / "beat.db")
    db.init(path)
    monkeypatch.setattr(refresh, "_run_refresh_all",
                        lambda db_path, force, run_id: {"id": run_id, "status": "complete",
                                                        "detail": {}})
    refresh.run_refresh_all(path)
    assert "refresh: " not in capsys.readouterr().out
    assert not _settle()
