"""The Mac's book follows the published one on state: it swaps once a book is
published, holds one whose run's code the live checkout lacks, and looks every half hour.

On 2026-12-27 run #280 published at 11:40:15Z and was killed in its last step at 12:00Z,
and the sync, waiting for the whole workflow, kept the 26 Dec book (FR-4). On 26 Dec a
book's seeds under older code were -$11.7bn against what the PR intended (SM-1).
"""

import datetime as dt
import importlib.util
import json
import pathlib
import sqlite3

import sync_watch

_spec = importlib.util.spec_from_file_location(
    "sync_book_on_state", pathlib.Path(__file__).resolve().parents[2] / "deploy" / "sync_book.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

NOW = lambda: dt.datetime(2026, 12, 27, 11, 45, tzinfo=dt.timezone.utc)      # noqa: E731


def _runs(status="in_progress", conclusion=None, created="2026-12-27T06:00:03Z"):
    return {"workflow_runs": [{"display_title": "Daily refresh", "created_at": created,
                               "status": status, "conclusion": conclusion}]}


def _wait(monkeypatch, tmp_path, runs, asset, held="2026-12-26T07:27:15Z"):
    monkeypatch.setattr(S, "STATE", tmp_path / "sync.json")
    (tmp_path / "sync.json").write_text(json.dumps({"asset_updated_at": held}))
    monkeypatch.setattr(S.T, "request", lambda method, path, token, body=None: (200, runs))
    monkeypatch.setattr(S, "_release", lambda token: {"updated_at": asset})
    monkeypatch.setattr(S, "WAIT_S", 0)
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    said = []
    return S._wait_for_run("refresh", "t", said.append, NOW), said


def test_the_sync_swaps_once_the_book_is_published_while_the_run_goes_on(tmp_path, monkeypatch):
    got, said = _wait(monkeypatch, tmp_path, _runs(), "2026-12-27T11:40:15Z")
    assert got is True and said == []


def test_a_run_killed_after_its_publish_still_hands_over_its_book(tmp_path, monkeypatch):
    got, _ = _wait(monkeypatch, tmp_path, _runs("completed", "cancelled"), "2026-12-27T11:40:15Z")
    assert got is True


def test_a_run_that_ended_without_publishing_says_so(tmp_path, monkeypatch):
    got, said = _wait(monkeypatch, tmp_path, _runs("completed", "failure"), "2026-12-26T07:27:15Z")
    assert got is False
    assert said == ["today's daily refresh ended (failure) without publishing a newer book;"
                    " not syncing"]


def test_a_book_published_before_todays_run_began_is_not_todays(tmp_path, monkeypatch):
    got, said = _wait(monkeypatch, tmp_path, _runs(), "2026-12-26T21:50:00Z", held="older")
    assert got is False and "published no book within 0 hours" in said[0]


# --- the code gate -------------------------------------------------------------------

def _book_with_code(path, fingerprint):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE refresh_runs (id INTEGER PRIMARY KEY, detail TEXT)")
    conn.execute("INSERT INTO refresh_runs (detail) VALUES (?)", (json.dumps(
        {"scope": "all", "health": {"code": {"fingerprint": fingerprint}}}),))
    conn.execute("INSERT INTO refresh_runs (detail) VALUES (?)", (json.dumps({"scope": "pulse"}),))
    conn.commit()
    conn.close()
    return path


def _head(tmp_path, sha):
    path = tmp_path / "live_head.json"
    path.write_text(json.dumps({"head": sha}))
    return path


def test_a_book_whose_run_changed_code_the_checkout_lacks_is_held(tmp_path):
    book = _book_with_code(tmp_path / "pub.db", "0f26cd1a48a0")
    head = _head(tmp_path, "796fb7a0" + "0" * 32)
    asked = []

    def compare(run, live, token):
        asked.append((run, live))
        return ["backend/forecast.py", "data/pool_incumbents.csv"]
    why = S._held_for_code(book, "t", head, compare)
    assert asked == [("0f26cd1a48a0", "796fb7a0" + "0" * 32)]
    assert why == ("the published book was valued by 0f26cd1a48a0, which changed 2 file(s) in"
                   " backend/ and data/ that the live checkout (796fb7a00000) lacks:"
                   " backend/forecast.py, data/pool_incumbents.csv")


def test_the_same_code_or_a_checkout_ahead_of_it_takes_the_book(tmp_path):
    book = _book_with_code(tmp_path / "pub.db", "0f26cd1a48a0")
    same = _head(tmp_path, "0f26cd1a48a0" + "1" * 28)
    assert S._held_for_code(book, "t", same, lambda *a: ["x"]) is None
    ahead = _head(tmp_path, "aaaa" * 10)
    assert S._held_for_code(book, "t", ahead, lambda *a: []) is None


def test_what_cannot_be_compared_is_held_and_what_has_no_stamp_is_not(tmp_path):
    book = _book_with_code(tmp_path / "pub.db", "0f26cd1a48a0")
    head = _head(tmp_path, "aaaa" * 10)
    assert "GitHub could not compare them" in S._held_for_code(book, "t", head, lambda *a: None)
    bare = _book_with_code(tmp_path / "bare.db", None)
    assert S._held_for_code(bare, "t", head, lambda *a: ["x"]) is None
    assert S._held_for_code(book, "t", tmp_path / "no_head.json", lambda *a: ["x"]) is None


def test_githubs_comparison_counts_only_code_and_data_that_is_not_history(monkeypatch):
    body = {"status": "ahead", "files": [{"filename": "backend/forecast.py"},
                                         {"filename": "data/history/snapshots.ndjson"},
                                         {"filename": "docs/x.md"},
                                         {"filename": "data/curated_catalysts.csv"}]}
    monkeypatch.setattr(S.T, "request", lambda method, path, token, body_=None: (200, body))
    assert S._code_ahead("run", "head", "t") == ["backend/forecast.py", "data/curated_catalysts.csv"]
    monkeypatch.setattr(S.T, "request", lambda method, path, token, body_=None: (200, {"status": "behind"}))
    assert S._code_ahead("run", "head", "t") == []
    monkeypatch.setattr(S.T, "request", lambda method, path, token, body_=None: (404, None))
    assert S._code_ahead("run", "head", "t") is None


def test_a_held_book_is_not_fetched_again_until_the_release_or_the_head_moves(tmp_path,
                                                                              monkeypatch):
    head = _head(tmp_path, "aaaa" * 10)
    monkeypatch.setattr(S, "LIVE_HEAD", head)
    held = tmp_path / "held.json"
    held.write_text(json.dumps({"asset_updated_at": "2026-12-27T11:40:15Z", "head": "aaaa" * 10}))
    assert S._still_held({"updated_at": "2026-12-27T11:40:15Z"}, held) is True
    assert S._still_held({"updated_at": "2026-12-27T18:00:00Z"}, held) is False
    head.write_text(json.dumps({"head": "bbbb" * 10}))
    assert S._still_held({"updated_at": "2026-12-27T11:40:15Z"}, held) is False


def test_one_sync_at_a_time(tmp_path):
    first = S._lock(tmp_path / "sync.lock")
    assert first is not None and S._lock(tmp_path / "sync.lock") is None
    first.close()
    assert S._lock(tmp_path / "sync.lock") is not None


def test_the_watchs_look_says_nothing_and_records_nothing_when_nothing_is_newer(tmp_path,
                                                                               monkeypatch):
    monkeypatch.setattr(S, "STATE", tmp_path / "sync.json")
    monkeypatch.setattr(S, "LAST", tmp_path / "sync_last.json")
    monkeypatch.setattr(S, "CURRENT", tmp_path / "current.db")
    (tmp_path / "current.db").write_text("")
    (tmp_path / "sync.json").write_text(json.dumps({"asset_updated_at": "2026-12-27T11:40:15Z"}))
    monkeypatch.setattr(S.T, "token_from_keychain", lambda: "t")
    monkeypatch.setattr(S, "_release", lambda token: {"updated_at": "2026-12-27T11:40:15Z"})
    said = []
    assert S.record(["--kind", "refresh", "--if-newer"], out=said.append) == 0
    assert said == [] and not (tmp_path / "sync_last.json").exists()


# --- the watch's side ----------------------------------------------------------------

def _repo(tmp_path, packed=False):
    root = tmp_path / "repo"
    git = root / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    if packed:
        (git / "packed-refs").write_text("# pack-refs\n" + "c" * 40 + " refs/heads/main\n")
    else:
        (git / "refs" / "heads" / "main").write_text("b" * 40 + "\n")
    return root


def test_the_head_is_read_from_the_git_files_loose_packed_or_detached(tmp_path):
    assert sync_watch.head(_repo(tmp_path)) == "b" * 40
    assert sync_watch.head(_repo(tmp_path / "p", packed=True)) == "c" * 40
    root = _repo(tmp_path / "d")
    (root / ".git" / "HEAD").write_text("d" * 40 + "\n")
    assert sync_watch.head(root) == "d" * 40
    assert sync_watch.head(tmp_path / "nowhere") is None


def test_the_head_is_written_where_the_sync_reads_it_and_only_when_it_moves(tmp_path):
    root, out, state = _repo(tmp_path), tmp_path / "live_head.json", {}
    assert sync_watch.keep_head(state, root, out) == "b" * 40
    assert json.loads(out.read_text())["head"] == "b" * 40
    out.write_text("left alone")
    sync_watch.keep_head(state, root, out)
    assert out.read_text() == "left alone"


def test_the_look_starts_the_quiet_sync_every_half_hour(tmp_path, monkeypatch):
    monkeypatch.delenv("ER_TOOL_SYNC_LOOK", raising=False)
    started, state = [], {}
    spawn = lambda argv, log: started.append((argv, log))                    # noqa: E731
    log = tmp_path / "trigger.log"
    assert sync_watch.look(state, 1000.0, spawn, log) == []             # the watch just started
    assert sync_watch.look(state, 1000.0 + 600, spawn, log) == [] and started == []
    sync_watch.look(state, 1000.0 + 1800, spawn, log)
    (argv, where), = started
    assert argv[0] == "/usr/bin/python3" and argv[1].endswith("deploy/sync_book.py")
    assert argv[2:] == ["--kind", "refresh", "--if-newer"] and where == log
    monkeypatch.setenv("ER_TOOL_SYNC_LOOK", "0")
    assert sync_watch.look(state, 1000.0 + 7200, spawn, log) == [] and len(started) == 1
