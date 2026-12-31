#!/usr/bin/env python3
"""Take a commit of main live on this Mac, as one job with one log line.

    tools/live_update.py check <sha> [--prs "#76 #74"]
        Read-only. Says whether the update can run, what it would change, and writes
        the seed rows it would load (from a copy of the live book) for review.
    tools/live_update.py run <sha> --prs "#76 #74" --go "<the owner's words>"
                         [--seeds <the file `check` wrote>]
        The update: the suite slot and the watch's lock, the fast-forward by commit, the
        seed load, the restart, the rewarm, and live compared with a clean tree.

Run it with the venv's Python from a clean worktree checked out at <sha> (or name one
with --tree), never from the checkout the app runs from: that worktree is the "clean
tree" the live values are compared with, and its code is what loads the seeds.

Why one job. On 2026-12-26 eight live updates were done by hand by several sessions.
Three fast-forwarded to origin/main and so took whatever had merged since the owner's
word. One kickstart a second after a fast-forward left an API worker holding the port
with no parent. Twice a push started in the gap between a suite ending and the
restart. #72's seed rows were loaded by hand 48 seconds after its code went live; had
that step been forgotten the book would have read 11.7 billion dollars low.

What it does, in order (``run``):
 1. Checks first, and stops on any: <sha> is merged (an ancestor of the remote's main),
    the live checkout is on main at an ancestor of it, no file the update changes is
    edited or untracked there, no suite or push is running, no book download is under
    way, the API answers, and this tree is clean at <sha>.
 2. Takes this Mac's suite slot (tools/slot) and the watch's lock, so no suite, no
    watch pass and no book swap runs in the gap. The book swap takes the same lock and
    waits ten minutes for it.
 3. Reads the 76 live values as they stand.
 4. ``git merge --ff-only <sha>`` in the live checkout: by commit, never origin/main.
 5. If the update changes data/assumptions/**: loads the seeds onto a copy of the live
    book first, stops unless the rows written are exactly the reviewed ones (--seeds),
    then loads them onto the live book and checks the same rows went in.
 6. Waits ten seconds, restarts the app job, waits for the API, and checks the port is
    held by this start's own processes.
 7. Recomputes the 76 values on the running API.
 8. Values the 76 from this clean tree on a copy of the live book and compares.
 9. Appends one line to LIVE_UPDATES.md: the commits, the pull requests, what moved,
    whether live equals the clean tree, and the owner's words.

Nothing is rolled back automatically: a step that fails says where things stand.
Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOME = pathlib.Path.home()
APP = pathlib.Path(os.environ.get("ER_APP_DIR") or HOME / "Library" / "Application Support" / "NovatalisLens")
LOGS = pathlib.Path(os.environ.get("ER_LOG_DIR") or HOME / "Library" / "Logs" / "NovatalisLens")
API = os.environ.get("ER_LIVE_API", "http://127.0.0.1:8000")
LABEL = "com.novatalis.lens.app"
HERE = pathlib.Path(__file__).resolve().parents[1]
TREE = HERE                      # the clean tree at the commit going live; --tree names another
CENT = 0.005
PART_FRESH_S = 15 * 60
SETTLE_S = 10
VALUE_ENV = {"ER_TOOL_WATCH_MINUTES": "0", "ER_TOOL_DEAL_CLOSINGS": "0", "ER_TOOL_RESPONSE_CACHE": "0",
             "ER_TOOL_RESPONSE_CACHE_DISK": "0", "ER_TOOL_CALL_LOG": "0", "ER_TOOL_MODEL_LOG": "0",
             "ER_TOOL_NOTIFY": "0", "ER_PULSE_FROM_BRANCH": "0", "PYTHONDONTWRITEBYTECODE": "1"}


class Stop(Exception):
    """A check failed: nothing further is done."""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(msg: str) -> None:
    print(f"{now()} live update: {msg}", flush=True)


def git(where, *args, check=True, quiet_locks=True) -> str:
    env = dict(os.environ)
    if quiet_locks:
        env["GIT_OPTIONAL_LOCKS"] = "0"          # a read must not rewrite the app's index
    done = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, env=env)
    if check and done.returncode:
        raise Stop(f"git {' '.join(args[:2])} failed in {where}: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def holds(where, *args) -> bool:
    """A git question answered by its exit code."""
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True).returncode == 0


def live_checkout() -> pathlib.Path:
    path = APP / "repo_path"
    if not path.exists():
        raise Stop(f"{path} is missing: it names the checkout the app runs from")
    return pathlib.Path(path.read_text().strip())


def book() -> pathlib.Path:
    return (APP / "book" / "current.db").resolve()


# --- what the update would change ------------------------------------------------------

def dirty(live) -> dict:
    """The live checkout's edited and untracked paths, as git status names them. Read
    NUL-separated and unstripped: the first column of a line can be a space, and a name
    with a space in it is quoted otherwise."""
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    done = subprocess.run(["git", "-C", str(live), "status", "--porcelain", "-z", "--untracked-files=all"],
                          capture_output=True, text=True, env=env)
    if done.returncode:
        raise Stop(f"git status failed in {live}: {done.stderr.strip()[:300]}")
    out, entries = {}, done.stdout.split("\0")
    skip = False
    for entry in entries:
        if skip:                       # the old name of a rename follows its entry
            skip = False
            continue
        if len(entry) > 3:
            out[entry[3:]] = entry[:2]
            skip = entry[0] in "RC"
    return out


def changed(tree, old: str, new: str) -> list:
    return [p for p in git(tree, "diff", "--name-only", old, new).splitlines() if p]


def plan(tree, live, sha: str, remote_main: str | None = None) -> dict:
    """The facts of the update and every reason it cannot run. Reads only."""
    problems, notes = [], []
    if not holds(tree, "cat-file", "-e", f"{sha}^{{commit}}"):
        raise Stop(f"{sha} is not a commit this repository holds: fetch in your own worktree first")
    full = git(tree, "rev-parse", f"{sha}^{{commit}}")
    if remote_main is None:
        listed = git(tree, "ls-remote", "origin", "refs/heads/main")
        remote_main = listed.split()[0] if listed else ""
    if not remote_main:
        problems.append("the remote did not say where main is")
    elif not holds(tree, "cat-file", "-e", f"{remote_main}^{{commit}}"):
        problems.append(f"the remote's main ({remote_main[:8]}) is not fetched here: fetch in your own "
                        "worktree, never in the app's checkout")
    elif not holds(tree, "merge-base", "--is-ancestor", full, remote_main):
        problems.append(f"{full[:8]} is not in the remote's main ({remote_main[:8]}): only a merged "
                        "commit goes live")
    head = git(live, "rev-parse", "HEAD")
    branch = git(live, "rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        problems.append(f"the live checkout is on {branch}, not main")
    forward = head != full and holds(tree, "merge-base", "--is-ancestor", head, full)
    if head == full:
        notes.append("the live checkout is already at this commit")
    elif not forward:
        problems.append(f"the live checkout ({head[:8]}) is not an ancestor of {full[:8]}: no fast-forward")
    files = changed(tree, head, full) if forward else []
    local = dirty(live)
    clash = sorted(set(files) & set(local))
    if clash:
        problems.append("the update changes files that are edited or untracked in the live checkout: "
                        + ", ".join(clash))
    seeds = [p for p in files if p.startswith("data/assumptions/")]
    migrations = [p for p in files if p.startswith("backend/migrations/")]
    if migrations:
        notes.append(f"{len(migrations)} new migration(s): the API applies them at start and every "
                     "company page recomputes once")
    return {"sha": full, "from": head, "remote_main": remote_main, "files": files, "seeds": seeds,
            "migrations": migrations, "local": local, "problems": problems, "notes": notes,
            "backend": any(p.startswith("backend/") for p in files)}


def processes() -> dict:
    """pid -> (the executable's name, the whole command line), for every process."""
    def column(name):
        out = subprocess.run(["ps", "-axo", f"pid=,{name}="], capture_output=True, text=True).stdout
        return {pid: rest.strip() for pid, _, rest in
                (line.strip().partition(" ") for line in out.splitlines()) if pid.isdigit()}
    names, lines = column("comm"), column("args")
    return {pid: (names[pid].rsplit("/", 1)[-1], lines.get(pid, "")) for pid in names}


def heavy(table: dict | None = None) -> list:
    """Suites and pushes that are running now, as "pid what" lines. A push that is
    waiting for the slot is a lockf, or the shell that started it, with `git push` in
    its arguments, and is not one: only git itself pushing, make running verify, and
    Python running the suite count."""
    out = []
    for pid, (name, line) in sorted((table if table is not None else processes()).items()):
        words = line.split()
        if name == "git" and "push" in words[1:]:      # `git -C <a path with spaces> push`
            out.append(f"{pid} git push")
        elif name == "make" and "verify" in words[1:4]:
            out.append(f"{pid} make verify")
        elif name.lower().startswith("python") and "-m pytest tests/ " in line + " ":
            out.append(f"{pid} pytest tests/")          # the whole suite, not one test file
    return out


def machine(tree, in_slot: bool = False) -> list:
    """Reasons the machine is not ready: a suite or push, a book download, a silent API.
    Outside the slot a running suite is only waited for (the slot does that); inside it,
    one is running without the slot and the update stops."""
    problems = []
    running = heavy()
    if running and in_slot:
        problems.append("a suite or a push is running outside the slot: " + "; ".join(running)[:300])
    for part in (APP / "book").glob("*.db.part"):
        if time.time() - part.stat().st_mtime < PART_FRESH_S:
            problems.append(f"a book download is under way ({part.name})")
    try:
        with urllib.request.urlopen(f"{API}/health", timeout=10) as resp:
            resp.read()
    except (urllib.error.URLError, OSError) as exc:
        problems.append(f"the live API did not answer /health ({exc})")
    if git(tree, "status", "--porcelain", "--untracked-files=no"):
        problems.append(f"this tree ({tree}) has uncommitted changes: it is not a clean tree")
    return problems


def watch_note() -> str:
    path = LOGS / "watch.ndjson"
    try:
        last = json.loads(path.read_text().strip().splitlines()[-1])
        return f"the watch's last pass ended {last.get('finished_at')}: {last.get('sentence', '')[:80]}"
    except (OSError, ValueError, IndexError):
        return "the watch's log could not be read"


# --- values ----------------------------------------------------------------------------

def tickers(path) -> list:
    conn = sqlite3.connect(f"file:{urllib.parse.quote(str(path))}?mode=ro", uri=True)
    try:
        return [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    finally:
        conn.close()


def live_values(names: list, bypass: bool, timeout: int = 900) -> tuple:
    """Each company's equity a share from the running API; with ``bypass`` recomputed and
    stored (what sync_book's rewarm does), without it as last stored."""
    got, failed = {}, []
    headers = {"User-Agent": "novatalis-lens-live-update"}
    if bypass:
        headers["x-cache-bypass"] = "1"
    for name in names:
        req = urllib.request.Request(f"{API}/companies/{urllib.parse.quote(name)}/fair-value", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                got[name] = json.loads(resp.read()).get("equity_per_share")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            failed.append(f"{name}: {exc}")
    return got, failed


CLEAN = """
import json, os, pathlib, sys
tree, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
os.chdir(tree / "backend"); sys.path.insert(0, str(tree / "backend"))
import db, fair_value
assert str(pathlib.Path(fair_value.__file__).resolve()).startswith(str(tree)), fair_value.__file__
conn = db.get_connection()
names = [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
conn.close()
got = {}
for name in names:
    try:
        got[name] = (fair_value.company(None, name) or {}).get("equity_per_share")
    except Exception as exc:
        got[name] = {"error": repr(exc)[:200]}
json.dump(got, open(out, "w"), indent=1)
"""

SEED = """
import json, os, pathlib, sys
tree, out = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
os.chdir(tree / "backend"); sys.path.insert(0, str(tree / "backend"))
import db, assumptions
assert str(pathlib.Path(assumptions.__file__).resolve()).startswith(str(tree)), assumptions.__file__
db.init()                      # the commit's migrations, as the app's own start applies them
conn = db.get_connection()
got = assumptions.load_seeds(conn)
conn.commit(); conn.close()
json.dump({k: v for k, v in got.items() if isinstance(v, (int, float, str))}, open(out, "w"))
"""


def in_tree(tree, script: str, db_path, out) -> None:
    env = dict(os.environ, ER_TOOL_DB=str(db_path), **VALUE_ENV)
    done = subprocess.run([sys.executable, "-c", script, str(tree), str(out)], env=env,
                          capture_output=True, text=True)
    if done.returncode:
        raise Stop(f"the clean tree's run failed: {done.stderr.strip()[-600:]}")


def copy_book(dest) -> pathlib.Path:
    """One consistent copy of the live book (sqlite's own backup), for this run alone."""
    src = sqlite3.connect(f"file:{urllib.parse.quote(str(book()))}?mode=ro", uri=True)
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return pathlib.Path(dest)


def moved(before: dict, after: dict) -> list:
    out = []
    for name in sorted(set(before) | set(after)):
        a, b = before.get(name), after.get(name)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if abs(a - b) >= CENT:
                out.append((name, a, b))
        elif a != b:
            out.append((name, a, b))
    return out


# --- seeds -----------------------------------------------------------------------------

ROW = ("asset_id", "indication_id", "region", "scenario", "key", "year")


def assumption_rows(path, copy: bool = False) -> dict:
    """The assumptions table of a book, read only.

    ``copy`` is for this run's own copies of the live book. sqlite's backup keeps the live
    book's WAL mode, and once the last connection to a copy closes its -shm file goes with
    it; a WAL book with no -shm beside it cannot be opened read-only ("unable to open
    database file", the first seed check on 28 Dec). A copy no process has open is read as
    an immutable file instead. A -wal left beside it would hold pages that read would miss,
    so that stops. The live book is never read this way: the app holds it open."""
    path = pathlib.Path(path)
    uri = f"file:{urllib.parse.quote(str(path))}?mode=ro"
    if copy:
        wal = path.with_name(path.name + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise Stop(f"{wal} holds pages not yet in the copy: something still has it open")
        uri += "&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return {tuple(r[k] for k in ROW): (r["value"], r["text_value"])
                for r in conn.execute("SELECT * FROM assumptions")}
    finally:
        conn.close()


def row_changes(before: dict, after: dict) -> list:
    """What a seed load did to the assumptions, as rows that can be compared and read."""
    out = []
    for key in sorted(set(before) | set(after), key=repr):
        a, b = before.get(key), after.get(key)
        if a != b:
            out.append({"row": list(key), "before": list(a) if a else None, "after": list(b) if b else None})
    return out


def seeds_on_copy(tree, work) -> list:
    clone = copy_book(work / "seed_check.db")
    before = assumption_rows(clone, copy=True)
    in_tree(tree, SEED, clone, work / "seed_check.json")
    return row_changes(before, assumption_rows(clone, copy=True))


# --- the app ---------------------------------------------------------------------------

def listeners(port: int = 8000) -> list:
    out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True)
    return sorted({int(p) for p in out.stdout.split()})


def parent(pid: int) -> int:
    out = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else 0


def command(pid: int) -> str:
    return subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def under_run_sh(pid: int) -> bool:
    seen = 0
    while pid > 1 and seen < 12:
        if "run.sh" in command(pid):
            return True
        pid, seen = parent(pid), seen + 1
    return False


def restart(wait_s: int = 180) -> None:
    say(f"waiting {SETTLE_S} s for the API's own reload to settle, then restarting the app job")
    time.sleep(SETTLE_S)
    old = set(listeners())
    done = subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{LABEL}"],
                          capture_output=True, text=True)
    if done.returncode:
        raise Stop(f"launchctl kickstart failed: {done.stderr.strip()[:300]}")
    deadline = time.time() + wait_s
    while time.time() < deadline:
        time.sleep(3)
        try:
            with urllib.request.urlopen(f"{API}/health", timeout=5) as resp:
                resp.read()
        except (urllib.error.URLError, OSError):
            continue
        held = listeners()
        if not held or set(held) & old:
            continue                                   # the earlier start is still going down
        strays = [p for p in held if not under_run_sh(p)]
        if not strays:
            say(f"the API is up on this start's own processes ({', '.join(map(str, held))})")
            return
        if strays:
            raise Stop("port 8000 is held by a process that is not this start's ("
                       + "; ".join(f"pid {p}, parent {parent(p)}: {command(p)[:80]}" for p in strays)
                       + "). The app is serving from it. Stop that pid, let the login job start "
                       "again, then rewarm and compare by hand")
    raise Stop(f"the API did not come back within {wait_s} s of the restart: see {LOGS / 'app.log'}")


# --- the log line ----------------------------------------------------------------------

def log_line(when: str, plan_: dict, prs: str, moves: list, equal: int, total: int,
             seed_rows: int | None, go: str, book_name: str) -> str:
    if moves:
        shown = ", ".join(f"{n} {a:.2f} to {b:.2f}" if isinstance(a, float) and isinstance(b, float)
                          else f"{n} {a} to {b}" for n, a, b in moves[:8])
        what = f"{len(moves)} of {total} moved ({shown}{', ...' if len(moves) > 8 else ''})"
    else:
        what = f"0 of {total} moved"
    seeds = "none" if seed_rows is None else f"{seed_rows} rows loaded"
    words = go.replace("|", "/").replace("\n", " ").strip()
    return (f"| {when} | `{plan_['from'][:8]}` to `{plan_['sha'][:8]}` | {prs} | {what} | "
            f"{equal} of {total} | {seeds} | {book_name} | \"{words}\" |")


HEADER = """# Live updates

One line for each time the live checkout moved, appended by `tools/live_update.py`. Times are UTC.
"Live = clean tree" counts companies whose value on the running API equals, to the cent, the
value a clean worktree at the same commit gives on a copy of the live book.

| When | Commits | Pull requests | Values (before to after) | Live = clean tree | Seeds | Book | The owner's words |
|---|---|---|---|---|---|---|---|
"""


def append_log(path: pathlib.Path, line: str) -> None:
    if not path.exists():
        path.write_text(HEADER)
    with path.open("a") as handle:
        handle.write(line + "\n")


# --- the two commands ------------------------------------------------------------------

def check(args) -> int:
    live = live_checkout()
    p = plan(TREE, live, args.sha)
    problems = p["problems"] + machine(TREE)
    if git(TREE, "rev-parse", "HEAD") != p["sha"]:
        problems.append(f"this tree is at {git(TREE, 'rev-parse', '--short=8', 'HEAD')}, not "
                        f"{p['sha'][:8]}: check it out at the commit going live")
    running = heavy()
    if running:
        say("note: running now, and the update will wait for the slot: " + "; ".join(running)[:300])
    say(f"live checkout {live} at {p['from'][:8]}; the update is to {p['sha'][:8]} "
        f"({len(p['files'])} files; remote main {p['remote_main'][:8]})")
    say(f"book {book().name}; {watch_note()}")
    for note in p["notes"]:
        say(f"note: {note}")
    if p["local"]:
        say(f"{len(p['local'])} edited or untracked paths in the live checkout are kept as they are")
    if p["seeds"] and git(TREE, "rev-parse", "HEAD") == p["sha"]:
        work = out_dir(p["sha"])
        rows = seeds_on_copy(TREE, work)
        path = work / "seeds_reviewed.json"
        path.write_text(json.dumps(rows, indent=1))
        say(f"the update changes {len(p['seeds'])} seed file(s); on a copy of the live book the load "
            f"writes {len(rows)} row(s): read {path}, then pass it to run as --seeds")
    elif not p["seeds"]:
        say("no file under data/assumptions/ changes: no seed load")
    for problem in problems:
        say(f"STOP: {problem}")
    say("ready" if not problems else f"not ready: {len(problems)} reason(s) above")
    return 1 if problems else 0


def out_dir(sha: str) -> pathlib.Path:
    path = APP / "streams" / "s0" / "live_updates" / f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S}_{sha[:8]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def run(args) -> int:
    if not args.go.strip():
        raise Stop("--go carries the owner's own words; without them nothing goes live")
    if not os.environ.get("ER_LIVE_UPDATE_LOCKED"):
        # Again from the top, inside the suite slot and the watch's lock.
        lock = LOGS / "watch.lock"
        env = dict(os.environ, ER_LIVE_UPDATE_LOCKED="1")
        cmd = [str(HERE / "tools" / "slot"), "lockf", "-k", "-t", str(args.watch_wait), str(lock),
               sys.executable, str(pathlib.Path(__file__).resolve()), *sys.argv[1:]]
        say("taking the suite slot and the watch's lock")
        return subprocess.run(cmd, env=env).returncode
    live = live_checkout()
    p = plan(TREE, live, args.sha)
    if git(TREE, "rev-parse", "HEAD") != p["sha"]:
        raise Stop(f"this tree is at {git(TREE, 'rev-parse', '--short=8', 'HEAD')}, not {p['sha'][:8]}: "
                   "check it out at the commit going live, so it is the clean tree")
    problems = p["problems"] + machine(TREE, in_slot=True)
    if p["from"] == p["sha"]:
        problems.append("the live checkout is already at this commit")
    if p["seeds"] and not args.seeds:
        problems.append("the update changes seed files: run check, read the rows, pass --seeds")
    if problems:
        raise Stop("; ".join(problems))
    work = out_dir(p["sha"])
    book_before = book()
    names = tickers(book_before)
    say(f"{p['from'][:8]} to {p['sha'][:8]}, {len(p['files'])} files, {len(names)} companies, book "
        f"{book_before.name}; working files in {work}")
    before, failed = live_values(names, bypass=False)
    if failed:
        raise Stop(f"{len(failed)} live values could not be read before the update: {failed[:3]}")
    (work / "before.json").write_text(json.dumps(before, indent=1))
    reviewed = None
    if p["seeds"]:
        reviewed = json.loads(pathlib.Path(args.seeds).read_text())
        rows = seeds_on_copy(TREE, work)
        if rows != reviewed:
            (work / "seeds_now.json").write_text(json.dumps(rows, indent=1))
            raise Stop(f"on a copy of the live book the seed load now writes {len(rows)} row(s), not the "
                       f"{len(reviewed)} reviewed: compare {work / 'seeds_now.json'} with {args.seeds}. "
                       "Nothing was changed")
    prints = {path: fingerprint(live / path) for path in p["local"]}
    git(live, "merge", "--ff-only", p["sha"], quiet_locks=False)
    if git(live, "rev-parse", "HEAD") != p["sha"]:
        raise Stop("the fast-forward did not land on the commit: look at the live checkout before anything else")
    say(f"the live checkout is at {p['sha'][:8]}")
    changed_local = [path for path, was in prints.items() if fingerprint(live / path) != was]
    if changed_local:
        raise Stop("the fast-forward changed files that were edited locally: " + ", ".join(changed_local)
                   + ". The live checkout is at the new commit; the app has not been restarted")
    if p["seeds"]:
        rows_before = assumption_rows(book_before)
        in_tree(TREE, SEED, book_before, work / "seed_live.json")
        applied = row_changes(rows_before, assumption_rows(book_before))
        (work / "seeds_applied.json").write_text(json.dumps(applied, indent=1))
        if applied != reviewed:
            raise Stop(f"the seed load wrote {len(applied)} row(s) to the live book, not the "
                       f"{len(reviewed)} reviewed: see {work / 'seeds_applied.json'}. The live checkout is "
                       "at the new commit; the app has not been restarted")
        say(f"{len(applied)} seed row(s) loaded onto the live book, as reviewed")
    restart()
    started = time.time()
    after, failed = live_values(names, bypass=True)
    (work / "after.json").write_text(json.dumps(after, indent=1))
    say(f"recomputed {len(after)} of {len(names)} values on the running API in {time.time() - started:.0f} s"
        + (f"; failed: {failed[:5]}" if failed else ""))
    clone = copy_book(work / "clean.db")
    in_tree(TREE, CLEAN, clone, work / "clean.json")
    clean = json.loads((work / "clean.json").read_text())
    differ = moved(after, clean)
    equal = len(names) - len(differ)
    moves = moved(before, after)
    swapped = book() != book_before
    line = log_line(now(), p, args.prs, moves, equal, len(names),
                    len(reviewed) if reviewed is not None else None, args.go,
                    book_before.name + (" (swapped during the update)" if swapped else ""))
    append_log(pathlib.Path(args.log), line)
    clone.unlink(missing_ok=True)
    say(f"values: {len(moves)} of {len(names)} moved; live equals the clean tree for {equal} of {len(names)}")
    for name, a, b in differ:
        say(f"  differs from the clean tree: {name} live {a} clean {b}")
    if swapped:
        say("the book was swapped during the update: compare again on the new book")
    say(f"logged in {args.log}")
    return 0 if not differ and not failed and not swapped else 3


def fingerprint(path: pathlib.Path) -> str:
    if path.is_dir():
        return "dir"
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return "missing"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    checking, running = sub.add_parser("check"), sub.add_parser("run")
    for one in (checking, running):
        one.add_argument("sha")
        one.add_argument("--prs", default="")
        one.add_argument("--tree", help="a clean worktree at <sha>, where this script's own "
                                        "checkout is not at that commit")
    running.add_argument("--go", required=True, help="the owner's own words")
    running.add_argument("--seeds", help="the seed rows `check` wrote, once read")
    running.add_argument("--watch-wait", type=int, default=900,
                         help="seconds to wait for a watch pass or a book swap to end")
    running.add_argument("--log", default=str(
        (live_checkout_or_none().parent / "AUDIT-2026-12-18" / "LIVE_UPDATES.md")))
    args = parser.parse_args(argv)
    if args.tree:
        global TREE
        TREE = pathlib.Path(args.tree).resolve()
    try:
        return check(args) if args.command == "check" else run(args)
    except Stop as stop:
        say(f"STOPPED: {stop}")
        return 2


def live_checkout_or_none() -> pathlib.Path:
    try:
        return live_checkout()
    except Stop:
        return TREE


if __name__ == "__main__":
    sys.exit(main())
