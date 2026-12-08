"""Study 3, as amended: the market's value of each drug against the book's.

The market's gap between success and failure, as a share of the price, is the event-only
move over sqrt(p(1 - p)), p the book's base-rate odds: the inverse of the book's own
statement of a binary readout's move (event_moves). Met results only, since a failed
drug is worth nothing in today's book whatever the market thought before; events whose
reaction or option window holds a results date are set apart. The book's side is its
current forecast of the asset (labelled current: the book after the result, not before),
and its gate call where one was recorded.

Writes ``STORE/results_values.json``.
"""
import json
import math
import sys

import stats as S
from analyze_implied import book_values, load
from lse import ROOT, STORE


def main(book):
    rows = load(book)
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
        p = r["base_p"]
        xs.append({**r, "move": m, "how": how, "gap": m / math.sqrt(p * (1 - p))})
    cur = book_values(book, {r["ticker"] for r in xs})
    out = []
    for r in xs:
        g = r.get("book_gate")
        out.append({"ticker": r["ticker"], "day": r["day"], "drug": (r.get("drug") or r.get("title") or "")[:60],
                    "asset_id": r["asset_id"], "event_move": r["move"], "how": r["how"],
                    "base_p": r["base_p"], "market_gap": r["gap"],
                    "book_current": cur.get((r["ticker"], r["asset_id"])),
                    "book_gate_gap": ((g["per_share_success"] - g["per_share_failure"]) / g["price"]) if g else None,
                    "reaction": r["reaction"], "confidence": r["confidence"]})
    have = [o for o in out if o["book_current"]]
    ratio = [o["market_gap"] / o["book_current"] for o in have]
    latest = {}
    for o in sorted(have, key=lambda o: o["day"]):
        latest[(o["ticker"], o["asset_id"])] = o
    summary = {"events": len(out), "with_book_value": len(have),
               "assets": len(latest), "companies": len({o["ticker"] for o in have}),
               "median_market_gap": S.median([o["market_gap"] for o in out]),
               "median_book_current": S.median([o["book_current"] for o in have]),
               "median_ratio": S.median(ratio),
               "share_book_at_least_half": sum(x <= 2 for x in ratio) / len(ratio) if ratio else None,
               "ranked": sorted(latest.values(), key=lambda o: -o["market_gap"] / o["book_current"])}
    (STORE / "results_values.json").write_text(json.dumps({"summary": summary, "rows": out}, indent=1, default=str))
    print({k: v for k, v in summary.items() if k != "ranked"})
    for o in summary["ranked"][:15]:
        print(f'{o["ticker"]:5} {o["day"]} {o["drug"][:34]:34} market {o["market_gap"]:.1%}  book {o["book_current"]:.2%}  {o["market_gap"]/o["book_current"]:.0f}x  ({o["how"]}, {o["confidence"]})')
    print("...")
    for o in summary["ranked"][-6:]:
        print(f'{o["ticker"]:5} {o["day"]} {o["drug"][:34]:34} market {o["market_gap"]:.1%}  book {o["book_current"]:.2%}  {o["market_gap"]/o["book_current"]:.1f}x')


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
