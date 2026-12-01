"""The options market's priced move for each event ahead, kept by the day it was read.

``market_reads.implied_moves`` reads a share's option chain and gives the one standard
deviation move priced to the first expiry on or after an event. The Universe tab shows it
live and until 2026-11-30 nothing kept it, so after a readout there was no saying what the
market had expected the day before (migration 119 has the case that showed it).

``record`` is run by the scheduled refresh, after the day's calls. For every pending
readout and regulatory decision due inside ``HORIZON_DAYS`` at a company with a US line,
it reads the chain once a company and appends one row an event. A day already on file is
left as it was. A chain that is refused, or lists no expiry late enough, writes nothing:
no figure is carried forward from another day and none is estimated. Where no chain
answers for any event the result says so, since that is the source refusing the machine
and not a quiet day.

The source. Cboe's delayed chain, the one the Universe tab was built on, has refused
every script since 2026-11-30 (bot protection, not a missing listing). Where
``MARKETDATA_TOKEN`` is set the record reads MarketData.app's documented API instead
(``options_marketdata.py``): a day delayed, inside a daily credit budget, soonest event
first, with the events the budget did not reach counted in the result. Each row says
which source it came from and when its quote was made (migration 121).

A registry-derived readout is dated by its study's primary completion, and a topline
follows that by months, so its options are read from ``TOPLINE_LAG_DAYS`` later, the rule
the Universe tab uses (``universe_command.TOPLINE_LAG_DAYS``). A curated date and a
regulatory date are read from the day itself.

``latest`` and ``before`` are the two reads: what the market prices now for each event,
and what it priced on the last day before a given one.
"""

from __future__ import annotations

import datetime as dt

import db

HORIZON_DAYS = 180
TOPLINE_LAG_DAYS = 120          # universe_command's own figure; a test holds them equal


def _day(text: str | None) -> dt.date | None:
    """A calendar date as a day: a month is read as its last day, as the calendar does."""
    text = (text or "").strip()
    try:
        if len(text) >= 10:
            return dt.date.fromisoformat(text[:10])
        if len(text) == 7:
            first = dt.date.fromisoformat(text + "-01")
            nxt = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            return nxt - dt.timedelta(days=1)
    except ValueError:
        return None
    return None


def due(conn, today: dt.date) -> list:
    """The pending events inside the horizon at companies whose options can be read."""
    end = today + dt.timedelta(days=HORIZON_DAYS)
    out = []
    for r in conn.execute(
            """SELECT cat.id, c.ticker, COALESCE(NULLIF(c.us_adr_ticker, ''), c.ticker) AS symbol,
                      cat.title, cat.catalyst_type, cat.expected_date, cat.is_curated
                 FROM catalysts cat JOIN companies c ON c.id = cat.company_id
                WHERE COALESCE(cat.status, 'pending') = 'pending'
                  AND cat.title IS NOT NULL AND cat.title <> ''
                ORDER BY c.ticker, cat.expected_date, cat.id"""):
        day = _day(r["expected_date"])
        if day is None or not (today <= day <= end):
            continue
        registry = (r["catalyst_type"] or "") == "data readout" and not r["is_curated"]
        start = day + dt.timedelta(days=TOPLINE_LAG_DAYS) if registry else day
        out.append({"catalyst_id": r["id"], "ticker": r["ticker"], "symbol": r["symbol"],
                    "title": r["title"], "catalyst_type": r["catalyst_type"],
                    "expected_date": r["expected_date"],
                    "options_from": start.isoformat()})
    return out


def record(db_path=None, as_of: str | None = None, today: dt.date | None = None,
           moves_fn=None) -> dict:
    """Append the day's implied moves. {"as_of", "events", "written", "kept", "no_chain"}.
    ``moves_fn`` stands in for ``market_reads.implied_moves`` in tests."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    as_of = as_of or today.isoformat()
    conn = db.get_connection(db_path)
    out = {"as_of": as_of, "events": 0, "written": 0, "kept": 0, "no_chain": 0}
    try:
        events = due(conn, today)
        out["events"] = len(events)
        requests = [(e["symbol"], e["options_from"]) for e in events]
        moves = {}
        if moves_fn is not None:
            moves = moves_fn(requests) if events else {}
        elif events:
            import options_marketdata
            if options_marketdata.token():
                answer = options_marketdata.read(requests)
                moves = answer["moves"]
                out.update(source=answer["source"], credits=answer["credits"],
                           left_for_budget=answer["left"])
                if answer["refused"]:
                    out["refused"] = answer["refused"]
            else:
                import market_reads
                moves = market_reads.implied_moves(requests)
                out["source"] = "cboe"
        for e in events:
            move = moves.get((e["symbol"], e["options_from"]))
            if not move or move.get("move") is None or move.get("iv") is None:
                out["no_chain"] += 1
                continue
            cur = conn.execute(
                """INSERT OR IGNORE INTO implied_moves
                       (as_of, ticker, symbol, catalyst_id, title, catalyst_type,
                        expected_date, options_from, expiry, iv, years, move, spot,
                        source, quoted_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (as_of, e["ticker"], e["symbol"], e["catalyst_id"], e["title"],
                 e["catalyst_type"], e["expected_date"], e["options_from"],
                 move.get("expiry"), move["iv"], move.get("years"), move["move"],
                 move.get("spot"), move.get("source") or out.get("source"),
                 move.get("quoted_at")))
            out["written" if cur.rowcount == 1 else "kept"] += 1
        conn.commit()
    finally:
        conn.close()
    if out["events"] and out["no_chain"] == out["events"]:
        # Cboe answered 403 to every symbol on 2026-11-30, and the chain reader takes a
        # 403 for a share with no listed options. One share without options is ordinary;
        # every share at once is the source refusing.
        if out.get("source") == "cboe":
            out["note"] = ("no chain answered for any of the day's events: Cboe refuses "
                           "scripts, and MARKETDATA_TOKEN is not set for the other source")
        else:
            out["note"] = ("no chain answered for any of the day's events: "
                           + (out.get("refused") or "the options source gave nothing"))
    return out


def _exists(conn) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'"
                        " AND name = 'implied_moves'").fetchone() is not None


def latest(conn) -> dict:
    """{(ticker, title): row} for the newest read of each event still on file."""
    if not _exists(conn):
        return {}
    rows = conn.execute(
        """SELECT m.* FROM implied_moves m
             JOIN (SELECT ticker, title, MAX(as_of) AS last FROM implied_moves
                    GROUP BY ticker, title) n
               ON n.ticker = m.ticker AND n.title = m.title AND n.last = m.as_of""")
    return {(r["ticker"], r["title"]): dict(r) for r in rows}


def before(conn, ticker: str, day: str) -> list:
    """Every event's row for ``ticker`` on the newest day before ``day`` it was read."""
    if not _exists(conn):
        return []
    last = conn.execute("SELECT MAX(as_of) FROM implied_moves WHERE ticker = ? AND as_of < ?",
                        (ticker, day)).fetchone()[0]
    if not last:
        return []
    return [dict(r) for r in conn.execute(
        "SELECT * FROM implied_moves WHERE ticker = ? AND as_of = ?", (ticker, last))]
