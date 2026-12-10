"""Every automatic write waits for a person, and each rule keeps its error count.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md. The book's one automatic
odds step before 2026-12-08 misread a dose cohort and stood for 14 days: nothing after
an automatic write asked anyone to look. Now:

- ``unreviewed`` lists every automatic close (a met or missed the resolver or the
  landing made) and every step a rule applied (``input_changes``) since ``SINCE`` that
  no person has marked. Book and data shows the count; the watch notifies on each.
- ``mark`` records a person's verdict: it stands, or it was reversed.
- ``record`` is each rule's tally: applied, reviewed, reversed. A rule reversed at
  least ``DEMOTE_AT`` times and in more than ``DEMOTE_RATE`` of its reviewed writes is
  demoted: the stepper holds its writes instead of applying them.
"""
from __future__ import annotations

import sqlite3

import events

SINCE = "2026-12-08"
DEMOTE_AT = 2
DEMOTE_RATE = 0.2


def unreviewed(conn, since: str = SINCE) -> list:
    out = []
    try:
        for r in conn.execute(
                """SELECT ic.change_key, ic.ticker, ic.catalyst_id, ic.rule_id, ic.old_value,
                          ic.new_value, ic.reason, ic.decided_at, ic.status FROM input_changes ic
                    WHERE ic.status IN ('applied', 'held') AND ic.key != '*'
                      AND ic.created_at >= ?
                      AND NOT EXISTS (SELECT 1 FROM reviews v
                                       WHERE v.item_key = 'change:' || ic.change_key)
                    ORDER BY ic.created_at DESC""", (since,)):
            out.append({"key": "change:" + r["change_key"],
                        "kind": "step" if r["status"] == "applied" else "waiting",
                        "ticker": r["ticker"], "catalyst_id": r["catalyst_id"],
                        "rule": r["rule_id"], "what": r["reason"], "at": r["decided_at"]})
        for r in conn.execute(
                """SELECT res.id, res.catalyst_id, res.outcome, res.source, res.basis,
                          res.resolved_at, co.ticker, c.title FROM catalyst_resolutions res
                     JOIN catalysts c ON c.id = res.catalyst_id
                     JOIN companies co ON co.id = c.company_id
                    WHERE ((res.automated = 1 AND res.outcome IN ('met', 'missed', 'held'))
                           OR (res.outcome = 'unknown' AND res.source = 'registry:stopped'))
                      AND res.resolved_at >= ?
                      AND NOT EXISTS (SELECT 1 FROM reviews v
                                       WHERE v.item_key = 'resolution:' || res.id)
                    ORDER BY res.id DESC""", (since,)):
            out.append({"key": f"resolution:{r['id']}", "kind": "close",
                        "ticker": r["ticker"], "catalyst_id": r["catalyst_id"],
                        "rule": r["source"],
                        "what": (f"{r['title']} waits for a person: {r['basis']}"
                                 if r["outcome"] == "held"
                                 else f"{r['title']} closed {r['outcome']}"),
                        "at": r["resolved_at"]})
    except sqlite3.Error:
        return []
    return out


def mark(conn, key: str, verdict: str, by: str | None = None, note: str | None = None) -> None:
    if verdict not in ("stands", "reversed"):
        raise ValueError("verdict is stands or reversed")
    conn.execute("INSERT OR REPLACE INTO reviews (item_key, verdict, reviewed_at, reviewed_by,"
                 " note) VALUES (?, ?, ?, ?, ?)", (key, verdict, events.now(), by, note))


def record(conn) -> dict:
    """{rule: {applied, reviewed, reversed, demoted}} over every automatic write."""
    out: dict = {}
    try:
        for r in conn.execute(
                """SELECT ic.rule_id AS rule, COUNT(*) n,
                          SUM(v.item_key IS NOT NULL) reviewed,
                          SUM(v.verdict = 'reversed' OR ic.status = 'reversed') reversed
                     FROM input_changes ic LEFT JOIN reviews v
                       ON v.item_key = 'change:' || ic.change_key
                    WHERE ic.status IN ('applied', 'reversed') AND ic.key != '*'
                    GROUP BY ic.rule_id"""):
            out[r["rule"]] = {"applied": r["n"], "reviewed": r["reviewed"] or 0,
                              "reversed": r["reversed"] or 0}
        for r in conn.execute(
                """SELECT res.source AS rule, COUNT(*) n, SUM(v.item_key IS NOT NULL) reviewed,
                          SUM(v.verdict = 'reversed' OR EXISTS (
                              SELECT 1 FROM catalyst_resolutions o
                               WHERE o.catalyst_id = res.catalyst_id AND o.outcome = 'reopened'
                                 AND o.id > res.id)) reversed
                     FROM catalyst_resolutions res LEFT JOIN reviews v
                       ON v.item_key = 'resolution:' || res.id
                    WHERE res.automated = 1 AND res.outcome IN ('met', 'missed')
                    GROUP BY res.source"""):
            out[r["rule"]] = {"applied": r["n"], "reviewed": r["reviewed"] or 0,
                              "reversed": r["reversed"] or 0}
    except sqlite3.Error:
        return {}
    for v in out.values():
        base = max(v["reviewed"], v["reversed"])
        v["demoted"] = bool(v["reversed"] >= DEMOTE_AT and base
                            and v["reversed"] / base > DEMOTE_RATE)
    return out


def demoted(conn, rule_id: str) -> bool:
    return bool(record(conn).get(rule_id, {}).get("demoted"))
