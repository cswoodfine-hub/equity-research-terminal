"""One full suite at a time on the shared Mac, a log for each worktree, and no suite in
the checkout the app runs from (tools/slot, tools/verify, tools/wt, githooks/pre-push).

On 2026-12-26 this Mac ran 21 pre-push suites, several at once: two together took 21 to
27 minutes each against 13 to 16 alone, every one wrote /tmp/er_verify.log, and one
pull request's saved log ended with the tail of another's run. Sessions held each other
off by message, and the messages arrived late."""
import os
import pathlib
import shutil
import sqlite3
import subprocess
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
needs_lockf = pytest.mark.skipif(not shutil.which("lockf"), reason="lockf is not installed")


def _env(tmp_path, **more):
    """The tools pointed at folders of the test's own: never this Mac's slot, app or book."""
    env = {k: v for k, v in os.environ.items() if k != "ER_SUITE_SLOT"}
    env.update(ER_LOCK_DIR=str(tmp_path / "locks"), ER_APP_DIR=str(tmp_path / "app"),
               ER_STREAMS_DIR=str(tmp_path / "streams"))
    env.update(more)
    return env


def _run(args, env, cwd=None, timeout=60):
    return subprocess.run([str(a) for a in args], env=env, cwd=cwd, capture_output=True,
                          text=True, timeout=timeout)


def _git(where, *args):
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True,
                          check=True).stdout.strip()


def _checkout(tmp_path, name="repo"):
    """A repository that holds the tools and the hook, with a `python` standing in for
    the suite: it says where it ran and exits as FAKE_SUITE_RC says."""
    repo = tmp_path / name
    shutil.copytree(TOOLS, repo / "tools")
    shutil.copytree(ROOT / "githooks", repo / "githooks")
    (repo / "backend").mkdir()
    (repo / "backend" / "keep").write_text("x")
    (repo / ".gitignore").write_text("backend/.venv\n*.db\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    for key, value in (("user.email", "t@example.test"), ("user.name", "t")):
        _git(repo, "config", key, value)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _suite(repo)
    return repo


def _suite(checkout):
    fake = checkout / "backend" / ".venv" / "bin" / "python"
    fake.parent.mkdir(parents=True)
    fake.write_text('#!/bin/sh\necho "suite in $PWD: $*"\necho "3 passed in 0.01s"\n'
                    'exit "${FAKE_SUITE_RC:-0}"\n')
    fake.chmod(0o755)


# --- the slot ------------------------------------------------------------------------

@needs_lockf
def test_suites_started_together_run_one_after_the_other(tmp_path):
    order = tmp_path / "order.txt"
    body = f'echo "$0 in" >> "{order}"; sleep 0.4; echo "$0 out" >> "{order}"'
    env = _env(tmp_path)
    runs = [subprocess.Popen([str(TOOLS / "slot"), "sh", "-c", body, name], env=env,
                             stderr=subprocess.DEVNULL) for name in ("a", "b", "c")]
    assert [r.wait(timeout=60) for r in runs] == [0, 0, 0]
    words = order.read_text().split()
    assert len(words) == 12
    # Each is in and out before the next is in: never two inside at once.
    for i in range(0, 12, 4):
        assert words[i] == words[i + 2] and (words[i + 1], words[i + 3]) == ("in", "out")


@needs_lockf
def test_the_slot_says_who_holds_it_and_keeps_the_commands_exit_code(tmp_path):
    env = _env(tmp_path)
    assert _run([TOOLS / "slot", "--status"], env).stdout.strip() == "slot: free"
    held = subprocess.Popen([str(TOOLS / "slot"), "sleep", "1.5"], env=env, cwd=tmp_path)
    said, deadline = "", time.time() + 10
    while not said.startswith("slot: held since ") and time.time() < deadline:
        time.sleep(0.05)
        said = _run([TOOLS / "slot", "--status"], env).stdout
    assert said.startswith("slot: held since ") and said.rstrip().endswith(": sleep 1.5")
    # A second command waits its turn, says so, and its exit code is the command's own.
    second = _run([TOOLS / "slot", "sh", "-c", "exit 7"], env)
    assert second.returncode == 7 and "slot: waiting; held since " in second.stderr
    assert held.wait(timeout=30) == 0
    assert _run([TOOLS / "slot", "--status"], env).stdout.strip() == "slot: free"
    # Inside the slot a second take does not wait for itself: the hook under
    # `tools/slot git push`, and make verify under the hook.
    nested = _run([TOOLS / "slot", TOOLS / "slot", "sh", "-c", 'echo "in $ER_SUITE_SLOT"'],
                  env, timeout=20)
    assert nested.stdout.strip() == f"in {tmp_path / 'locks' / 'suite.lock'}"


@needs_lockf
def test_a_command_under_a_lockf_of_the_slot_taken_by_hand_does_not_wait_for_itself(tmp_path):
    """Since the hook takes the slot, a push wrapped by hand in `lockf -k <the lock> git push`
    with no ER_SUITE_SLOT reached tools/slot inside the hook while its own wrapper held the
    lock, and waited for ever. tools/slot now sees the lockf above it and goes straight on;
    a lockf of some other file above it is no reason to."""
    env = _env(tmp_path)
    lock = tmp_path / "locks" / "suite.lock"
    lock.parent.mkdir(parents=True)
    inner = f'"{TOOLS / "slot"}" sh -c "echo inside"'
    ran = _run(["lockf", "-k", lock, "sh", "-c", inner], env, timeout=20)
    assert (ran.returncode, ran.stdout.strip()) == (0, "inside")
    # Under a lockf of another file, the slot is taken as usual (and is free here).
    other = tmp_path / "other.lock"
    ran = _run(["lockf", "-k", other, "sh", "-c", inner], env, timeout=20)
    assert (ran.returncode, ran.stdout.strip()) == (0, "inside")
    # And while someone else holds the slot, a command under that other lockf waits its turn.
    held = subprocess.Popen(["lockf", "-k", str(lock), "sleep", "1.5"], env=env)
    time.sleep(0.4)
    start = time.time()
    ran = _run(["lockf", "-k", other, "sh", "-c", inner], env, timeout=30)
    assert ran.stdout.strip() == "inside" and time.time() - start > 0.8
    assert held.wait(timeout=30) == 0


def test_without_lockf_the_command_just_runs(tmp_path):
    """The GitHub runner has no lockf and the machine to itself."""
    env = _env(tmp_path, PATH=str(tmp_path / "empty"))
    ran = _run(["/bin/sh", TOOLS / "slot", "/bin/echo", "ran"], env)
    assert (ran.returncode, ran.stdout.strip()) == (0, "ran")
    status = _run(["/bin/sh", TOOLS / "slot", "--status"], env)
    assert "no lockf on this machine" in status.stdout
    assert not (tmp_path / "locks").exists()


# --- make verify ---------------------------------------------------------------------

def test_verify_keeps_the_exit_code_and_writes_this_worktrees_own_log(tmp_path):
    repo = _checkout(tmp_path)
    env = _env(tmp_path, FAKE_SUITE_RC="5")
    first = _run([repo / "tools" / "verify"], env, cwd=repo)
    log = pathlib.Path(_git(repo, "rev-parse", "--absolute-git-dir")) / "er_verify.log"
    assert first.returncode == 5
    assert "3 passed in 0.01s" in first.stdout and f"verify: log {log}" in first.stdout
    assert f"at {_git(repo, 'rev-parse', '--short=8', 'HEAD')}, exit 5" in first.stdout
    assert "no book at backend/er_tool.db" in first.stdout
    assert "-m pytest tests/ -q --ignore=tests/test_refresh.py" in log.read_text()
    assert f"suite in {os.path.realpath(repo)}/backend" in log.read_text()
    # A second worktree's suite writes a second log, and the first is left as it was.
    other = tmp_path / "other"
    _git(repo, "worktree", "add", "-q", "--detach", str(other), "HEAD")
    _suite(other)
    kept = log.read_text()
    second = _run([other / "tools" / "verify"], _env(tmp_path), cwd=other)
    its_log = pathlib.Path(_git(other, "rev-parse", "--absolute-git-dir")) / "er_verify.log"
    assert second.returncode == 0 and its_log != log
    assert f"suite in {os.path.realpath(other)}/backend" in its_log.read_text()
    assert log.read_text() == kept


def test_verify_refuses_the_checkout_the_app_runs_from_and_a_link_to_the_live_book(tmp_path):
    """There backend/er_tool.db is the live book, which the suite opens for writing, and
    every file a suite touches under backend/ reloads the app's API."""
    repo = _checkout(tmp_path)
    app = tmp_path / "app"
    (app / "book").mkdir(parents=True)
    (app / "repo_path").write_text(f"{repo}\n")
    env = _env(tmp_path)
    refused = _run([repo / "tools" / "verify"], env, cwd=repo)
    assert refused.returncode == 2
    assert "verify: refused, this is the checkout the app runs from." in refused.stderr
    assert "tools/wt new" in refused.stderr
    assert not (repo / ".git" / "er_verify.log").exists()      # the suite never started
    # A worktree of one's own runs it, unless its book is a link to the live one.
    other = tmp_path / "other"
    _git(repo, "worktree", "add", "-q", "--detach", str(other), "HEAD")
    _suite(other)
    assert _run([other / "tools" / "verify"], env, cwd=other).returncode == 0
    sqlite3.connect(app / "book" / "er_tool-20261227T072715.db").close()
    (app / "book" / "current.db").symlink_to(app / "book" / "er_tool-20261227T072715.db")
    (other / "backend" / "er_tool.db").symlink_to(app / "book" / "current.db")
    linked = _run([other / "tools" / "verify"], env, cwd=other)
    assert linked.returncode == 2
    assert "verify: refused, backend/er_tool.db links to the live book." in linked.stderr
    # A copy of the book is what a worktree holds.
    (other / "backend" / "er_tool.db").unlink()
    shutil.copy(app / "book" / "er_tool-20261227T072715.db", other / "backend" / "er_tool.db")
    copied = _run([other / "tools" / "verify"], env, cwd=other)
    assert copied.returncode == 0 and "verify: book " in copied.stdout


# --- the hook ------------------------------------------------------------------------

def test_the_hook_takes_the_slot_with_the_tools_beside_it(tmp_path):
    """Every worktree runs the hook of the checkout core.hooksPath names, so the slot is
    taken there: a branch cut before the slot existed queues with the rest."""
    repo = _checkout(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "make").write_text('#!/bin/sh\necho "make $* with slot [${ER_SUITE_SLOT:-none}]"\n')
    (bin_dir / "make").chmod(0o755)
    env = _env(tmp_path)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    line = f"refs/heads/work {_git(repo, 'rev-parse', 'HEAD')} refs/heads/work {'0' * 40}\n"
    # Run from an older worktree that has no tools/ of its own.
    old = tmp_path / "old"
    _git(repo, "worktree", "add", "-q", "--detach", str(old), "HEAD")
    shutil.rmtree(old / "tools")
    ran = subprocess.run([str(repo / "githooks" / "pre-push"), "origin", "x"], cwd=old, env=env,
                         input=line, capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0
    slot = tmp_path / "locks" / "suite.lock" if shutil.which("lockf") else "none"
    assert f"make verify with slot [{slot}]" in ran.stdout
    # A checkout from before the slot (no tools/slot beside the hook) runs make as it did.
    shutil.rmtree(repo / "tools")
    bare = subprocess.run([str(repo / "githooks" / "pre-push"), "origin", "x"], cwd=old, env=env,
                          input=line, capture_output=True, text=True, timeout=60)
    assert bare.returncode == 0 and "make verify with slot [none]" in bare.stdout


# --- a worktree of one's own ---------------------------------------------------------

@pytest.mark.skipif(not shutil.which("sqlite3"), reason="the sqlite3 command is not installed")
def test_a_new_worktree_is_outside_the_app_with_its_own_branch_venv_link_and_book(tmp_path):
    repo = _checkout(tmp_path)
    origin = tmp_path / "origin.git"
    # main by name: git's default branch is a machine's setting (master on GitHub's runners).
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    # main moves on the remote after the app's checkout last looked.
    ahead = tmp_path / "ahead"
    subprocess.run(["git", "clone", "-q", str(origin), str(ahead)], check=True)
    (ahead / "later").write_text("y")
    _git(ahead, "add", "later")
    _git(ahead, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "later")
    _git(ahead, "push", "-q", "origin", "HEAD:refs/heads/main")
    tip = _git(ahead, "rev-parse", "HEAD")
    # The app: its checkout, and a live book with one row in it.
    app = tmp_path / "app"
    (app / "book").mkdir(parents=True)
    (app / "repo_path").write_text(f"{repo}\n")
    live = sqlite3.connect(app / "book" / "er_tool-20261227T072715.db")
    live.execute("CREATE TABLE companies (ticker TEXT)")
    live.execute("INSERT INTO companies VALUES ('ABBV')")
    live.commit()
    live.close()
    (app / "book" / "current.db").symlink_to(app / "book" / "er_tool-20261227T072715.db")
    env = _env(tmp_path)
    made = _run([repo / "tools" / "wt", "new", "s9", "demo"], env, cwd=repo)
    assert made.returncode == 0, made.stderr
    wt = tmp_path / "streams" / "s9" / "wt-demo"
    assert f"wt: made    {wt}" in made.stdout
    # Its own branch at main as the remote holds it now, fetched there and not in the app's
    # checkout, and tracking nothing.
    assert _git(wt, "rev-parse", "--abbrev-ref", "HEAD") == "claude/demo"
    assert _git(wt, "rev-parse", "HEAD") == tip
    assert not (repo / ".git" / "FETCH_HEAD").exists()
    assert _git(repo, "rev-parse", "HEAD") != tip and _git(repo, "status", "--porcelain") == ""
    assert subprocess.run(["git", "-C", str(wt), "rev-parse", "--abbrev-ref", "claude/demo@{u}"],
                          capture_output=True).returncode != 0
    # The app's venv by link, never a second install.
    assert os.readlink(wt / "backend" / ".venv") == str(repo / "backend" / ".venv")
    # A book of its own: a file, not a link to the live one, and writable.
    book = wt / "backend" / "er_tool.db"
    assert book.is_file() and not book.is_symlink()
    mine = sqlite3.connect(book)
    assert mine.execute("SELECT ticker FROM companies").fetchall() == [("ABBV",)]
    mine.execute("INSERT INTO companies VALUES ('MINE')")
    mine.commit()
    mine.close()
    copies = sorted((tmp_path / "streams" / "books").glob("book_raw_*.db"))
    assert len(copies) == 1 and not os.access(copies[0], os.W_OK)
    shared = sqlite3.connect(f"file:{copies[0]}?immutable=1", uri=True)
    assert shared.execute("SELECT count(*) FROM companies").fetchone() == (1,)
    shared.close()
    assert _run([repo / "tools" / "wt", "book"], env, cwd=repo).stdout.strip() == str(copies[0])
    # The same name twice is refused; a second worktree shares the day's copy of the book.
    again = _run([repo / "tools" / "wt", "new", "s9", "demo"], env, cwd=repo)
    assert again.returncode == 1 and "already there" in again.stderr
    assert _run([repo / "tools" / "wt", "new", "s9", "second", "claude/demo"], env, cwd=repo).returncode == 0
    assert sorted((tmp_path / "streams" / "books").glob("book_raw_*.db")) == copies
    # Nothing is made under iCloud Drive.
    cloud = _env(tmp_path, ER_STREAMS_DIR=str(tmp_path / "Mobile Documents" / "streams"))
    refused = _run([repo / "tools" / "wt", "new", "s9", "third"], cloud, cwd=repo)
    assert refused.returncode == 1 and "is under iCloud Drive" in refused.stderr
    # The list says which is the app's and which hold nothing that is waiting to land.
    listed = _run([repo / "tools" / "wt", "list", "--dirty"], env, cwd=repo)
    rows = {line.split("\t")[-1]: line.split("\t") for line in listed.stdout.splitlines()[1:]}
    assert rows[str(repo)][0] == "app"
    assert rows[os.path.realpath(wt)][0] == "merged" and rows[os.path.realpath(wt)][6] == "claude/demo"
    assert "3 worktrees, 2 of them at a commit already in origin/main" in listed.stderr
