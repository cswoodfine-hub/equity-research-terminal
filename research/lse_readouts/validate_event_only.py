"""Check an event-only move that needs one expiry, before the book uses it.

The book's daily record (implied_record) keeps one expiry an event, the first after it,
so the two-expiry split of study 1 is not open to it. The candidate: the expiry's total
variance less the stock's ordinary variance over the sessions to that expiry, ordinary
taken from its own daily closes in the book over the 130 sessions before the read, by a
robust spread (1.4826 times the median absolute deviation) so past jumps do not count as
ordinary. Tested on the past events' history (study 5): the raw move falls as the event
nears; a usable event-only move should not, and should still rank the actual reaction.

Writes ``STORE/results_event_only.json``. Searched, not registered: this chooses a
display, not a rule.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sqlite3
import sys

import stats as S
from lse import ROOT, STORE
from store import query

WINDOW = 130
BUCKETS = ((1, 1), (2, 5), (6, 10), (11, 20), (21, 40), (41, 60))


def closes(book, ticker):
    rows = book.execute(
        """SELECT substr(p.as_of, 1, 10) d, p.close FROM prices p JOIN companies c
             ON c.id = p.company_id WHERE c.ticker = ? AND p.close > 0 ORDER BY p.as_of""",
        (ticker,)).fetchall()
    out = {}
    for d, c in rows:
        out[d] = c
    return sorted(out.items())


def ordinary(series, day, robust=True):
    past = [c for d, c in series if d < day][-(WINDOW + 1):]
    if len(past) < WINDOW // 2:
        return None
    r = [math.log(b / a) for a, b in zip(past, past[1:])]
    if robust:
        med = S.median(r)
        return 1.4826 * S.median([abs(x - med) for x in r])
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))


def sessions(day, expiry):
    a, b = dt.date.fromisoformat(day), dt.date.fromisoformat(expiry)
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def main(book_path):
    book = sqlite3.connect(book_path)
    hist = query("SELECT * FROM implied_history WHERE gate LIKE 'event:%' ORDER BY gate, day")
    reacts = {f"event:{r['event_id']}": r for r in query(
        "SELECT r.event_id, r.abnormal, r.results_in_reaction FROM reactions r")}
    by_gate: dict = {}
    for h in hist:
        by_gate.setdefault(h["gate"], []).append(h)
    res = {}
    for robust in (True, False):
        label = "robust" if robust else "plain"
        buckets = {f"{a}-{b}": {"raw": [], "event": []} for a, b in BUCKETS}
        eve, negative, total = [], 0, 0
        cache = {}
        for gate, rows in by_gate.items():
            t = rows[0]["ticker"]
            if t not in cache:
                cache[t] = closes(book, t)
            calc = []
            for r in rows:
                sd = ordinary(cache[t], r["day"], robust)
                if sd is None:
                    calc.append(None)
                    continue
                var = r["iv"] ** 2 * r["years"] - sd ** 2 * sessions(r["day"], r["expiry"])
                total += 1
                negative += var <= 0
                calc.append(math.sqrt(max(var, 0.0)))
            if calc[-1] is None or calc[-1] <= 0:
                continue
            last_raw, last_ev = rows[-1]["move"], calc[-1]
            for back, (r, ev) in enumerate(zip(reversed(rows), reversed(calc)), start=1):
                if ev is None:
                    continue
                for a, b in BUCKETS:
                    if a <= back <= b:
                        buckets[f"{a}-{b}"]["raw"].append(r["move"] / last_raw)
                        buckets[f"{a}-{b}"]["event"].append(ev / last_ev)
            rx = reacts.get(gate)
            if rx and rx["abnormal"] is not None and not rx["results_in_reaction"]:
                eve.append((last_ev, last_raw, abs(rx["abnormal"])))
        res[label] = {
            "reads": total, "no_event_variance_left": negative,
            "by_sessions_before": {k: {"n": len(v["raw"]),
                                       "raw_ratio": S.median(v["raw"]) if v["raw"] else None,
                                       "event_ratio": S.median(v["event"]) if v["event"] else None}
                                   for k, v in buckets.items()},
            "eve_vs_reaction": {
                "n": len(eve),
                "spearman_event": S.spearman([e[0] for e in eve], [e[2] for e in eve]),
                "spearman_raw": S.spearman([e[1] for e in eve], [e[2] for e in eve]),
                "median_reaction_over_event": S.median([e[2] / e[0] for e in eve if e[0] > 0]),
                "median_reaction_over_raw": S.median([e[2] / e[1] for e in eve])}}
    (STORE / "results_event_only.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
