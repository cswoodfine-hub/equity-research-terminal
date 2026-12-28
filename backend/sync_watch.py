"""The Mac's book follows the published one on state, not on a timetable.

The sync ran at 06:00 and 10:00 only. A book published at any other hour waited for the
next morning, and a Mac that was off at those hours skipped them: from 10 to 26 December
the Mac served a book behind the newest refresh for 39.5 of its 215 awake hours (18%),
under a green tile (accuracy swarm, FR-4).

From the watch loop, which runs every minute while the app is up:

* ``keep_head`` writes the live checkout's HEAD outside iCloud Drive
  (``live_head.json`` in the app's folder), where the sync can read it: the 06:00 and
  10:00 jobs run under launchd, which may not read inside iCloud, and the sync holds a
  book whose run's code the checkout lacks (``deploy/sync_book._held_for_code``).
* ``look`` starts ``deploy/sync_book.py --kind refresh --if-newer`` every half hour, in
  the background. It says nothing and records nothing where no newer book is published,
  takes one sync at a time, and waits for a suite or a live update that holds the suite
  slot.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens"
LIVE_HEAD = APP_DIR / "live_head.json"
SYNC = ROOT / "deploy" / "sync_book.py"
PYTHON = "/usr/bin/python3"     # the sync is the standard library only, as under launchd
LOOK_S = 1800


def head(root: pathlib.Path | None = None) -> str | None:
    """The checkout's HEAD commit, read from its git files: no git process is run in the
    app's checkout. None where it cannot be read."""
    root = root or ROOT
    try:
        dot = root / ".git"
        gitdir = (pathlib.Path(dot.read_text().split(":", 1)[1].strip()) if dot.is_file()
                  else dot)
        if not gitdir.is_absolute():
            gitdir = (root / gitdir).resolve()
        common = gitdir
        if (gitdir / "commondir").exists():
            common = (gitdir / (gitdir / "commondir").read_text().strip()).resolve()
        text = (gitdir / "HEAD").read_text().strip()
        if not text.startswith("ref:"):
            return text or None
        ref = text.split(":", 1)[1].strip()
        for base in (gitdir, common):
            if (base / ref).exists():
                return (base / ref).read_text().strip() or None
        for line in (common / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except (OSError, IndexError):
        return None
    return None


def keep_head(state: dict, root: pathlib.Path | None = None,
              path: pathlib.Path | None = None) -> str | None:
    """Write the live HEAD where the sync reads it, when it has changed. Returns it."""
    got = head(root)
    if got and got != state.get("live_head"):
        target = path or LIVE_HEAD
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({
                "head": got, "root": str(root or ROOT),
                "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
            state["live_head"] = got
        except OSError:
            return got
    return got


def look(state: dict, now: float, spawn=None, log_path: pathlib.Path | None = None) -> list:
    """Every LOOK_S, start the quiet sync in the background. The first look is LOOK_S
    after the watch starts. ``ER_TOOL_SYNC_LOOK=0`` turns it off. Lines for the log."""
    if os.getenv("ER_TOOL_SYNC_LOOK", "1") == "0" or not SYNC.exists():
        return []
    if "sync_look_at" not in state:
        state["sync_look_at"] = now
        return []
    if now - state["sync_look_at"] < LOOK_S:
        return []
    state["sync_look_at"] = now
    if log_path is None:
        import watch_files
        log_path = watch_files.LOG_DIR / "trigger.log"
    try:
        (spawn or _spawn)([PYTHON, str(SYNC), "--kind", "refresh", "--if-newer"],
                          pathlib.Path(log_path))
    except OSError as exc:
        return [f"sync look: {type(exc).__name__}: {exc}"[:200]]
    return []


def _spawn(argv: list, log_path: pathlib.Path) -> None:
    """Start it and do not wait: a download and a swap take minutes, and the watch must
    not stop looking at the news meanwhile. Its lines go to the trigger log, as the 06:00
    and 10:00 jobs' do."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as out:
        subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         cwd=str(ROOT), start_new_session=True)
