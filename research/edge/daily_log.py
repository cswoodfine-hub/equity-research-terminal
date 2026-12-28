"""The daily run that keeps the plan's forward tests fed (steps 3 to 7).

Each forecaster has to be on its ledger before its readout or month end, so the logging
runs every day on this Mac, where the LSE store is. In order:

1. ``git fetch --no-write-fetch-head origin main``, so the scripts read the record the
   scheduled run committed this morning (``ledger_io.history``). It runs in the live
   checkout, where the watch's travel push once read ``FETCH_HEAD`` and a fetch between its
   two steps built the travel commit on main (26 December). The travel push no longer reads
   it, and this fetch no longer writes it; ``origin/main`` is still updated.
2. The registry model's shadow predictions (``research/pos_science/shadow.py``), which
   step 5's S3 reads.
3. Step 5's shadow odds, step 4's overlay factors and step 3's legs, each appending a row
   only where a gate's figures changed.
4. Step 6's lenses and the P1 portfolio, in the last seven days of a month only (the
   window step 7 reads them in), and only on a book whose closes are current.
5. Step 7's month, once its return has ended.

A step that fails is logged and the rest still run. Nothing is committed and nothing in
the book changes. One summary line a run goes to
~/Library/Logs/NovatalisLens/research.log, and the whole summary is printed.

    backend/.venv/bin/python research/edge/daily_log.py
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
import pathlib
import sqlite3
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PY = str(ROOT / "backend" / ".venv" / "bin" / "python")
LOG = pathlib.Path.home() / "Library" / "Logs" / "NovatalisLens" / "research.log"
BOOK = ROOT / "backend" / "er_tool.db"
STALE_DAYS = 4          # a book whose newest close is older than this is not current
LENS_WINDOW = 7         # value_call.STALE_DAYS: lens rows count this close to month end
TIMEOUT = 45 * 60

STEPS = [
    ("registry shadow", ["research/pos_science/shadow.py"], "pos_science"),
    ("step 5 shadow odds", ["research/edge/shadow_step5.py"], None),
    ("step 4 overlays", ["-c", "import sys; sys.path.insert(0, 'research/edge'); "
                         "import overlays, json; print(json.dumps({'written': "
                         "overlays.log_pending()}))"], None),
    ("step 3 legs", ["research/edge/legs.py"], None),
    ("step 10 forecast set", ["research/edge/forecast_set.py"], None),
    ("step 10 market odds", ["research/lse_readouts/pending_odds.py"], None),
    ("step 6 lenses", ["research/edge/lenses.py"], "lenses"),
    ("P1 portfolio", ["research/edge/portfolio.py"], "lenses"),
    ("step 7 value call", ["research/edge/value_call.py"], None),
]


def book_close_day() -> str | None:
    try:
        conn = sqlite3.connect(f"file:{BOOK}?mode=ro", uri=True)
        try:
            return conn.execute("SELECT MAX(substr(as_of, 1, 10)) FROM prices "
                                "WHERE interval = '1d'").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def in_lens_window(today: dt.date) -> bool:
    last = calendar.monthrange(today.year, today.month)[1]
    return today.day > last - LENS_WINDOW


def _tail(text: str) -> str:
    """The script's printed summary, cut to a line."""
    text = (text or "").strip()
    try:
        got = json.loads(text[text.index("{"):]) if "{" in text else None
    except ValueError:
        got = None
    if isinstance(got, dict):
        keep = {k: v for k, v in got.items()
                if k in ("written", "gates", "s0", "s1", "s2", "s3", "valued", "refused",
                         "months_logged", "waiting_on_closes", "next_month")}
        return json.dumps(keep or {k: got[k] for k in list(got)[:4]}, default=str)
    return text.splitlines()[-1][:300] if text else ""


def run(today: dt.date | None = None, runner=subprocess.run) -> dict:
    today = today or dt.date.today()
    out = {"day": today.isoformat(), "steps": []}
    try:
        got = runner(["git", "fetch", "--quiet", "--no-write-fetch-head", "origin", "main"],
                     cwd=ROOT,
                     capture_output=True, text=True, timeout=300)
        out["fetch"] = "ok" if got.returncode == 0 else (got.stderr or "failed").strip()[:200]
    except (OSError, subprocess.SubprocessError) as exc:
        out["fetch"] = f"failed: {exc}"
    close_day = book_close_day()
    current = bool(close_day and (today - dt.date.fromisoformat(close_day)).days
                   <= STALE_DAYS)
    out["book_closes_to"] = close_day
    out["book_current"] = current
    for name, args, gate in STEPS:
        if gate == "lenses" and not in_lens_window(today):
            out["steps"].append({"step": name, "skipped": "outside the month-end window"})
            continue
        if gate == "lenses" and not current:
            out["steps"].append({"step": name, "skipped":
                                 f"the book's closes stop at {close_day}"})
            continue
        cwd = ROOT / "research" / "pos_science" if gate == "pos_science" else ROOT
        cmd = [PY] + ([str(ROOT / args[0])] if args[0].endswith(".py") else args)
        start = time.time()
        try:
            got = runner(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
            row = {"step": name, "ok": got.returncode == 0,
                   "seconds": round(time.time() - start)}
            row["said" if got.returncode == 0 else "error"] = (
                _tail(got.stdout) if got.returncode == 0
                else (got.stderr or got.stdout or "").strip().splitlines()[-1:])
        except (OSError, subprocess.SubprocessError) as exc:
            row = {"step": name, "ok": False, "error": str(exc)[:300]}
        out["steps"].append(row)
    failed = [s["step"] for s in out["steps"] if s.get("ok") is False]
    out["failed"] = failed
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as fh:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        ran = sum(1 for s in out["steps"] if s.get("ok"))
        fh.write(f"{stamp} research: {ran} ran, {len(failed)} failed"
                 f"{' (' + ', '.join(failed) + ')' if failed else ''}; book closes to "
                 f"{close_day}{'' if current else ' (not current)'}\n")
    return out


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=1, default=str))
    sys.exit(1 if res["failed"] else 0)
