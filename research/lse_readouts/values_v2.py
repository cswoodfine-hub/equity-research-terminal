"""Study 3 rerun (PREREGISTRATION.md, amendment of 5 December 2026): the three faults fixed.

As values.py, with: the reaction netted against PPH for companies worth $25bn or more and
XBI otherwise; repeat presentations, re-filed releases and approvals dropped, by the
release's quote and by an earlier readout of the same trial or drug in the book; met
readouts that fell on the size-netted measure dropped; and projected results days set
apart for filers whose earlier results dates the book does not hold.

Writes ``STORE/results_values_v2.json``.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import sqlite3
import sys

import stats as S
from analyze_implied import book_values, load
from drift import reaction
from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import benchmark_series  # noqa: E402
import db  # noqa: E402
import signal_test as T  # noqa: E402

LARGE = 25e9
REPEAT = re.compile(
    r"build[s]? on (?:the )?(?:positive )?(?:top-?line|results)|previously (?:announced|reported|disclosed)|"
    r"top-?line (?:results|data) (?:were )?announced in|will be presented|were presented|"
    r"presented (?:at|during|in)|late[- ]breaking|(?:full|detailed|additional|pooled|further|new) "
    r"(?:results|data|analys[ie]s)|published (?:in|online)|approv(?:al|ed)", re.I)


def _d(s):
    return dt.date.fromisoformat(s[:10])


def main(book):
    rows = load(book)
    conn = db.get_connection(book)
    prices = T.load_prices(conn)
    bars = {s: benchmark_series.series(conn, s) for s in ("XBI", "PPH")}
    conn.close()
    bench = {s: ([d for d, _ in b], [c for _, c in b]) for s, b in bars.items()}
    raw = sqlite3.connect(book)
    shares = {}
    for cid, pe, v in raw.execute(
            "SELECT company_id, period_end, value FROM financials WHERE metric IN ('WeightedAverageDilutedShares', 'SharesOutstanding')"
            " AND value > 0 ORDER BY period_end"):
        shares.setdefault(cid, []).append((pe, v))
    quotes = {a: (q or "") for a, q in raw.execute("SELECT accession, quote FROM trial_readouts")}
    readouts = [dict(zip(("company_id", "drug", "nct", "outcome", "day"), r)) for r in raw.execute(
        "SELECT company_id, lower(coalesce(drug, '')), nct_id, outcome, substr(event_date, 1, 10)"
        " FROM trial_readouts WHERE outcome IN ('positive', 'negative') AND event_date IS NOT NULL")]
    names = {i: {n.lower() for n in (g, b) if n and len(n) >= 4}
             for i, g, b in raw.execute("SELECT id, generic_name, brand_name FROM assets")}
    results26 = {}
    for cid, d in raw.execute("SELECT company_id, reported_on FROM earnings_surprises WHERE reported_on IS NOT NULL"):
        results26.setdefault(cid, []).append(_d(d))
    raw.close()

    verdicts: dict = {}

    def cap(r):
        """The book's own market value (its diluted shares, ADR-consistent) scaled to the
        pre-news close; the latest diluted or outstanding count on file where it has none."""
        s = prices.get(r["company_id"])
        pre = r["timing"].get("pre_session")
        if not s or not pre:
            return None
        i = T._index(s, pre)
        if i is None:
            return None
        if r["ticker"] not in verdicts:
            import forecast_view
            try:
                verdicts[r["ticker"]] = forecast_view.company_verdict(book, r["ticker"]) or {}
            except Exception:                                # noqa: BLE001
                verdicts[r["ticker"]] = {}
        v = verdicts[r["ticker"]]
        if v.get("market_cap") and v.get("close"):
            return v["market_cap"] * s["close"][i] / v["close"]
        sh = [v for pe, v in shares.get(r["company_id"], []) if pe <= r["day"]] or \
             [v for _, v in shares.get(r["company_id"], [])][:1]
        return s["close"][i] * sh[-1] if sh else None

    def repeat(r):
        text = " ".join(quotes.get(a, "") for a in r.get("accessions") or [])
        if text and REPEAT.search(text):
            return "quote"
        mine = names.get(r["asset_id"], set()) | ({r["drug"].lower()} if r.get("drug") else set())
        want = "positive" if r["outcome"] == "met" else "negative"
        for o in readouts:
            if o["company_id"] != r["company_id"] or o["outcome"] != want:
                continue
            gap = (_d(r["day"]) - _d(o["day"])).days
            if not 7 <= gap <= 365:
                continue
            if (r.get("nct") and o["nct"] == r["nct"]) or any(n in o["drug"] for n in mine if o["drug"]):
                return "earlier readout"
        return None

    def projected_results(r):
        pre, post = r["timing"].get("pre_session"), r["timing"].get("react_session")
        if not pre or not post:
            return False
        lo, hi = _d(pre), _d(post)
        for d in results26.get(r["company_id"], []):
            for back in (364, 728):
                x = d - dt.timedelta(days=back)
                if lo - dt.timedelta(days=7) <= x <= hi + dt.timedelta(days=7):
                    return True
        return False

    counts = {"met_with_move": 0, "repeat_quote": 0, "repeat_earlier": 0, "wrong_sign": 0,
              "no_reaction": 0, "projected_results": 0, "large_cap": 0}
    xs = []
    for r in rows:
        i = r["implied"]
        if i.get("two_after_move") and not r["results_in_two_after"]:
            m, how = i["two_after_move"], "two after"
        elif i.get("book_formula_move") and not r["results_in_book_formula"]:
            m, how = i["book_formula_move"], "book formula"
        else:
            continue
        if r["results_in_reaction"] or r["base_p"] is None or not r["asset_id"] or r["outcome"] != "met":
            continue
        counts["met_with_move"] += 1
        c = cap(r)
        sym = "PPH" if c and c >= LARGE else "XBI"
        counts["large_cap"] += sym == "PPH"
        t = r["timing"]
        react = reaction(prices, bench[sym], r["company_id"], t.get("pre_session"), t.get("react_session")) \
            if t.get("pre_session") and t.get("react_session") else None
        why = repeat(r)
        if why:
            counts["repeat_quote" if why == "quote" else "repeat_earlier"] += 1
            continue
        if projected_results(r):
            counts["projected_results"] += 1
            continue
        if react is None:
            counts["no_reaction"] += 1
            continue
        if react <= 0:
            counts["wrong_sign"] += 1
            continue
        p = r["base_p"]
        xs.append({**r, "move": m, "how": how, "gap": m / math.sqrt(p * (1 - p)),
                   "benchmark": sym, "size_netted": react, "ex_post_gap": react / (1 - p)})
    cur = book_values(book, {r["ticker"] for r in xs})
    out = [{"ticker": r["ticker"], "day": r["day"], "drug": (r.get("drug") or r.get("title") or "")[:60],
            "asset_id": r["asset_id"], "event_move": r["move"], "how": r["how"], "base_p": r["base_p"],
            "benchmark": r["benchmark"], "reaction": r["size_netted"], "market_gap": r["gap"],
            "ex_post_gap": r["ex_post_gap"], "book_current": cur.get((r["ticker"], r["asset_id"])),
            "confidence": r["confidence"]} for r in xs]
    have = [o for o in out if o["book_current"]]
    latest = {}
    for o in sorted(have, key=lambda o: o["day"]):
        latest[(o["ticker"], o["asset_id"])] = o
    ratio = [o["market_gap"] / o["book_current"] for o in latest.values()]
    ratio_post = [o["ex_post_gap"] / o["book_current"] for o in latest.values()]
    summary = {"dropped": counts, "events_kept": len(out), "with_book_value": len(have),
               "assets": len(latest), "companies": len({o["ticker"] for o in have}),
               "median_market_gap": S.median([o["market_gap"] for o in out]),
               "median_ex_post_gap": S.median([o["ex_post_gap"] for o in out]),
               "median_book_current": S.median([o["book_current"] for o in have]),
               "median_ratio_by_asset": S.median(ratio), "median_ex_post_ratio_by_asset": S.median(ratio_post),
               "share_within_2x": sum(0.5 <= x <= 2 for x in ratio) / len(ratio) if ratio else None,
               "share_market_above_2x": sum(x > 2 for x in ratio) / len(ratio) if ratio else None,
               "share_market_below_half": sum(x < 0.5 for x in ratio) / len(ratio) if ratio else None,
               "spearman_market_vs_book": S.spearman([o["market_gap"] for o in latest.values()],
                                                     [o["book_current"] for o in latest.values()]),
               "ranked": sorted(latest.values(), key=lambda o: -o["market_gap"] / o["book_current"])}
    (STORE / "results_values_v2.json").write_text(json.dumps({"summary": summary, "rows": out}, indent=1, default=str))
    print(json.dumps({k: v for k, v in summary.items() if k != "ranked"}, indent=1, default=str))
    for o in summary["ranked"]:
        print(f'{o["ticker"]:5} {o["day"]} {o["drug"][:32]:32} {o["benchmark"]} react {o["reaction"]:+.1%} '
              f'market {o["market_gap"]:.1%} ex-post {o["ex_post_gap"]:.1%} book {o["book_current"]:.2%} '
              f'{o["market_gap"] / o["book_current"]:.1f}x')


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
