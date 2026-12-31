"""The last two weeks' news for every covered company, for the Universe tab's day list.

One read in place of one a company: the headlines each company's page lists
(``/companies/{t}/news``), with the shares' move on the session each fell on. Raw on
purpose. Which lines are the company's own, and which tell one story, are the same rules
Key insights uses (``ki_news``, ``insights_view.news``), and the page applies them.
"""

from __future__ import annotations

import datetime as dt

import db

DAYS = 14
MAX_DAYS = 31


def _moves(conn, tickers: list, start: str) -> dict:
    """{ticker: [[day, move], ...]}: each session's move from the close before it, from a
    fortnight ahead of ``start`` so that the first day has a close to move from."""
    if not tickers:
        return {}
    early = (dt.date.fromisoformat(start) - dt.timedelta(days=14)).isoformat()
    closes: dict = {}
    marks = ",".join("?" * len(tickers))
    for r in conn.execute(
            f"""SELECT c.ticker, substr(p.as_of, 1, 10) AS d, p.close FROM prices p
                  JOIN companies c ON c.id = p.company_id
                 WHERE p.interval = '1d' AND p.close IS NOT NULL AND p.as_of >= ?
                   AND c.ticker IN ({marks}) ORDER BY p.as_of""", (early, *tickers)):
        closes.setdefault(r["ticker"], {})[r["d"]] = r["close"]
    out = {}
    for t, held in closes.items():
        days = sorted(held)
        out[t] = [[d, round(held[d] / held[b] - 1, 4)] for b, d in zip(days, days[1:])
                  if d >= start and held[b]]
    return out


def build(db_path=None, days: int = DAYS, today: dt.date | None = None) -> dict:
    """{"from", "to", "names": {ticker: name}, "news": [...], "moves": {...}}."""
    today = today or dt.date.today()
    days = max(1, min(int(days or DAYS), MAX_DAYS))
    start, end = (today - dt.timedelta(days=days - 1)).isoformat(), today.isoformat()
    conn = db.get_connection(db_path)
    try:
        rows = [dict(r) for r in conn.execute(
            """SELECT c.ticker, c.name, n.source, n.title, n.url,
                      substr(n.published_at, 1, 10) AS published_at
                 FROM news n JOIN companies c ON c.id = n.company_id
                WHERE substr(n.published_at, 1, 10) BETWEEN ?1 AND ?2
               UNION
               -- A pulse item naming two companies is stored in news under the first.
               SELECT c.ticker, c.name, 'pulse', p.headline, p.url,
                      substr(COALESCE(p.published_at, p.pulse_date), 1, 10)
                 FROM pulse_items p JOIN pulse_item_companies pc ON pc.item_id = p.id
                 JOIN companies c ON c.id = pc.company_id
                WHERE substr(COALESCE(p.published_at, p.pulse_date), 1, 10) BETWEEN ?1 AND ?2
                ORDER BY 6 DESC, 1, 4""", (start, end))]
        names = {r["ticker"]: r["name"] for r in rows}
        moves = _moves(conn, sorted(names), start)
    finally:
        conn.close()
    return {"from": start, "to": end, "names": names, "moves": moves,
            "news": [{k: v for k, v in r.items() if k != "name"} for r in rows]}
