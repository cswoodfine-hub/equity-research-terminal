"""The book's stake against the options' priced move, as a predictor of the realised move
(PREREGISTRATION.md, registration of 5 December 2026). Writes ``STORE/results_swing.json``."""

from __future__ import annotations

import json
import math
import sqlite3
import sys

import stats as S
from analyze_implied import book_values
from lse import ROOT, STORE
import values_v2 as V


def main(book):
    rows = V.load(book)
    conn = V.db.get_connection(book)
    prices = V.T.load_prices(conn)
    bars = {s: V.benchmark_series.series(conn, s) for s in ("XBI", "PPH")}
    conn.close()
    bench = {s: ([d for d, _ in b], [c for _, c in b]) for s, b in bars.items()}
    import forecast_view
    verdict = {}

    def big(r, close_pre):
        if r["ticker"] not in verdict:
            try:
                verdict[r["ticker"]] = forecast_view.company_verdict(book, r["ticker"]) or {}
            except Exception:                                    # noqa: BLE001
                verdict[r["ticker"]] = {}
        v = verdict[r["ticker"]]
        return bool(v.get("market_cap") and v.get("close") and v["market_cap"] * close_pre / v["close"] >= V.LARGE)

    cur = book_values(book, {r["ticker"] for r in rows if r["asset_id"]})
    a, b = [], []
    for r in rows:
        i, t = r["implied"], r["timing"]
        if i.get("two_after_move") and not r["results_in_two_after"]:
            m = i["two_after_move"]
        elif i.get("book_formula_move") and not r["results_in_book_formula"]:
            m = i["book_formula_move"]
        else:
            continue
        if not m or r["results_in_reaction"] or not t.get("pre_session") or not t.get("react_session"):
            continue
        s = prices.get(r["company_id"])
        k = V.T._index(s, t["pre_session"]) if s else None
        if k is None:
            continue
        sym = "PPH" if big(r, s["close"][k]) else "XBI"
        react = V.reaction(prices, bench[sym], r["company_id"], t["pre_session"], t["react_session"])
        if react is None:
            continue
        g = r.get("book_gate")
        if g and g.get("price") and g.get("p_gate") is not None and 0 < g["p_gate"] < 1:
            bb = abs(g["per_share_success"] - g["per_share_failure"]) / g["price"] * math.sqrt(g["p_gate"] * (1 - g["p_gate"]))
            a.append({"ticker": r["ticker"], "company_id": r["company_id"], "day": r["day"], "outcome": r["outcome"],
                      "b": bb, "m": m, "reaction": react, "x": bb / m, "y": abs(react) / m})
        p = r["base_p"]
        v = cur.get((r["ticker"], r["asset_id"]))
        if r["outcome"] == "met" and p and v:
            bb = v * math.sqrt(p * (1 - p))
            b.append({"ticker": r["ticker"], "company_id": r["company_id"], "day": r["day"], "b": bb, "m": m,
                      "reaction": react, "x": bb / m, "y": abs(react) / m, "benchmark": sym})

    def part(xs):
        if len(xs) < 3:
            return {"n": len(xs), "rows": xs}
        out = {"n": len(xs), "companies": len({x["company_id"] for x in xs}),
               "spearman": S.spearman([x["x"] for x in xs], [x["y"] for x in xs]),
               "median_b_over_m": S.median([x["x"] for x in xs]),
               "median_actual_over_m": S.median([x["y"] for x in xs])}
        if len(xs) >= 10:
            out["interval"] = S.cluster_bootstrap(xs, lambda s: S.spearman([x["x"] for x in s], [x["y"] for x in s]))
            lo, hi = sorted(xs, key=lambda x: x["x"])[:len(xs) // 3], sorted(xs, key=lambda x: x["x"])[-(len(xs) // 3):]
            out["bottom_third_actual_over_m"] = S.median([x["y"] for x in lo])
            out["top_third_actual_over_m"] = S.median([x["y"] for x in hi])
        if len(xs) <= 15:
            out["rows"] = xs
        return out
    res = {"A_as_the_book_stood": part(a), "B_book_now_met_only": part(b)}
    res["B_passes"] = bool(res["B_book_now_met_only"].get("interval") and res["B_book_now_met_only"]["interval"][0] > 0
                           and res["B_book_now_met_only"]["n"] >= 30 and res["B_book_now_met_only"]["companies"] >= 10)
    (STORE / "results_swing.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
