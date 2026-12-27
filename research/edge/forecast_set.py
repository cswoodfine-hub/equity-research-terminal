"""Step 10b: the 2027 forecast set (PREREGISTRATION.md, "Step 10").

For every pending readout and FDA decision in the newest committed gate record dated up to
the end of 2027: the book's odds, S0 (the step 2 recalibration, Phase 3 gates), E1 (the
evidence-adjusted odds of 7 December 2026, where given) and the step 3 market gap and
implied move, appended to research/edge/forecast_set_ledger.ndjson only where a row's
figures changed. The market's smile odds (q_smile) are London Strategic Edge data and stay
in the local pending-odds ledger; ``score`` joins them. Nothing is written to the book.

    backend/.venv/bin/python research/edge/forecast_set.py          # log today
    backend/.venv/bin/python research/edge/forecast_set.py score    # count and score
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(HERE))

import db  # noqa: E402
import ledger_io  # noqa: E402

LEDGER = HERE / "forecast_set_ledger.ndjson"
EVIDENCE = HERE / "evidence_odds_2026-12-07.csv"
LSE_LEDGER = (pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "lse"
              / "pending_odds.ndjson")
UNTIL = "2027-12-31"
RECAL = (0.939, 1.669)
SCORE_AT, MIN_COMPANIES, T_NEEDED = 30, 10, 3.0


def _logit(p: float) -> float:
    p = min(max(p, 0.01), 0.99)
    return math.log(p / (1 - p))


def recalibrated(p: float | None) -> float | None:
    return None if p is None else 1 / (1 + math.exp(-(RECAL[0] + RECAL[1] * _logit(p))))


def evidence() -> dict:
    lines = [l for l in EVIDENCE.read_text().splitlines() if l and not l.startswith("#")]
    return {int(r["catalyst_id"]): float(r["p"]) for r in csv.DictReader(lines)}


def book_odds(g: dict) -> tuple[float | None, str | None]:
    if g.get("p_gate") is not None:
        return float(g["p_gate"]), "p_gate"
    if g.get("pos_now") is not None:
        return float(g["pos_now"]), "pos_now"
    return None, None


def rows_for(gates: list, legs: dict, e1: dict, today: str) -> list:
    out = []
    for g in gates:
        day = str(g.get("expected_date") or "")
        if not day or day[:10] <= today:
            continue
        if day[:10] > UNTIL and g["catalyst_id"] not in e1:
            continue
        p, source = book_odds(g)
        leg = legs.get(g["catalyst_id"]) or {}
        out.append({"run": today, "key": f'{g["catalyst_id"]}:{g["ticker"]}',
                    "catalyst_id": g["catalyst_id"], "ticker": g["ticker"],
                    "asset": g.get("asset_name"), "gate": g.get("gate"),
                    "expected_date": day, "p_book": p, "p_book_source": source,
                    "p_s0": recalibrated(p) if g.get("gate") == "p3_to_nda" else None,
                    "p_e1": e1.get(g["catalyst_id"]),
                    "event_move": leg.get("event_move"), "g_mkt": leg.get("g_mkt"),
                    "g_book": leg.get("g_book"), "gate_calls_as_of": g.get("as_of")})
    return out


def log(today: dt.date | None = None) -> dict:
    today_s = (today or dt.date.today()).isoformat()
    gate_rows = ledger_io.history("gate_calls.ndjson")
    newest = max(r["as_of"] for r in gate_rows)
    gates = [r for r in gate_rows if r["as_of"] == newest]
    legs = ledger_io.newest_by_key(HERE / "legs_ledger.ndjson", "catalyst_id")
    e1 = evidence()
    rows = rows_for(gates, legs, e1, today_s)
    # Events E1 names that the gate record does not price still carry E1 and the book's
    # catalyst, so they are scored: an unpriced PDUFA is exactly what the book misses.
    have = {r["catalyst_id"] for r in rows}
    conn = db.get_connection()
    for cid, p in e1.items():
        if cid in have:
            continue
        got = conn.execute(
            "SELECT k.id, c.ticker, k.title, COALESCE(k.guided_date, k.expected_date), "
            "k.status FROM catalysts k JOIN companies c ON c.id = k.company_id WHERE k.id = ?",
            (cid,)).fetchone()
        if got and got[4] == "pending":
            rows.append({"run": today_s, "key": f"{cid}:{got[1]}", "catalyst_id": cid,
                         "ticker": got[1],
                         "asset": (got[2] or "")[:60], "gate": None,
                         "expected_date": got[3], "p_book": None, "p_book_source": None,
                         "p_s0": None, "p_e1": p, "event_move": None, "g_mkt": None,
                         "g_book": None, "gate_calls_as_of": newest})
    conn.close()
    written = ledger_io.append_changed(LEDGER, rows, "key",
                                       ignore=("run", "gate_calls_as_of"))
    return {"run": today_s, "gate_calls_as_of": newest, "events": len(rows),
            "with_e1": sum(1 for r in rows if r["p_e1"] is not None),
            "with_s0": sum(1 for r in rows if r["p_s0"] is not None), "written": written}


def smile_counts(r: dict, same_day: list) -> bool:
    """Step 10a's amendment: a smile fit counts only where it can be the readout's own."""
    q, band = r.get("q_smile"), r.get("q_smile_interval")
    if q is None or not band or band[1] - band[0] >= 0.3 or not 0.03 < q < 0.97:
        return False
    if (r.get("gap") or 0) < 0.05:
        return False
    shared = [o for o in same_day if o.get("read_on") == r.get("read_on")
              and o.get("ticker") == r.get("ticker") and o.get("e2") == r.get("e2")
              and o.get("version") == r.get("version")]
    return len(shared) == 1


# --- scoring (registered: read at 30 resolved with both forecasts, 10 companies) -----------
def score() -> dict:
    """Each resolved event on its newest row logged strictly before the day of the event,
    as ``call_log`` dates it (``ledger_io.in_force``); the market's smile odds the same
    way. Until 2026-12-27 the cut was the catalyst's last change, which a later edit
    moves, so a row logged after the result could be scored as a forecast of it."""
    lines = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()] \
        if LEDGER.exists() else []
    by: dict = {}
    for r in lines:
        by.setdefault(r["key"], []).append(r)
    smile: dict = {}
    if LSE_LEDGER.exists():
        lse = [json.loads(l) for l in LSE_LEDGER.read_text().splitlines() if l.strip()]
        for r in lse:
            if smile_counts(r, lse):
                smile.setdefault(r["catalyst_id"], []).append(
                    {"run": r["read_on"], "q": r["q_smile"]})
    conn = db.get_connection()
    try:
        outcomes = ledger_io.outcomes(conn)
    finally:
        conn.close()
    done, too_late = [], 0
    for key, rows in by.items():
        cid = rows[-1]["catalyst_id"]
        outcome = outcomes.get(cid)
        if outcome is None:
            continue
        row = ledger_io.in_force(rows, outcome)
        if row is None:
            too_late += 1             # no forecast on file before the event: not scored
            continue
        q = ledger_io.in_force(smile.get(cid, []), outcome)
        done.append({**row, "y": 1 if outcome["passed"] else 0,
                     "event_date": outcome["date"], "q_smile": q["q"] if q else None})
    out = {"logged": len(by), "resolved": len(done), "logged_too_late": too_late,
           "companies": len({r["ticker"] for r in done})}
    for name in ("p_book", "p_s0", "p_e1", "q_smile"):
        pts = [(r[name], r["y"]) for r in done if r.get(name) is not None]
        if pts:
            out[name] = {"n": len(pts),
                         "brier": sum((p - y) ** 2 for p, y in pts) / len(pts),
                         "log_loss": -sum(math.log(max(1e-6, p if y else 1 - p))
                                          for p, y in pts) / len(pts)}
    both = [r for r in done if r.get("p_book") is not None and r.get("q_smile") is not None]
    if len(both) < SCORE_AT or len({r["ticker"] for r in both}) < MIN_COMPANIES:
        out["encompassing"] = (f"too few to say: {len(both)} resolved with both the book's and "
                               f"the market's odds, against {SCORE_AT} and {MIN_COMPANIES} "
                               f"companies")
    else:
        out["encompassing"] = "registered threshold reached: run the clustered logit"
    return out


if __name__ == "__main__":
    print(json.dumps(score() if sys.argv[1:2] == ["score"] else log(), indent=1, default=str))
