"""Plan step 3: size the readout legs from the options and the tape (A1).

Registered in research/edge/PREREGISTRATION.md ("Step 3: the legs") before this was run.
Reads the committed gate and options records and the book's own closes; writes only
research/edge/legs_ledger.ndjson (append) and, where it is not on file yet, the registered
run's summary research/edge/legs_2026-12-07.json (ledger_io.write_once).

    backend/.venv/bin/python research/edge/legs.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import db  # noqa: E402
import engines  # noqa: E402
import gate_calibration as GC  # noqa: E402
import implied_record  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ledger_io  # noqa: E402

HISTORY = ROOT / "data" / "history"
LEDGER = HERE / "legs_ledger.ndjson"
SUMMARY = HERE / "legs_2026-12-07.json"
Q_CLIP = (0.05, 0.95)
MIN_CELL = 8


def _ndjson(name: str) -> list:
    """The committed record, as ``main`` holds it (ledger_io says why)."""
    return ledger_io.history(name)


def newest_calls() -> tuple:
    rows = _ndjson("gate_calls.ndjson")
    last = max(r["as_of"] for r in rows)
    return last, {r["catalyst_id"]: r for r in rows
                  if r["as_of"] == last and r.get("catalyst_id") is not None}


def newest_reads() -> dict:
    out = {}
    for r in _ndjson("implied_moves.ndjson"):
        cid = r.get("catalyst_id")
        if cid is None:
            continue
        key = (r["as_of"], r.get("recorded_at") or "")
        if cid not in out or key > (out[cid]["as_of"], out[cid].get("recorded_at") or ""):
            out[cid] = r
    return out


def tape_legs(rows: list, home: dict) -> dict:
    """{engine: {"up", "down", "n_up", "n_down", "pooled_up", "pooled_down"}} from the
    one-session abnormal reactions of signed readouts since 2024."""
    def med(values):
        return statistics.median(values) if values else None
    pos_all = [r["reaction"] for r in rows if r["outcome"] == "positive" and r["reaction"] is not None]
    neg_all = [r["reaction"] for r in rows if r["outcome"] == "negative" and r["reaction"] is not None]
    out = {"pooled": {"up": med(pos_all), "down": med(neg_all),
                      "n_up": len(pos_all), "n_down": len(neg_all)}}
    for eng in sorted({e for e in home.values() if e}):
        pos = [r["reaction"] for r in rows if r["outcome"] == "positive"
               and r["reaction"] is not None and home.get(r["ticker"]) == eng]
        neg = [r["reaction"] for r in rows if r["outcome"] == "negative"
               and r["reaction"] is not None and home.get(r["ticker"]) == eng]
        out[eng] = {"up": med(pos) if len(pos) >= MIN_CELL else out["pooled"]["up"],
                    "down": med(neg) if len(neg) >= MIN_CELL else out["pooled"]["down"],
                    "n_up": len(pos), "n_down": len(neg),
                    "up_pooled": len(pos) < MIN_CELL, "down_pooled": len(neg) < MIN_CELL}
    return out


def results_projected(conn) -> dict:
    """{ticker: [days]}: every results day of the last 400 days moved forward 364 days
    (Nasdaq's reported date, or a 10-Q, 10-K or 20-F filing). Amendment R1."""
    start = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    out: dict = {}
    q = ("SELECT c.ticker, e.reported_on FROM earnings_surprises e JOIN companies c"
         " ON c.id = e.company_id WHERE e.reported_on >= ?")
    for t, d in conn.execute(q, (start,)):
        out.setdefault(t, []).append(d[:10])
    for t, d in conn.execute(
            "SELECT c.ticker, f.filed_date FROM filings f JOIN companies c ON c.id ="
            " f.company_id WHERE f.form_type IN ('10-Q', '10-K', '20-F') AND f.filed_date >= ?",
            (start,)):
        out.setdefault(t, []).append(d[:10])
    return {t: sorted({(dt.date.fromisoformat(d) + dt.timedelta(days=364)).isoformat()
                       for d in days}) for t, days in out.items()}


def quantiles(values: list) -> dict | None:
    v = sorted(values)
    if not v:
        return None
    def q(p):
        k = (len(v) - 1) * p
        lo, hi = math.floor(k), math.ceil(k)
        return v[lo] + (v[hi] - v[lo]) * (k - lo)
    return {"n": len(v), "p25": q(0.25), "median": q(0.5), "p75": q(0.75),
            "share_above_1": sum(x > 1 for x in v) / len(v),
            "share_above_2": sum(x > 2 for x in v) / len(v),
            "share_above_10": sum(x > 10 for x in v) / len(v)}


def main() -> dict:
    run = dt.date.today().isoformat()
    call_day, calls = newest_calls()
    reads = newest_reads()
    home = engines.home()
    conn = db.get_connection()
    try:
        cal = GC.build()["rows"]
        tape = tape_legs(cal, home)
        projected = results_projected(conn)
        rows, counts = [], {"calls": len(calls), "with_read": 0, "event_nil": 0,
                            "unreadable": 0, "no_book_gap": 0}
        cache: dict = {}
        for cid, call in sorted(calls.items()):
            read = reads.get(cid)
            if read is None:
                continue
            counts["with_read"] += 1
            t = call["ticker"]
            if t not in cache:
                cache[t] = implied_record.closes(conn, t)
            eo = implied_record.event_only(read, cache[t])
            m = eo["event_move"]
            price = call.get("price")
            s, f, now = (call.get("per_share_success"), call.get("per_share_failure"),
                         call.get("per_share_now"))
            q_raw = call.get("p_gate") if call.get("p_gate") is not None else call.get("pos_now")
            q = None if q_raw is None else min(max(q_raw, Q_CLIP[0]), Q_CLIP[1])
            g_book = ((s - f) / price) if price and None not in (s, f) else None
            row = {"run": run, "call_as_of": call_day, "read_as_of": read["as_of"],
                   "catalyst_id": cid, "ticker": t, "engine": home.get(t),
                   "asset": call.get("asset_name"), "gate": call.get("gate"),
                   "expected_date": call.get("expected_date"), "q": q,
                   "q_source": "p_gate" if call.get("p_gate") is not None else "pos_now",
                   "raw_move": read.get("move"), "event_move": m, "why": eo["why"],
                   "g_book": g_book, "g_mkt": None, "g_mkt_q50": None, "ratio": None,
                   "book_up": ((s - now) / price) if price and None not in (s, now) else None,
                   "book_down": ((f - now) / price) if price and None not in (f, now) else None,
                   "mkt_up": None, "mkt_down": None,
                   "tape_up": tape.get(home.get(t) or "pooled", tape["pooled"])["up"],
                   "tape_down": tape.get(home.get(t) or "pooled", tape["pooled"])["down"]}
            window = [d for d in projected.get(t, [])
                      if str(read.get("quoted_at") or read["as_of"])[:10] <= d <= read["expiry"]]
            row["results_in_window"] = window
            tu, td = row["tape_up"], row["tape_down"]
            row["g_tape"] = (tu - td) if None not in (tu, td) else None
            row["ratio_tape"] = (row["g_tape"] / g_book
                                 if row["g_tape"] and g_book and g_book > 0 else None)
            if m is None:
                counts["unreadable"] += 1
            elif m == 0:
                counts["event_nil"] += 1
            if m and q is not None:
                g = m / math.sqrt(q * (1 - q))
                row.update(g_mkt=g, g_mkt_q50=2 * m, mkt_up=(1 - q) * g, mkt_down=-q * g)
                if g_book and g_book > 0:
                    row["ratio"] = g / g_book
                else:
                    counts["no_book_gap"] += 1
            rows.append(row)
    finally:
        conn.close()
    ratios = [r["ratio"] for r in rows if r["ratio"] is not None]
    q50 = [r["g_mkt_q50"] / r["g_book"] for r in rows
           if r["g_mkt_q50"] and r["g_book"] and r["g_book"] > 0]
    by_engine = {}
    for eng in sorted({r["engine"] or "none" for r in rows}):
        mine = [r for r in rows if (r["engine"] or "none") == eng]
        by_engine[eng] = {
            "ratio": quantiles([r["ratio"] for r in mine if r["ratio"] is not None]),
            "g_mkt": quantiles([r["g_mkt"] for r in mine if r["g_mkt"] is not None]),
            "g_book": quantiles([r["g_book"] for r in mine if r["g_book"] is not None]),
        }
    clean = [r["ratio"] for r in rows if r["ratio"] is not None and not r["results_in_window"]]
    robust = {
        "R1_clean_windows": {"ratio": quantiles(clean), "by_engine": {
            eng: quantiles([r["ratio"] for r in rows if r["ratio"] is not None
                            and not r["results_in_window"] and (r["engine"] or "none") == eng])
            for eng in sorted({r["engine"] or "none" for r in rows})},
            "reads_with_results_in_window": sum(1 for r in rows if r["results_in_window"])},
        "R2_tape_gap": {"ratio": quantiles([r["ratio_tape"] for r in rows
                                            if r["ratio_tape"] is not None]),
                        "by_engine": {eng: quantiles([r["ratio_tape"] for r in rows
                                                      if r["ratio_tape"] is not None
                                                      and (r["engine"] or "none") == eng])
                                      for eng in sorted({r["engine"] or "none" for r in rows})}},
    }
    summary = {"robustness": robust, "registered": "research/edge/PREREGISTRATION.md, Step 3", "run": run,
               "call_day": call_day, "counts": counts, "ratio": quantiles(ratios),
               "ratio_at_q50": quantiles(q50), "by_engine": by_engine, "tape_legs": tape,
               "g_mkt_all": quantiles([r["g_mkt"] for r in rows if r["g_mkt"] is not None]),
               "g_book_all": quantiles([r["g_book"] for r in rows if r["g_book"] is not None])}
    # A row stands until a later one replaces it. The legs are fractions of the day's
    # price and so move daily; a row is written when the market's read, the book's
    # odds, the gate or its date change, which is what the forward test compares.
    summary["written"] = ledger_io.append_changed(
        LEDGER, rows, "catalyst_id",
        compare=("read_as_of", "q", "q_source", "gate", "expected_date"))
    ledger_io.write_once(SUMMARY, json.dumps({**summary, "rows": rows}, indent=1,
                                             default=float))
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=float))
