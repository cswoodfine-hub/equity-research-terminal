"""Plan step 7: the monthly value call (B3), and the step 6 lenses scored the same way.

Registered in research/edge/PREREGISTRATION.md ("The value call (B3)" and "Step 7") before
any month was computed. Each month end from 30 November 2026, every company's value gap
(value over price, less one) is set beside its next month's return less XBI's, and the
pairs are frozen in research/edge/value_call_ledger.ndjson once that next month end has
passed. Blind until the read: no correlation is computed before 31 October 2028, and the
12-month draw not before 1 December 2027. Nothing is written to the book.

    backend/.venv/bin/python research/edge/value_call.py            # log what has ended
    backend/.venv/bin/python research/edge/value_call.py status     # months and sizes only
    backend/.venv/bin/python research/edge/value_call.py read       # from 2028-10-31
    backend/.venv/bin/python research/edge/value_call.py draw12     # from 2027-12-01
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
import math
import pathlib
import random
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import benchmark_series  # noqa: E402
import call_log  # noqa: E402
import db  # noqa: E402
import price_record  # noqa: E402

LEDGER = HERE / "value_call_ledger.ndjson"
LENSES = HERE / "lenses_ledger.ndjson"
RECORD = "data/history/model_calls.ndjson"
FIRST = dt.date(2026, 11, 30)
READ_ON = dt.date(2028, 10, 31)
DRAW12_ON = dt.date(2027, 12, 1)
STALE_DAYS = 7          # a call or lens row counts for a month end it is this close to
END_SLACK = 5           # a close must fall this close to its month end
MIN_NAMES = 10
PERMUTATIONS = 1000
SEED = 20261207
LENS_KEYS = {"L1": "l1_erosion", "L2": "l2_beta_cap", "L3": "l3_cash_floor",
             "L5": "l5_mid"}       # L5 from the first lens rows that carry it


# --- dates ---------------------------------------------------------------------------
def month_end(d: dt.date) -> dt.date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def next_month_end(d: dt.date) -> dt.date:
    return month_end(d + dt.timedelta(days=1))


def month_ends(start: dt.date, until: dt.date) -> list:
    """Every month end from ``start`` whose next month end is before ``until``: the
    months whose return has ended."""
    out, m = [], month_end(start)
    while next_month_end(m) < until:
        out.append(m)
        m = next_month_end(m)
    return out


# --- the record ----------------------------------------------------------------------
def load_calls() -> list:
    """The committed call record, origin/main's copy where git has one (the scheduled
    run commits there daily), else the working copy."""
    text = None
    try:
        got = subprocess.run(["git", "show", f"origin/main:{RECORD}"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        if got.returncode == 0 and got.stdout.strip():
            text = got.stdout
    except (OSError, subprocess.SubprocessError):
        text = None
    if text is None:
        text = (ROOT / RECORD).read_text()
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def newest_within(rows: list, end: dt.date, day_key: str) -> dict:
    """{ticker: row}, each company's newest row dated on or before ``end`` and no more
    than STALE_DAYS before it; a scheduled row wins a tie on the day."""
    lo = (end - dt.timedelta(days=STALE_DAYS)).isoformat()
    hi = end.isoformat()
    out: dict = {}
    for r in rows:
        day = (r.get(day_key) or "")[:10]
        if not (lo <= day <= hi):
            continue
        t = r["ticker"]
        old = out.get(t)
        key = (day, r.get("source") == "scheduled")
        if old is None or key > ((old.get(day_key) or "")[:10],
                                 old.get("source") == "scheduled"):
            out[t] = r
    return out


def lens_value(row: dict, key: str) -> float | None:
    """The lens read against its own no-change rerun and put on the book's level: a lens
    that does not move a company is the book."""
    book, base, lens = row.get("book"), row.get("recompute_base"), row.get(key)
    if book is None or key not in row:
        return None                 # a row logged before the lens existed
    if lens is None or not base:
        return book
    return lens / base * book


# --- one month -----------------------------------------------------------------------
def _close_near(conn, ticker: str, end: dt.date):
    got = call_log._close_on(conn, ticker, end.isoformat())
    if not got or (end - dt.date.fromisoformat(got[0])).days > END_SLACK:
        return None
    return got


def ready(conn, nxt: dt.date) -> bool:
    """The book holds closes reaching the next month end: XBI has a bar within the slack
    and the daily series has moved at least that far."""
    bench = benchmark_series.on_or_before(benchmark_series.series(conn), nxt.isoformat())
    if not bench or (nxt - dt.date.fromisoformat(bench[0])).days > END_SLACK:
        return False
    newest = conn.execute("SELECT MAX(substr(as_of, 1, 10)) FROM prices "
                          "WHERE interval = '1d'").fetchone()[0]
    return bool(newest and newest >= bench[0])


def excess_return(conn, ticker: str, end: dt.date, nxt: dt.date, bars: list):
    a, b = _close_near(conn, ticker, end), _close_near(conn, ticker, nxt)
    if not (a and b and a[1]):
        return None
    x0 = benchmark_series.on_or_before(bars, a[0])
    x1 = benchmark_series.on_or_before(bars, b[0])
    if not (x0 and x1 and x0[1]):
        return None
    return (b[1] / a[1] - 1) - (x1[1] / x0[1] - 1)


def build_month(conn, end: dt.date, calls: list, lens_rows: list) -> list:
    """The ledger lines for one month end: the book's call, each lens, and the book's
    call split by the positioning flag."""
    nxt = next_month_end(end)
    bars = benchmark_series.series(conn)
    book = newest_within(calls, end, "as_of")
    lenses = newest_within(lens_rows, end, "run")
    ret_cache: dict = {}

    def ret(t):
        if t not in ret_cache:
            ret_cache[t] = excess_return(conn, t, end, nxt, bars)
        return ret_cache[t]

    def line(forecaster, gaps: dict, group="all"):
        pairs, no_return = [], []
        for t, (gap, cohort) in sorted(gaps.items()):
            y = ret(t)
            if y is None:
                no_return.append(t)
                continue
            pairs.append([t, gap, y, cohort])
        return {"month_end": end.isoformat(), "next_end": nxt.isoformat(),
                "forecaster": forecaster, "group": group, "n": len(pairs),
                "counts": len(pairs) >= MIN_NAMES, "no_return": no_return,
                "pairs": pairs}

    book_gaps = {}
    for t, r in book.items():
        if r.get("fair_value") is None:
            continue
        price = price_record.settled_close(conn, t, r.get("price_date") or r["as_of"])
        price = price if price else r.get("price")
        if price:
            book_gaps[t] = (r["fair_value"] / price - 1, r.get("cohort"))
    out = [line("book", book_gaps)]
    cohort_of = {t: g[1] for t, g in book_gaps.items()}
    for name, key in LENS_KEYS.items():
        gaps = {}
        for t, r in lenses.items():
            v = lens_value(r, key)
            if v is not None and r.get("close"):
                gaps[t] = (v / r["close"] - 1, cohort_of.get(t))
        out.append(line(name, gaps))
    if lenses:
        flagged = {t for t, r in lenses.items() if r.get("l4_flag")}
        seen = set(lenses)
        out.append(line("book", {t: g for t, g in book_gaps.items() if t in flagged},
                        group="L4 flagged"))
        out.append(line("book", {t: g for t, g in book_gaps.items()
                                 if t in seen and t not in flagged},
                        group="L4 unflagged"))
    return out


# --- the ledger ----------------------------------------------------------------------
def ledger() -> list:
    if not LEDGER.exists():
        return []
    return [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]


def log(today: dt.date | None = None) -> dict:
    """Write every month whose return has ended and is not on the ledger yet."""
    today = today or dt.date.today()
    done = {(l["month_end"], l["forecaster"], l["group"]) for l in ledger()}
    calls = load_calls()
    lens_rows = ([json.loads(l) for l in LENSES.read_text().splitlines() if l.strip()]
                 if LENSES.exists() else [])
    conn = db.get_connection()
    written, waiting = [], []
    try:
        for end in month_ends(FIRST, today):
            if (end.isoformat(), "book", "all") in done:
                continue
            if not ready(conn, next_month_end(end)):
                waiting.append(end.isoformat())
                continue
            lines = [l for l in build_month(conn, end, calls, lens_rows)
                     if (l["month_end"], l["forecaster"], l["group"]) not in done]
            with open(LEDGER, "a") as fh:
                for l in lines:
                    fh.write(json.dumps(l, default=float) + "\n")
            written.append(end.isoformat())
    finally:
        conn.close()
    ended = month_ends(FIRST, today)
    upcoming = next_month_end(ended[-1]) if ended else FIRST
    return {"today": today.isoformat(), "written": written,
            "waiting_on_closes": waiting,
            # The next month end to be scored, and the day its return ends.
            "next_month": upcoming.isoformat(),
            "next_month_loggable_after": next_month_end(upcoming).isoformat(),
            **status()}


def status() -> dict:
    """What is logged: months and sizes, never a correlation."""
    rows = ledger()
    by: dict = {}
    for l in rows:
        key = l["forecaster"] if l["group"] == "all" else f'{l["forecaster"]}, {l["group"]}'
        by.setdefault(key, []).append((l["month_end"], l["n"], l["counts"]))
    return {"months_logged": {k: sum(c for _m, _n, c in v) for k, v in by.items()},
            "sizes": {k: [f"{m}: {n}" for m, n, _c in v] for k, v in by.items()},
            "read_on": READ_ON.isoformat(), "draw12_on": DRAW12_ON.isoformat()}


# --- the read (blind until READ_ON) --------------------------------------------------
def fama_macbeth(ics: list) -> dict:
    n = len(ics)
    if n < 2:
        return {"months": n, "mean_ic": ics[0] if ics else None, "t": None}
    mean = sum(ics) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in ics) / (n - 1))
    return {"months": n, "mean_ic": mean, "t": mean / (sd / math.sqrt(n)) if sd else None}


def placebo(months: list, observed: float, reps: int = PERMUTATIONS,
            seed: int = SEED) -> dict:
    """The gaps permuted across companies within each month; the mean monthly Spearman
    of each permutation, and the one-sided p of the observed mean."""
    rng = random.Random(seed)
    means = []
    for _ in range(reps):
        ics = []
        for xs, ys in months:
            xs = xs[:]
            rng.shuffle(xs)
            ic = call_log.spearman(xs, ys)
            if ic is not None:
                ics.append(ic)
        means.append(sum(ics) / len(ics) if ics else 0.0)
    above = sum(m >= observed for m in means)
    means.sort()
    return {"p": (1 + above) / (reps + 1), "p95": means[int(0.95 * (reps - 1))]}


def score(lines: list) -> dict:
    months, ics = [], []
    for l in sorted(lines, key=lambda l: l["month_end"]):
        if not l["counts"]:
            continue
        xs, ys = [p[1] for p in l["pairs"]], [p[2] for p in l["pairs"]]
        ic = call_log.spearman(xs, ys)
        if ic is not None:
            months.append((xs, ys))
            ics.append(ic)
    out = fama_macbeth(ics)
    if ics:
        out["placebo"] = placebo(months, out["mean_ic"])
        out["adopted"] = bool(out["t"] is not None and out["t"] > 3
                              and out["placebo"]["p"] < 0.01)
    return out


def read(today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    if today < READ_ON:
        return {"refused": f"blind until {READ_ON.isoformat()}", **status()}
    rows = [l for l in ledger() if l["month_end"] <= "2028-09-30"]
    groups: dict = {}
    for l in rows:
        groups.setdefault((l["forecaster"], l["group"]), []).append(l)
    out = {f"{f}, {g}" if g != "all" else f: score(ls) for (f, g), ls in groups.items()}
    cohorts = {}
    for c in ("pharma", "biotech", "cellgene"):
        ls = [{**l, "pairs": [p for p in l["pairs"] if p[3] == c]}
              for l in groups.get(("book", "all"), [])]
        for l in ls:
            l["counts"] = len(l["pairs"]) >= MIN_NAMES
        cohorts[c] = score(ls)
    return {"read_on": today.isoformat(), "pooled": out, "cohorts_not_tests": cohorts}


def draw12(today: dt.date | None = None) -> dict:
    """The 30 November 2026 calls against the year to 30 November 2027, one draw."""
    today = today or dt.date.today()
    if today < DRAW12_ON:
        return {"refused": f"blind until {DRAW12_ON.isoformat()}"}
    end, nxt = FIRST, dt.date(2027, 11, 30)
    calls = newest_within(load_calls(), end, "as_of")
    conn = db.get_connection()
    try:
        bars = benchmark_series.series(conn)
        xs, ys = [], []
        for t, r in sorted(calls.items()):
            price = (price_record.settled_close(conn, t, r.get("price_date") or r["as_of"])
                     or r.get("price"))
            y = excess_return(conn, t, end, nxt, bars)
            if r.get("fair_value") is None or not price or y is None:
                continue
            xs.append(r["fair_value"] / price - 1)
            ys.append(y)
    finally:
        conn.close()
    return {"companies": len(xs), "spearman": call_log.spearman(xs, ys),
            "note": "one draw, not a test"}


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "log"
    fn = {"log": log, "status": status, "read": read, "draw12": draw12}[mode]
    print(json.dumps(fn(), indent=1, default=float))
