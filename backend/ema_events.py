"""EMA's decisions on a covered company's drug, into the regulatory events the sizer reads.

Step 9 of docs/plans/2026-12-08-news-to-valuation.md. The EMA fetcher
(``fetchers/news_ema.py``) stores each CHMP opinion and each first EU authorisation as a
news row, matched to a company where the medicine's name or substance is one of its own.
Here each such row becomes a ``regulatory_events`` row, read from the regulator's own
words and with no model: the item's title is the quote, its status the kind.

- ``Status: Opinion`` is a CHMP positive opinion (``positive_opinion``). It closes no gate:
  the book holds no EU decision gate (none of the 1,114 catalysts in data/history on
  2026-12-09 names the EU, the EC, the CHMP or the EMA), and a PDUFA gate is the FDA's.
  The sizer reads it as a step toward approval, within its own bound
  (``sizer.BOUNDS["positive_opinion"]``).
- The first EPAR after the Commission's decision is ``eu_approval``; a refusal
  ``eu_refused``; a withdrawn application ``eu_withdrawn``. Each is recorded and sized by
  no one: the opinion already moved the odds where it was favourable, the Commission
  follows the committee, and a European refusal says little about an American
  application. They are on the news to value view with the reason nothing moved.

The same decision read from the company's release (``regulatory_events.extract``) within
a week is a duplicate, kept and sized once.
"""
from __future__ import annotations

import datetime as dt

import db
import events

LOOKBACK_DAYS = 21
KIND_OF_STEP = {"opinion": "positive_opinion", "authorised": "eu_approval",
                "refused": "eu_refused", "withdrawn": "eu_withdrawn"}


def _asset(conn, company_id: int, item: dict) -> tuple:
    """(asset_id, how) by the substance first, then by the medicine's name."""
    import applications
    asset_id, how = applications.match_asset(conn, company_id, item["substance"])
    if asset_id is None:
        by_name, how_name = applications.match_asset(conn, company_id, item["name"])
        if by_name is not None:
            return by_name, how_name
    return asset_id, how


def read(db_path=None, today: dt.date | None = None) -> dict:
    """Every EMA item on a covered company not yet read, as a regulatory event."""
    import regulatory_events
    from fetchers.news_ema import parse_title
    today = today or dt.date.today()
    since = (today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    got = {"read": 0, "opinions": 0, "matched": 0}
    conn = db.get_connection(db_path)
    try:
        rows = [dict(r) for r in conn.execute(
            """SELECT n.id, n.company_id, n.title, n.url, n.published_at, c.ticker
                 FROM news n JOIN companies c ON c.id = n.company_id
                WHERE n.source = 'ema' AND n.published_at >= ?
                ORDER BY n.published_at, n.id""", (since,))]
        for row in rows:
            key = events.event_id(url=row["url"])
            if conn.execute("SELECT 1 FROM regulatory_events WHERE event_key = ?",
                            (key,)).fetchone():
                continue
            item = parse_title(row["title"])
            if item is None:
                continue
            kind = KIND_OF_STEP[item["step"]]
            asset_id, how = _asset(conn, row["company_id"], item)
            ev = {"event_key": key, "source": "ema", "company_id": row["company_id"],
                  "ticker": row["ticker"], "asset_id": asset_id, "asset_match": how,
                  "kind": kind, "drug": f"{item['name']} ({item['substance']})",
                  "event_date": item["authorised"] or str(row["published_at"])[:10],
                  "quote": row["title"], "url": row["url"]}
            same = regulatory_events.duplicate_of(conn, ev) if asset_id else None
            if same:
                ev.update(asset_id=None, asset_match=f"duplicate of {same}")
            regulatory_events._store(conn, ev)
            events.mark_read(conn, key)
            got["read"] += 1
            got["opinions"] += kind == "positive_opinion"
            got["matched"] += bool(ev["asset_id"])
        conn.commit()
    finally:
        conn.close()
    return got
