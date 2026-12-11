"""Write a pass of the timing reader to the register and the book, by the write procedure.

docs/plans/2026-12-09-nothing-unaccounted.md, "The write procedure": every date written
carries a quoted, dated source and an independent second read (readout_timing.py checks
both before a row reaches the report), then a dry run, then the write.

    python tools/readout_timing_apply.py dry REPORT.json DRY.json      # step 7
    python tools/readout_timing_apply.py write REPORT.json DRY.json    # steps 1, 8, 9

``REPORT.json`` is what ``readout_timing.py dryrun`` wrote. ``dry`` copies the book,
applies a copy of the register with the new rows to it, and values each company whose
dates move, before and after, in a fresh process each (fair_value.company). A move of 5%
a share or more, a value that turns negative or one that does not build holds that
company's rows. ``write`` backs the live book up beside it, appends the rows that passed
to ``data/readout_timing.csv``, applies the register to the live book, reads every date
back, and values each company again: its move must equal the dry run's to the cent, or
the book is restored from the backup and the batch stops.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile

BACKEND = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import readout_timing  # noqa: E402

MAX_MOVE = 0.05
WORKERS = 4
BOOK_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "book"


def value_per_share(db_path: pathlib.Path, ticker: str):
    code = ("import os,sys,json; os.environ['ER_TOOL_DB']=sys.argv[1]; import db, pathlib; "
            "db.DB_PATH=pathlib.Path(sys.argv[1]); import fair_value; "
            "o=fair_value.company(sys.argv[1], sys.argv[2]) or {}; "
            "print(json.dumps(o.get('equity_per_share')))")
    out = subprocess.run([sys.executable, "-c", code, str(db_path), ticker], cwd=str(BACKEND),
                         capture_output=True, text=True, timeout=1800,
                         env={**os.environ, "ER_TOOL_DB": str(db_path)})
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


def _values(db_path: pathlib.Path, tickers: list) -> dict:
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        return dict(zip(tickers, pool.map(lambda t: value_per_share(db_path, t), tickers)))


def _copy(src: pathlib.Path, dest: pathlib.Path) -> pathlib.Path:
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dest))
    a.backup(b)
    b.close()
    a.close()
    return dest


def rows_of(report: dict) -> list:
    out = []
    for c in report["companies"].values():
        out += c["rows"] + c.get("checked", [])
    return out


def _dates(conn) -> dict:
    return {r["id"]: (r["guided_date"], r["guided_confidence"], r["timing_checked_on"],
                      r["result_due_by"])
            for r in conn.execute("SELECT id, guided_date, guided_confidence,"
                                  " timing_checked_on, result_due_by FROM catalysts")}


def _apply(book: pathlib.Path, root: pathlib.Path, today: dt.date) -> dict:
    db.init(book)
    conn = db.get_connection(book)
    try:
        before = _dates(conn)
        got = readout_timing.apply_register(conn, root, today)
        conn.commit()
        after = _dates(conn)
        moved = {cid: {"from": before.get(cid), "to": v} for cid, v in after.items()
                 if before.get(cid) != v}
        tick = {r["id"]: r["ticker"] for r in conn.execute(
            "SELECT c.id, co.ticker FROM catalysts c JOIN companies co ON co.id = c.company_id")}
    finally:
        conn.close()
    got["ncts"] = sorted(got["ncts"])
    return {"applied": got, "moved": moved, "tickers": sorted({tick[c] for c in moved})}


def dry(report: dict, today: dt.date) -> dict:
    work = pathlib.Path(tempfile.mkdtemp())
    book = _copy(db.version()[0], work / "book.db")
    root = work / "data"
    root.mkdir()
    shutil.copy(readout_timing.ROOT / readout_timing.REGISTER, root / readout_timing.REGISTER)
    shutil.copy(readout_timing.ROOT / readout_timing.CONGRESSES, root / readout_timing.CONGRESSES)
    # The values before, on the book as it stands with migration 132 applied.
    db.init(book)
    added = sum(readout_timing.append(r, root) for r in rows_of(report))
    probe = _copy(book, work / "probe.db")
    moved = _apply(probe, root, today)
    tickers = moved["tickers"]
    before = _values(book, tickers)
    _apply(book, root, today)
    after = _values(book, tickers)
    held = {}
    for t in tickers:
        b, a = before.get(t), after.get(t)
        if b is None or a is None:
            held[t] = "the company's value did not build before or after"
        elif a < 0:
            held[t] = "the value turns negative"
        elif b and abs(a - b) / abs(b) >= MAX_MOVE:
            held[t] = f"moves the value {100 * (a - b) / b:+.1f}% a share"
    return {"made": dt.datetime.now().isoformat(timespec="seconds"), "rows_added": added,
            "catalysts_moved": len(moved["moved"]), "moved": moved["moved"],
            "tickers": tickers, "before": before, "after": after, "held": held}


def write(report: dict, dry_run: dict, today: dt.date) -> dict:
    live = (BOOK_DIR / "current.db").resolve()
    (BOOK_DIR / "backups").mkdir(exist_ok=True)
    backup = _copy(live, BOOK_DIR / "backups" /
                   f"pre-readout-timing-{dt.datetime.now():%Y%m%dT%H%M%S}.db")
    held = set(dry_run["held"])
    rows = [r for r in rows_of(report) if r["ticker"] not in held]
    tickers = [t for t in dry_run["tickers"] if t not in held]
    before = _values(live, tickers)
    added = sum(readout_timing.append(r) for r in rows)
    got = _apply(live, readout_timing.ROOT, today)
    # Read every date back from the live book.
    conn = db.get_connection(live)
    try:
        now = _dates(conn)
    finally:
        conn.close()
    unread = [cid for cid, m in got["moved"].items() if now.get(cid) != m["to"]]
    after = _values(live, tickers)
    mismatch = {}
    for t in tickers:
        b, a = before.get(t), after.get(t)
        db_, da = dry_run["before"].get(t), dry_run["after"].get(t)
        if None in (b, a, db_, da) or abs((a - b) - (da - db_)) > 0.005:
            mismatch[t] = {"live": [b, a], "dry": [db_, da]}
    out = {"backup": str(backup), "rows_added": added, "catalysts_moved": len(got["moved"]),
           "unread": unread, "mismatch": mismatch, "before": before, "after": after,
           "held": dry_run["held"]}
    if unread or mismatch:
        _copy(backup, live)
        out["restored"] = True
    return out


if __name__ == "__main__":
    import env  # noqa: F401
    cmd, report_path, dry_path = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
    report = json.loads(report_path.read_text())
    today = dt.date.fromisoformat(report.get("read_on") or dt.date.today().isoformat())
    if cmd == "dry":
        got = dry(report, today)
        dry_path.write_text(json.dumps(got, indent=1, default=str))
    else:
        got = write(report, json.loads(dry_path.read_text()), today)
        dry_path.with_name(dry_path.stem + "_written.json").write_text(
            json.dumps(got, indent=1, default=str))
    print(json.dumps({k: v for k, v in got.items() if k not in ("moved", "before", "after")},
                     indent=1, default=str))
