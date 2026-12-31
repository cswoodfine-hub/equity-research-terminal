"""A company just bought, carried at the price paid until there is evidence of its own.

A deal agreed and not closed is held at its price on both sides (forecast_view._sotp, accuracy
plan D5), so nothing moves the day it is signed. Without a rule for the day it closes, the
whole gap between the price and the book's own value would land then, on no news at all:
about $22bn on Sanofi for Insmed. So a deal that closes keeps the price paid (decided with
the analyst on 2026-12-28) until the first real evidence after closing:

- a trial result or a regulatory decision on one of its drugs (a catalyst resolved met or
  missed, dated after the closing);
- or a year of the new owner's sales, where one of its drugs is on the market.

From then the assets count at the book's own value like any other, and that value is stated
beside the price all along. The evidence is read for the deal, not drug by drug: a price is
paid for the company, and nobody files how it splits.

It covers the deals in ``data/pending_acquisitions.csv``, from the day each closes. A row
therefore stays in that file until its evidence arrives. A deal that closed before it was
registered there is valued as it always was.
"""

from __future__ import annotations

import datetime as dt

SALES_YEAR = 365


def ledger_row(ticker: str, target: str, announced: str, ledger: list) -> dict | None:
    """The completed ledger row for the deal, its closing read from the target's own filing
    where the watcher found one (acquisitions.rows). A closing before the announcement is
    another deal with the same party."""
    import acquisitions
    return next((r for r in ledger if r["ticker"].upper() == ticker.upper()
                 and r["status"].lower() == "completed" and len(r["event_date"]) >= 10
                 and r["event_date"][:10] >= (announced or "")[:10]
                 and acquisitions.same_target(r["target"], target)), None)


def evidence(conn, assets: list, closed: str, as_of) -> str | None:
    """What has been learned of the deal's drugs since it closed, or None."""
    ids = [a["asset_id"] for a in assets]
    if ids:
        marks = ",".join("?" * len(ids))
        row = conn.execute(
            f"""SELECT c.title, c.catalyst_type, c.status,
                       COALESCE(c.resolved_event_date, c.expected_date) AS on_date
                  FROM catalysts c
                 WHERE c.asset_id IN ({marks}) AND c.status IN ('met', 'missed')
                   AND COALESCE(c.resolved_event_date, c.expected_date) > ?
                   AND COALESCE(c.resolved_event_date, c.expected_date) <= ?
              ORDER BY on_date LIMIT 1""",
            [*ids, closed, str(as_of or "9999-12-31")[:10]]).fetchone()
        if row:
            return f"{row['catalyst_type'] or 'a result'} on {row['on_date']}, {row['status']}"
    if any(a.get("is_marketed") for a in assets) and as_of:
        try:
            age = dt.date.fromisoformat(str(as_of)[:10]) - dt.date.fromisoformat(closed)
        except ValueError:
            return None
        if age.days >= SALES_YEAR:
            return "a year of its sales since the closing"
    return None


def closed_deals(conn, ticker: str, lines: list, as_of) -> list[dict]:
    """The registered deals of this company that have closed, each {target, closed,
    price_musd, assets, rnpv, evidence}. ``evidence`` None is a deal still held at its
    price. One with no price on the ledger or no drug in the book is left out: there is
    nothing to hold, or nothing to hold it in place of."""
    import acquired_models
    import acquisitions
    import pending_acquisitions
    rows = [r for r in pending_acquisitions.rows(include_closed=True)
            if r["acquirer"].upper() == (ticker or "").upper()]
    if not rows:
        return []
    ledger = acquisitions.rows()
    by_name = {acquired_models._norm((l.get("name") or "")): l for l in lines
               if l.get("asset_id") is not None}
    deals: dict = {}
    for r in rows:
        done = ledger_row(ticker, r["target"], r["announced"], ledger)
        if done is None:
            continue
        try:
            price = float((done["upfront_musd"] or "").replace(",", ""))
        except ValueError:
            continue
        deal = deals.setdefault(r["target"], {
            "target": r["target"], "closed": done["event_date"][:10], "price_musd": price,
            "assets": []})
        names = [acquired_models._norm(n)
                 for n in (r["asset"], *acquired_models.names_in(r["asset"]))]
        line = next((by_name[n] for n in names if n and n in by_name), None)
        if line is not None:
            deal["assets"].append({"asset_id": line["asset_id"], "name": line.get("name"),
                                   "is_marketed": bool(line.get("is_marketed")),
                                   "rnpv_share": line["rnpv_share"]})
    out = [d for d in deals.values() if d["assets"]]
    for d in out:
        d["rnpv"] = sum(a["rnpv_share"] or 0.0 for a in d["assets"])
        d["evidence"] = evidence(conn, d["assets"], d["closed"], as_of)
    return out
