"""Where the watch keeps its log and the files beside it, in a module of its own.

Readers that keep a file beside the watch's log (conditional.py's validators, one_writer's
switch) once imported watch.py for the path, and watch imports the refresh: that put the
whole refresh, payer data included, behind every module that reads a press feed, which
tests/test_payer_access.py forbids for the valuation (2026-12-09).
"""
from __future__ import annotations

import os
import pathlib

LOG_DIR = pathlib.Path.home() / "Library" / "Logs" / "NovatalisLens"


def log_path() -> pathlib.Path | None:
    """Where each pass is appended, one JSON line a pass. ER_TOOL_WATCH_LOG names
    another file; set empty, nothing is written (the test suite)."""
    named = os.getenv("ER_TOOL_WATCH_LOG")
    if named is not None:
        return pathlib.Path(named) if named.strip() else None
    return LOG_DIR / "watch.ndjson"


def side_file(name: str) -> pathlib.Path | None:
    """The lock and the unread mark sit beside the log, so a suite that turns the log off
    turns them off too."""
    log = log_path()
    return log.with_name(name) if log is not None else None


# Touched while the watch is alive; deploy/watch_alarm.py, a job of its own, tells a
# person once it is half an hour old.
HEARTBEAT = "watch_heartbeat"


def beat() -> None:
    """Say the watch is alive: once a minute between passes, and at each source and each
    reader inside one, since a pass can run past ten minutes. A pass that hangs stops
    beating, which is the point. Never the reason a pass fails."""
    path = side_file(HEARTBEAT)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    except OSError:
        pass
