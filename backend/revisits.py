"""Every revisit of a company's inputs, with the gap between value and price when it began (R5).

The model audit of 2026-12-18 found the book's research agenda set by the gap to the price
(LEAD-02): a company was read again when its value looked wrong against the share price, and
every Praxis revision after the 2026-12-05 size-gap review moved the value towards the price
(W5-17). Each change cited a source, so no single change was wrong; the pattern was in which
companies were read again, and nothing recorded that.

This records it. A revisit is opened before anything is changed: who, the trigger from a
closed list, what it covers, and the company's value and price as the book last recorded
them (``model_calls``, its newest call), read by this module and never typed by the writer,
so the gap is the one the book showed when the revisit began. It is closed once, with the
company's value a share before and after the change as the writer measured them on one book,
or as unchanged where nothing moved. A revisit that changes nothing is a revisit: a book that
is looked at only where it sits below the price, and changed only upwards, is what this is
here to show.

``check`` is the direction-blindness check, a measurement run when there is something to
measure: whether revisits are opened where the book sits below the price more often than the
book itself sits there, and whether the changes they make move the value towards the price
more often than away. Split by trigger, the random audits (random_audit.py) are the control.
No rule, list or page acts on the gap; it is recorded so the check can be run.

The log lives in ``ledger/revisits/``, one file a revisit, beside ``data/`` and not in it,
for the thesis log's reason: a revisit changes nothing the book computes, and a file under
``data/`` moves the response cache's stamp and every value's inputs fingerprint. One file
each, not one appended log, so two changes made in parallel never touch the same file, and
nor does the live checkout's own entry when it is fast-forwarded.

    python backend/revisits.py open TICKER --trigger T [--ref R] [--scope S] [--by NAME] [--note N] [--db BOOK]
    python backend/revisits.py close ID (--before X --after Y | --unchanged) [--ref PR] [--note N]
    python backend/revisits.py list [--open]
    python backend/revisits.py check [--db BOOK]

It imports nothing from the valuation: the value it records is the one the book recorded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sqlite3
import sys
import uuid
from pathlib import Path

import random_audit

BACKEND_DIR = Path(__file__).resolve().parent
LEDGER = BACKEND_DIR.parent / "ledger" / "revisits"

# Why the company was looked at again. Closed, so revisits group and count; the writer's own
# words go in the note.
TRIGGERS = {
    "random_audit": "drawn in the month's random audit (data/random_audits.csv)",
    "audit_finding": "a finding of a model audit names the company or its inputs",
    "event": "a filing, readout, label, regulatory decision, deal or news item",
    "source_restatement": "a source the inputs cite restated its figure",
    "scheduled": "a review on a calendar, such as a quarter's register renewal",
    "model_change": "a change to the engine or a convention reaches the company's inputs",
    "price_gap": ("the value looked wrong against the price: recorded so it can be counted, "
                  "never a reason anything acts on"),
    "other": "the note says why",
}
DIRECTIONS = ("up", "down", "none")
MIN_READ = 10          # below this many revisits the check gives counts and no reading
Z = 1.959964           # the 95% interval


def ledger_dir(path=None) -> Path:
    return Path(path or os.getenv("ER_TOOL_REVISITS") or LEDGER)


def _now(now=None) -> str:
    return (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _book(db_path=None) -> Path:
    return Path(db_path or os.getenv("ER_TOOL_DB") or BACKEND_DIR / "er_tool.db")


def _read_only(db_path) -> sqlite3.Connection:
    """The book opened for reading only: a revisit is logged against the live book, and
    logging one must never write to it."""
    path = _book(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"no book at {path}")
    conn = None
    try:
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1")
    except sqlite3.OperationalError:
        if conn is not None:
            conn.close()
        # A frozen copy (chmod a-w, no -shm beside it) cannot be opened read-only in WAL
        # mode. Nobody can write such a file, so reading it as immutable is exact.
        if os.access(path, os.W_OK):
            raise
        conn = sqlite3.connect(f"{path.as_uri()}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _gap(value, price):
    if value is None or not price or price <= 0:
        return None
    return value / price - 1.0


def latest_call(conn, ticker: str) -> dict | None:
    """The company's newest recorded call: the day, its value a share and the close it was
    made against, with the gap between them. None where the book has recorded no call."""
    row = conn.execute(
        """SELECT as_of, fair_value, price, price_date FROM model_calls
            WHERE ticker = ? ORDER BY as_of DESC LIMIT 1""", (ticker,)).fetchone()
    if row is None:
        return None
    return {"as_of": row["as_of"], "fair_value": row["fair_value"], "price": row["price"],
            "price_date": row["price_date"], "gap": _gap(row["fair_value"], row["price"])}


def open_revisit(ticker: str, trigger: str, *, ref: str | None = None,
                 scope: str | None = None, by: str | None = None, note: str | None = None,
                 db_path=None, ledger=None, universe_path=None, now=None) -> dict:
    """Open a revisit and write it. Refused for a trigger outside ``TRIGGERS`` or a ticker
    outside the universe; the value and price are the book's, read here."""
    ticker = (ticker or "").strip().upper()
    if ticker not in random_audit.universe(universe_path):
        raise ValueError(f"{ticker or 'no ticker'} is not in data/companies_seed.csv")
    trigger = (trigger or "").strip().lower()
    if trigger not in TRIGGERS:
        raise ValueError(f"'{trigger}' is not a trigger: one of {', '.join(TRIGGERS)}")
    conn = _read_only(db_path)
    try:
        call = latest_call(conn, ticker)
    finally:
        conn.close()
    opened = _now(now)
    entry = {"id": uuid.uuid4().hex[:8], "ticker": ticker, "opened_at": opened,
             "by": by or os.getenv("ER_TOOL_ANALYST") or None, "trigger": trigger,
             "trigger_ref": ref, "scope": scope, "note": note,
             "book": call or {"as_of": None, "fair_value": None, "price": None,
                              "price_date": None, "gap": None},
             "closed_at": None, "before": None, "after": None, "direction": None,
             "change_pct": None, "change_ref": None, "close_note": None}
    folder = ledger_dir(ledger)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{opened[:10]}-{ticker}-{entry['id']}.json"
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(entry, handle, indent=1)
        handle.write("\n")
    entry["path"] = str(path)
    return entry


def _find(revisit_id: str, ledger=None) -> Path:
    found = sorted(ledger_dir(ledger).glob(f"*-{revisit_id}.json"))
    if len(found) != 1:
        raise ValueError(f"no single revisit {revisit_id} in {ledger_dir(ledger)}")
    return found[0]


def close_revisit(revisit_id: str, *, before: float | None = None, after: float | None = None,
                  unchanged: bool = False, ref: str | None = None, note: str | None = None,
                  ledger=None, now=None) -> dict:
    """Close a revisit once: the company's value a share before and after the change on one
    book, as the writer measured them, or unchanged. The opening fields are not touched."""
    path = _find(revisit_id, ledger)
    entry = json.loads(path.read_text(encoding="utf-8"))
    if entry.get("closed_at"):
        raise ValueError(f"revisit {revisit_id} was closed on {entry['closed_at']}")
    if unchanged:
        if before is not None or after is not None:
            raise ValueError("unchanged takes no values")
        direction, change = "none", 0.0
    else:
        if before is None or after is None:
            raise ValueError("close with the value before and after, or as unchanged")
        before, after = float(before), float(after)
        if not (math.isfinite(before) and math.isfinite(after)):
            raise ValueError("before and after must be numbers")
        direction = "up" if after > before else "down" if after < before else "none"
        change = (after / before - 1.0) if before else None
    entry.update({"closed_at": _now(now), "before": before, "after": after,
                  "direction": direction, "change_pct": change, "change_ref": ref,
                  "close_note": note})
    temp = path.with_suffix(".json.part")
    temp.write_text(json.dumps(entry, indent=1) + "\n", encoding="utf-8")
    os.replace(temp, path)
    return entry


def entries(ledger=None) -> list[dict]:
    """Every revisit on file, oldest first."""
    folder = ledger_dir(ledger)
    if not folder.exists():
        return []
    out = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]
    return sorted(out, key=lambda e: (e.get("opened_at") or "", e.get("id") or ""))


# --- the direction-blindness check ----------------------------------------------------------

def wilson(k: int, n: int) -> tuple | None:
    """The 95% Wilson interval of k in n."""
    if not n:
        return None
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def _book_below(conn, days) -> dict:
    """For each recorded day, the share of the companies valued that day whose value was
    below the close: the book's own base rate for where a revisit could have been opened."""
    out = {}
    for day in sorted({d for d in days if d}):
        rows = conn.execute(
            """SELECT fair_value, price FROM model_calls WHERE as_of = ?
                AND fair_value IS NOT NULL AND price > 0""", (day,)).fetchall()
        if rows:
            out[day] = sum(1 for r in rows if r["fair_value"] < r["price"]) / len(rows)
    return out


def _reading(k: int, n: int, against: float | None, more: str, fewer: str) -> dict:
    share = k / n if n else None
    interval = wilson(k, n)
    if n < MIN_READ or against is None or interval is None:
        word = f"too few to read ({n} of the {MIN_READ} a reading needs)"
    elif interval[0] > against:
        word = more
    elif interval[1] < against:
        word = fewer
    else:
        word = "no difference shown"
    return {"k": k, "n": n, "share": share, "interval": interval, "against": against,
            "reading": word}


def blindness(revisit_list: list[dict], book_below: dict) -> dict:
    """The check over a list of revisits, given the book's share below the price on each
    recorded day. Pure: ``check`` reads the two and calls this."""
    with_gap = [e for e in revisit_list if (e.get("book") or {}).get("gap") is not None]
    below = sum(1 for e in with_gap if e["book"]["gap"] < 0)
    days = [book_below[e["book"]["as_of"]] for e in with_gap if e["book"]["as_of"] in book_below]
    base = sum(days) / len(days) if days else None
    where = _reading(below, len(with_gap), base,
                     "revisits cluster where the book is below the price",
                     "revisits cluster where the book is above the price")
    moved = [e for e in with_gap if e.get("direction") in ("up", "down") and e["book"]["gap"]]
    towards = sum(1 for e in moved
                  if (e["direction"] == "up") == (e["book"]["gap"] < 0))
    which_way = _reading(towards, len(moved), 0.5,
                         "changes move the value towards the price",
                         "changes move the value away from the price")
    return {"revisits": len(revisit_list), "with_gap": len(with_gap),
            "open": sum(1 for e in revisit_list if not e.get("closed_at")),
            "unchanged": sum(1 for e in revisit_list if e.get("direction") == "none"),
            "where_opened": where, "which_way": which_way}


def check(db_path=None, ledger=None) -> dict:
    """The direction-blindness check over every revisit on file, whole and by trigger."""
    found = entries(ledger)
    conn = _read_only(db_path)
    try:
        book_below = _book_below(conn, [(e.get("book") or {}).get("as_of") for e in found])
    finally:
        conn.close()
    out = {"all": blindness(found, book_below), "by_trigger": {}}
    for trigger in TRIGGERS:
        some = [e for e in found if e.get("trigger") == trigger]
        if some:
            out["by_trigger"][trigger] = blindness(some, book_below)
    return out


def _pct(x) -> str:
    return "no figure" if x is None else f"{x:.0%}"


def _print_check(got: dict) -> None:
    for name, part in [("all revisits", got["all"])] + list(got["by_trigger"].items()):
        w, d = part["where_opened"], part["which_way"]
        print(f"{name}: {part['revisits']} revisits, {part['open']} open, "
              f"{part['unchanged']} unchanged")
        lo_hi = (f" ({_pct(w['interval'][0])} to {_pct(w['interval'][1])})"
                 if w["interval"] else "")
        print(f"  opened below the price: {w['k']} of {w['n']}, {_pct(w['share'])}{lo_hi}; "
              f"the book below it on those days {_pct(w['against'])}: {w['reading']}")
        lo_hi = (f" ({_pct(d['interval'][0])} to {_pct(d['interval'][1])})"
                 if d["interval"] else "")
        print(f"  moved towards the price: {d['k']} of {d['n']}, {_pct(d['share'])}{lo_hi}; "
              f"against one half: {d['reading']}")


def _main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="The revisit log (R5).")
    sub = parser.add_subparsers(dest="action", required=True)
    o = sub.add_parser("open", help="open a revisit before changing a company's inputs")
    o.add_argument("ticker")
    o.add_argument("--trigger", required=True, choices=tuple(TRIGGERS))
    o.add_argument("--ref", help="what set it off: a filing, a finding, a month, a link")
    o.add_argument("--scope", help="which inputs: an asset, a register, the whole company")
    o.add_argument("--by", help="who: the analyst or the session")
    o.add_argument("--note")
    o.add_argument("--db", help="the book to read the value and price from")
    c = sub.add_parser("close", help="close a revisit with the measured before and after")
    c.add_argument("id")
    c.add_argument("--before", type=float)
    c.add_argument("--after", type=float)
    c.add_argument("--unchanged", action="store_true")
    c.add_argument("--ref", help="the change: a PR, a commit, a batch")
    c.add_argument("--note")
    ls = sub.add_parser("list", help="the revisits on file")
    ls.add_argument("--open", action="store_true", help="only those not closed")
    k = sub.add_parser("check", help="the direction-blindness check")
    k.add_argument("--db", help="the book whose recorded calls give the base rate")
    args = parser.parse_args(argv)
    try:
        return _act(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"revisits.py {args.action}: {exc}", file=sys.stderr)
        return 2


def _act(args) -> int:
    if args.action == "open":
        e = open_revisit(args.ticker, args.trigger, ref=args.ref, scope=args.scope,
                         by=args.by, note=args.note, db_path=args.db)
        b = e["book"]
        print(f"revisit {e['id']} opened: {e['ticker']}, {e['trigger']}; the book's call of "
              f"{b['as_of'] or 'no day'} is on it ({e['path']})")
        return 0
    if args.action == "close":
        e = close_revisit(args.id, before=args.before, after=args.after,
                          unchanged=args.unchanged, ref=args.ref, note=args.note)
        print(f"revisit {e['id']} closed: {e['direction']}")
        return 0
    if args.action == "list":
        for e in entries():
            if args.open and e.get("closed_at"):
                continue
            print(f"{e['id']} {e['opened_at'][:10]} {e['ticker']:6s} {e['trigger']:18s} "
                  f"{e.get('direction') or 'open'}")
        return 0
    _print_check(check(args.db))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
