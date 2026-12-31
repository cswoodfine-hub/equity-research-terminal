"""A notification when the watch writes to the model, holds something, or drops something.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md: there was no channel of
any kind, so an automatic write and a watch that had died both went unseen. Only the
watch's own process calls this, and only where ``ER_TOOL_NOTIFY`` is not 0. On the Mac it
uses the system's own ``osascript``; anything that fails is ignored.

The phone is a second channel, off until ``deploy/watch_alarm.py --phone-on`` makes a topic
(ntfy.sh). A message reaches it only where the caller gives ``phone``, a wording of its own
that holds nothing but what is public: a ticker and the kind of event, never a figure of
the book's. That a watch has gone silent is told by ``deploy/watch_alarm.py``, which is a
job of its own because a dead watch can tell nobody.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import urllib.request

TOPIC_FILE = (pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens"
              / "alert_topic")
NTFY = "https://ntfy.sh/"


def allowed() -> bool:
    return os.getenv("ER_TOOL_NOTIFY", "1") != "0"


def on() -> bool:
    return allowed() and os.path.exists("/usr/bin/osascript")


def send(title: str, text: str, phone: str | None = None) -> bool:
    """To the Mac, and to the phone where ``phone`` gives its wording and a topic is set."""
    if phone:
        to_phone(title, phone)
    if not on():
        return False
    safe = lambda s: s.replace("\\", "").replace('"', "'")[:240]   # noqa: E731
    try:
        subprocess.run(["/usr/bin/osascript", "-e",
                        f'display notification "{safe(text)}" with title "{safe(title)}"'],
                       timeout=10, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def topic() -> str | None:
    try:
        return TOPIC_FILE.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def to_phone(title: str, text: str) -> bool:
    name = topic() if allowed() else None
    if not name:
        return False
    req = urllib.request.Request(NTFY, method="POST", data=json.dumps(
        {"topic": name, "title": title, "message": text[:500]}).encode())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except (OSError, ValueError):
        return False
