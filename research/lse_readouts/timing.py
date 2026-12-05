"""When each result reached the market, read from the minute the price jumped.

The book dates a result by the day its source carries (a release's date, an 8-K's filing
day), and a release before the open, during the session or after the close is a
different day for the price. Every study here needs the last price before the news and
the first close after it, so the date is read from the tape: London Strategic Edge's
one-minute candles for the underlying, pre-market and after-hours included, from three
days before the book's date to the day after.

The jump. For every bar in the search span (the book's day before, 04:00 New York, to the
day after, 09:30) the move from the last price before the bar to the price fifteen
minutes on is taken, and the largest is the candidate. It counts as the news where:

- it is at least ``MIN_Z`` times the span's typical fifteen-minute move (the median
  absolute move, scaled to a standard deviation), and at least ``MIN_MOVE``;
- it holds: thirty minutes on, the price is still at least half the jump from where it
  started, in the same direction, so a stray print in a thin pre-market is not news.

The onset is the first bar inside the fifteen minutes that carries half the jump. Where
no jump qualifies, the event keeps the book's day and says so (``status``).

Writes ``STORE/timing.json``: per event the onset in UTC and New York time, its session
(pre-market, regular, after-hours), the last regular session before it and the first
regular close after it, and how far the book's day is from the tape's.
"""

from __future__ import annotations

import bisect
import csv
import datetime as dt
import io
import json
import math
import sqlite3
import statistics
import sys
from zoneinfo import ZoneInfo

from lse import ROOT, STORE, Client

NY = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
MIN_Z = 6.0
MIN_MOVE = 0.01
HORIZON = dt.timedelta(minutes=15)
HOLD = dt.timedelta(minutes=30)


def sessions(book: str) -> list[str]:
    conn = sqlite3.connect(book)
    days = sorted({r[0][:10] for r in conn.execute(
        "SELECT as_of FROM benchmark_prices WHERE symbol = 'XBI'")})
    conn.close()
    return days


def bars(client: Client, symbol: str, day: str) -> list[tuple]:
    d = dt.date.fromisoformat(day)
    status, body = client.get("/v3/export", market="us_stocks", symbol=symbol,
                              timeframe="1m", format="csv",
                              **{"from": (d - dt.timedelta(days=4)).isoformat(),
                                 "to": (d + dt.timedelta(days=1)).isoformat()})
    if status != 200:
        return []
    out = []
    for r in csv.DictReader(io.StringIO(body)):
        try:
            t = dt.datetime.fromisoformat(r["time"]).replace(tzinfo=UTC)
            out.append((t, float(r["close"]), float(r.get("volume") or 0)))
        except (KeyError, ValueError):
            continue
    return sorted(out)


def _price_before(times, prices, t):
    i = bisect.bisect_left(times, t) - 1
    return prices[i] if i >= 0 else None


def _price_at_or_after(times, prices, t):
    i = bisect.bisect_left(times, t)
    return (prices[i], times[i]) if i < len(times) else (None, None)


def _session(t_ny: dt.datetime) -> str:
    hm = t_ny.hour * 60 + t_ny.minute
    if hm < 9 * 60 + 30:
        return "pre-market"
    if hm < 16 * 60:
        return "regular"
    return "after-hours"


def jump(series: list[tuple], day: str) -> dict:
    if len(series) < 30:
        return {"status": "no tape"}
    times = [b[0] for b in series]
    prices = [b[1] for b in series]
    d = dt.date.fromisoformat(day)
    lo = dt.datetime.combine(d - dt.timedelta(days=1), dt.time(4, 0), NY).astimezone(UTC)
    hi = dt.datetime.combine(d + dt.timedelta(days=1), dt.time(9, 30), NY).astimezone(UTC)
    moves = []
    for t, p in zip(times, prices):
        before = _price_before(times, prices, t)
        after, _ = _price_at_or_after(times, prices, t + HORIZON)
        if before and after:
            moves.append((t, math.log(after / before), before))
    if not moves:
        return {"status": "no tape"}
    scale = statistics.median(abs(m[1]) for m in moves) * 1.4826 or 1e-9
    inside = [m for m in moves if lo <= m[0] < hi]
    if not inside:
        return {"status": "no tape in the span"}
    t, move, before = max(inside, key=lambda m: abs(m[1]))
    z = abs(move) / scale
    later, _ = _price_at_or_after(times, prices, t + HOLD)
    holds = later is not None and math.log(later / before) * math.copysign(1, move) >= 0.5 * abs(move)
    if z < MIN_Z or abs(move) < MIN_MOVE or not holds:
        return {"status": "no clear jump", "z": round(z, 1), "move": move,
                "candidate_utc": t.isoformat(), "holds": holds}
    onset = t
    i = bisect.bisect_left(times, t)
    while i < len(times) and times[i] <= t + HORIZON:
        if math.log(prices[i] / before) * math.copysign(1, move) >= 0.5 * abs(move):
            onset = times[i]
            break
        i += 1
    ny = onset.astimezone(NY)
    return {"status": "jump", "z": round(z, 1), "move": move, "onset_utc": onset.isoformat(),
            "onset_ny": ny.isoformat(), "session": _session(ny), "price_before": before}


def place(result: dict, day: str, days: list[str]) -> dict:
    """The last regular session that closed before the news and the first that closed
    after it, from the onset where there is one, else from the book's day."""
    if result.get("status") == "jump":
        ny = dt.datetime.fromisoformat(result["onset_ny"])
        news_day = ny.date().isoformat()
        if result["session"] == "after-hours":
            pre = max(d for d in days if d <= news_day)
            post = min(d for d in days if d > news_day)
        else:
            pre = max(d for d in days if d < news_day)
            post = min(d for d in days if d >= news_day)
        lag = (dt.date.fromisoformat(news_day) - dt.date.fromisoformat(day)).days
        return {"news_day": news_day, "pre_session": pre, "react_session": post,
                "book_lag_days": lag}
    pre = max(d for d in days if d < day)
    post = min(d for d in days if d >= day)
    return {"news_day": None, "pre_session": pre, "react_session": post,
            "book_lag_days": None}


def main(book: str):
    client = Client()
    days = sessions(book)
    panel = json.loads((STORE / "panel.json").read_text())
    out = {}
    for e in panel:
        series = bars(client, e["underlying"], e["day"])
        res = jump(series, e["day"])
        res.update(place(res, e["day"], days))
        res["bars"] = len(series)
        out[e["id"]] = res
        print(e["id"], e["ticker"], e["day"], res["status"], res.get("session"),
              res.get("book_lag_days"), res.get("z"), flush=True)
    (STORE / "timing.json").write_text(json.dumps(out, indent=1, default=str))
    print("calls", client.calls)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
