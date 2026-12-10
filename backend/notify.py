"""A notification on this Mac when the watch writes to the model, or stops looking.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md: there was no channel of
any kind, so an automatic write and a watch that had died both went unseen. Only the
watch's own process calls this, and only where ``ER_TOOL_NOTIFY`` is not 0. Uses the
system's own ``osascript``; anything that fails is ignored.
"""
from __future__ import annotations

import os
import subprocess


def on() -> bool:
    return os.getenv("ER_TOOL_NOTIFY", "1") != "0" and os.path.exists("/usr/bin/osascript")


def send(title: str, text: str) -> bool:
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
