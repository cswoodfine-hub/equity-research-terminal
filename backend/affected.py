"""Which companies' values a change can move: the reverse index the warm pass reads.

Stage 4 of docs/plans/2026-12-08-backend-for-news-pipeline.md. The cache stamp is one
for the whole book, so any write makes every company's reads stale, and the warm pass
recomputed them in ticker order: a readout landed on Stoke waited behind Abbvie to
Biogen. Now the companies a write touched are recomputed first, with the ones it moves
through the model:

- the company whose input, resolution or news it is;
- every company with an asset drawing on the same patient pool (pool_crowding: a
  rival's odds step moves each co-claimant's penetration);
- every company named as the economics partner of a touched asset, and the owners of
  assets that name a touched company as partner (forecast_view's ``partner_ticker``:
  a Stoke readout moves Biogen's value through zorevunersen).

The rest are still recomputed after; this orders the work, it does not skip any, so a
read is never served stale on its account.
"""
from __future__ import annotations

import sqlite3


def touched(conn, since: str) -> set:
    """Tickers with an input change, a resolution, a proposal or news since ``since``."""
    out: set = set()
    queries = (
        "SELECT ticker FROM assumption_edits WHERE changed_at >= ?",
        """SELECT co.ticker FROM catalyst_resolutions r JOIN catalysts c ON c.id = r.catalyst_id
             JOIN companies co ON co.id = c.company_id WHERE r.resolved_at >= ?""",
        "SELECT ticker FROM news_events WHERE first_seen_at >= ?",
        "SELECT ticker FROM input_changes WHERE created_at >= ?",
    )
    for sql in queries:
        try:
            out.update(r[0] for r in conn.execute(sql, (since,)) if r[0])
        except sqlite3.Error:
            continue
    return out


def reach(conn, tickers: set) -> list:
    """The tickers, then everyone a change to them moves through the model."""
    if not tickers:
        return []
    marks = ",".join("?" * len(tickers))
    order = list(sorted(tickers))
    seen = set(order)

    def add(rows):
        for r in rows:
            if r[0] and r[0] not in seen:
                seen.add(r[0])
                order.append(r[0])
    try:
        # Co-claimants of the same pool: same indication group, or the same indication.
        add(conn.execute(
            f"""SELECT DISTINCT oc.ticker
                  FROM assets a JOIN companies c ON c.id = a.owner_company_id
                  JOIN assumptions s ON s.asset_id = a.id AND s.indication_id IS NOT NULL
                  JOIN indications i ON i.id = s.indication_id
                  LEFT JOIN indication_groups g ON g.indication_name = i.name
                  JOIN indications i2 ON (i2.id = i.id OR i2.name IN (
                        SELECT g2.indication_name FROM indication_groups g2
                         WHERE g2.group_key = g.group_key))
                  JOIN assumptions s2 ON s2.indication_id = i2.id
                  JOIN assets a2 ON a2.id = s2.asset_id
                  JOIN companies oc ON oc.id = a2.owner_company_id
                 WHERE c.ticker IN ({marks}) AND s.key IN ('prevalence', 'peak_share')
                   AND s2.key IN ('prevalence', 'peak_share')""", tuple(tickers)))
        # Partners, both ways.
        add(conn.execute(
            f"""SELECT DISTINCT p.text_value FROM assumptions p
                  JOIN assets a ON a.id = p.asset_id
                  JOIN companies c ON c.id = a.owner_company_id
                 WHERE p.key = 'partner_ticker' AND c.ticker IN ({marks})""", tuple(tickers)))
        add(conn.execute(
            f"""SELECT DISTINCT c.ticker FROM assumptions p
                  JOIN assets a ON a.id = p.asset_id
                  JOIN companies c ON c.id = a.owner_company_id
                 WHERE p.key = 'partner_ticker' AND p.text_value IN ({marks})""", tuple(tickers)))
    except sqlite3.Error:
        pass
    return order
