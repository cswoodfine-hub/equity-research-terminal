"""After the reaction: does the share keep going? (study 7)

The rules registered in data/signals.csv for it (two on 2026-12-04 before this ran, one on
2026-12-05 after, judged on later events only), measured by
the book's own harness (backend/signal_test.measure): entry at the close of the session
after the first close that follows the news, against XBI, against a same-day placebo of
the book's other companies, after one spread a round trip, t by month and by company.

- readout_positive_drift: met or positive, and the share up against XBI over the reaction
  (last close before the news to the first close after it). Outperform at 21 sessions.
- readout_negative_drift: missed or negative, and the share down over the reaction.
  Underperform at 21 sessions.

Every result is shown on all events and on the events whose timing is graded high
(confidence.py). Prices are the book's daily closes; nothing is fetched.

Writes ``STORE/drift.json``.
"""

from __future__ import annotations

import bisect
import json
import sqlite3
import statistics
import sys

from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import benchmark_series  # noqa: E402
import db  # noqa: E402
import signal_test as T  # noqa: E402

PATH = (1, 5, 21, 63)


def reaction(prices, bench, cid, pre, post):
    s = prices.get(cid)
    if not s:
        return None
    i, j = T._index(s, pre), T._index(s, post)
    bd, bc = bench
    bi, bj = bisect.bisect_left(bd, pre), bisect.bisect_left(bd, post)
    if None in (i, j) or bi >= len(bd) or bj >= len(bd) or bd[bi] != pre or bd[bj] != post:
        return None
    return (s["close"][j] / s["close"][i] - 1) - (bc[bj] / bc[bi] - 1)


def t_by_company(rows, key):
    by = {}
    for r in rows:
        by.setdefault(r["company_id"], []).append(r[key])
    means = [statistics.mean(v) for v in by.values()]
    if len(means) < 3:
        return None
    sd = statistics.stdev(means)
    return statistics.mean(means) / (sd / len(means) ** 0.5) if sd else None


def main(book: str):
    conn = db.get_connection(book)
    prices = T.load_prices(conn)
    bars = benchmark_series.series(conn)
    bench = ([d for d, _ in bars], [c for _, c in bars])
    conn.close()
    panel = json.loads((STORE / "panel.json").read_text())
    tim = json.loads((STORE / "timing.json").read_text())
    events = []
    for e in panel:
        t = tim.get(str(e["id"])) or {}
        pre, post = t.get("pre_session"), t.get("react_session")
        if not pre or not post:
            continue
        r = reaction(prices, bench, e["company_id"], pre, post)
        if r is None:
            continue
        events.append({"id": e["id"], "company_id": e["company_id"], "ticker": e["ticker"],
                       "outcome": e["outcome"], "reaction": r, "react": post,
                       "confidence": t.get("confidence")})
    out = {"events": len(events), "rules": {}, "paths": {}}
    # readout_positive_lag (registered 2026-12-05, searched) is the positive events at 63
    # sessions, underperform, found on the events to that day: only later ones count.
    for name, outcome, sign, side, written, after in (
            ("readout_positive_drift", "met", 1, "outperform", "2026-12-04", ""),
            ("readout_negative_drift", "missed", -1, "underperform", "2026-12-04", ""),
            ("readout_positive_lag", "met", 1, "underperform", "2026-12-05", "2026-12-05")):
        basis = "searched" if name == "readout_positive_lag" else "written_first"
        for subset, keep in (("all", lambda e: True), ("high", lambda e: e["confidence"] == "high")):
            ev = [{"company_id": e["company_id"], "day": e["react"]} for e in events
                  if e["outcome"] == outcome and sign * e["reaction"] > 0 and keep(e)
                  and e["react"] > after]
            res = {"events": len(ev)}
            for label, h in T.HORIZONS:
                m = T.measure(prices, bench, ev, side=side, horizon=h, basis=basis,
                              written=written)
                res[label] = {k: m.get(k) for k in (
                    "measured", "median_against_xbi", "mean_against_xbi", "on_side_of_xbi",
                    "placebo_on_side_of_xbi", "over_placebo_net", "halves",
                    "winners_capped", "passes_backtest", "verdict", "dropped")}
            res["by_floor_21"] = [
                dict({k: v for k, v in T.measure(prices, bench, ev, side=side, horizon=21,
                                                  basis=basis, written=written,
                                                  min_dollar_volume=f).items()
                      if k in ("measured", "over_placebo_net", "passes_backtest")}, floor=f)
                for f in T.FLOORS]
            out["rules"][f"{name}:{subset}"] = res
    # The path after the reaction close, by outcome and by the reaction's sign, on all.
    for outcome in ("met", "missed"):
        for direction in ("up", "down"):
            ev = [e for e in events if e["outcome"] == outcome
                  and (e["reaction"] > 0) == (direction == "up")]
            row = {"n": len(ev), "reaction_median": statistics.median([e["reaction"] for e in ev]) if ev else None}
            for h in PATH:
                vals = []
                for e in ev:
                    s = prices.get(e["company_id"])
                    v = T.forward(s, bench, e["react"], h) if s else None
                    if v is not None:
                        vals.append({"company_id": e["company_id"], "v": v})
                row[h] = {"n": len(vals),
                          "median": statistics.median([v["v"] for v in vals]) if vals else None,
                          "mean": statistics.mean([v["v"] for v in vals]) if vals else None,
                          "t_by_company": t_by_company(vals, "v")}
            out["paths"][f"{outcome}:{direction}"] = row
    (STORE / "drift.json").write_text(json.dumps(out, indent=1, default=str))
    for k, v in out["rules"].items():
        m = v["1 month"]
        net = m.get("over_placebo_net") or {}
        print(k, "events", v["events"], "measured", m.get("measured"), "net mean",
              net.get("mean"), "t month", net.get("t_by_month"), "t company",
              net.get("t_by_company"), "|", m.get("verdict"))
    for k, v in out["paths"].items():
        print(k, v["n"], {h: (round(v[h]["median"] or 0, 3), v[h]["n"]) for h in PATH})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
