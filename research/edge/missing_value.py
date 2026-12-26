"""Step 9: what the market pays for in biotech that the book does not model.

Registered in research/edge/PREREGISTRATION.md ("Step 9") before any figure was
computed. A decomposition, not a test. Writes research/edge/missing_value_2026-12-07.json.

    backend/.venv/bin/python research/edge/missing_value.py
"""

from __future__ import annotations

import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import math  # noqa: E402

import call_log  # noqa: E402
import db  # noqa: E402
import engines  # noqa: E402
import forecast_view as V  # noqa: E402

OUT = HERE / "missing_value_2026-12-07.json"
ENGINES = ("biotech", "cellgene")
EARLY = ("Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3")


def unmodelled_programmes(conn, company_id: int, modelled: set) -> int:
    """Clinical assets the company owns that carry no model in the book."""
    rows = conn.execute(
        f"""SELECT DISTINCT a.id FROM assets a JOIN asset_indications ai ON ai.asset_id = a.id
             WHERE a.owner_company_id = ? AND ai.phase IN ({",".join("?" * len(EARLY))})
               AND COALESCE(ai.development_status, '') NOT IN ('discontinued')""",
        (company_id, *EARLY)).fetchall()
    return sum(1 for r in rows if r["id"] not in modelled)


def row(conn, ticker: str, engine: str) -> dict | None:
    v = V.company_verdict(None, ticker)
    s = (v or {}).get("sotp") or {}
    if s.get("equity") is None or not s.get("close") or not v.get("diluted_shares"):
        return None
    shares = v["diluted_shares"]
    cap = s["close"] * shares / 1e6
    claims = (s.get("other_claims_total") or 0.0) - (s.get("owed_on_deals") or 0.0)
    market_ev = cap - s["net_cash"] - claims
    # Until 2026-12-23 the spend to launch was a step below the enterprise value
    # (burn_to_launch and issue_cost). The company's own costs now sit inside it (G&A,
    # research, development), and only the cost of raising the shortfall sits below.
    launch = (s.get("financing") or {}).get("cost") or 0.0
    carry = s["enterprise_today"] / s["enterprise"] if s.get("enterprise") else 1.0
    book_ev = s["enterprise_today"] - launch
    m = (s.get("marketed") or {}).get("rnpv") or 0.0
    p_r = (s.get("pipeline") or {}).get("rnpv") or 0.0
    p_n = (s.get("pipeline") or {}).get("npv") or 0.0
    products = (m + p_r) * carry
    rest = book_ev - products
    unrisked_ev = book_ev + (p_n - p_r) * carry
    company_id = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                              (ticker,)).fetchone()["id"]
    modelled = {l["asset_id"] for l in v.get("modelled") or []}
    return {"ticker": ticker, "engine": engine, "market_cap": cap, "market_ev": market_ev,
            "book_ev": book_ev, "products": products, "pipeline_rnpv": p_r * carry,
            "pipeline_npv": p_n * carry, "spend_to_launch": launch,
            "gap": market_ev - book_ev,
            "odds_multiple": market_ev / unrisked_ev if unrisked_ev > 0 else None,
            "peak_multiple": (market_ev - rest) / products if products > 0 else None,
            "unmodelled_programmes": unmodelled_programmes(conn, company_id, modelled),
            "modelled_assets": len(modelled)}


RECAL = (0.939, 1.669)          # step 2's fit of the label on the book's Phase 3 rate
CASES = {"low": (1.3, 0.02), "high": (1.65, 0.05)}   # mean peak multiple, bids a year
PREMIUM = 0.53                   # H1 2026 median control premium, $1-25bn biopharma targets


def _recal(p: float) -> float:
    p = min(max(p, 0.01), 0.99)
    return 1 / (1 + math.exp(-(RECAL[0] + RECAL[1] * math.log(p / (1 - p)))))


def corrected(r: dict) -> dict:
    """The step 9 amendment: recalibrated odds, the mean peak and a takeover option, all
    at their published sizes, together. The market's equity over the corrected book's."""
    v = V.company_verdict(None, r["ticker"])
    s = v["sotp"]
    carry = s["enterprise_today"] / s["enterprise"] if s.get("enterprise") else 1.0
    pipe = [l for l in v["modelled"] if l.get("counted", True) and not l.get("is_marketed")]
    odds_add = sum(l["rnpv_share"] * (_recal(l["pos"]) / l["pos"] - 1)
                   for l in pipe if l.get("pos")) * carry
    rest = r["book_ev"] - r["products"]
    below_ev = r["market_cap"] - r["market_ev"]
    book_eq = r["book_ev"] + below_ev
    out = {"market_over_book": r["market_cap"] / book_eq if book_eq > 0 else None,
           "odds_uplift": odds_add / r["products"] if r["products"] else None}
    for name, (peak, rate) in CASES.items():
        eq = rest + (r["products"] + odds_add) * peak + below_ev
        if eq > 0:
            eq *= 1 + (1 - (1 - rate) ** 3) * PREMIUM
        out[name] = r["market_cap"] / eq if eq > 0 else None
    return out


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def main() -> dict:
    home = engines.home()
    conn = db.get_connection()
    rows = []
    for t, eng in sorted(home.items()):
        if eng in ENGINES:
            r = row(conn, t, eng)
            if r:
                rows.append(r)
    conn.close()
    below = [r for r in rows if r["gap"] > 0]
    for r in below:
        if r["products"] > 0:
            r["corrected"] = corrected(r)
    pm = [(r["peak_multiple"], r["unmodelled_programmes"]) for r in rows
          if r["peak_multiple"] is not None and r["peak_multiple"] > 0]
    out = {"registered": "research/edge/PREREGISTRATION.md, Step 9", "companies": len(rows),
           "market_above_book": len(below),
           "gap_total_mm": sum(r["gap"] for r in rows),
           "gap_below_total_mm": sum(r["gap"] for r in below),
           "odds_multiple_median": med([r["odds_multiple"] for r in rows]),
           "odds_multiple_median_where_market_above": med([r["odds_multiple"] for r in below]),
           "peak_multiple_median": med([r["peak_multiple"] for r in rows]),
           "peak_multiple_median_where_market_above": med([r["peak_multiple"] for r in below]),
           "peak_multiple_by_engine": {e: med([r["peak_multiple"] for r in rows if r["engine"] == e])
                                       for e in ENGINES},
           "unmodelled_vs_peak_spearman": call_log.spearman([p for p, _ in pm], [u for _, u in pm]),
           "unmodelled_median": med([r["unmodelled_programmes"] for r in rows]),
           "together": {k: med([(r.get("corrected") or {}).get(k) for r in below])
                        for k in ("market_over_book", "low", "high")},
           "together_n": sum(1 for r in below if (r.get("corrected") or {}).get("high")),
           "together_within_1_5_high": sum(1 for r in below
                                           if ((r.get("corrected") or {}).get("high") or 99) <= 1.5),
           "rows": rows}
    OUT.write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = main()
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1, default=float))
    for r in sorted(res["rows"], key=lambda r: -(r["gap"])):
        print(f'{r["ticker"]:6} {r["engine"]:8} mktEV {r["market_ev"]:9,.0f} bookEV {r["book_ev"]:8,.0f} '
              f'gap {r["gap"]:9,.0f} odds x{(r["odds_multiple"] or 0):6.2f} peak x{(r["peak_multiple"] or 0):6.2f} '
              f'unmodelled {r["unmodelled_programmes"]:3} modelled {r["modelled_assets"]}')
