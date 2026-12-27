"""The change-only ledger and the daily runner's gates.

    cd backend && .venv/bin/python -m pytest ../research/edge/test_daily_log.py
"""

import datetime as dt
import importlib.util
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IO = _load("ledger_io")
D = _load("daily_log")


def _rows(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_a_row_is_written_only_when_its_figures_change(tmp_path):
    led = tmp_path / "l.ndjson"
    day1 = [{"run": "2026-12-07", "catalyst_id": 1, "p": 0.5},
            {"run": "2026-12-07", "catalyst_id": 2, "p": 0.4}]
    assert IO.append_changed(led, day1, "catalyst_id") == 2
    day2 = [{"run": "2026-12-08", "catalyst_id": 1, "p": 0.5},      # unchanged
            {"run": "2026-12-08", "catalyst_id": 2, "p": 0.45},     # moved
            {"run": "2026-12-08", "catalyst_id": 3, "p": 0.1}]      # new
    assert IO.append_changed(led, day2, "catalyst_id") == 2
    assert [(r["catalyst_id"], r["run"]) for r in _rows(led)] == [
        (1, "2026-12-07"), (2, "2026-12-07"), (2, "2026-12-08"), (3, "2026-12-08")]
    # The same day again writes nothing.
    assert IO.append_changed(led, day2, "catalyst_id") == 0


def test_compared_fields_ignore_what_moves_with_the_price(tmp_path):
    led = tmp_path / "l.ndjson"
    keep = ("read_as_of", "q")
    IO.append_changed(led, [{"catalyst_id": 1, "read_as_of": "a", "q": 0.5, "g": 0.1}],
                      "catalyst_id", compare=keep)
    assert IO.append_changed(led, [{"catalyst_id": 1, "read_as_of": "a", "q": 0.5,
                                    "g": 0.2}], "catalyst_id", compare=keep) == 0
    assert IO.append_changed(led, [{"catalyst_id": 1, "read_as_of": "b", "q": 0.5,
                                    "g": 0.2}], "catalyst_id", compare=keep) == 1


def test_a_registered_summary_is_written_once_and_never_over(tmp_path):
    path = tmp_path / "legs_2026-12-07.json"
    assert IO.write_once(path, '{"run": "2026-12-07"}')
    assert not IO.write_once(path, '{"run": "2026-12-24"}')
    assert json.loads(path.read_text())["run"] == "2026-12-07"


def test_the_lenses_run_only_in_a_months_last_week():
    assert not D.in_lens_window(dt.date(2026, 12, 24))
    assert D.in_lens_window(dt.date(2026, 12, 25))
    assert D.in_lens_window(dt.date(2026, 12, 31))
    assert D.in_lens_window(dt.date(2027, 2, 22)) and not D.in_lens_window(dt.date(2027, 2, 21))


def test_a_failing_step_is_logged_and_the_rest_still_run(monkeypatch, tmp_path):
    monkeypatch.setattr(D, "LOG", tmp_path / "research.log")
    monkeypatch.setattr(D, "book_close_day", lambda: "2026-12-29")
    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        bad = any("legs.py" in str(c) for c in cmd)
        return subprocess.CompletedProcess(cmd, 1 if bad else 0, stdout='{"written": 3}',
                                           stderr="boom" if bad else "")

    got = D.run(dt.date(2026, 12, 30), runner=runner)
    assert got["failed"] == ["step 3 legs"]
    assert [s["step"] for s in got["steps"] if s.get("ok")] == [
        "registry shadow", "step 5 shadow odds", "step 4 overlays",
        "step 10 forecast set", "step 10 market odds", "step 6 lenses", "P1 portfolio", "step 7 value call"]
    assert "1 failed (step 3 legs)" in (tmp_path / "research.log").read_text()


def test_a_stale_book_skips_the_lenses_and_says_why(monkeypatch, tmp_path):
    monkeypatch.setattr(D, "LOG", tmp_path / "research.log")
    monkeypatch.setattr(D, "book_close_day", lambda: "2026-11-30")
    ok = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")
    got = D.run(dt.date(2026, 12, 30), runner=ok)
    [lens] = [s for s in got["steps"] if s["step"] == "step 6 lenses"]
    assert lens["skipped"] == "the book's closes stop at 2026-11-30"
    assert "(not current)" in (tmp_path / "research.log").read_text()


def test_the_fetch_writes_no_fetch_head(monkeypatch, tmp_path):
    """The run fetches main in the live checkout, where FETCH_HEAD once decided what the
    watch's travel push was built on. It updates origin/main and leaves FETCH_HEAD alone."""
    monkeypatch.setattr(D, "LOG", tmp_path / "research.log")
    monkeypatch.setattr(D, "book_close_day", lambda: "2026-12-29")
    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="{}", stderr="")

    D.run(dt.date(2026, 12, 30), runner=runner)
    (fetch,) = [c for c in calls if c[:2] == ["git", "fetch"]]
    assert "--no-write-fetch-head" in fetch and fetch[-2:] == ["origin", "main"]
