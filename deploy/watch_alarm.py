#!/usr/bin/python3
"""Tell a person when the terminal's watch has gone silent.

The watch reads company releases and filings every few minutes and says nothing when it
dies: it was silent for most of 16 to 21 December 2026 and nobody was told, because the
only alerts came from the watch itself. So a launchd job of its own runs this every ten
minutes. It reads the time the watch last showed it was alive (``watch_heartbeat``, a file
beside the watch's log that ``backend/watch_files.py`` touches) and sends a notification
once that is more than SILENT_MINUTES old, again every AGAIN_HOURS while it lasts, and one
more when the watch is back.

    watch_alarm.py                 look once (what launchd runs)
    watch_alarm.py --phone-on      make a phone topic and print how to subscribe
    watch_alarm.py --phone-off     stop sending to the phone
    watch_alarm.py --test          send one test notification to every channel that is on

What it cannot do: raise an alarm while this Mac is asleep or off, since nothing runs then.
A Mac that has just woken is given one more look before it says anything, because the watch
wakes with it. ``ER_TOOL_WATCH_MINUTES=0`` turns the watch off on purpose; remove this job
with it (``bash deploy/install_trigger.sh remove``).

The phone channel is off until ``--phone-on``. It goes through ntfy.sh, a free push service
with no account: a topic's name is its password, so it is made at random, kept outside the
repository and never logged. Only what is already public goes to it (a company's ticker and
the kind of event), never an odds figure or a value.

Standard library only: launchd runs it on the system Python, from a copy outside iCloud.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import secrets
import subprocess
import sys
import urllib.error
import urllib.request

LOG_DIR = pathlib.Path.home() / "Library" / "Logs" / "NovatalisLens"
APP_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens"
HEARTBEAT = "watch_heartbeat"          # watch_files.HEARTBEAT, touched by the watch
STATE = "watch_alarm.json"
TOPIC_FILE = "alert_topic"             # notify.TOPIC_FILE reads the same file
SILENT_MINUTES = 30
AGAIN_HOURS = 6
# A look this long after the one before means the Mac slept in between.
SLEPT_MINUTES = 20
NTFY = "https://ntfy.sh/"


def topic(app_dir: pathlib.Path = APP_DIR) -> str | None:
    try:
        return (app_dir / TOPIC_FILE).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def notify_mac(title: str, text: str) -> bool:
    if not os.path.exists("/usr/bin/osascript"):
        return False
    safe = lambda s: s.replace("\\", "").replace('"', "'")[:240]   # noqa: E731
    try:
        got = subprocess.run(["/usr/bin/osascript", "-e",
                              f'display notification "{safe(text)}" with title "{safe(title)}"'],
                             timeout=10, capture_output=True)
        return got.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def notify_phone(title: str, text: str, name: str | None) -> bool:
    if not name:
        return False
    req = urllib.request.Request(
        NTFY, method="POST",
        data=json.dumps({"topic": name, "title": title, "message": text}).encode())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _read(path: pathlib.Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def _when(text) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(text))
    except ValueError:
        return None


def decide(beat: dt.datetime | None, state: dict, now: dt.datetime) -> tuple:
    """(what to say or None, the state to keep). ``beat`` is when the watch was last alive.

    Nothing is said where no heartbeat was ever written: a watch on code before this one
    writes none, and it is not known to be silent."""
    last_look = _when(state.get("looked_at"))
    kept = {**state, "looked_at": now.isoformat()}
    if beat is None:
        return None, kept
    minutes = (now - beat).total_seconds() / 60
    told = _when(state.get("told_at"))
    if minutes <= SILENT_MINUTES:
        kept.pop("told_at", None)
        return (("The watch is running again", "It is reading releases and filings.")
                if told else None), kept
    slept = last_look is None or (now - last_look).total_seconds() / 60 > SLEPT_MINUTES
    if slept or (told and (now - told).total_seconds() < AGAIN_HOURS * 3600):
        return None, kept
    kept["told_at"] = now.isoformat()
    return ("The watch has gone silent",
            f"It last ran at {beat.astimezone():%H:%M on %d %b}. No release or filing has been "
            "read since. Open the terminal app to start it again."), kept


def look(log_dir: pathlib.Path = LOG_DIR, app_dir: pathlib.Path = APP_DIR,
         now: dt.datetime | None = None, mac=notify_mac, phone=notify_phone, out=print) -> int:
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        beat = dt.datetime.fromtimestamp((log_dir / HEARTBEAT).stat().st_mtime, dt.timezone.utc)
    except OSError:
        beat = None
    say, state = decide(beat, _read(log_dir / STATE), now)
    if say:
        reached = [n for n, sent in (("the Mac", mac(*say)),
                                     ("the phone", phone(*say, topic(app_dir)))) if sent]
        out(f"{now:%Y-%m-%d %H:%M:%S} UTC alarm: {say[0]}. {say[1]} "
            f"[told {' and '.join(reached) or 'nobody: no channel took it'}]")
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / STATE).write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
    return 0


def main(argv: list, app_dir: pathlib.Path = APP_DIR, out=print) -> int:
    if not argv:
        return look()
    if argv == ["--phone-on"]:
        name = topic(app_dir) or f"novatalis-{secrets.token_urlsafe(18)}"
        app_dir.mkdir(parents=True, exist_ok=True)
        path = app_dir / TOPIC_FILE
        path.write_text(name + "\n", encoding="utf-8")
        path.chmod(0o600)
        out("Phone alerts are on. In the free ntfy app (iPhone or Android), subscribe to:")
        out(f"  {name}")
        out("Keep that name to yourself: anyone who has it can read the alerts.")
        return 0
    if argv == ["--phone-off"]:
        try:
            (app_dir / TOPIC_FILE).unlink()
        except FileNotFoundError:
            pass
        out("Phone alerts are off.")
        return 0
    if argv == ["--test"]:
        text = "This is a test. Alerts from the terminal will look like this."
        out(f"Mac: {'sent' if notify_mac('Novatalis Lens', text) else 'not sent'}")
        name = topic(app_dir)
        out("Phone: " + (("sent" if notify_phone("Novatalis Lens", text, name) else "not sent")
                         if name else "off (--phone-on turns it on)"))
        return 0
    out("usage: watch_alarm.py [--phone-on | --phone-off | --test]")
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
