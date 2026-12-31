"""One year of closes for every covered company, and the few figures the Trading tab's
Compare board sets them beside.

The closes are the book's own daily bars laid on one calendar, the sector fund's (XLV), so
two lines on the chart are the same day at the same place; a day a share did not trade
carries the close before it. The figures are read from the comps valuation and the screen
as the API has already made them and are never computed here: where they are not warm yet
the closes stand alone and the payload says it is not complete.
"""

from __future__ import annotations

import db

SESSIONS = 253          # a year, and the close it is measured from


def _held(path: str, query: str = ""):
    import response_cache
    return response_cache.cached_json(path, query)


def _r(x, n=4):
    return None if x is None else round(x, n)


def _get(row, *keys):
    for k in keys:
        row = (row or {}).get(k)
    return row


def build(db_path=None, reader=None) -> dict:
    import engines
    reader = reader or _held
    comps, screen = reader("/comps/valuation", ""), reader("/screen", "")
    whole = comps is not None and screen is not None
    comps = {c["ticker"]: c for c in (comps or {}).get("companies") or []}
    screen = {r["ticker"]: r for r in screen or []}
    conn = db.get_connection(db_path)
    try:
        funds = {s: {r["d"]: r["close"] for r in conn.execute(
            "SELECT substr(as_of, 1, 10) AS d, close FROM benchmark_prices"
            " WHERE symbol = ? AND close IS NOT NULL", (s,))} for s in ("XLV", "XBI")}
        days = sorted(funds["XLV"] or funds["XBI"])[-SESSIONS:]
        home = engines.rule_home(db_path)
        out = {}
        for c in conn.execute("SELECT id, ticker, name FROM companies ORDER BY ticker"):
            closes = {r["d"]: r["close"] for r in conn.execute(
                "SELECT substr(as_of, 1, 10) AS d, close FROM prices WHERE company_id = ?"
                " AND interval = '1d' AND close IS NOT NULL AND as_of >= ? ORDER BY as_of",
                (c["id"], days[0] if days else ""))}
            line, last = [], None
            for d in days:
                last = closes.get(d, last)
                line.append(_r(last, 4 if last is not None and last < 5 else 2))
            row = comps.get(c["ticker"]) or {}
            out[c["ticker"]] = {
                "n": c["name"], "e": home.get(c["ticker"]), "c": line,
                "px": line[-1] if line else None,
                "d1": _r(_get(row, "market", "change_1d")),
                "d5": _r(_get(row, "market", "change_5d")),
                "cap": _get(row, "market", "market_cap_usd_m"),
                "beta": _get(row, "market", "beta"),
                "vol": _r(_get(row, "market", "vol_1y")),
                "g": _r(_get(row, "growth", "revenue_fy")),
                "m": _r((screen.get(c["ticker"]) or {}).get("net_margin")),
                "loe": _r(_get(row, "healthcare", "loe_share_5y")),
                "up": _r(_get(row, "model", "upside_12m")),
                "tier": _get(row, "model", "tier", "tier"),
                "tg": _get(row, "street", "price_target", "value")}
        return {"days": days, "xlv": [_r(funds["XLV"].get(d), 2) for d in days],
                "xbi": [_r(funds["XBI"].get(d), 2) for d in days], "co": out,
                "complete": whole}
    finally:
        conn.close()
