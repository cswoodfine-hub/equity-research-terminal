"""The options' priced move for every past and pending gate, day by day (study 5).

The book's own definition (``implied_record``, ``market_reads.implied_move``): on each day,
the at-the-money volatility of the first listed expiry on or after the event, times the
square root of the years to it. The book has kept it only since 30 November 2026; this
rebuilds it for the ``LOOKBACK`` sessions before each panel event (dated from the tape),
and for each event the book has pending inside its 180-day horizon (dated from
``options_from``, as the record reads them), up to the last session on file.

Per expiry the contracts read are the call and put at every strike that brackets the
share's close on some day of the span; each contract's daily Greeks come from one export.
An expiry is used from the day its contracts were listed.

Kept in the local research store only (``STORE/history.json``), for backtests; never
written to the book, whose history is published.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import sqlite3
import sys
from zoneinfo import ZoneInfo

from lse import ROOT, STORE, Client

sys.path.insert(0, str(ROOT / "backend"))
import implied_record  # noqa: E402

NY = ZoneInfo("America/New_York")
LOOKBACK = 60
LAST = "2026-12-03"


def closes(client: Client, und: str, start: str, end: str) -> dict:
    status, body = client.get("/v3/export", market="us_stocks", symbol=und, timeframe="1d",
                              format="csv", **{"from": start, "to": end})
    if status != 200:
        return {}
    out = {}
    for r in csv.DictReader(io.StringIO(body)):
        try:
            out[(r.get("date") or r["time"])[:10]] = float(r["close"])
        except (KeyError, ValueError):
            continue
    return out


def contracts(client: Client, und: str, expiry: str) -> list:
    status, d = client.json("/v3/pairs", market="us_options", underlying=und, expiry=expiry,
                            limit=5000)
    return (d or {}).get("pairs") or []


def greeks(client: Client, symbol: str, start: str, end: str) -> dict:
    status, body = client.get("/v3/export", market="us_options", symbol=symbol,
                              data="greeks", timeframe="1d", format="csv",
                              **{"from": start, "to": end})
    if status != 200:
        return {}
    out = {}
    for r in csv.DictReader(io.StringIO(body)):
        try:
            iv = float(r["iv"])
        except (KeyError, ValueError, TypeError):
            continue
        if iv == iv and iv > 0.01:
            out[r["time"][:10]] = iv
    return out


def series(client: Client, und: str, event_day: str, days: list[str], expiries: list[str],
           end: str) -> list:
    span = [d for d in days if d < event_day and d <= end][-LOOKBACK:]
    if not span:
        return []
    spot = closes(client, und, span[0], span[-1])
    later = [x for x in expiries if x >= event_day]
    out = {}
    todo = list(span)
    for exp in later[:4]:
        if not todo:
            break
        pairs = contracts(client, und, exp)
        if not pairs:
            continue
        listed = min((p.get("listed_date") or "9999") for p in pairs)
        use = [d for d in todo if d >= listed and d in spot]
        if not use:
            continue
        strikes = sorted({float(p["strike"]) for p in pairs})
        need = set()
        for d in use:
            s = spot[d]
            below = [k for k in strikes if k <= s]
            above = [k for k in strikes if k >= s]
            if below:
                need.add(max(below))
            if above:
                need.add(min(above))
        ivs: dict = {}
        for k in sorted(need):
            for p in pairs:
                if float(p["strike"]) == k:
                    ivs[(k, p.get("option_type") or p.get("right"))] = greeks(
                        client, p["symbol"], use[0], use[-1])
        close_exp = dt.datetime.combine(dt.date.fromisoformat(exp), dt.time(16), NY)
        for d in use:
            s = spot[d]
            below = [k for k in strikes if k <= s]
            above = [k for k in strikes if k >= s]
            if not below or not above:
                continue
            lo, hi = max(below), min(above)

            def at(k):
                v = [ivs.get((k, typ), {}).get(d) for typ in ("call", "put")]
                v = [x for x in v if x]
                return sum(v) / len(v) if v else None
            a, b = at(lo), at(hi)
            if a is None and b is None:
                continue
            a = a if a is not None else b
            b = b if b is not None else a
            w = 0.0 if hi == lo else (s - lo) / (hi - lo)
            iv = a + w * (b - a)
            t = (close_exp - dt.datetime.combine(dt.date.fromisoformat(d), dt.time(16), NY)
                 ).total_seconds() / (365 * 86400)
            if t > 0:
                out[d] = {"expiry": exp, "iv": iv, "years": t, "move": iv * math.sqrt(t),
                          "spot": s}
        todo = [d for d in todo if d not in out and d < listed]
    return [{"day": d, **out[d]} for d in sorted(out)]


def main(book: str):
    import timing
    client = Client()
    days = timing.sessions(book) + ["2026-12-01", "2026-12-02", "2026-12-03"]
    days = sorted(set(days))
    panel = json.loads((STORE / "panel.json").read_text())
    tim = json.loads((STORE / "timing.json").read_text())
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    pending = implied_record.due(conn, dt.date(2026, 12, 3))
    conn.close()
    path = STORE / "history.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    expiries: dict = {}
    jobs = []
    for e in panel:
        t = tim.get(str(e["id"])) or {}
        day = t.get("react_session") or e["day"]
        jobs.append((f"event:{e['id']}", e["underlying"], day, e["ticker"]))
    for p in pending:
        jobs.append((f"pending:{p['catalyst_id']}", p["symbol"], p["options_from"], p["ticker"]))
    for key, und, day, ticker in jobs:
        if key in done:
            continue
        if und not in expiries:
            status, d = client.json("/v3/pairs", market="us_options", underlying=und, limit=1)
            expiries[und] = (d or {}).get("expiries") or []
        try:
            rows = series(client, und, day, days, expiries[und], LAST) if expiries[und] else []
        except Exception as exc:                              # noqa: BLE001
            rows = {"error": f"{type(exc).__name__}: {exc}"}
        done[key] = {"underlying": und, "event_day": day, "ticker": ticker, "rows": rows}
        path.write_text(json.dumps(done))
        print(key, ticker, day, len(rows) if isinstance(rows, list) else rows, flush=True)
    print("calls", client.calls)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
