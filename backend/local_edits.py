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
import pathlib

import assumption_log
import assumptions as assumptions_module
import catalyst_outcomes
import db

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
EDITS = DATA / "local_edits.csv"
RESOLUTIONS = DATA / "local_resolutions.csv"
# The writes a seed load makes, which the seed files carry already.
SEEDED = ("initial_seed", "seed_correction", "seed_retraction")
EDIT_FIELDS = ("ticker", "asset", "indication", "region", "scenario", "key", "year",
               "value", "text_value", "unit", "source", "note", "reason", "changed_by",
               "changed_at", "rationale")
RES_FIELDS = ("ticker", "title", "expected_date", "outcome", "status", "event_date",
              "resolved_at", "source", "evidence", "basis")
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
    rows = conn.execute(
        f"""WITH latest AS (
                SELECT e.*, ROW_NUMBER() OVER (
                    PARTITION BY e.asset_id, IFNULL(e.indication_id, 0), e.region,
                                 e.scenario, e.key, IFNULL(e.year, 0)
                    ORDER BY e.changed_at DESC, e.id DESC) AS n
                  FROM assumption_edits e)
            SELECT c.ticker, COALESCE(x.brand_name, x.generic_name) AS asset,
                   i.name AS indication, a.region, a.scenario, a.key, a.year, a.value,
                   a.text_value, a.unit, a.source, a.note, l.reason, l.changed_by,
                   l.changed_at, l.rationale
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
             ORDER BY c.ticker, asset, a.key, indication""", SEEDED).fetchall()
    return [dict(r) for r in rows]


def resolutions(conn) -> list:
    """Each readout resolution here, by company, catalyst title and expected date."""
    rows = conn.execute(
        """SELECT co.ticker, c.title, c.expected_date, r.outcome, c.status, r.event_date,
                  r.resolved_at, r.source, r.evidence, r.basis
             FROM catalyst_resolutions r
             JOIN catalysts c ON c.id = r.catalyst_id
             JOIN companies co ON co.id = c.company_id
            ORDER BY co.ticker, c.expected_date, c.title, r.id""").fetchall()
    return [dict(r) for r in rows]


def export(db_path=None, edits_path=None, res_path=None) -> dict:
    """Write both files from this book. Returns the row counts."""
    conn = db.get_connection(db_path)
    try:
        edits, resolved = hand_edits(conn), resolutions(conn)
    finally:
        conn.close()
    _write(pathlib.Path(edits_path or EDITS), EDIT_FIELDS, edits)
    _write(pathlib.Path(res_path or RESOLUTIONS), RES_FIELDS, resolved)
    return {"edits": len(edits), "resolutions": len(resolved)}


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
                       f"{row.get('rationale') or ''}").strip())
        written += 1
    return {"written": written, "same": same, "missing": missing}


def apply_resolutions(conn, path=None) -> dict:
    """Close each exported readout the book still holds pending, and reopen each one a
    person reopened here that the book still holds met or missed. Returns counts."""
    closed = held = missing = reopened = 0
    for row in _read(pathlib.Path(path or RESOLUTIONS)):
        cat = conn.execute(
            """SELECT c.id, c.status FROM catalysts c JOIN companies co
                 ON co.id = c.company_id
                WHERE co.ticker = ? AND c.title = ? AND IFNULL(c.expected_date, '') = ?""",
            (row["ticker"], row["title"], row.get("expected_date") or "")).fetchone()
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
                reopened += 1
            else:
                held += 1
            continue
        # A resolution that left the catalyst pending here (a slip, which moves the date
        # rather than closing it) is not carried: the refresh reads its own slips.
        if (row.get("status") or "pending") == "pending":
            held += 1
            continue
        if (cat["status"] or "pending") != "pending":
            held += 1
            continue
        # A person reopened it after this result was read as its own: not again.
        if catalyst_outcomes.held_open(conn, cat["id"], row.get("event_date") or None):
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
        conn.execute("UPDATE catalysts SET status = ?, updated_at = ? WHERE id = ?",
                     (row.get("status") or row["outcome"],
                      row.get("event_date") or row.get("resolved_at"), cat["id"]))
        closed += 1
    return {"closed": closed, "already": held, "missing": missing, "reopened": reopened}


def apply(conn, edits_path=None, res_path=None) -> dict:
    """Both files, resolutions first so a readout is closed before its step is written."""
    return {"resolutions": apply_resolutions(conn, res_path),
            "edits": apply_edits(conn, edits_path)}


if __name__ == "__main__":
    print(export())
