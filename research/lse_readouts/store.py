"""Read the research database for a new backtest.

    from store import connect, events, query
    rows = events(confidence="high", with_options=True)
    query("SELECT * FROM implied_history WHERE ticker = ? ORDER BY day", ("BIIB",))

Every table is described in build_store.py. The raw answers behind them are in
``STORE/cache.db``: ``lse.Client().get(path, **params)`` returns a cached answer without a
call, and fetches (and caches) one it has not seen. Local only: see the licence note in
lse.py.
"""

from __future__ import annotations

import sqlite3

from lse import STORE


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(STORE / "research.db")
    conn.row_factory = sqlite3.Row
    return conn


def query(sql: str, params=()) -> list[dict]:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def events(confidence: str | None = None, with_options: bool = False,
           clean: bool = False) -> list[dict]:
    """The panel joined to its timing, reaction and option reads. ``clean`` leaves out
    events whose reaction or option window holds a results date."""
    sql = """SELECT e.*, t.status, t.session, t.onset_ny, t.pre_session, t.react_session,
                    t.book_lag_days, t.confidence, r.abnormal, r.results_in_reaction, o.*
               FROM events e LEFT JOIN timing t USING (event_id)
               LEFT JOIN reactions r USING (event_id) LEFT JOIN option_reads o USING (event_id)
              WHERE 1 = 1"""
    params: list = []
    if confidence:
        sql += " AND t.confidence = ?"
        params.append(confidence)
    if with_options:
        sql += " AND (o.two_after_move IS NOT NULL OR o.book_formula_move IS NOT NULL)"
    if clean:
        sql += " AND COALESCE(r.results_in_reaction, 0) = 0 AND COALESCE(o.results_in_two_after, 0) = 0"
    return query(sql + " ORDER BY e.day", tuple(params))
