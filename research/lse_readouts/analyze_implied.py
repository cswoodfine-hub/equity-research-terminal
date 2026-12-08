"""Studies 1 and 3, analysed as PREREGISTRATION.md states them.

Joins the panel, the timing, the option reads (implied.py) and the book's closes, then:

1. The event-only move (both methods) against the absolute abnormal reaction: the ratio,
   the rank correlation, and the share of reactions beyond one and two of the priced
   standard deviations. Shown on all events and on those timed with high confidence.
2. The implied odds q (kept fits) against the outcome, beside the book's base-rate odds
   and a flat rate: Brier score and AUC, intervals from resampling companies.
3. The market's value of the drug, (e^u - e^d) as a share of the price, against the
   book's: its gate call where one was recorded, and its current forecast of the asset
   (labelled current, so not the book as it stood). Also the ex-post value, the reaction
   over the probability the result resolved.

Writes ``STORE/results_implied.json`` and prints a summary.
"""

from __future__ import annotations

import json
import math
import sys

import stats as S
from drift import reaction
from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import benchmark_series  # noqa: E402
import db  # noqa: E402
import signal_test as T  # noqa: E402


def load(book):
    conn = db.get_connection(book)
    prices = T.load_prices(conn)
    bars = benchmark_series.series(conn)
    conn.close()
    bench = ([d for d, _ in bars], [c for _, c in bars])
    panel = json.loads((STORE / "panel.json").read_text())
    tim = json.loads((STORE / "timing.json").read_text())
    imp = json.loads((STORE / "implied.json").read_text())
    results = results_days(book)
    rows = []
    for e in panel:
        t, i = tim.get(str(e["id"])) or {}, imp.get(str(e["id"])) or {}
        r = None
        if t.get("pre_session") and t.get("react_session"):
            r = reaction(prices, bench, e["company_id"], t["pre_session"], t["react_session"])
        days = results.get(e["company_id"], [])

        def holds(lo, hi):
            return bool(lo and hi and any(lo < d <= hi for d in days))
        rows.append({**e, "timing": t, "implied": i, "reaction": r,
                     "confidence": t.get("confidence"),
                     "results_in_reaction": holds(t.get("pre_session"), t.get("react_session")),
                     "results_in_two_after": holds(i.get("pre_session"), i.get("e3")),
                     "results_in_book_formula": holds(i.get("book_as_of"), i.get("e2"))})
    return rows


def results_days(book) -> dict:
    """{company_id: [days]} on which results came out: Nasdaq's reported dates and the
    10-Q, 10-K and 20-F filing days, so a window holding one can be set apart."""
    import sqlite3
    conn = sqlite3.connect(book)
    out: dict = {}
    for cid, d in conn.execute("SELECT company_id, reported_on FROM earnings_surprises"
                               " WHERE reported_on IS NOT NULL"):
        out.setdefault(cid, []).append(d[:10])
    for cid, d in conn.execute("SELECT company_id, filed_date FROM filings WHERE form_type"
                               " IN ('10-Q', '10-K', '20-F') AND filed_date IS NOT NULL"):
        out.setdefault(cid, []).append(d[:10])
    conn.close()
    return out


def move_table(rows, key):
    xs = [r for r in rows if r["reaction"] is not None and (r["implied"].get(key) or 0) > 0]
    if not xs:
        return {"n": 0}
    ratio = [abs(r["reaction"]) / r["implied"][key] for r in xs]
    return {"n": len(xs), "companies": len({r["company_id"] for r in xs}),
            "median_priced": S.median([r["implied"][key] for r in xs]),
            "median_abs_reaction": S.median([abs(r["reaction"]) for r in xs]),
            "median_ratio": S.median(ratio),
            "beyond_1sd": sum(x > 1 for x in ratio) / len(ratio),
            "beyond_2sd": sum(x > 2 for x in ratio) / len(ratio),
            "spearman": S.spearman([r["implied"][key] for r in xs], [abs(r["reaction"]) for r in xs]),
            "spearman_interval": S.cluster_bootstrap(
                xs, lambda s: S.spearman([r["implied"][key] for r in s],
                                         [abs(r["reaction"]) for r in s]))}


def odds_table(rows):
    xs = [r for r in rows if (r["implied"].get("two_outcomes") or {}).get("kept")
          and r["base_p"] is not None]
    if len(xs) < 5:
        return {"n": len(xs)}
    lab = [1 if r["outcome"] == "met" else 0 for r in xs]
    q = [r["implied"]["two_outcomes"]["q"] for r in xs]
    b = [r["base_p"] for r in xs]
    flat = sum(lab) / len(lab)

    def sc(s, f):
        return f([r["implied"]["two_outcomes"]["q"] for r in s],
                 [1 if r["outcome"] == "met" else 0 for r in s])

    def sb(s, f):
        return f([r["base_p"] for r in s], [1 if r["outcome"] == "met" else 0 for r in s])
    return {"n": len(xs), "companies": len({r["company_id"] for r in xs}),
            "met_share": flat, "mean_q": sum(q) / len(q), "mean_base": sum(b) / len(b),
            "brier_q": S.brier(q, lab), "brier_base": S.brier(b, lab),
            "brier_flat": S.brier([flat] * len(lab), lab),
            "auc_q": S.auc(q, lab), "auc_base": S.auc(b, lab),
            "auc_q_interval": S.cluster_bootstrap(xs, lambda s: sc(s, S.auc)),
            "auc_base_interval": S.cluster_bootstrap(xs, lambda s: sb(s, S.auc)),
            "brier_diff_interval": S.cluster_bootstrap(
                xs, lambda s: sc(s, S.brier) - sb(s, S.brier)),
            "rows": [{"ticker": r["ticker"], "day": r["day"], "outcome": r["outcome"],
                      "q": r["implied"]["two_outcomes"]["q"],
                      "q_interval": r["implied"]["two_outcomes"].get("q_interval"),
                      "base_p": r["base_p"]} for r in xs]}


def book_values(book, tickers):
    """{(ticker, asset_id): (asset per-share value / price)} from the current forecast."""
    import forecast_view
    out = {}
    for t in sorted(tickers):
        try:
            v = forecast_view.company_verdict(book, t) or {}
        except Exception:                                    # noqa: BLE001
            continue
        close = v.get("close") or (v.get("sotp") or {}).get("close")
        for line in (v.get("modelled") or []):
            if line.get("asset_id") and close and line.get("per_share") is not None:
                out[(t, line["asset_id"])] = line["per_share"] / close
    return out


def value_table(rows, book):
    xs = [r for r in rows if (r["implied"].get("two_outcomes") or {}).get("kept")]
    tick = {r["ticker"] for r in xs if r["asset_id"]}
    current = book_values(book, tick)
    out = []
    for r in xs:
        two = r["implied"]["two_outcomes"]
        q = two["q"]
        ex_post = None
        if r["reaction"] is not None:
            resolved = (1 - q) if r["outcome"] == "met" else q
            ex_post = abs(r["reaction"]) / resolved if resolved > 0.02 else None
        g = r.get("book_gate")
        out.append({"ticker": r["ticker"], "day": r["day"], "outcome": r["outcome"],
                    "drug": r.get("drug") or r.get("title"), "asset_id": r["asset_id"],
                    "market_gap": two["gap"], "market_gap_interval": two.get("gap_interval"),
                    "ex_post_gap": ex_post,
                    "book_gate_gap": ((g["per_share_success"] - g["per_share_failure"]) / g["price"])
                    if g else None,
                    "book_current_value": current.get((r["ticker"], r["asset_id"]))})
    return out


def main(book):
    rows = load(book)
    high = [r for r in rows if r["confidence"] == "high"]
    res = {"moves": {}, "odds": {}, "values": None}
    flag = {"two_after_move": "results_in_two_after", "book_formula_move": "results_in_book_formula",
            "to_expiry_move": "results_in_two_after"}
    for label, key in (("two_after", "two_after_move"), ("book_formula", "book_formula_move"),
                       ("to_expiry", "to_expiry_move")):
        clean = [r for r in rows if not r[flag[key]] and not r["results_in_reaction"]]
        res["moves"][label] = {"all": move_table(rows, key), "high": move_table(high, key),
                               "clean": move_table(clean, key),
                               "clean_high": move_table([r for r in clean if r["confidence"] == "high"], key)}
    res["odds"] = {"all": odds_table(rows), "high": odds_table(high)}
    two = [r["implied"].get("two_outcomes") or {} for r in rows]
    res["fits"] = {"attempted": sum(1 for t in two if "q" in t),
                   "kept": sum(1 for t in two if t.get("kept")),
                   "too_few_strikes": sum(1 for t in two if t.get("why"))}
    res["values"] = value_table(rows, book)
    (STORE / "results_implied.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k != "values"}, indent=1, default=str)[:6000])
    vals = [v for v in res["values"] if v["book_current_value"]]
    print("values with a current book figure:", len(vals))
    for v in sorted(vals, key=lambda v: -(v["market_gap"] / max(v["book_current_value"], 1e-4)))[:15]:
        print(v["ticker"], v["day"], (v["drug"] or "")[:30], "market", round(v["market_gap"], 3),
              "book", round(v["book_current_value"], 4), "ex post", v["ex_post_gap"] and round(v["ex_post_gap"], 3))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
