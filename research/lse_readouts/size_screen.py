"""Where the market holds a drug, or a company, at more than the book does.

Three lenses, each the market's figure against the book's, for every company and asset:

- **Company.** The book's equity value per share against the close (``company_verdict``),
  and the market's enterprise value (market cap less the book's net cash) against the
  book's rNPV of its modelled lines.
- **Past readouts.** Study 3 (both runs): the event move over sqrt(p(1 - p)), as a share
  of the company, against the asset's current per-share value over the close.
- **Pending readouts.** ``pending_odds``: the options' event move over sqrt(p(1 - p)), the
  stake the market prices, against the book's success-minus-failure gap.

Writes ``STORE/size_screen.json`` (local: it carries London Strategic Edge reads) and
prints the ranked list. Reads the book; writes nothing to it.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys

from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import forecast_view  # noqa: E402


def main(book):
    conn = sqlite3.connect(book)
    tickers = [t for (t,) in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    conn.close()
    companies, assets = {}, {}
    for t in tickers:
        try:
            v = forecast_view.company_verdict(book, t) or {}
        except Exception as exc:                             # noqa: BLE001
            companies[t] = {"error": f"{type(exc).__name__}: {exc}"}
            continue
        sotp = v.get("sotp") or {}
        mc, close = v.get("market_cap"), v.get("close")
        net = sotp.get("net_cash")
        lines = [l for l in v.get("modelled") or [] if l.get("counted", True)]
        rnpv = sum(l.get("rnpv_share") or 0 for l in lines)
        companies[t] = {"close": close, "per_share": v.get("per_share"), "pct_of_price": v.get("pct_of_price"),
                        "market_cap_mm": mc / 1e6 if mc else None, "net_cash_mm": net,
                        "market_ev_mm": (mc / 1e6 - net) if mc and net is not None else None,
                        "book_rnpv_mm": rnpv, "lines": len(lines),
                        "top_line_share": (max((l.get("rnpv_share") or 0) for l in lines) / rnpv) if lines and rnpv > 0 else None,
                        "refused": v.get("refused")}
        for l in lines:
            if l.get("asset_id"):
                assets[(t, l["asset_id"])] = {"ticker": t, "asset_id": l["asset_id"], "name": l.get("name"),
                                              "rnpv_mm": l.get("rnpv_share"), "npv_mm": l.get("npv_share"),
                                              "pos": l.get("pos"), "peak_mm": l.get("peak_revenue"),
                                              "phase": l.get("phase"), "marketed": l.get("is_marketed")}
    reads = []
    for fname, run in (("results_values.json", "study 3 first run"), ("results_values_v2.json", "study 3 rerun")):
        p = STORE / fname
        if p.exists():
            for r in json.loads(p.read_text())["rows"]:
                if r.get("book_current"):
                    reads.append({"ticker": r["ticker"], "asset_id": r["asset_id"], "source": run, "day": r["day"],
                                  "market": r["market_gap"], "book": r["book_current"],
                                  "ratio": r["market_gap"] / r["book_current"]})
    p = STORE / "results_pending_odds.json"
    if p.exists():
        for r in json.loads(p.read_text())["rows"]:
            if r.get("move") and r.get("gap") and 0 < r["p_book"] < 1:
                stake = r["move"] / math.sqrt(r["p_book"] * (1 - r["p_book"]))
                reads.append({"ticker": r["ticker"], "asset_id": None, "asset": r["asset"], "source": "pending",
                              "day": r["expected_date"], "market": stake, "book": r["gap"],
                              "ratio": stake / r["gap"] if r["gap"] > 0 else None,
                              "results_in_window": r["results_in_window"]})
    out = {"companies": companies, "assets": {f"{k[0]}:{k[1]}": v for k, v in assets.items()}, "reads": reads}
    (STORE / "size_screen.json").write_text(json.dumps(out, indent=1, default=str))
    print("companies", len(companies), "assets", len(assets), "reads", len(reads))
    print("\n== companies, book value under the price (book per share / close) ==")
    rows = [(t, c) for t, c in companies.items() if c.get("pct_of_price")]
    for t, c in sorted(rows, key=lambda x: x[1]["pct_of_price"]):
        ev, rn = c.get("market_ev_mm"), c.get("book_rnpv_mm")
        print(f'{t:5} book/price {c["pct_of_price"]:.2f}  market EV {ev and round(ev):>9}  book rNPV {round(rn):>9}  '
              f'lines {c["lines"]:3}  top line {c["top_line_share"] and round(c["top_line_share"], 2)}')
    print("no value:", [t for t, c in companies.items() if not c.get("pct_of_price")])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
