"""The event-size rule (PREREGISTRATION.md, registration of 2026-12-04), backtested.

An at-the-money straddle on the first expiry after the news (E2), bought at the pre-news
close at the price E2's at-the-money volatility gives (Black-Scholes, strike at the close,
no rate), held to expiry and settled on the share's close that day, from the book's daily
closes. Return: payoff over premium less one; a sale is the negative. Costs: 10% of the
premium a round trip, assumed.

- **Baseline:** bought on every event with an E2 volatility, then on the clean events
  (no results date in the windows) and those timed with high confidence.
- **The rule:** events with a gate call before the news, ranked by the book's event move
  over the market's; long the top third, short the bottom third.

Writes ``STORE/results_straddles.json``.
"""

from __future__ import annotations

import bisect
import json
import math
import statistics
import sys

import stats as S
from analyze_implied import load
from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import db  # noqa: E402
import signal_test as T  # noqa: E402

COST = 0.10


def close_on(series, day):
    i = bisect.bisect_left(series["days"], day)
    return series["close"][i] if i < len(series["days"]) and series["days"][i] == day else None


def summary(rows, key="net"):
    if not rows:
        return {"n": 0}
    vals = [r[key] for r in rows]
    by = {}
    for r in rows:
        by.setdefault(r["company_id"], []).append(r[key])
    means = [statistics.mean(v) for v in by.values()]
    t = None
    if len(means) >= 3 and statistics.stdev(means) > 0:
        t = statistics.mean(means) / (statistics.stdev(means) / math.sqrt(len(means)))
    half = len(rows) // 2
    srt = sorted(rows, key=lambda r: r["day"])
    return {"n": len(rows), "companies": len(by), "mean": statistics.mean(vals),
            "median": statistics.median(vals), "profitable": sum(v > 0 for v in vals) / len(vals),
            "t_by_company": t,
            "halves": [statistics.mean(r[key] for r in part) for part in (srt[:half], srt[half:]) if part],
            "mean_capped_95": statistics.mean(sorted(vals)[:max(1, int(0.95 * len(vals)))])}


def main(book):
    conn = db.get_connection(book)
    prices = T.load_prices(conn)
    conn.close()
    rows = load(book)
    trades = []
    for r in rows:
        i, t = r["implied"], r["timing"]
        if not (i.get("iv2") and i.get("t2") and i.get("e2") and t.get("pre_session")):
            continue
        s = prices.get(r["company_id"])
        if not s:
            continue
        s0, s1 = close_on(s, t["pre_session"]), close_on(s, i["e2"])
        if not s0 or not s1:
            continue
        unit = S.bs(1.0, 1.0, i["t2"], i["iv2"], True)       # a call at the money per unit
        premium = 2 * unit                                  # call and put are equal at K = S
        gross = abs(s1 / s0 - 1) / premium - 1
        b = None
        g = r.get("book_gate")
        if g:
            b = abs(g["per_share_success"] - g["per_share_failure"]) / g["price"] * math.sqrt(
                g["p_gate"] * (1 - g["p_gate"]))
        m = i.get("two_after_move") or i.get("book_formula_move")
        trades.append({"id": r["id"], "company_id": r["company_id"], "ticker": r["ticker"],
                       "day": r["day"], "outcome": r["outcome"], "gross": gross,
                       "net": gross - COST, "premium": premium, "move_to_expiry": s1 / s0 - 1,
                       "confidence": r["confidence"],
                       "clean": not r["results_in_two_after"] and not r["results_in_reaction"],
                       "book_move": b, "market_move": m})
    out = {"cost_round_trip": COST,
           "baseline_all": summary(trades),
           "baseline_clean": summary([x for x in trades if x["clean"]]),
           "baseline_high": summary([x for x in trades if x["confidence"] == "high"]),
           "baseline_short_all": summary([dict(x, short=-x["gross"] - COST) for x in trades], "short")}
    ranked = sorted([x for x in trades if x["book_move"] is not None and x["market_move"]],
                    key=lambda x: x["book_move"] / x["market_move"])
    third = len(ranked) // 3
    longs, shorts = ranked[-third:] if third else [], ranked[:third] if third else []
    legs = [dict(x, leg="long", ret=x["net"]) for x in longs] + \
           [dict(x, leg="short", ret=-x["gross"] - COST) for x in shorts]
    out["rule"] = {"ranked": len(ranked), "per_third": third, "summary": summary(legs, "ret"),
                   "rows": [{k: x[k] for k in ("ticker", "day", "outcome", "book_move",
                                               "market_move", "gross")} for x in ranked],
                   "verdict": (f"too few to say: {len(legs)} events in the ranked thirds against "
                               "the 30 the registration needs") if len(legs) < 30 else None}
    (STORE / "results_straddles.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != "rule"}, indent=1, default=str))
    print("rule:", json.dumps({k: v for k, v in out["rule"].items() if k != "rows"}, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
