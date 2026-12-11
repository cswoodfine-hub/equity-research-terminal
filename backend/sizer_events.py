"""The events that owe the sizer a decision (sizer.py), read from what the book holds.

Four sources, each since ``STEP_FROM`` and never twice (a decided event carries a
marker in ``input_changes``):

1. A catalyst closed met or missed (a readout, an approval, a refusal, an acceptance)
   on an asset with stated odds, that no stated legs priced: the stepper found none to
   apply. Tied by window or by words it is not here (stage 0 holds those).
2. A result held because of what kind of result it is (an interim look, a cohort, a
   subgroup, a secondary endpoint, a non-inferiority miss, a Phase 2 part): the
   catalyst stays open, and the sizer decides what it is worth.
3. A regulatory event read the same hour from the company's own release or filing
   (regulatory_events.py): an approval, a complete response letter, an acceptance.
4. A class read-through (class_readthrough.py): a readout for one drug, owed by the other
   modelled drugs of its mechanism and therapeutic area, at most 5 points on their odds.
   ER_TOOL_CLASS_READTHROUGH=0 turns it off.

Each comes with its document: the text kept for its event, the filing body, or the
reader's quote and opening.
"""
from __future__ import annotations

import re
import sqlite3

import catalyst_outcomes
import events

# Holds about what kind of result it is, which the sizer sizes; every other hold is
# about which study it is, and stays with a person.
KIND_HOLDS = ("the reader reports", "the quoted result is a", "non-inferiority endpoint missed",
              "the result is stated for part of a study", "a Phase 2 result from a Phase 2/3")
# The resolver's own pattern: a release's accession ("news:396") carries a colon, and
# read to the first one it was "news", so the sizer found no document for it.
_REF = catalyst_outcomes._READOUT_REF
_PHASE = re.compile(r"\bPhase\s*(\d)", re.I)


def _document(conn, accession: str | None, key: str | None) -> tuple:
    """(quote, document, event_date) for a stored result."""
    quote = doc = day = None
    if accession:
        r = conn.execute("SELECT quote, lead, event_date FROM trial_readouts WHERE accession = ?",
                         (accession,)).fetchone()
        if r:
            quote, doc, day = r["quote"], " ".join(filter(None, (r["quote"], r["lead"]))), r["event_date"]
        body = conn.execute("SELECT text FROM filing_sections WHERE accession = ? LIMIT 1",
                            (accession,)).fetchone()
        if body and body[0]:
            doc = body[0]
    if key:
        try:
            kept = conn.execute("SELECT text FROM documents WHERE event_id = ? ORDER BY"
                                " fetched_at DESC LIMIT 1", (key,)).fetchone()
            if kept:
                doc = kept[0]
        except sqlite3.Error:
            pass
    return quote, doc, day


def _kind(cat: dict, outcome: str) -> str | None:
    t = cat["catalyst_type"]
    if t == "data readout":
        m = _PHASE.search(cat["title"] or "")
        return "phase2" if m and m.group(1) == "2" else "readout_final"
    if t in ("PDUFA", "regulatory decision"):
        return "approval" if outcome == "met" else "crl"
    if t == "regulatory submission" and outcome == "met":
        return "filing_accepted"
    return None


def pending(conn, since: str) -> list:
    out = []
    try:
        closed = conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.outcome, res.event_id, res.evidence,
                       res.event_date, c.catalyst_type, c.title, c.asset_id, co.ticker,
                       COALESCE(a.brand_name, a.generic_name) AS asset_name
                  FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                  JOIN companies co ON co.id = c.company_id
                  LEFT JOIN assets a ON a.id = c.asset_id
                 WHERE res.outcome IN ('met', 'missed') AND c.status = res.outcome
                   AND res.resolved_at >= ? AND c.asset_id IS NOT NULL
                   AND {catalyst_outcomes.standing('res')}
                   AND NOT {catalyst_outcomes.tied_by_window("c")}""", (since,)).fetchall()
    except sqlite3.Error:
        return []
    for r in closed:
        if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND key = 'pos'"
                            " AND scenario = 'base'", (r["asset_id"],)).fetchone():
            continue          # derived odds read the closed catalyst themselves
        if conn.execute("SELECT 1 FROM assumption_edits WHERE trigger_ref = ? AND reason = 'readout'",
                        (f"catalyst:{r['catalyst_id']}",)).fetchone():
            continue          # the stated legs answered it
        # The stepper decides first: stated legs, where they price the event, are the
        # analyst's own sizing. Only its recorded nil hands the event to the model.
        if not conn.execute("SELECT 1 FROM input_changes WHERE rule_id = 'legs_step'"
                            " AND catalyst_id = ? AND status = 'nil'", (r["catalyst_id"],)).fetchone():
            continue
        kind = _kind(dict(r), r["outcome"])
        if kind is None:
            continue
        ref = _REF.match(r["evidence"] or "")
        acc = ref.group(1) if ref else None
        key = r["event_id"] or f"resolution:{r['id']}"
        quote, doc, day = _document(conn, acc, r["event_id"])
        out.append({"event_id": key, "kind": kind, "ticker": r["ticker"],
                    "asset_id": r["asset_id"], "asset_name": r["asset_name"],
                    "catalyst_id": r["catalyst_id"],
                    "outcome": "positive" if r["outcome"] == "met" else "negative",
                    "quote": quote or r["evidence"], "document": doc or r["evidence"],
                    "event_date": r["event_date"] or day})
    for r in conn.execute(
            """SELECT res.id, res.catalyst_id, res.evidence, res.event_date, res.event_id,
                      c.asset_id, c.title, co.ticker, COALESCE(a.brand_name, a.generic_name) AS asset_name
                 FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                 JOIN companies co ON co.id = c.company_id
                 LEFT JOIN assets a ON a.id = c.asset_id
                WHERE res.outcome = 'held' AND res.resolved_at >= ? AND c.asset_id IS NOT NULL""",
            (since,)).fetchall():
        ev = r["evidence"] or ""
        if not any(k in ev for k in KIND_HOLDS):
            continue
        if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND key = 'pos'"
                            " AND scenario = 'base'", (r["asset_id"],)).fetchone():
            continue
        ref = _REF.match(ev)
        acc = ref.group(1) if ref else None
        outcome = "positive" if ": met" in ev[:200] else "negative" if ": missed" in ev[:200] else None
        key = r["event_id"] or events.for_readout(conn, acc) or f"resolution:{r['id']}"
        quote, doc, day = _document(conn, acc, key)
        out.append({"event_id": key, "kind": "readout_partial", "ticker": r["ticker"],
                    "asset_id": r["asset_id"], "asset_name": r["asset_name"],
                    "catalyst_id": r["catalyst_id"], "outcome": outcome,
                    "quote": quote or ev, "document": doc or ev,
                    "event_date": r["event_date"] or day})
    try:
        import regulatory_events
        out.extend(regulatory_events.pending(conn, since))
    except (ImportError, sqlite3.Error):
        pass
    # 4. Class read-through: each result above, sized on the other modelled drugs of
    # its mechanism and area (class_readthrough.py; ER_TOOL_CLASS_READTHROUGH=0 is off).
    try:
        import class_readthrough
        out.extend(class_readthrough.pending(conn, since))
    except (ImportError, sqlite3.Error):
        pass
    return out
