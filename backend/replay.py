"""Put past results through today's tie rules, and set the answer beside what happened.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md. Nothing could test a rule
on past news before it went live. This replays every signed result the readers stored
over a span of days through the tie a close must pass now
(``catalyst_outcomes.tie_hold``), against the study each was closed on or names, and
reads the ledger for what actually became of it: closed by which rule, still standing
or reopened by a person. Read-only: the book is opened ``mode=ro`` and nothing is
written anywhere.

What it answers, for a rule change: of the closes made, how many the rules would now
hold; of the closes a person later reopened (the known errors), how many they would
now catch; and which closes that stand they would now hold, the price of the change in
clicks.

It replays the tie, not the reading: the results are the ones the readers stored then.
Replaying the reading as well, a past day's documents through the reader with the clock
set to that day, needs the documents (kept from 2026-12-08, migration 125) and the
clock threaded through trial_readouts, press_readouts and pdufa; until then the reading
is measured on hand labels by reader_eval.py.

    backend/.venv/bin/python backend/replay.py 2026-10-01 2026-12-08
"""
from __future__ import annotations

import json
import sqlite3
import sys

import catalyst_outcomes
import db
import study_outcomes


def _ro(db_path=None):
    path = db.version(db_path)[0]
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def replay(start: str, end: str, conn=None) -> dict:
    """Every signed stored result dated in [start, end] through today's tie."""
    own = conn is None
    conn = conn or _ro()
    rows = []
    try:
        results = [dict(r) for r in conn.execute(
            """SELECT * FROM trial_readouts WHERE outcome IN ('positive', 'negative')
                AND event_date BETWEEN ? AND ? ORDER BY event_date""", (start, end))]
        for r in results:
            # Exactly this result: "readout news:3%" also took news:396's closes, and a
            # release's address with "%" after it took a longer address's.
            ref = catalyst_outcomes.readout_like(r["accession"])
            closes = [dict(x) for x in conn.execute(
                """SELECT res.id, res.catalyst_id, res.outcome, res.source, res.basis,
                          c.description, c.title, c.company_id,
                          EXISTS (SELECT 1 FROM catalyst_resolutions o
                                   WHERE o.catalyst_id = res.catalyst_id
                                     AND o.outcome = 'reopened' AND o.id > res.id) AS reopened
                     FROM catalyst_resolutions res JOIN catalysts c ON c.id = res.catalyst_id
                    WHERE res.outcome IN ('met', 'missed')
                      AND (res.evidence LIKE ? OR (? IS NOT NULL AND res.evidence LIKE ?))""",
                (ref, r.get("source_url"), f"{r.get('source_url')}: %"))]
            if not closes:
                continue
            for c in closes:
                nct = (c["description"] or "").split(" | ")[0] or None
                window = (c["source"] == "trial_readouts" and (
                    str(c["basis"]).startswith("an announced result for the same company")
                    or "singled out by tokens" in str(c["basis"])))
                phase = catalyst_outcomes._phase_of(c["title"])
                if window:
                    why = "held: the window rule or a tie by words"
                elif c["basis"] == catalyst_outcomes.PER_STUDY_BASIS:
                    # A close made study by study is replayed on the study's own read:
                    # its sentence and its outcome, not the release's (study_outcomes.py).
                    per = study_outcomes.rows_for(conn, r["accession"])
                    mine = per.get(nct)
                    why = ("held: the per-study read is not on file" if mine is None else
                           f"held: {mine.get('reason')}" if mine["status"] != "stated" else
                           catalyst_outcomes.study_tie(
                               conn, r, mine,
                               catalyst_outcomes.stated_alike(per, mine["outcome"]) | {nct},
                               phase, c["title"]))
                else:
                    why = catalyst_outcomes.tie_hold(conn, c["company_id"], r, nct, phase,
                                                     c["title"])
                rows.append({"accession": r["accession"], "event_date": r["event_date"],
                             "catalyst_id": c["catalyst_id"], "study": nct,
                             "closed": c["outcome"], "by": c["source"],
                             "reopened": bool(c["reopened"]),
                             "now": "hold" if why else "close", "why": why})
    finally:
        if own:
            conn.close()
    reopened = [x for x in rows if x["reopened"]]
    standing = [x for x in rows if not x["reopened"]]
    return {"span": [start, end], "closes": len(rows),
            "now_held": sum(x["now"] == "hold" for x in rows),
            "errors_on_record": len(reopened),
            "errors_now_caught": sum(x["now"] == "hold" for x in reopened),
            "standing_now_held": [f"{x['catalyst_id']} {x['study']}: {x['why']}"
                                  for x in standing if x["now"] == "hold"],
            "rows": rows}


if __name__ == "__main__":
    got = replay(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
    print(json.dumps({k: v for k, v in got.items() if k != "rows"}, indent=1))
