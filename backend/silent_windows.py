"""Readout windows that closed with nothing seen, on drugs not yet approved (audit FR-8).

The calendar closes a readout "unknown" when its window passes and no result was read:
no announcement and no registry move 45 days after the window, or a filing inside the
window in which the reader found no result. That is silence, not a result, so the drug
keeps its pre-readout odds. Until 2026-12-28 nobody was asked: ``review.unreviewed``
listed an "unknown" only where the registry had stopped the study, and the results check
names a result read and not applied, never a result never read. AbbVie's AFFIRM and
CERVINO stayed pending for months that way (PR #76).

``rows`` lists each such window with the value that rides on the drug's odds, and says
two things about the study that decide how much the silence matters:

- **at the gate**: the study is at the drug's own phase or later. A Phase 2 study that
  closes silently on a Phase 3 drug (MariTide's diabetes study, 30bn of the 62bn the
  audit quoted) does not carry the Phase 3 odds.
- **pivotal**: not an extension, a rollover, a long-term follow-up or a long-term safety
  study by its registry title and primary outcome (``extension_studies.cannot_carry``).

``leads`` sweeps what the company has filed since the start of the window's year for a
sentence that states a result and names the drug or the study: the MD&A of its 10-K and
10-Qs, and for a foreign filer its 20-F's financial review and its 6-Ks (the method of
PR #76 and #77, by the drug's names as well as the study's, since a Phase 2 study
rarely has an acronym). A lead closes nothing: it points a person to the sentence.

A window is answered by a later met, missed or reopening on its catalyst, or by a
person's mark on the review list (``resolution:<id>``).

Reads; never writes, and never fetches.

    backend/.venv/bin/python backend/silent_windows.py [TICKER ...]
"""
from __future__ import annotations

import sqlite3

import catalyst_outcomes
import extension_studies
import filed_results

# The closes that are silence: the calendar's two rules and the Phase 1 backfill's "read
# out or ended with no met or missed on file". A stopped study is listed already.
SOURCES = ("calendar", "phase1:held")
_RANK = {"Phase 1": 1, "Phase 1/2": 2, "Phase 2": 3, "Phase 2/3": 4, "Phase 3": 5,
         "Phase 4": 6}
# Where a company's own account of its results is filed.
_SWEEP = (("10-K", "mdna"), ("10-Q", "mdna"), ("20-F", "financial_review"),
          ("6-K", "exhibit"), ("6-K", "body"))


def _unapproved(conn, asset_id: int) -> dict | None:
    """The drug's name and phase where it is modelled, not on sale and not retired."""
    row = conn.execute(
        """SELECT a.id, COALESCE(a.generic_name, a.brand_name) AS name, a.generic_name,
                  a.brand_name, a.internal_code, a.is_marketed,
                  (SELECT MAX(ai.phase) FROM asset_indications ai WHERE ai.asset_id = a.id
                     AND ai.is_lead = 1) AS phase
             FROM assets a WHERE a.id = ?""", (asset_id,)).fetchone()
    if row is None or row["is_marketed"]:
        return None
    if conn.execute("SELECT 1 FROM retired_programmes WHERE asset_id = ?",
                    (asset_id,)).fetchone():
        return None
    if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
                        " LIMIT 1", (asset_id,)).fetchone():
        return None
    return dict(row)


def _value(conn, asset_id: int) -> dict:
    """{pos, rnpv, npv} of the drug at the owner's share, in the company's reporting
    currency, from the forecast as it stands; empty where it cannot be built."""
    import forecast_view
    try:
        state = forecast_view._legs_state(conn, asset_id)
    except Exception:                                              # noqa: BLE001
        return {}
    built = state.get("built")
    if not built:
        return {}
    share = state.get("share")
    share = 1.0 if share is None else share
    return {"pos": built.get("pos"), "rnpv": (built.get("rnpv") or 0.0) * share,
            "npv": (built.get("npv") or 0.0) * share, "phase": (built.get("phase"))}


def rows(conn, valued: bool = True) -> list:
    """Each unanswered silent close of a data readout on a drug not yet approved, the
    largest value first. ``valued`` False skips the forecasts (no pos, rnpv or npv)."""
    out = []
    marks = ",".join("?" * len(SOURCES))
    try:
        found = conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.source, res.basis, res.resolved_at,
                       cat.title, cat.description, cat.source_url, cat.expected_date,
                       cat.asset_id AS own_asset, co.ticker, co.id AS company_id
                  FROM catalyst_resolutions res JOIN catalysts cat ON cat.id = res.catalyst_id
                  JOIN companies co ON co.id = cat.company_id
                 WHERE res.outcome = 'unknown' AND cat.status = 'unknown'
                   AND cat.catalyst_type = 'data readout' AND res.source IN ({marks})
                   AND res.id = (SELECT MAX(o.id) FROM catalyst_resolutions o
                                  WHERE o.catalyst_id = res.catalyst_id
                                    AND o.outcome = 'unknown')
                   AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions o
                                    WHERE o.catalyst_id = res.catalyst_id AND o.id > res.id
                                      AND o.outcome IN ('met', 'missed',
                                                        '{catalyst_outcomes.REOPENED}'))
                 ORDER BY res.id""", SOURCES).fetchall()
    except sqlite3.Error:
        return []
    values: dict = {}
    for r in found:
        try:
            if conn.execute("SELECT 1 FROM reviews WHERE item_key = ?",
                            (f"resolution:{r['id']}",)).fetchone():
                continue
        except sqlite3.Error:
            pass
        ncts = filed_results._NCT.findall(f"{r['description'] or ''} {r['source_url'] or ''}")
        nct = ncts[0] if ncts else None
        trial = conn.execute(
            "SELECT asset_id, title, phase, overall_status, primary_completion_date, acronym,"
            "       primary_outcome FROM trials WHERE nct_id = ?", (nct,)).fetchone() \
            if nct else None
        asset_id = (trial["asset_id"] if trial and trial["asset_id"] else r["own_asset"])
        drug = _unapproved(conn, asset_id) if asset_id else None
        if drug is None:
            continue
        if valued and asset_id not in values:
            values[asset_id] = _value(conn, asset_id)
        val = values.get(asset_id) or {}
        if valued and (val.get("pos") is None or val["pos"] >= 1.0 - 1e-9):
            continue                 # no forecast, or carried as approved
        study_phase = (trial["phase"] if trial else None) or (r["title"] or "").split(",")[0]
        drug_phase = val.get("phase") or drug["phase"]
        at_gate = (_RANK.get(study_phase or "", 0) >= _RANK.get(drug_phase or "", 99)
                   if drug_phase else None)
        title = (trial["title"] if trial else None) or r["title"]
        out.append({
            "id": r["id"], "key": f"resolution:{r['id']}", "ticker": r["ticker"],
            "company_id": r["company_id"], "catalyst_id": r["catalyst_id"],
            "asset_id": asset_id, "name": drug["name"], "nct_id": nct,
            "acronym": trial["acronym"] if trial else None, "study": title,
            "study_phase": study_phase, "drug_phase": drug_phase, "at_gate": at_gate,
            "pivotal": not extension_studies.cannot_carry(
                title, trial["primary_outcome"] if trial else None),
            "status": trial["overall_status"] if trial else None,
            "completion": trial["primary_completion_date"] if trial else None,
            "expected_date": r["expected_date"], "closed": str(r["resolved_at"])[:10],
            "source": r["source"], "basis": r["basis"],
            "pos": val.get("pos"), "rnpv": val.get("rnpv"), "npv": val.get("npv")})
    out.sort(key=lambda x: (-(x["rnpv"] or 0.0), x["id"]))
    return out


def _names(conn, row: dict) -> set:
    """What a filing would call the drug or the study, lower-cased: its names and codes,
    the study's registry number and acronym."""
    names = set()
    asset = conn.execute("SELECT generic_name, brand_name, internal_code FROM assets"
                         " WHERE id = ?", (row["asset_id"],)).fetchone()
    for value in tuple(asset or ()) + (row.get("nct_id"), row.get("acronym")):
        if value and len(str(value).strip()) >= 4:
            names.add(str(value).strip().lower())
    try:
        for r in conn.execute("SELECT internal_code FROM asset_aliases WHERE asset_id = ?",
                              (row["asset_id"],)):
            if r[0] and len(r[0].strip()) >= 4:
                names.add(r[0].strip().lower())
    except sqlite3.Error:
        pass
    return names


def leads(conn, row: dict, limit: int = 3) -> list:
    """Sentences the company has filed since the start of the window's year that state a
    result and name the drug or the study, newest filing first: [{form, filed, reading,
    quote, url}]. One a filing at most."""
    names = _names(conn, row)
    since = f"{str(row.get('expected_date') or row['closed'])[:4]}-01-01"
    if not names:
        return []
    out = []
    wanted = " OR ".join("(s.form_type = ? AND s.section = ?)" for _ in _SWEEP)
    args = [x for pair in _SWEEP for x in pair]
    try:
        docs = conn.execute(
            f"""SELECT s.accession, s.form_type, s.filed_date, s.text, f.url
                  FROM filing_sections s LEFT JOIN filings f ON f.accession = s.accession
                 WHERE s.company_id = ? AND s.filed_date >= ? AND ({wanted})
                 ORDER BY s.filed_date DESC, s.id DESC""",
            (row["company_id"], since, *args)).fetchall()
    except sqlite3.Error:
        return []
    seen = set()
    for doc in docs:
        if doc["accession"] in seen:
            continue
        text = filed_results.clean(doc["text"])
        low = text.lower()
        present = [n for n in names if n in low]
        if not present:
            continue
        for sentence, _before, after in filed_results._statements(text, present):
            seen.add(doc["accession"])
            out.append({"form": doc["form_type"], "filed": doc["filed_date"],
                        "reading": filed_results.reading(f"{sentence} {after}"),
                        "quote": sentence, "url": doc["url"] or f"edgar:{doc['accession']}"})
            break
        if len(out) >= limit:
            break
    return out


def describe(row: dict, found: list | None = None) -> str:
    """One window in a sentence, as the tile and the review list print it."""
    study = row.get("acronym") or row.get("nct_id") or "a study"
    parts = [f"{row['study_phase'] or 'a'} readout of {study} closed on {row['closed']} "
             f"with nothing seen ({row['basis']})"]
    if row.get("pos") is not None:
        parts.append(f"the drug is carried at {row['pos']:.1%}"
                     + (f", worth {row['rnpv']:,.0f}mm risked" if row.get("rnpv") is not None
                        else ""))
    if row.get("at_gate") is False:
        parts.append(f"an earlier-phase study than the drug's {row['drug_phase']}, so it "
                     "does not carry the odds")
    if not row.get("pivotal"):
        parts.append("the study reads as an extension, a long-term follow-up or a safety "
                     "study")
    for lead in found or []:
        said = {"positive": "positive", "negative": "negative"}.get(lead["reading"], "a result")
        parts.append(f"the {lead['form']} of {lead['filed']} states {said} for the drug: "
                     f"{lead['quote'][:240]}")
        break
    return "; ".join(parts)


def build(conn, with_leads: bool = True) -> dict:
    """{"items": [...], "at_gate": n, "rnpv_at_gate": ...}: every unanswered silent window
    with its value, its description and, where a filing states a result, the sentence."""
    items = []
    for row in rows(conn):
        found = leads(conn, row) if with_leads else []
        items.append({**row, "leads": found, "why": describe(row, found)})
    decisive = [i for i in items if i["at_gate"] and i["pivotal"]]
    return {"items": items, "at_gate": len(decisive),
            "drugs": len({i["asset_id"] for i in items}),
            "drugs_at_gate": len({i["asset_id"] for i in decisive})}


if __name__ == "__main__":
    import sys

    import db
    conn = db.get_connection()
    got = build(conn)
    for item in got["items"]:
        if sys.argv[1:] and item["ticker"] not in sys.argv[1:]:
            continue
        flag = "GATE " if item["at_gate"] and item["pivotal"] else "     "
        print(f"{flag}{item['ticker']:6} {item['name'][:28]:<28} readout "
              f"{item['catalyst_id']}: {item['why']}")
    print(f"{len(got['items'])} windows on {got['drugs']} drugs; {got['at_gate']} at the "
          f"drug's own gate on {got['drugs_at_gate']} drugs")
