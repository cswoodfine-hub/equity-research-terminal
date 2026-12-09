"""Closing a catalyst and stepping the model are two jobs, and this is the second.

Stage 2 of docs/plans/2026-12-08-backend-for-news-pipeline.md. Until now only a landed
readout (landed_readouts) stepped the stated odds, at the moment it closed the catalyst.
A catalyst closed any other way never moved them: the resolver's named-study close, a
regulatory decision (an approval, an acceptance, a complete response letter), a
resolution carried from the other book. All three live cases on 2026-12-08 were
regulatory, and each reached the odds only through a hand edit up to 13 days later.

So the step is its own pass over the standing resolutions. For each met or missed close
recorded since ``STEP_FROM`` that carries no step yet, it asks the same resolve the
terminal's button calls (``forecast_view.resolve_catalyst``, with ``already_closed``),
which steps the stated legs where they price this catalyst and refuses, with the reason,
everywhere else. Either way the outcome is written to ``input_changes`` (migration 125)
under a key made from the event and the catalyst, so the pass is restartable: a pass
that dies after the close and before the step is finished by the next, and one already
done is never done twice, here or after the swap. A refusal is recorded as ``nil`` with
its reason: the "recorded nil" the news-to-valuation plan asks for.

Not stepped: a close the window rule or a tie by words made (held for a person since
stage 0), an unknown, anything before ``STEP_FROM`` (the past is not backfilled by a
rule), and a catalyst on no modelled asset.
"""
from __future__ import annotations

import datetime as dt
import sqlite3

import catalyst_outcomes
import db
import events

RULE_ID = "legs_step"
RULE_VERSION = "2026-12-08"
# Closes recorded before this day are the past: they are not stepped by a rule now.
STEP_FROM = "2026-12-08"


def change_key(event_key: str | None, resolution_id: int, ticker: str, catalyst_id: int) -> str:
    return f"{event_key or f'resolution:{resolution_id}'}|{RULE_ID}|{ticker}|catalyst:{catalyst_id}|pos"


def candidates(conn, since: str = STEP_FROM) -> list:
    """Standing met or missed closes since ``since`` with no step decided yet."""
    try:
        rows = conn.execute(
            f"""SELECT res.id, res.catalyst_id, res.outcome, res.event_id, res.source,
                       res.resolved_at, co.ticker, cat.asset_id
                  FROM catalyst_resolutions res
                  JOIN catalysts cat ON cat.id = res.catalyst_id
                  JOIN companies co ON co.id = cat.company_id
                 WHERE res.outcome IN ('met', 'missed') AND cat.status = res.outcome
                   AND res.resolved_at >= ? AND {catalyst_outcomes.standing('res')}
                   AND NOT {catalyst_outcomes.tied_by_window()}
                 ORDER BY res.id""", (since,)).fetchall()
    except sqlite3.OperationalError:                   # a book before migration 125
        return []
    out = []
    for r in rows:
        key = change_key(r["event_id"], r["id"], r["ticker"], r["catalyst_id"])
        if conn.execute("SELECT 1 FROM input_changes WHERE change_key = ?", (key,)).fetchone():
            continue
        # A step the landing already wrote for this catalyst counts as decided.
        if conn.execute("SELECT 1 FROM assumption_edits WHERE trigger_ref = ? AND reason ="
                        " 'readout' LIMIT 1", (f"catalyst:{r['catalyst_id']}",)).fetchone():
            _decide(conn, key, r, "applied", None, None,
                    "stepped when the readout landed (landed_readouts)")
            continue
        out.append({**dict(r), "change_key": key})
    return out


def _decide(conn, key: str, r, status: str, old, new, reason: str) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id, rule_version,
               ticker, catalyst_id, key, old_value, new_value, status, reason, created_at,
               decided_at, decided_by)
           VALUES (?, ?, ?, ?, ?, ?, 'pos', ?, ?, ?, ?, ?, ?, 'stepper')""",
        (key, r["event_id"] or f"resolution:{r['id']}", RULE_ID, RULE_VERSION, r["ticker"],
         r["catalyst_id"], old, new, status, reason[:500], events.now(), events.now()))


def run(db_path=None, since: str = STEP_FROM) -> dict:
    """Step every closed catalyst that still owes its step. Returns counts and lines."""
    import forecast_view
    conn = db.get_connection(db_path)
    try:
        todo = candidates(conn, since)
        conn.commit()
    finally:
        conn.close()
    stepped, nil, lines = 0, 0, []
    conn = db.get_connection(db_path)
    try:
        import review
        held_rule = review.demoted(conn, RULE_ID)
    finally:
        conn.close()
    for r in todo:
        if held_rule:
            # Reversed too often by a person: its writes wait for one (review.py).
            conn = db.get_connection(db_path)
            try:
                _decide(conn, r["change_key"], r, "held", None, None,
                        "the rule is demoted: a person reversed too many of its steps")
                conn.commit()
            finally:
                conn.close()
            continue
        try:
            got = forecast_view.resolve_catalyst(
                db_path, r["ticker"], r["catalyst_id"], r["outcome"],
                event_id=r["event_id"], rule_id=RULE_ID, already_closed=True)
            status, old, new = ("applied", (got or {}).get("pos_before"),
                                (got or {}).get("pos_applied")) if got else ("nil", None, None)
            reason = (f"stepped from {old} to {new} on catalyst {r['catalyst_id']} "
                      f"{r['outcome']} ({r['source']})" if got else
                      "the catalyst is on no modelled line")
        except ValueError as exc:
            status, old, new, reason = "nil", None, None, str(exc)
        except Exception as exc:                                     # noqa: BLE001
            # The forecast did not build: decided nothing, so the next pass asks again.
            lines.append(f"{r['ticker']} catalyst {r['catalyst_id']}: "
                         f"{type(exc).__name__}: {exc}"[:200])
            continue
        conn = db.get_connection(db_path)
        try:
            _decide(conn, r["change_key"], r, status, old, new, reason)
            if status == "applied":
                events.mark_applied(conn, r["event_id"])
            conn.commit()
        finally:
            conn.close()
        stepped += status == "applied"
        nil += status == "nil"
        if status == "applied":
            lines.append(f"{r['ticker']}: {reason}")
    return {"stepped": stepped, "nil": nil, "lines": lines}


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=1))
