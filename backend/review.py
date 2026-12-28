"""Every automatic write waits for a person, and each rule keeps its error count.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md. The book's one automatic
odds step before 2026-12-08 misread a dose cohort and stood for 14 days: nothing after
an automatic write asked anyone to look. Now:

- ``unreviewed`` lists every automatic close (a met or missed the resolver or the
  landing made) and every step a rule applied (``input_changes``) since ``SINCE`` that
  no person has marked. Book and data shows the count; the watch notifies on each. It
  also lists, whatever their date, the readout windows that closed with nothing seen on
  a drug not yet approved (``silent_windows``), which closed without asking anyone.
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


# The basis of a gate held because its release named several studies and the reader
# recorded one outcome a release (catalyst_outcomes._hold_several).
SEVERAL_BASIS = "an announcement that names several studies of the drug"
PER_STUDY_HELD = "an announced result read study by study, held for a person"


def _read_per_study(conn, res) -> bool:
    """Whether a gate held whole for a release that named several studies has since had
    that release read study by study (study_outcomes.py), so the question the hold put
    to a person is answered study by study: stated (the resolver closes it, and the
    close is listed), not stated or restated (nothing to settle), or held again with its
    own reason (that newer hold is listed instead)."""
    import catalyst_outcomes
    import study_outcomes
    if not str(res["basis"] or "").startswith(SEVERAL_BASIS):
        return False
    # The accession runs to the colon before a space: a release's is "news:396".
    ref = catalyst_outcomes._READOUT_REF.match(res["evidence"] or "")
    nct = (res["description"] or "").split(" | ")[0]
    row = study_outcomes.rows_for(conn, ref.group(1)).get(nct) if ref and nct else None
    if row is None:
        return False
    if row["status"] != "held":
        return True
    return conn.execute("SELECT 1 FROM catalyst_resolutions WHERE catalyst_id = ?"
                        " AND outcome = 'held' AND basis LIKE ? LIMIT 1",
                        (res["catalyst_id"], PER_STUDY_HELD + "%")).fetchone() is not None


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
                          res.resolved_at, res.evidence, co.ticker, c.title,
                          c.description FROM catalyst_resolutions res
                     JOIN catalysts c ON c.id = res.catalyst_id
                     JOIN companies co ON co.id = c.company_id
                    WHERE ((res.automated = 1 AND res.outcome IN ('met', 'missed', 'held'))
                           OR (res.outcome = 'unknown' AND res.source = 'registry:stopped'))
                      AND res.resolved_at >= ?
                      AND NOT EXISTS (SELECT 1 FROM reviews v
                                       WHERE v.item_key = 'resolution:' || res.id)
                    ORDER BY res.id DESC""", (since,)):
            if r["outcome"] == "held" and _read_per_study(conn, r):
                continue
            out.append({"key": f"resolution:{r['id']}", "kind": "close",
                        "ticker": r["ticker"], "catalyst_id": r["catalyst_id"],
                        "rule": r["source"],
                        "what": (f"{r['title']} waits for a person: {r['basis']}"
                                 if r["outcome"] == "held"
                                 else f"{r['title']} closed {r['outcome']}"),
                        "at": r["resolved_at"]})
    except sqlite3.Error:
        return []
    return out + _silent(conn)


def _silent(conn) -> list:
    """Readout windows that closed with nothing seen on a drug not yet approved
    (silent_windows.py; audit FR-8), each with the value on the drug's odds and any
    sentence a filing has since stated. Whatever their date: nobody was asked when they
    closed. Those at the drug's own gate first. A failure here must not take the list of
    automatic writes down with it."""
    try:
        import silent_windows
        got = silent_windows.build(conn)["items"]
    except Exception:                                              # noqa: BLE001
        return []
    got.sort(key=lambda i: (not (i["at_gate"] and i["pivotal"]), -(i["rnpv"] or 0.0)))
    return [{"key": i["key"], "kind": "silent", "ticker": i["ticker"],
             "catalyst_id": i["catalyst_id"], "rule": i["source"],
             "what": f"{i['name']}: {i['why']}", "at": i["closed"]} for i in got]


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


# --- review marks travel with the Mac's other decisions ------------------------------
#
# A mark is a row in this book only, and the daily swap replaces the book, so until
# 2026-12-10 every verdict given on the Mac was lost at 06:00 and the list came back
# whole. A change is the same row in both books (its content key). A resolution is not:
# each book numbers its own, so it travels as what it is, the company, the catalyst's
# title and expected date, the outcome, the source and the event date, the same identity
# local_edits gives a resolution.

def travelling(conn) -> list:
    """Every mark in this book, keyed so another book can find the same item."""
    out = []
    try:
        for r in conn.execute("SELECT * FROM reviews ORDER BY item_key"):
            mark = {"verdict": r["verdict"], "reviewed_at": r["reviewed_at"],
                    "reviewed_by": r["reviewed_by"], "note": r["note"]}
            kind, _, ref = (r["item_key"] or "").partition(":")
            if kind == "change":
                out.append({**mark, "kind": "change", "change_key": ref})
            elif kind == "resolution":
                row = conn.execute(
                    """SELECT co.ticker, c.title, c.expected_date, res.outcome, res.source,
                              res.event_date FROM catalyst_resolutions res
                         JOIN catalysts c ON c.id = res.catalyst_id
                         JOIN companies co ON co.id = c.company_id WHERE res.id = ?""",
                    (ref,)).fetchone()
                if row is not None:
                    out.append({**mark, "kind": "resolution", **dict(row)})
    except sqlite3.Error:
        return []
    return out


def apply_travelled(conn, marks: list) -> int:
    """Each mark onto the item this book holds, where it has one and no mark of its own:
    a verdict given here first stands."""
    added = 0
    for m in marks:
        keys = []
        try:
            if m.get("kind") == "change" and m.get("change_key"):
                if conn.execute("SELECT 1 FROM input_changes WHERE change_key = ?",
                                (m["change_key"],)).fetchone():
                    keys = ["change:" + m["change_key"]]
            elif m.get("kind") == "resolution":
                keys = ["resolution:%d" % r[0] for r in conn.execute(
                    """SELECT res.id FROM catalyst_resolutions res
                         JOIN catalysts c ON c.id = res.catalyst_id
                         JOIN companies co ON co.id = c.company_id
                        WHERE co.ticker = ? AND c.title = ?
                          AND IFNULL(c.expected_date, '') = IFNULL(?, '')
                          AND res.outcome = ? AND IFNULL(res.source, '') = IFNULL(?, '')
                          AND IFNULL(res.event_date, '') = IFNULL(?, '')""",
                    (m.get("ticker"), m.get("title"), m.get("expected_date"),
                     m.get("outcome"), m.get("source"), m.get("event_date")))]
            for key in keys:
                added += conn.execute(
                    "INSERT OR IGNORE INTO reviews (item_key, verdict, reviewed_at,"
                    " reviewed_by, note) VALUES (?, ?, ?, ?, ?)",
                    (key, m.get("verdict"), m.get("reviewed_at") or events.now(),
                     m.get("reviewed_by"), m.get("note"))).rowcount
        except sqlite3.Error:
            continue
    return added
