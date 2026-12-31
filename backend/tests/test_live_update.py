"""The live update as one job (tools/live_update.py): what it refuses, what it leaves
alone, and the line it logs. The restart and the running API are stood in for; the git
steps run on real repositories in a temporary folder."""
import argparse
import importlib.util
import json
import pathlib
import sqlite3
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture()
def L():
    spec = importlib.util.spec_from_file_location("live_update", ROOT / "tools" / "live_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(where, *args):
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def _commit(repo, path, text, message):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture()
def world(tmp_path, L, monkeypatch):
    """A remote, the app's checkout one commit behind it, and the integrator's tree."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    tree = tmp_path / "tree"
    subprocess.run(["git", "init", "-q", "-b", "main", str(tree)], check=True)
    _git(tree, "remote", "add", "origin", str(origin))
    first = _commit(tree, "backend/code.py", "one\n", "first")
    _commit(tree, "data/deal_payments.csv", "a\n", "register")
    live_at = _git(tree, "rev-parse", "HEAD")
    _git(tree, "push", "-q", "origin", "HEAD:refs/heads/main")
    live = tmp_path / "live"
    subprocess.run(["git", "clone", "-q", str(origin), str(live)], check=True)
    merged = _commit(tree, "backend/code.py", "two\n", "second")
    _git(tree, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(live, "fetch", "-q", "origin")           # the objects, as the shared store has them
    app, logs = tmp_path / "app", tmp_path / "logs"
    (app / "book").mkdir(parents=True)
    logs.mkdir()
    (app / "repo_path").write_text(f"{live}\n")
    book = sqlite3.connect(app / "book" / "er_tool-1.db")
    book.execute("CREATE TABLE companies (ticker TEXT)")
    book.executemany("INSERT INTO companies VALUES (?)", [("ABBV",), ("MRK",)])
    book.commit()
    book.close()
    (app / "book" / "current.db").symlink_to(app / "book" / "er_tool-1.db")
    monkeypatch.setattr(L, "APP", app)
    monkeypatch.setattr(L, "LOGS", logs)
    monkeypatch.setattr(L, "TREE", tree)
    return argparse.Namespace(tree=tree, live=live, origin=origin, first=first, live_at=live_at,
                              merged=merged, app=app, tmp=tmp_path)


def test_a_push_waiting_for_the_slot_is_not_a_push_that_is_running(L):
    table = {
        "10": ("git", "/usr/bin/git push origin claude/x"),
        "11": ("make", "/usr/bin/make verify"),
        "12": ("Python", "/x/Python -m pytest tests/ -q --ignore=tests/test_refresh.py"),
        "20": ("lockf", "/usr/bin/lockf -k /locks/suite.lock git push origin claude/y"),
        "21": ("zsh", "/bin/zsh -c ER_SUITE_SLOT=1 /usr/bin/lockf -k /locks/suite.lock git push origin claude/y"),
        "22": ("Python", "/x/Python -m pytest tests/test_one_writer.py -q"),
        "23": ("git", "/usr/bin/git status --porcelain"),
        "24": ("git", "/usr/bin/git -C /Users/x/Mobile Documents/Mac Handover Backup/Novatalis Lens/ER Tool push --quiet origin abc:refs/heads/mac-edits"),
    }
    assert L.heavy(table) == ["10 git push", "11 make verify", "12 pytest tests/", "24 git push"]


def test_only_a_merged_commit_the_live_checkout_can_fast_forward_to_goes_live(L, world):
    ready = L.plan(world.tree, world.live, world.merged)
    assert ready["problems"] == [] and ready["from"] == world.live_at and ready["sha"] == world.merged
    assert ready["files"] == ["backend/code.py"] and ready["backend"] and not ready["seeds"]
    # A commit that is not in the remote's main.
    stray = _commit(world.tree, "backend/code.py", "three\n", "not merged")
    assert any("only a merged commit goes live" in p for p in
               L.plan(world.tree, world.live, stray)["problems"])
    # A live checkout that has moved somewhere the commit does not contain.
    _commit(world.live, "local.txt", "x\n", "a commit made in the live checkout")
    assert any("no fast-forward" in p for p in L.plan(world.tree, world.live, world.merged)["problems"])
    with pytest.raises(L.Stop):
        L.plan(world.tree, world.live, "0" * 40)


def test_a_file_edited_in_the_live_checkout_that_the_update_changes_stops_it(L, world):
    """The watch appends to registers in the live checkout. A fast-forward over one is
    refused by git half way through a live update unless it is seen first."""
    (world.live / "backend" / "code.py").write_text("edited here\n")
    (world.live / "research").mkdir()
    (world.live / "research" / "ledger.ndjson").write_text("{}\n")         # untracked, untouched
    p = L.plan(world.tree, world.live, world.merged)
    assert p["problems"] == ["the update changes files that are edited or untracked in the live "
                             "checkout: backend/code.py"]
    assert set(p["local"]) == {"backend/code.py", "research/ledger.ndjson"}
    # Edits the update does not touch are no reason to stop.
    _git(world.live, "checkout", "--", "backend/code.py")
    (world.live / "data" / "deal_payments.csv").write_text("a\nb\n")
    assert L.plan(world.tree, world.live, world.merged)["problems"] == []


def test_seed_files_in_the_update_are_named_and_need_reviewed_rows(L, world, monkeypatch):
    seeded = _commit(world.tree, "data/assumptions/abbv_skyrizi.csv", "ticker\nABBV\n", "seed")
    _git(world.tree, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(world.live, "fetch", "-q", "origin")
    assert L.plan(world.tree, world.live, seeded)["seeds"] == ["data/assumptions/abbv_skyrizi.csv"]
    monkeypatch.setenv("ER_LIVE_UPDATE_LOCKED", "1")
    monkeypatch.setattr(L, "machine", lambda tree, in_slot=False: [])
    args = argparse.Namespace(sha=seeded, prs="#1", go="Yes, update it", seeds=None, watch_wait=1,
                              log=str(world.tmp / "LIVE_UPDATES.md"))
    with pytest.raises(L.Stop, match="pass --seeds"):
        L.run(args)
    assert _git(world.live, "rev-parse", "HEAD") == world.live_at          # nothing moved


def test_the_rows_a_seed_load_wrote_are_compared_row_by_row(L):
    before = {(1, None, "US", "base", "pos", None): (0.5, None),
              (1, None, "US", "base", "price", None): (100.0, None)}
    after = {(1, None, "US", "base", "pos", None): (0.6, None),
             (1, None, "US", "base", "price", None): (100.0, None),
             (2, 7, "EU", "base", "note", None): (None, "new")}
    assert L.row_changes(before, after) == [
        {"row": [1, None, "US", "base", "pos", None], "before": [0.5, None], "after": [0.6, None]},
        {"row": [2, 7, "EU", "base", "note", None], "before": None, "after": [None, "new"]}]
    assert L.row_changes(before, before) == []


def _wal_book(path):
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE assumptions (asset_id, indication_id, region, scenario, key, year,"
                 " value, text_value)")
    conn.execute("INSERT INTO assumptions VALUES (1, NULL, 'US', 'base', 'pos', NULL, 0.5, NULL)")
    conn.commit()
    return conn


def test_a_copy_of_a_wal_book_is_read_once_its_writer_has_closed(L, tmp_path, monkeypatch):
    """The live book is in WAL mode and so is a backup of it. The first seed check on
    28 Dec could not open its own copy read-only: the copy had no -shm beside it."""
    live = _wal_book(tmp_path / "live.db")              # held open, as the app holds the book
    monkeypatch.setattr(L, "book", lambda: tmp_path / "live.db")
    copy = L.copy_book(tmp_path / "copy.db")
    assert open(copy, "rb").read(20)[18:20] == b"\x02\x02"          # the copy is in WAL mode
    want = {(1, None, "US", "base", "pos", None): (0.5, None)}
    assert L.assumption_rows(copy, copy=True) == want
    assert L.assumption_rows(tmp_path / "live.db") == want        # the live book, read as before
    live.close()


def test_a_copy_with_pages_still_in_its_wal_is_not_read(L, tmp_path):
    writer = _wal_book(tmp_path / "copy.db")             # a writer that has not let go
    writer.execute("PRAGMA wal_autocheckpoint = 0")
    writer.execute("INSERT INTO assumptions VALUES (2, NULL, 'EU', 'base', 'pos', NULL, 0.4, NULL)")
    writer.commit()
    assert (tmp_path / "copy.db-wal").stat().st_size > 0
    with pytest.raises(L.Stop, match="not yet in the copy"):
        L.assumption_rows(tmp_path / "copy.db", copy=True)
    writer.close()


def test_the_update_is_one_job_and_one_line(L, world, monkeypatch):
    """Fast-forward by commit, local files kept, values read before and after, live
    compared with the clean tree, and the owner's words in the log."""
    (world.live / "data" / "deal_payments.csv").write_text("a\nthe watch's row\n")
    steps = []
    values = {False: {"ABBV": 156.50, "MRK": 135.37}, True: {"ABBV": 157.58, "MRK": 135.37}}
    monkeypatch.setenv("ER_LIVE_UPDATE_LOCKED", "1")
    monkeypatch.setattr(L, "machine", lambda tree, in_slot=False: [])
    monkeypatch.setattr(L, "restart", lambda: steps.append(
        ("restart", _git(world.live, "rev-parse", "HEAD"))))
    monkeypatch.setattr(L, "live_values", lambda names, bypass, timeout=900: (
        steps.append(("values", bypass)) or dict(values[bypass]), []))

    def in_tree(tree, script, db_path, out):
        steps.append(("clean tree", pathlib.Path(db_path).name))
        pathlib.Path(out).write_text(json.dumps({"ABBV": 157.5801, "MRK": 135.37}))
    monkeypatch.setattr(L, "in_tree", in_tree)
    log = world.tmp / "LIVE_UPDATES.md"
    args = argparse.Namespace(sha=world.merged, prs="#76 #74", go="Yes, update it | now",
                              seeds=None, watch_wait=1, log=str(log))
    assert L.run(args) == 0
    assert _git(world.live, "rev-parse", "HEAD") == world.merged
    assert (world.live / "backend" / "code.py").read_text() == "two\n"
    assert (world.live / "data" / "deal_payments.csv").read_text() == "a\nthe watch's row\n"
    # Read before, moved, restarted on the new commit, recomputed, then the clean tree.
    assert steps == [("values", False), ("restart", world.merged), ("values", True),
                     ("clean tree", "clean.db")]
    lines = log.read_text().splitlines()
    assert lines[0] == "# Live updates" and len([x for x in lines if x.startswith("| 20")]) == 1
    row = lines[-1]
    assert f"`{world.live_at[:8]}` to `{world.merged[:8]}`" in row and "| #76 #74 |" in row
    assert "1 of 2 moved (ABBV 156.50 to 157.58)" in row and "| 2 of 2 |" in row
    assert "| none | er_tool-1.db |" in row and row.endswith('| "Yes, update it / now" |')
    # Already there: nothing to do, nothing logged twice, and the header stands once.
    with pytest.raises(L.Stop, match="already at this commit"):
        L.run(args)
    assert log.read_text().count("# Live updates") == 1
    assert len([x for x in log.read_text().splitlines() if x.startswith("| 20")]) == 1


def test_no_words_from_the_owner_no_update(L, world, monkeypatch):
    monkeypatch.setenv("ER_LIVE_UPDATE_LOCKED", "1")
    args = argparse.Namespace(sha=world.merged, prs="", go="  ", seeds=None, watch_wait=1,
                              log=str(world.tmp / "LIVE_UPDATES.md"))
    with pytest.raises(L.Stop, match="the owner's own words"):
        L.run(args)
    assert _git(world.live, "rev-parse", "HEAD") == world.live_at


def test_live_that_differs_from_the_clean_tree_is_said_and_fails_the_job(L, world, monkeypatch):
    monkeypatch.setenv("ER_LIVE_UPDATE_LOCKED", "1")
    monkeypatch.setattr(L, "machine", lambda tree, in_slot=False: [])
    monkeypatch.setattr(L, "restart", lambda: None)
    monkeypatch.setattr(L, "live_values", lambda names, bypass, timeout=900: (
        {"ABBV": 157.58, "MRK": 135.37}, []))
    monkeypatch.setattr(L, "in_tree", lambda tree, script, db_path, out: pathlib.Path(out).write_text(
        json.dumps({"ABBV": 157.58, "MRK": 93.01})))
    log = world.tmp / "LIVE_UPDATES.md"
    args = argparse.Namespace(sha=world.merged, prs="#62", go="Yes", seeds=None, watch_wait=1,
                              log=str(log))
    assert L.run(args) == 3
    assert "| 1 of 2 |" in log.read_text().splitlines()[-1]
