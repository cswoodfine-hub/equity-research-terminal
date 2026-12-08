"""The events every study here reads: each clinical result since mid-2024, once.

Two sources, merged:

- **A, the resolved calendar.** A data readout the book closed met or missed, between
  15 July 2024 (the first day London Strategic Edge holds option Greeks) and 27 November
  2026 (so a day after it has a close in the book). Registry-dated closures are left out:
  their date is a primary completion, not an announcement.
- **B, every signed result read.** A ``trial_readouts`` row the reader marked positive or
  negative in the same span, the day the market saw the document.

A B row on the same company within ``MERGE_DAYS`` of an A row is the same news, and the
pair is one event dated by the earlier of the two with A's outcome. Twin studies closed
on one day are one event. Each event carries the odds the book's own rule gives the
transition its readout settles (``pos_granular``'s area chain: Phase 3 to filing for a
Phase 3 result, Phase 2 to Phase 3 for a Phase 2), which are fixed published rates and so
carry no hindsight, and, where the book's call log had begun (9 October 2026), the gate
call it recorded the day before.

Writes ``STORE/panel.json``. Reads the book; writes nothing to it.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import sys

from lse import ROOT, STORE

sys.path.insert(0, str(ROOT / "backend"))
import pos_granular  # noqa: E402
import product_areas  # noqa: E402

START, END = "2024-07-15", "2026-11-27"
MERGE_DAYS = 3
GATE = {1: "p1_to_p2", 2: "p2_to_p3", 3: "p3_to_nda"}
_PHASE = re.compile(r"\bPhase\s*(\d)", re.I)


def _phase(text):
    m = _PHASE.search(text or "")
    return int(m.group(1)) if m else None


def _days(a: str, b: str) -> int:
    return abs((dt.date.fromisoformat(a[:10]) - dt.date.fromisoformat(b[:10])).days)


def build(book: str) -> list[dict]:
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    companies = {r["id"]: dict(r) for r in conn.execute(
        "SELECT id, ticker, us_adr_ticker, primary_exchange FROM companies")}
    a_rows = [dict(r) for r in conn.execute(
        """SELECT r.catalyst_id, r.outcome, substr(r.event_date, 1, 10) AS day, r.source,
                  k.asset_id, k.title, k.company_id, k.description AS nct
             FROM catalyst_resolutions r JOIN catalysts k ON k.id = r.catalyst_id
            WHERE r.outcome IN ('met', 'missed') AND k.catalyst_type = 'data readout'
              AND r.event_date BETWEEN ? AND ? AND r.source != 'trial_readouts:registry'
            ORDER BY r.event_date""", (START, END + " 23:59"))]
    b_rows = [dict(r) for r in conn.execute(
        """SELECT accession, company_id, drug, phase, outcome, event_date AS day, source_url
             FROM trial_readouts WHERE outcome IN ('positive', 'negative')
              AND event_date BETWEEN ? AND ? ORDER BY event_date""", (START, END))]
    events: list[dict] = []
    for a in a_rows:
        same = next((e for e in events if e["company_id"] == a["company_id"]
                     and e["day"] == a["day"] and "A" in e["panel"]), None)
        if same:
            same["catalyst_ids"].append(a["catalyst_id"])
            if a["outcome"] == "missed":
                same["mixed"] = same["mixed"] or same["outcome"] == "met"
            continue
        events.append({"company_id": a["company_id"], "day": a["day"],
                       "outcome": a["outcome"], "panel": "A",
                       "catalyst_ids": [a["catalyst_id"]], "asset_id": a["asset_id"],
                       "phase": _phase(a["title"]), "title": a["title"], "nct": a["nct"],
                       "drug": None, "accessions": [], "mixed": False,
                       "date_source": a["source"]})
    for b in b_rows:
        match = next((e for e in events if e["company_id"] == b["company_id"]
                      and _days(e["day"], b["day"]) <= MERGE_DAYS), None)
        if match:
            if "B" not in match["panel"]:
                match["panel"] += "B"
            match["accessions"].append(b["accession"])
            match["drug"] = match["drug"] or b["drug"]
            if b["day"] < match["day"]:
                match["day"] = b["day"]
            if match["phase"] is None and b["phase"] is not None:
                match["phase"] = int(b["phase"])
            continue
        events.append({"company_id": b["company_id"], "day": b["day"],
                       "outcome": "met" if b["outcome"] == "positive" else "missed",
                       "panel": "B", "catalyst_ids": [], "asset_id": None,
                       "phase": int(b["phase"]) if b["phase"] is not None else None,
                       "title": None, "nct": None, "drug": b["drug"],
                       "accessions": [b["accession"]], "mixed": False,
                       "date_source": "reader"})
    table = pos_granular.transitions()
    for i, e in enumerate(sorted(events, key=lambda e: (e["day"], e["company_id"]))):
        co = companies[e["company_id"]]
        e["id"] = i + 1
        e["ticker"] = co["ticker"]
        e["underlying"] = co["us_adr_ticker"] or co["ticker"]
        if e["asset_id"] is None and e["drug"]:
            row = conn.execute(
                """SELECT id FROM assets WHERE owner_company_id = ? AND
                       (lower(?) LIKE '%' || lower(generic_name) || '%'
                        OR lower(?) LIKE '%' || lower(brand_name) || '%'
                        OR lower(generic_name) LIKE '%' || lower(?) || '%')
                     AND length(coalesce(generic_name, brand_name, '')) >= 4 LIMIT 1""",
                (e["company_id"], e["drug"], e["drug"], e["drug"])).fetchone()
            e["asset_id"] = row["id"] if row else None
        area = product_areas.area_for(conn, e["asset_id"]) if e["asset_id"] else None
        gate = GATE.get(e["phase"])
        point = None
        if gate:
            point, _used, label = pos_granular._area_chain(table, area, (gate,))
            e["base_area"] = label
        e["base_gate"], e["base_p"] = gate, point
        e["book_gate"] = None
        if e["asset_id"]:
            g = conn.execute(
                """SELECT as_of, catalyst_id, gate, p_gate, per_share_now, per_share_success,
                          per_share_failure, price FROM gate_calls
                    WHERE asset_id = ? AND as_of < ? ORDER BY as_of DESC LIMIT 1""",
                (e["asset_id"], e["day"])).fetchone()
            if g and g["price"] and None not in (g["p_gate"], g["per_share_now"],
                                                  g["per_share_success"],
                                                  g["per_share_failure"]):
                e["book_gate"] = dict(g)
    conn.close()
    return sorted(events, key=lambda e: e["id"])


if __name__ == "__main__":
    book = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db")
    rows = build(book)
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / "panel.json").write_text(json.dumps(rows, indent=1, default=str))
    by = {}
    for r in rows:
        by[r["panel"]] = by.get(r["panel"], 0) + 1
    print(len(rows), "events", by, "met", sum(r["outcome"] == "met" for r in rows),
          "missed", sum(r["outcome"] == "missed" for r in rows),
          "with base odds", sum(r["base_p"] is not None for r in rows),
          "with a book gate call", sum(bool(r["book_gate"]) for r in rows),
          "mixed", sum(r["mixed"] for r in rows))
