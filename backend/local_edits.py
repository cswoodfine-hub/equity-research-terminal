"""The route up from this Mac to the published book: hand edits and readout resolutions.

The scheduled run builds the published book from the seed files and its own history and
reads nothing the analyst's machine wrote, so a value corrected by hand in the terminal,
or a readout the hourly watch resolved on the Mac, stayed on the Mac. On 2026-12-04 five
such values separated the two books: BEACON had met its endpoint (Beam, 2026-11-10) and
BEAM-101 had stepped to its success odds on the Mac while the published book still held
the readout pending; Vertex's debt weight, re-struck from its 10-Q after the $4.5bn term
loan, was still the published book's "near-zero debt" placeholder; and two corrected
anchors (Foundayo, rilvegostomig) never reached it, because the seed reconcile cannot
correct a row it does not own. The Mac's daily sync (deploy/sync_book.py) refuses to
overwrite them, so the two books could not meet.

Two committed files carry them, keyed by name rather than id so they survive a rebuild:

- ``data/local_edits.csv``: every assumption row whose latest write on this Mac was not
  a seed load, at its current value, with who changed it, why and when.
- ``data/local_resolutions.csv``: every readout resolution on this Mac, by the company,
  the catalyst's title and its expected date.

``export`` writes them from this Mac's book (``make export-edits``). ``apply`` is run by
the refresh after the seeds load: an edit is written only where the published value
differs, through ``assumptions.save`` so the ledger records it, and a resolution closes
a catalyst only while it is still pending. Both are idempotent. A row naming an asset,
indication or catalyst the book does not hold is skipped and counted, never guessed.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import tempfile
import sqlite3

import announced_readouts
import assumption_log
import assumptions as assumptions_module
import catalyst_outcomes
import db
import events

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
EDITS = DATA / "local_edits.csv"
RESOLUTIONS = DATA / "local_resolutions.csv"
# The writes a seed load makes, which the seed files carry already.
SEEDED = ("initial_seed", "seed_correction", "seed_retraction")
# The sources of an "unknown" a rule made from dates alone, with no result read: the
# calendar's (no announced result and no registry move inside the window) and the Phase 1
# backfill's hold of 2026-12-10. Where a book holds such a readout open, its dates have
# moved since, and they stand (apply_resolutions).
AUTOMATIC_UNKNOWN = ("calendar", "phase1:held")
EDIT_FIELDS = ("ticker", "asset", "indication", "region", "scenario", "key", "year",
               "value", "text_value", "unit", "source", "note", "reason", "changed_by",
               "changed_at", "rationale",
               # Since 2026-12-08 an edit travels with what it acted on, so a rule's step
               # can still be found, and undone, by its event on the other book.
               "trigger_ref", "origin", "event_id", "rule_id")
RES_FIELDS = ("ticker", "title", "expected_date", "outcome", "status", "event_date",
              "resolved_at", "source", "evidence", "basis", "event_id",
              # The study's registry number, from the catalyst's page. Title and date do
              # not single out a readout: Bristol's POETYK SLE-1 and SLE-2 are both
              # "Phase 3, Sotyktu" due 2026-10-19, and 15 keys in the book on 2026-12-10
              # were shared, so a reopening carried by them reached the wrong study.
              "nct_id")
CTGOV = "https://clinicaltrials.gov/study/"
EVENTS = DATA / "local_events.ndjson"
_HEADER = {
    EDITS: ("# Hand edits made on the analyst's Mac, exported by backend/local_edits.py "
            "(make export-edits) and applied by the\n# refresh after the seeds load, where "
            "the published value differs. Keyed by name; one row a field.\n"),
    RESOLUTIONS: ("# Readout resolutions made on the analyst's Mac, exported by "
                  "backend/local_edits.py and applied by the refresh\n# to a catalyst "
                  "still pending in the published book. Keyed by company, title and "
                  "expected date.\n"),
}


def _write(path: pathlib.Path, fields: tuple, rows: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        handle.write(_HEADER[path] if path in _HEADER else "")
        out = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        out.writeheader()
        for row in rows:
            out.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fields})


def _read(path: pathlib.Path) -> list:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


def hand_edits(conn) -> list:
    """Each assumption row whose latest ledger entry here is not a seed load, at its
    current value."""
    marks = ",".join("?" * len(SEEDED))
    query = (
        f"""WITH latest AS (
                SELECT e.*, ROW_NUMBER() OVER (
                    PARTITION BY e.asset_id, IFNULL(e.indication_id, 0), e.region,
                                 e.scenario, e.key, IFNULL(e.year, 0)
                    ORDER BY e.changed_at DESC, e.id DESC) AS n
                  FROM assumption_edits e)
            SELECT c.ticker, COALESCE(x.brand_name, x.generic_name) AS asset,
                   i.name AS indication, a.region, a.scenario, a.key, a.year, a.value,
                   a.text_value, a.unit, a.source, a.note, l.reason, l.changed_by,
                   l.changed_at, l.rationale, l.trigger_ref, {{provenance}}
              FROM latest l
              JOIN assumptions a ON a.asset_id = l.asset_id
               AND IFNULL(a.indication_id, 0) = IFNULL(l.indication_id, 0)
               AND a.region = l.region AND a.scenario = l.scenario AND a.key = l.key
               AND IFNULL(a.year, 0) = IFNULL(l.year, 0)
              JOIN assets x ON x.id = a.asset_id
              JOIN companies c ON c.id = x.owner_company_id
              LEFT JOIN indications i ON i.id = a.indication_id
             WHERE l.n = 1 AND l.op != 'delete'
               AND COALESCE(l.reason, '') NOT IN ({marks})
             ORDER BY c.ticker, asset, a.key, indication""")
    try:
        rows = conn.execute(query.format(provenance="l.origin, l.event_id, l.rule_id"),
                            SEEDED).fetchall()
    except sqlite3.OperationalError:                    # a book before migration 125
        rows = conn.execute(query.format(provenance="NULL AS origin, NULL AS event_id,"
                                                    " NULL AS rule_id"), SEEDED).fetchall()
    return [dict(r) for r in rows]


def seed_loads(new, local_path) -> list:
    """Seed loads made on this Mac that the new book does not hold, as rows to write.

    A pull request's seeds reach the published book only at the next refresh, so a live
    update loads them onto this Mac's book by hand. ``hand_edits`` leaves seed loads out,
    since the seed files carry them, and the swap therefore dropped them: a book the run
    published from a checkout taken before the merge, or a pulse pass that reseeds
    nothing, put the new code on the old seeds until the next morning (accuracy swarm,
    the verifier's missed item under SM-1).

    A row comes across where its latest write here is a seed load, the new book reads it
    differently, and the new book last wrote it before this Mac did. One the new book
    wrote later is the new book's: an older seed must never undo a newer one. ``new`` is
    a connection to the new book; this Mac's book is attached beside it."""
    marks = ",".join("?" * len(SEEDED))
    new.execute("ATTACH DATABASE ? AS here", (str(local_path),))
    try:
        rows = new.execute(
            f"""WITH latest AS (
                    SELECT e.*, ROW_NUMBER() OVER (
                        PARTITION BY e.asset_id, IFNULL(e.indication_id, 0), e.region,
                                     e.scenario, e.key, IFNULL(e.year, 0)
                        ORDER BY e.changed_at DESC, e.id DESC) AS n
                      FROM here.assumption_edits e),
                mine AS (
                    SELECT c.ticker, COALESCE(x.brand_name, x.generic_name) AS asset,
                           i.name AS indication, a.region, a.scenario, a.key, a.year,
                           a.value, a.text_value, a.unit, a.source, a.note, l.reason,
                           l.changed_by, l.changed_at, l.rationale
                      FROM latest l
                      JOIN here.assumptions a ON a.asset_id = l.asset_id
                       AND IFNULL(a.indication_id, 0) = IFNULL(l.indication_id, 0)
                       AND a.region = l.region AND a.scenario = l.scenario
                       AND a.key = l.key AND IFNULL(a.year, 0) = IFNULL(l.year, 0)
                      JOIN here.assets x ON x.id = a.asset_id
                      JOIN here.companies c ON c.id = x.owner_company_id
                      LEFT JOIN here.indications i ON i.id = a.indication_id
                     WHERE l.n = 1 AND l.op != 'delete'
                       AND COALESCE(l.reason, '') IN ({marks}))
                SELECT DISTINCT m.* FROM mine m
                  JOIN main.companies c2 ON c2.ticker = m.ticker
                  JOIN main.assets x2 ON x2.owner_company_id = c2.id
                   AND (x2.brand_name = m.asset OR x2.generic_name = m.asset)
                  LEFT JOIN main.indications i2 ON i2.name = m.indication
                  LEFT JOIN main.assumptions a2 ON a2.asset_id = x2.id
                   AND IFNULL(a2.indication_id, 0) = IFNULL(i2.id, 0)
                   AND a2.region = m.region AND a2.scenario = m.scenario
                   AND a2.key = m.key AND IFNULL(a2.year, 0) = IFNULL(m.year, 0)
                 WHERE (m.indication IS NULL OR i2.id IS NOT NULL)
                   AND NOT (a2.asset_id IS NOT NULL
                            AND (a2.value IS m.value OR ABS(a2.value - m.value) < 1e-9)
                            AND IFNULL(a2.text_value, '') = IFNULL(m.text_value, ''))
                   AND IFNULL((SELECT MAX(e2.changed_at) FROM main.assumption_edits e2
                                WHERE e2.asset_id = x2.id
                                  AND IFNULL(e2.indication_id, 0) = IFNULL(i2.id, 0)
                                  AND e2.region = m.region AND e2.scenario = m.scenario
                                  AND e2.key = m.key
                                  AND IFNULL(e2.year, 0) = IFNULL(m.year, 0)), '')
                       < m.changed_at
                 ORDER BY m.ticker, m.asset, m.key""", SEEDED).fetchall()
    finally:
        new.commit()
        new.execute("DETACH DATABASE here")
    out = []
    for row in rows:
        row = dict(row)
        # Written back as the seed's own correction, so the reconcile still owns the row
        # and a later change to the file reaches it.
        row["reason"] = "seed_correction"
        row["rationale"] = (f"a seed load on this Mac at {row['changed_at']}, carried at the"
                            " swap: the new book last wrote this row before it")
        out.append(row)
    return out


def resolutions(conn) -> list:
    """Each readout resolution here, by company, catalyst title and expected date."""
    query = """SELECT co.ticker, c.title, c.expected_date, r.outcome, c.status, r.event_date,
                      r.resolved_at, r.source, r.evidence, r.basis, {event},
                      CASE WHEN c.source_url LIKE 'https://clinicaltrials.gov/study/NCT%'
                           THEN substr(c.source_url, 34) END AS nct_id
                 FROM catalyst_resolutions r
                 JOIN catalysts c ON c.id = r.catalyst_id
                 JOIN companies co ON co.id = c.company_id
                ORDER BY co.ticker, c.expected_date, c.title, r.id"""
    try:
        rows = conn.execute(query.format(event="r.event_id")).fetchall()
    except sqlite3.OperationalError:                    # a book before migration 125
        rows = conn.execute(query.format(event="NULL AS event_id")).fetchall()
    return [dict(r) for r in rows]


def export(db_path=None, edits_path=None, res_path=None, events_path=None) -> dict:
    """Write the three files from this book. Returns the row counts.

    The third is the news this Mac saw first (``data/local_events.ndjson``), one event a
    line keyed by its content: the watch reads the feeds hours before the published book
    does, and its first sight is the record of how fast the book reads news."""
    conn = db.get_connection(db_path)
    try:
        edits, resolved = hand_edits(conn), resolutions(conn)
        seen = events.rows(conn, seen_on="mac")
    finally:
        conn.close()
    _write(pathlib.Path(edits_path or EDITS), EDIT_FIELDS, edits)
    _write(pathlib.Path(res_path or RESOLUTIONS), RES_FIELDS, resolved)
    # The committed file only when the committed edit files are written, so a call that
    # names its own edit files (a test, the carry) never touches data/.
    events_path = events_path or (EVENTS if edits_path is None else None)
    if events_path is not None:
        with pathlib.Path(events_path).open("w", encoding="utf-8") as handle:
            for row in seen:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
    return {"edits": len(edits), "resolutions": len(resolved), "events": len(seen)}


def apply_events(conn, path=None) -> dict:
    """Merge the Mac's first sightings into this book by key; earlier sight wins."""
    if path is None:
        return {"merged": 0}
    path = pathlib.Path(path)
    if not path.exists():
        return {"merged": 0}
    with path.open(encoding="utf-8") as handle:
        got = [json.loads(line) for line in handle if line.strip()]
    return {"merged": events.merge_rows(got, conn)}


def _num(text):
    try:
        return float(text) if str(text).strip() != "" else None
    except ValueError:
        return None


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def apply_edits(conn, path=None) -> dict:
    """Write each exported edit the book does not already hold. Returns counts."""
    written = same = missing = 0
    for row in _read(pathlib.Path(path or EDITS)):
        asset = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND (a.brand_name = ? OR a.generic_name = ?)
                ORDER BY (a.brand_name = ?) DESC, a.is_marketed DESC, a.id LIMIT 1""",
            (row["ticker"], row["asset"], row["asset"], row["asset"])).fetchone()
        indication_id = None
        if (row.get("indication") or "").strip():
            ind = conn.execute("SELECT id FROM indications WHERE name = ?",
                               (row["indication"],)).fetchone()
            indication_id = ind["id"] if ind else -1
        if asset is None or indication_id == -1:
            missing += 1
            continue
        year = int(float(row["year"])) if (row.get("year") or "").strip() else None
        value, text = _num(row.get("value")), (row.get("text_value") or "").strip() or None
        held = conn.execute(
            """SELECT value, text_value FROM assumptions WHERE asset_id = ?
                AND IFNULL(indication_id, 0) = IFNULL(?, 0) AND region = ?
                AND scenario = ? AND key = ? AND IFNULL(year, 0) = IFNULL(?, 0)""",
            (asset["id"], indication_id, row["region"], row["scenario"], row["key"],
             year)).fetchone()
        if held is not None and _same(held["value"], value) \
                and (held["text_value"] or None) == text:
            same += 1
            continue
        reason = (row.get("reason") or "").strip().lower()
        if reason not in assumption_log.REASONS:
            reason = "correction"
        assumptions_module.save(
            conn, asset["id"],
            [{"indication_id": indication_id, "region": row["region"],
              "scenario": row["scenario"], "key": row["key"], "year": year,
              "value": value, "text_value": text, "unit": row.get("unit") or None,
              "source": row.get("source") or None, "note": row.get("note") or None}],
            changed_by=row.get("changed_by") or None, reason=reason,
            rationale=(f"from data/local_edits.csv, made {row.get('changed_at')}: "
                       f"{row.get('rationale') or ''}").strip(),
            trigger_ref=row.get("trigger_ref") or None,
            origin=row.get("origin") or None, event_id=row.get("event_id") or None,
            rule_id=row.get("rule_id") or None)
        written += 1
    return {"written": written, "same": same, "missing": missing}


def apply_resolutions(conn, path=None) -> dict:
    """Close each exported readout the book still holds pending, and reopen each one a
    person reopened here that the book still holds met or missed. Returns counts."""
    closed = held = missing = reopened = 0
    repaired = unbacked(conn)
    for row in _read(pathlib.Path(path or RESOLUTIONS)):
        # By the study's registry page where the row carries it; a row exported before
        # 2026-12-10 has none and is found by title and date alone, as it always was.
        nct = (row.get("nct_id") or "").strip()
        cat = conn.execute(
            """SELECT c.id, c.status FROM catalysts c JOIN companies co
                 ON co.id = c.company_id
                WHERE co.ticker = ? AND c.title = ? AND IFNULL(c.expected_date, '') = ?
                  AND (? = '' OR c.source_url = ?)""",
            (row["ticker"], row["title"], row.get("expected_date") or "", nct,
             CTGOV + nct)).fetchone()
        if cat is None:
            missing += 1
            continue
        # A reopening is a person's finding that the resolution before it was wrong. It
        # puts back to pending a catalyst the book holds met or missed, once.
        if row["outcome"] == catalyst_outcomes.REOPENED:
            day = (row.get("resolved_at") or "")[:10]
            if (cat["status"] or "pending") in ("met", "missed") and catalyst_outcomes.reopen_row(
                    conn, cat["id"], row.get("evidence") or "", row.get("event_date") or None,
                    dt.date.fromisoformat(day) if day else dt.date.today()):
                # And the step it made, where this book took one: reopen_row alone left a
                # carried reopening with its odds still stepped (found 2026-12-08).
                asset = conn.execute("SELECT asset_id FROM catalysts WHERE id = ?",
                                     (cat["id"],)).fetchone()
                catalyst_outcomes.undo_step(
                    conn, cat["id"], asset["asset_id"] if asset else None,
                    row.get("evidence") or "reopened on the analyst's Mac", None,
                    row.get("event_id") or None)
                reopened += 1
            else:
                held += 1
            continue
        # Only a closing outcome closes, and it closes with its own outcome. Until
        # 2026-12-08 the catalyst's status on the Mac was written instead, so an unknown
        # row for a catalyst later met there closed it met with no met resolution behind
        # it. A slip, a held or an ambiguous result leaves the catalyst pending here and
        # is not carried: the refresh reads its own.
        if row["outcome"] not in ("met", "missed", "unknown"):
            held += 1
            continue
        # A rule's "unknown" from dates alone is not carried onto a readout this book
        # holds pending. The rules read the same dates on both writers, so where this book
        # holds it open its dates have moved since, and they stand. Carried, they closed 12
        # readouts on the Mac each morning that the run had reopened, and the Mac's travel
        # closed them again on the runner: the two books never met (SM-7). A result read,
        # a stopped study or a person's ruling is still carried.
        if (row["outcome"] == "unknown" and row.get("source") in AUTOMATIC_UNKNOWN
                and (cat["status"] or "pending") == "pending"):
            held += 1
            continue
        # An unknown is the one close an observation overturns (catalyst_outcomes).
        if (cat["status"] or "pending") != "pending" and not (
                cat["status"] == "unknown" and row["outcome"] in ("met", "missed")):
            held += 1
            continue
        # A person reopened it after this result was read as its own: not again by a
        # rule. A result a person entered by hand is the ruling the reopening waits for
        # (readout_corrections.py records the outcome right after its reopening), so it
        # is carried.
        if row.get("source") != announced_readouts.SOURCE and catalyst_outcomes.held_open(
                conn, cat["id"], row.get("event_date") or None):
            held += 1
            continue
        conn.execute(
            """INSERT OR IGNORE INTO catalyst_resolutions
                   (catalyst_id, outcome, event_date, resolved_at, source, evidence, basis,
                    dedupe)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (cat["id"], row["outcome"], row.get("event_date") or None,
             row.get("resolved_at") or None, row.get("source") or None,
             row.get("evidence") or None, row.get("basis") or None,
             row.get("evidence") or ""))
        if row.get("event_id"):
            catalyst_outcomes.cite_event(conn, cat["id"], row["outcome"],
                                         row.get("evidence"), row["event_id"])
        conn.execute("UPDATE catalysts SET status = ?, updated_at = ? WHERE id = ?",
                     (row["outcome"], row.get("event_date") or row.get("resolved_at"),
                      cat["id"]))
        closed += 1
    return {"closed": closed, "already": held, "missing": missing, "reopened": reopened,
            "unbacked": repaired}


def unbacked(conn) -> int:
    """Put back a readout whose status says met or missed with no resolution behind it.

    Until 2026-12-08 a carried resolution wrote the catalyst's status on the Mac in place
    of its own outcome, so an unknown row for a catalyst later met there set it met with
    nothing on the ledger to say so. The flaw was fixed; what it wrote was not. On
    2026-12-11 three readouts still stood so, carried on 2026-11-16: argenx's EMPASSION
    (met, its only resolutions unknown) and Biogen's TOPAZ-1 and TOPAZ-2 (missed). A
    status no resolution backs blocked every closer: the resolver and the carry close a
    readout only while it is pending or unknown, so EMPASSION's result of 2026-12-02 was
    never recorded and its release was listed as a result that closed nothing.

    Such a readout goes back to what its own resolutions say: unknown where its newest
    is unknown, pending where it has none or was reopened. A status a person set in the
    terminal carries its note on the description ("| resolved met") and is left alone.
    Returns the readouts put back."""
    rows = conn.execute(
        """SELECT c.id, (SELECT r.outcome FROM catalyst_resolutions r
                          WHERE r.catalyst_id = c.id ORDER BY r.id DESC LIMIT 1) AS newest
             FROM catalysts c
            WHERE c.catalyst_type = 'data readout' AND c.status IN ('met', 'missed')
              AND IFNULL(c.description, '') NOT LIKE '%| resolved %'
              AND EXISTS (SELECT 1 FROM catalyst_resolutions r WHERE r.catalyst_id = c.id)
              AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions r
                               WHERE r.catalyst_id = c.id AND r.outcome = c.status)""").fetchall()
    for row in rows:
        conn.execute("UPDATE catalysts SET status = ? WHERE id = ?",
                     ("unknown" if row["newest"] == "unknown" else "pending", row["id"]))
    return len(rows)


def apply(conn, edits_path=None, res_path=None, events_path=None) -> dict:
    """Both files, resolutions first so a readout is closed before its step is written.

    On the scheduled run the files come from the Mac's own folder (ER_MAC_EDITS_DIR, read
    from the mac-edits branch: one_writer.py) where it holds them, so the Mac's edits
    reach the published book without waiting for a commit to main."""
    import os
    mac = os.getenv("ER_MAC_EDITS_DIR")
    if mac and edits_path is None and res_path is None and events_path is None:
        folder = pathlib.Path(mac)
        if (folder / "local_edits.csv").exists():
            edits_path, res_path = folder / "local_edits.csv", folder / "local_resolutions.csv"
            events_path = folder / "local_events.ndjson"
    return {"resolutions": apply_resolutions(conn, res_path),
            "edits": apply_edits(conn, edits_path),
            "events": apply_events(conn, events_path or (EVENTS if edits_path is None
                                                          else None))}


def _names(conn, asset) -> set:
    """Every name an asset goes by in ``conn``: brand, generic and id, as the sync's guard
    keys a hand edit by whichever the ledger row carried."""
    rows = conn.execute(
        "SELECT id, brand_name, generic_name FROM assets WHERE brand_name = ?"
        " OR generic_name = ? OR CAST(id AS TEXT) = ?",
        (str(asset), str(asset), str(asset))).fetchall()
    return {str(v) for r in rows for v in (r["id"], r["brand_name"], r["generic_name"]) if v}


def carry(local_path, new_path, pairs, work_dir) -> dict:
    """Carry this Mac's work onto a newly published book before it is swapped in.

    The daily sync used to refuse the whole book while one hand edit on this Mac was not
    in it, so on 2026-12-08 the terminal stayed on the 7th, with no refresh and no pulse,
    for two edits waiting on a pull request. Instead, the edits the guard names
    (``pairs``, (asset, key) as the sync keys them) are written onto the new book through
    ``apply_edits``, which logs each as the hand edit it is, so the guard still finds it
    on the next sync and ``make export-edits`` still exports it. Every readout resolution
    on this Mac goes with them through ``apply_resolutions``, which closes only what the
    new book holds pending and reopens only what a person reopened here. So does what the
    Mac read, which the published book never holds: readout timing's documents and
    statements, so the next reading pass reads only what is new and the statements keep
    travelling, with the Mac's timing register put back on the readouts it dates
    (``readout_timing.carry``), and the Mac's own model reads (``read_log.carry``). Only
    the named edits travel and only the register's dates are put back: the published
    book's own values stand everywhere else."""
    work = pathlib.Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    edits_path, res_path = work / "carry_edits.csv", work / "carry_resolutions.csv"
    local = db.get_connection(local_path)
    try:
        wanted = {}
        for asset, key in pairs:
            wanted.setdefault(key, set()).update(_names(local, asset) | {str(asset)})
        edits = [r for r in hand_edits(local) if str(r["asset"]) in wanted.get(r["key"], ())]
        resolved = resolutions(local)
    finally:
        local.close()
    _write(edits_path, EDIT_FIELDS, edits)
    _write(res_path, RES_FIELDS, resolved)
    db.init(new_path)                  # the new book may predate this code's migrations
    new = db.get_connection(new_path)
    try:
        got = apply(new, edits_path, res_path)
        # And the seed loads made here that the new book does not hold (seed_loads):
        # a live update's hand-loaded seeds, which the guard does not name.
        seeds_path = work / "carry_seeds.csv"
        _write(seeds_path, EDIT_FIELDS, seed_loads(new, local_path))
        got["seeds"] = apply_edits(new, seeds_path)
        seeds_path.unlink()
        # Every event this book holds, whoever saw it: first sight survives the swap.
        # And every verdict given on the review list here, after the resolutions it may
        # name are carried (review.travelling).
        import review
        local = db.get_connection(local_path)
        try:
            got["events"] = {"merged": events.merge(local, new)}
            # And the items of FDA's and EMA's feeds the watch read here, which the run's
            # own read may not hold: without them the first pass after a swap found them
            # new again and ran every reader (news_fda.carry_feeds).
            from fetchers import news_fda
            got["feeds"] = news_fda.carry_feeds(local, new)
            got["reviews"] = review.apply_travelled(new, review.travelling(local))
            # And the acquired models written here, with any withdrawn since.
            import acquired_models
            with tempfile.TemporaryDirectory() as tmp:
                acquired_models.export_into(pathlib.Path(tmp))
                got["models"] = acquired_models.apply_folder(new, pathlib.Path(tmp))
            # And what the Mac read: readout timing's documents and statements, then its
            # register on the new book, and its own model reads. Both soft, so neither can
            # cost the edits and resolutions above.
            import read_log
            import readout_timing
            got["timing"] = readout_timing.carry(local, new)
            got["model_reads"] = read_log.carry(local, new)
        finally:
            local.close()
        new.commit()
        new.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        new.close()
    edits_path.unlink()
    res_path.unlink()
    return got


BOOK_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "book"


def carry_asked(body: dict, book_dir: pathlib.Path | None = None) -> dict:
    """``carry`` as the running API does it for deploy/sync_book.py (POST /book/carry).

    The 06:00 and 10:00 syncs run as a background job under the system Python, which
    macOS does not let read inside iCloud Drive, where the backend and its interpreter
    sit: on 2026-12-09 both syncs failed to carry for "Operation not permitted" on
    .venv/pyvenv.cfg and the guard refused the day's books. The API runs under the app's
    login job, which may read there, so the sync asks it. Both books must be files in the
    book folder, so the route cannot be pointed at any other database. ValueError where
    they are not."""
    book_dir = (book_dir or BOOK_DIR).resolve()
    paths = []
    for name in ("local", "new"):
        path = pathlib.Path(str(body.get(name) or "")).resolve()
        if path.parent != book_dir or not path.is_file():
            raise ValueError(f"{name} must be a book file in {book_dir}")
        paths.append(path)
    pairs = [(str(a), str(k)) for a, k in (body.get("pairs") or [])]
    return carry(paths[0], paths[1], pairs, book_dir / "carry")


if __name__ == "__main__":
    import json
    import sys
    if sys.argv[1:2] == ["carry"]:
        # local_edits.py carry LOCAL_DB NEW_DB PAIRS_JSON WORK_DIR, for deploy/sync_book.py
        print(json.dumps(carry(sys.argv[2], sys.argv[3], json.loads(sys.argv[4]),
                               sys.argv[5])))
    else:
        print(export())
