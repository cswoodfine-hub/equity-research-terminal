"""The market's odds on the book's pending readouts (PREREGISTRATION.md, 5 December 2026).

For each readout in the newest ``gate_calls`` falling inside ``HORIZON_DAYS``, the options'
event-only move m on the last session on file, the book's gap G between its per-share value
on success and on failure, and the odds q that make a binary move of G carry a standard
deviation of m: q(1 - q) = (m / G)^2. Where m > G / 2 there is no such q: the options price
more at stake than the book's legs hold.

``python pending_odds.py`` reads and appends one dated row a readout to
``STORE/pending_odds.ndjson`` (local only: London Strategic Edge data); ``score`` joins the
rows to the book's resolutions once 30 have resolved. Nothing is written to the book.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import pathlib
import sqlite3
import sys
from zoneinfo import ZoneInfo

import stats as S
from analyze_implied import results_days
from lse import ROOT, STORE, Client

_spec = importlib.util.spec_from_file_location("lse_history", pathlib.Path(__file__).with_name("history.py"))
_hist = importlib.util.module_from_spec(_spec)   # backend/history.py shares the name
_spec.loader.exec_module(_hist)
closes, contracts, greeks = _hist.closes, _hist.contracts, _hist.greeks
_spec2 = importlib.util.spec_from_file_location("lse_implied", pathlib.Path(__file__).with_name("implied.py"))
_imp = importlib.util.module_from_spec(_spec2)   # and so does backend/implied.py
_spec2.loader.exec_module(_imp)

NY = ZoneInfo("America/New_York")
HORIZON_DAYS = 200
LEDGER = STORE / "pending_odds.ndjson"
SCORE_AT, MIN_COMPANIES = 30, 10
VERSION = 2          # 10a (research/edge/PREREGISTRATION.md): market gaps and smile odds


def last_weekday(today: dt.date | None = None) -> str:
    """The newest full session the store can hold: the weekday before today."""
    day = (today or dt.date.today()) - dt.timedelta(days=1)
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return day.isoformat()


def _close(day: str) -> dt.datetime:
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(16), NY)


def _years(a: str, b: str) -> float:
    return (_close(b) - _close(a)).total_seconds() / (365 * 86400)


def window(expected: str, confidence: str | None) -> tuple[str, str] | None:
    """The earliest and latest day the readout can fall on, from the book's date."""
    if not expected:
        return None
    if len(expected) == 7:
        y, m = map(int, expected.split("-"))
        first = dt.date(y, m, 1)
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        return first.isoformat(), (nxt - dt.timedelta(days=1)).isoformat()
    d = dt.date.fromisoformat(expected[:10])
    if confidence == "quarter":
        q0 = 3 * ((d.month - 1) // 3) + 1
        first = dt.date(d.year, q0, 1)
        nxt = dt.date(d.year + (q0 == 10), (q0 + 2) % 12 + 1, 1)
        return first.isoformat(), (nxt - dt.timedelta(days=1)).isoformat()
    if confidence == "half":
        first = dt.date(d.year, 1 if d.month <= 6 else 7, 1)
        last = dt.date(d.year, 6, 30) if d.month <= 6 else dt.date(d.year, 12, 31)
        return first.isoformat(), last.isoformat()
    return d.isoformat(), d.isoformat()


def atm_iv(client: Client, und: str, expiry: str, day: str, spot: float) -> float | None:
    """At-the-money volatility: each bracketing contract's latest daily Greeks within the
    week to ``day`` (a small company's contract reports only on days it trades), else the
    smile of the week's trades on the expiry (study 1's reading)."""
    week = (dt.date.fromisoformat(day) - dt.timedelta(days=7)).isoformat()
    pairs = contracts(client, und, expiry)
    strikes = sorted({float(p["strike"]) for p in pairs})
    below = [k for k in strikes if k <= spot]
    above = [k for k in strikes if k >= spot]
    if below and above and max(below) >= 0.8 * spot and min(above) <= 1.25 * spot:
        lo, hi = max(below), min(above)

        def at(k):
            v = []
            for p in pairs:
                if float(p["strike"]) == k:
                    g = greeks(client, p["symbol"], week, day)
                    if g:
                        v.append(g[max(g)])
            return sum(v) / len(v) if v else None
        a, b = at(lo), at(hi)
        if a is not None or b is not None:
            a = a if a is not None else b
            b = b if b is not None else a
            w = 0.0 if hi == lo else (spot - lo) / (hi - lo)
            return a + w * (b - a)
    rows = client.flow(und, week, day, expiry=expiry, strike_min=round(spot * 0.5, 2),
                       strike_max=round(spot * 2, 2)) or []
    got = _imp.atm(_imp.smile(rows), spot) if rows else None
    return got["iv"] if got else None


def event_move(client: Client, und: str, day: str, span: tuple, expiries: list) -> dict:
    """The book's formula across the readout's window, else two expiries after it."""
    start, end = span
    spot = closes(client, und, (dt.date.fromisoformat(day) - dt.timedelta(days=10)).isoformat(),
                  day).get(day)
    if not spot:
        return {"why": "no close on the day"}
    before = [x for x in expiries if day < x < start]
    after = [x for x in expiries if x > end]
    out = {"spot": spot}
    if not after:
        return {**out, "why": "no listed expiry after the readout's window"}
    e2 = after[0]
    iv2 = atm_iv(client, und, e2, day, spot)
    t2 = _years(day, e2)
    out.update(e2=e2, iv2=iv2, t2=t2)
    if iv2 is None:
        return {**out, "why": "no at-the-money volatility on the expiry after"}
    if before:
        e1 = before[-1]
        iv1 = atm_iv(client, und, e1, day, spot)
        t1 = _years(day, e1)
        if iv1 is not None and t2 > t1 > 0:
            var = iv2 ** 2 * t2 - iv1 ** 2 * t1 - iv1 ** 2 * (t2 - t1)
            out.update(e1=e1, iv1=iv1, t1=t1, variance=var, how="book formula")
            if var > 0:
                out["move"] = math.sqrt(var)
                return out
            out["why"] = "no event premium: the expiry after is priced at or below the one before"
    if len(after) >= 2:
        e3 = after[1]
        iv3 = atm_iv(client, und, e3, day, spot)
        t3 = _years(day, e3)
        if iv3 is not None and t3 > t2:
            sig2 = max((iv3 ** 2 * t3 - iv2 ** 2 * t2) / (t3 - t2), 0.0)
            var = iv2 ** 2 * t2 - sig2 * t2
            out.update(e3=e3, iv3=iv3, t3=t3, variance=var, how="two after")
            if var > 0:
                out["move"], out["why"] = math.sqrt(var), None
                return out
            out["why"] = "no event premium: the later expiry's rate is at or above the earlier's"
            return out
    return {**out, "why": out.get("why") or "no second expiry to separate the event from the ordinary days"}


def invert(m: float, gap: float, p: float) -> dict:
    """q on the book's side of a half, or none where the move is beyond the book's legs."""
    r = m / (gap * math.sqrt(p * (1 - p))) if gap > 0 and 0 < p < 1 else None
    if gap <= 0 or m > gap / 2:
        return {"q": None, "beyond_legs": True, "ratio": r}
    root = math.sqrt(max(1 - 4 * (m / gap) ** 2, 0.0))
    lo, hi = (1 - root) / 2, (1 + root) / 2
    return {"q": hi if p >= 0.5 else lo, "q_other": lo if p >= 0.5 else hi,
            "beyond_legs": False, "ratio": r}


def market_gaps(m: float | None, p: float | None) -> dict:
    """10a: the event move carried to a gap at the book's odds, and the least any odds allow."""
    if m is None:
        return {"gap_market": None, "gap_market_half": None}
    return {"gap_market": m / math.sqrt(p * (1 - p)) if p and 0 < p < 1 else None,
            "gap_market_half": 2 * m}


def smile_odds(client: Client, und: str, day: str, expiry: str | None, spot: float | None,
               iv: float | None, t: float | None, seed: int) -> dict:
    """10a: the market's own odds, study 1's two-outcome fit on the expiry after the window,
    from the week's trades to ``day``. None, with why, where the fit is not kept."""
    if not expiry or not spot or not iv or not t:
        return {"q_smile": None, "smile_why": "no expiry, close or volatility to fit on"}
    week = (dt.date.fromisoformat(day) - dt.timedelta(days=7)).isoformat()
    rows = client.flow(und, week, day, expiry=expiry, strike_min=round(spot * 0.3, 2),
                       strike_max=round(spot * 3, 2)) or []
    got = _imp.two_outcomes(_imp.smile(rows), spot, t, iv, seed) if rows else {"why": "no trades"}
    if not got.get("kept"):
        return {"q_smile": None, "smile_why": got.get("why") or
                f"no better than one lognormal (p {got.get('p_value', float('nan')):.2f})",
                "smile_strikes": got.get("core_strikes")}
    return {"q_smile": got["q"], "q_smile_interval": got.get("q_interval"),
            "gap_smile": got["gap"], "gap_smile_interval": got.get("gap_interval"),
            "smile_p_value": got["p_value"], "smile_strikes": got.get("core_strikes"),
            "smile_why": None}


def gate_p(g: dict) -> float | None:
    if g["p_gate"] is not None:
        return g["p_gate"]
    s, f, n = g["pos_success"], g["pos_failure"], g["pos_now"]
    if None in (s, f, n) or s <= f:
        return None
    return min(max((n - f) / (s - f), 0.0), 1.0)


def run(book: str, day: str):
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    as_of = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    horizon = (dt.date.fromisoformat(day) + dt.timedelta(days=HORIZON_DAYS)).isoformat()
    gates = [dict(r) for r in conn.execute(
        """SELECT g.*, c.id AS company_id FROM gate_calls g JOIN companies c ON c.ticker = g.ticker
            WHERE g.as_of = ? AND g.expected_date > ? AND substr(g.expected_date, 1, 10) <= ?
              AND g.per_share_success IS NOT NULL AND g.price > 0
            ORDER BY g.ticker, g.expected_date""", (as_of, day, horizon))]
    conn.close()
    research = sqlite3.connect(STORE / "research.db")
    und_of = dict(research.execute("SELECT ticker, underlying FROM events"))
    research.close()
    results = results_days(book)
    client = Client()
    expiries: dict = {}
    out = []
    for g in gates:
        span = window(g["expected_date"], g["date_confidence"])
        p = gate_p(g)
        if not span or span[0] <= day or p is None:
            continue
        und = und_of.get(g["ticker"], g["ticker"])
        if und not in expiries:
            status, d = client.json("/v3/pairs", market="us_options", underlying=und, limit=1)
            expiries[und] = sorted((d or {}).get("expiries") or [])
        ev = event_move(client, und, day, span, expiries[und])
        gap = (g["per_share_success"] - g["per_share_failure"]) / g["price"]
        last = max(results.get(g["company_id"], ["0000"]))
        flagged = False
        if last != "0000" and ev.get("e2"):
            lo = ev.get("e1") or day
            nxt = dt.date.fromisoformat(last)
            while nxt.isoformat() <= ev["e2"]:
                nxt += dt.timedelta(days=91)
                if lo <= (nxt + dt.timedelta(days=10)).isoformat() and \
                        (nxt - dt.timedelta(days=10)).isoformat() <= ev["e2"]:
                    flagged = True
        row = {"read_on": day, "gate_calls_as_of": as_of, "catalyst_id": g["catalyst_id"],
               "ticker": g["ticker"], "company_id": g["company_id"], "asset": g["asset_name"],
               "gate": g["gate"], "trial": g["trial"], "expected_date": g["expected_date"],
               "date_confidence": g["date_confidence"], "window": span, "p_book": p,
               "p_from_legs": g["p_gate"] is None, "gap": gap, "price": g["price"],
               "results_in_window": flagged, **{k: ev.get(k) for k in
                                                ("how", "move", "e1", "e2", "e3", "iv1", "iv2", "iv3", "why")}}
        if ev.get("move") is not None:
            row.update(invert(ev["move"], gap, p))
        row["version"] = VERSION
        row.update(market_gaps(ev.get("move"), p))
        row.update(smile_odds(client, und, day, ev.get("e2"), ev.get("spot"), ev.get("iv2"),
                              ev.get("t2"), seed=int(g["catalyst_id"])))
        out.append(row)
        print(f'{g["ticker"]:5} {str(g["asset_name"])[:28]:28} {g["expected_date"]:10} p {p:.2f} '
              f'gap {gap:7.2%} move {ev.get("move") or 0:6.2%} '
              f'q {row.get("q") if row.get("q") is None else round(row["q"], 2)} '
              f'R {row.get("ratio") and round(row["ratio"], 1)} '
              f'qs {row.get("q_smile") if row.get("q_smile") is None else round(row["q_smile"], 2)} '
              f'{ev.get("why") or row.get("smile_why") or ""}', flush=True)
    seen = set()
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            e = json.loads(line)
            seen.add((e["read_on"], e["catalyst_id"], e.get("version", 1)))
    with LEDGER.open("a") as f:
        for r in out:
            if (r["read_on"], r["catalyst_id"], VERSION) not in seen:
                f.write(json.dumps(r, default=str) + "\n")
    print("calls", client.calls)
    return out


def summary(rows: list) -> dict:
    read = [r for r in rows if r.get("move") is not None]
    clean = [r for r in read if not r["results_in_window"]]
    beyond = [r for r in clean if r["beyond_legs"]]
    within = [r for r in clean if not r["beyond_legs"]]
    return {"pending_in_horizon": len(rows), "with_event_move": len(read), "clean": len(clean),
            "companies": len({r["ticker"] for r in clean}),
            "beyond_legs": len(beyond), "within_legs": len(within),
            "median_ratio": S.median([r["ratio"] for r in clean if r["ratio"]]),
            "median_move": S.median([r["move"] for r in clean]),
            "median_gap": S.median([r["gap"] for r in clean]),
            "within": sorted(({"ticker": r["ticker"], "asset": r["asset"], "date": r["expected_date"],
                               "p": round(r["p_book"], 3), "q": round(r["q"], 3),
                               "move": round(r["move"], 4), "gap": round(r["gap"], 4),
                               "ratio": round(r["ratio"], 2)} for r in within),
                             key=lambda x: x["q"] - x["p"])}


def score(book: str):
    rows = [json.loads(x) for x in LEDGER.read_text().splitlines()] if LEDGER.exists() else []
    first: dict = {}
    for r in rows:
        if r.get("move") is not None and not r["results_in_window"]:
            first.setdefault(r["catalyst_id"], r)
    conn = sqlite3.connect(book)
    status = {i: s for i, s in conn.execute("SELECT id, status FROM catalysts")}
    conn.close()
    done = [(r, status.get(r["catalyst_id"])) for r in first.values()
            if status.get(r["catalyst_id"]) in ("met", "missed")]
    res = {"predicted": len(first), "resolved": len(done),
           "companies": len({r["ticker"] for r, _ in done})}
    if len(done) >= SCORE_AT and res["companies"] >= MIN_COMPANIES:
        y = [1 if s == "met" else 0 for _, s in done]
        res["auc_p_book"] = S.auc([r["p_book"] for r, _ in done], y)
        res["auc_ratio_for_miss"] = S.auc([r["ratio"] for r, _ in done if r["ratio"]],
                                          [1 - v for (r, _), v in zip(done, y) if r["ratio"]])
        qs = [(r["q"], v) for (r, _), v in zip(done, y) if r.get("q") is not None]
        res["auc_q"] = S.auc([a for a, _ in qs], [b for _, b in qs]) if qs else None
    else:
        res["verdict"] = f"too few to say: {len(done)} resolved against the {SCORE_AT} registered"
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    book = str(ROOT / "backend" / "er_tool.db")
    if sys.argv[1:2] == ["score"]:
        score(book)
    else:
        rows = run(book, sys.argv[1] if len(sys.argv) > 1 else last_weekday())
        s = summary(rows)
        (STORE / "results_pending_odds.json").write_text(json.dumps({"summary": s, "rows": rows},
                                                                     indent=1, default=str))
        print(json.dumps({k: v for k, v in s.items() if k != "within"}, indent=1))
        for w in s["within"]:
            print(w)
