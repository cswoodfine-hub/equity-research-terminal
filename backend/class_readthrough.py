"""Class read-through: one drug's result, sized on the other modelled drugs of its mechanism.

Step 8 of docs/plans/2026-12-08-news-to-valuation.md. When a readout for one drug lands,
other modelled drugs that work the same way in the same disease area owe the sizer a
decision of kind ``class``: their odds may move, by at most 5 points (``sizer.BOUNDS``),
up on a positive result and down on a negative one (``sizer.DIRECTION``). The model
sizes it with the sizer's usual checks and second read; a step past 5 points waits for a
person. It is the least proven idea in the plan (the genetics study is the warning), so
``ER_TOOL_CLASS_READTHROUGH=0`` turns it off.

**What lands.** Since ``sizer.STEP_FROM``: a catalyst closed met or missed on a data
readout (not tied by window or by words alone, not reopened since), and a stored result
(``trial_readouts``) tied to one study and one asset, read as final and primary where the
reader said what kind of result it was.

**Who shares the mechanism.** The ChEMBL mechanism of action the book holds for each
asset (``asset_pharmacology``, kind ``mechanism``: the target and the action together, so
an agonist and an antagonist of one receptor are not a class). A target alone is not
used for the same reason. Two drugs are a class where they share one mechanism (a dual
agonist shares each of its two), and only where both sit in the same therapeutic area
(``product_areas.area_for``). Never the drug itself: not the same asset, not one the book
folds into it (``assets.molecule_id``), not the same ChEMBL molecule or generic name under
another company's name. A combination of molecules is neither a source nor a peer: its
result is the combination's. A peer holds stated odds: a pipeline drug's own, or a
marketed drug's for an indication it is still in development for.
"""
from __future__ import annotations

import os
import re
import sqlite3

ENV = "ER_TOOL_CLASS_READTHROUGH"
KIND = "class"


def enabled() -> bool:
    return os.getenv(ENV, "1") != "0"


def _norm(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def mechanisms(conn, asset_id: int) -> set:
    """The ChEMBL mechanisms of action the book holds for the asset and the compound it
    folds into, lower-cased; 'unknown' is no mechanism."""
    ids = _family(conn, asset_id)
    marks = ",".join("?" * len(ids))
    return {r[0].strip().lower() for r in conn.execute(
        f"SELECT value FROM asset_pharmacology WHERE kind = 'mechanism'"
        f" AND asset_id IN ({marks})", tuple(ids))
        if r[0] and r[0].strip().lower() != "unknown"}


def _family(conn, asset_id: int) -> set:
    """The asset and every asset the book says is the same compound (molecule_id either
    way)."""
    out = {asset_id}
    row = conn.execute("SELECT molecule_id FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if row and row[0]:
        out.add(row[0])
    for r in conn.execute("SELECT id FROM assets WHERE molecule_id IN (%s)"
                          % ",".join("?" * len(out)), tuple(out)):
        out.add(r[0])
    return out


def identity(conn, asset_id: int) -> dict:
    """What makes a drug itself: its family of asset ids, its ChEMBL molecule ids and its
    generic name."""
    fam = _family(conn, asset_id)
    marks = ",".join("?" * len(fam))
    refs = {r[0] for r in conn.execute(
        f"SELECT DISTINCT ref FROM asset_pharmacology WHERE kind = 'molecule'"
        f" AND asset_id IN ({marks}) AND ref IS NOT NULL", tuple(fam))}
    names = {_norm(r[0]) for r in conn.execute(
        f"SELECT generic_name FROM assets WHERE id IN ({marks})", tuple(fam)) if r[0]}
    return {"ids": fam, "refs": refs, "names": names}


def is_combination(conn, asset_id: int) -> bool:
    """More than one ChEMBL molecule on the asset: a combination's result is its own."""
    n = conn.execute("SELECT COUNT(DISTINCT ref) FROM asset_pharmacology WHERE asset_id = ?"
                     " AND kind = 'molecule'", (asset_id,)).fetchone()[0]
    return n > 1


def _area(conn, asset_id: int, cache: dict) -> str | None:
    if asset_id not in cache:
        import product_areas
        import therapeutic_areas
        try:
            area = product_areas.area_for(conn, asset_id)
        except Exception:                                           # noqa: BLE001
            area = None
        cache[asset_id] = None if area in (None, therapeutic_areas.OTHER) else area
    return cache[asset_id]


def peers(conn, asset_id: int, cache: dict | None = None) -> list:
    """The modelled pipeline drugs of the same mechanism and disease area as this one,
    each with the mechanisms they share. Empty where the asset has no mechanism or area
    on file, or is a combination."""
    cache = {} if cache is None else cache
    mine = mechanisms(conn, asset_id)
    area = _area(conn, asset_id, cache)
    if not mine or not area or is_combination(conn, asset_id):
        return []
    me = identity(conn, asset_id)
    marks = ",".join("?" * len(mine))
    rows = conn.execute(
        f"""SELECT DISTINCT p.asset_id, a.generic_name, a.brand_name, c.ticker
              FROM asset_pharmacology p JOIN assets a ON a.id = p.asset_id
              JOIN companies c ON c.id = a.owner_company_id
             WHERE p.kind = 'mechanism' AND LOWER(TRIM(p.value)) IN ({marks})
               AND EXISTS (SELECT 1 FROM assumptions s WHERE s.asset_id = a.id
                           AND s.key = 'pos' AND s.scenario = 'base'
                           AND (IFNULL(a.is_marketed, 0) = 0 OR s.indication_id IS NOT NULL))
             ORDER BY c.ticker, a.generic_name""", tuple(sorted(mine))).fetchall()
    out = []
    for r in rows:
        other = r["asset_id"]
        if other in me["ids"] or _norm(r["generic_name"]) in me["names"]:
            continue
        them = identity(conn, other)
        if them["refs"] & me["refs"] or them["ids"] & me["ids"]:
            continue
        if is_combination(conn, other) or _area(conn, other, cache) != area:
            continue
        shared = sorted(mine & mechanisms(conn, other))
        if shared:
            out.append({"asset_id": other, "ticker": r["ticker"],
                        "name": r["brand_name"] or r["generic_name"],
                        "mechanisms": shared, "area": area})
    return out


def sources(conn, since: str) -> list:
    """The results that landed since ``since``, one a drug and event: {event_id,
    asset_id, ticker, name, outcome, quote, document, event_date}."""
    import catalyst_outcomes
    import events
    import sizer_events
    out, seen = [], set()
    try:
        closed = conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.outcome, res.event_id, res.evidence,
                       res.event_date, c.asset_id, co.ticker,
                       COALESCE(a.brand_name, a.generic_name) AS asset_name
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                  LEFT JOIN assets a ON a.id = c.asset_id
                 WHERE res.outcome IN ('met', 'missed') AND c.status = res.outcome
                   AND c.catalyst_type = 'data readout'
                   AND res.resolved_at >= ? AND c.asset_id IS NOT NULL
                   AND {catalyst_outcomes.standing('res')}
                   AND NOT {catalyst_outcomes.tied_by_window("c")}
                 ORDER BY res.id""", (since,)).fetchall()
    except sqlite3.Error:
        closed = []
    for r in closed:
        ref = sizer_events._REF.match(r["evidence"] or "")
        acc = ref.group(1) if ref else None
        key = r["event_id"] or events.for_readout(conn, acc) or f"resolution:{r['id']}"
        if (key, r["asset_id"]) in seen:
            continue
        seen.add((key, r["asset_id"]))
        quote, doc, day = sizer_events._document(conn, acc, r["event_id"])
        out.append({"event_id": key, "asset_id": r["asset_id"], "ticker": r["ticker"],
                    "name": r["asset_name"],
                    "outcome": "positive" if r["outcome"] == "met" else "negative",
                    "quote": quote or r["evidence"], "document": doc or r["evidence"],
                    "event_date": r["event_date"] or day})
    try:
        readouts = conn.execute(
            """SELECT r.id, r.accession, r.asset_id, r.outcome, r.quote, r.lead, r.event_date,
                      r.effect_quote, co.ticker, COALESCE(a.brand_name, a.generic_name) AS asset_name
                 FROM trial_readouts r JOIN assets a ON a.id = r.asset_id
                 JOIN companies co ON co.id = a.owner_company_id
                WHERE r.asset_id IS NOT NULL AND r.nct_id IS NOT NULL
                  AND r.outcome IN ('positive', 'negative') AND r.event_date >= ?
                  AND IFNULL(r.analysis, 'final') = 'final'
                  AND IFNULL(r.endpoint_role, 'primary') = 'primary'
                ORDER BY r.id""", (since,)).fetchall()
    except sqlite3.Error:
        readouts = []
    for r in readouts:
        key = events.for_readout(conn, r["accession"]) or f"readout:{r['id']}"
        if (key, r["asset_id"]) in seen:
            continue
        seen.add((key, r["asset_id"]))
        _quote, doc, _day = sizer_events._document(conn, r["accession"], key)
        text = " ".join(x for x in (r["quote"], r["effect_quote"], r["lead"]) if x)
        out.append({"event_id": key, "asset_id": r["asset_id"], "ticker": r["ticker"],
                    "name": r["asset_name"], "outcome": r["outcome"], "quote": r["quote"],
                    "document": doc or text, "event_date": r["event_date"]})
    return out


def pending(conn, since: str) -> list:
    """Sizer events of kind ``class``: one for each peer of each drug whose result landed.
    Empty when the switch is off."""
    if not enabled():
        return []
    cache: dict = {}
    out = []
    for src in sources(conn, since):
        for peer in peers(conn, src["asset_id"], cache):
            out.append({"event_id": src["event_id"], "kind": KIND, "ticker": peer["ticker"],
                        "asset_id": peer["asset_id"], "asset_name": peer["name"],
                        "catalyst_id": None, "outcome": src["outcome"],
                        "quote": src["quote"], "document": src["document"],
                        "event_date": src["event_date"],
                        "read_through": {"asset_id": src["asset_id"], "name": src["name"],
                                         "ticker": src["ticker"],
                                         "mechanisms": peer["mechanisms"],
                                         "area": peer["area"]}})
    return out


def prompt_lines(event: dict) -> str:
    """The lines the sizer's prompt carries for a read-through, so the model and the
    second read know the news is another drug's on purpose."""
    rt = event.get("read_through") or {}
    if not rt:
        return ""
    return ("READ-THROUGH: this news is a result for a different drug, "
            f"{rt.get('name')} ({rt.get('ticker')}), which shares this drug's mechanism "
            f"({'; '.join(rt.get('mechanisms') or [])}) in {rt.get('area')}. That it "
            "concerns another drug is expected and is not a reason to refuse or disagree. "
            "Size only what a result for the shared mechanism says about this drug's own "
            "odds; where the document gives no basis for that, return a nil.\n\n")
