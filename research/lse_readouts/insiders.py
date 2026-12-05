"""How far London Strategic Edge's insider trades reach for the book's companies (study 6).

Their collection is a recent record (from 2025 for about 500 companies, from 21 October
2026 for the rest, by their own documentation). The officer-purchase test of 2026-11-23
used the SEC's quarterly data sets from 2016, so this only asks whether the collection
could add an out-of-sample period: per company in the book, its first and last filing
and rows, and the open-market purchases by officers it holds since its first filing.

Writes ``STORE/insiders.json``.
"""

from __future__ import annotations

import json
import sqlite3
import sys

from lse import ROOT, STORE, Client


def main(book: str):
    client = Client()
    conn = sqlite3.connect(book)
    tickers = [r[0] for r in conn.execute(
        "SELECT COALESCE(NULLIF(us_adr_ticker, ''), ticker) FROM companies ORDER BY ticker")]
    local = dict(conn.execute(
        "SELECT c.ticker, COUNT(*) FROM insider_transactions i JOIN companies c"
        " ON c.id = i.company_id GROUP BY c.ticker").fetchall()) if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE name = 'insider_transactions'").fetchone() else {}
    conn.close()
    out = {"companies": {}, "book_rows": local}
    for t in tickers:
        status, d = client.json("/v3/reference", dataset="insider_trades", symbol=t, limit=5)
        series = (d or {}).get("series") or []
        row = next((s for s in series if s.get("symbol") == t), None)
        rec = {"first": row and row.get("first"), "last": row and row.get("last"),
               "rows": row and row.get("rows")}
        if row:
            status, p = client.json("/v3/reference/preview", dataset="insider_trades",
                                    symbol=t, **{"from": "2016-01-01"})
            rows = (p or {}).get("rows") or []
            rec["preview_rows"] = len(rows)
            rec["officer_purchases_in_preview"] = sum(
                1 for r in rows if (r.get("transaction_type") or "").startswith("P")
                and "officer" in (r.get("type_of_owner") or "").lower())
        out["companies"][t] = rec
        print(t, rec, flush=True)
    (STORE / "insiders.json").write_text(json.dumps(out, indent=1))
    print("calls", client.calls)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
