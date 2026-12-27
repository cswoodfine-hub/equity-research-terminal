"""Rows a parser derived are derived again when the parser changes (finding FR-6 of the
accuracy plan, 2026-12-27).

A fetched payload was parsed and thrown away, so the rows it gave stood until the next
fetch whatever happened to the code that read them. PR #62 took acquired in-process R&D
out of the R&D run-rate on 2026-12-26: on the new code Merck was worth $135 a share, the
book said $93 and went on saying it, because nothing asked EDGAR again until the next
morning and the next morning's run hung. A merged fix was not in the value.

Three things change that.

- **The payload is kept.** A fetcher hands the bytes it parsed to ``keep`` in the same
  write as its rows, stamped with the version and the code of the reader that derived
  them (``source_payloads``, migration 202612271040).
- **A reader has a version.** ``READERS`` names each parser that can be run again over
  what the book keeps: its version, the source files it is, the rows it owns and the
  function that derives them. The version is a date, raised by hand in the same change as
  any edit that can alter the rows parsed from the same payload. It is ordered on
  purpose. A hash of the code says the code differs and not which is newer, and this
  Mac's checkout is sometimes behind the code that derived the book it was sent: derived
  again there, the rows would go back to the older reading.
- **A newer reader derives its rows again.** ``run`` takes each reader whose version is
  above the one its payloads were last derived at, runs it over the stored payloads and
  writes what a fresh fetch of the same bytes would write, through the fetcher's own
  ``normalise`` and ``upsert``. That is the proof: the payload is the document the rows
  came from, hashed when it arrived, and the parse is a function of it. Each row that
  moves is recorded (``rederivations``).

Without ``apply`` the run is made on a copy of the book and reports what would move, so a
person sees the diff before the book takes it. The whole-universe refresh calls it before
it fetches (``refresh._run_refresh_all``), so the record shows what the change of program
moved apart from what the day's data moved; inside a refresh a reader whose code changed
with no change of version is derived again too, since the refresh is about to derive those
rows with that code anyway.

    python backend/rederive.py                 what would move, on a copy; nothing written
    python backend/rederive.py --apply         derive again on the book
    python backend/rederive.py --status        each reader's standing, and nothing else
    add --db PATH for another book, --reader NAME for one reader, --force to derive again
    whatever the versions say, --json for the report as JSON

Only parsers are here. A reader that asks a model is not a function of its document, and
re-reading costs calls; the earnings exhibit and filing table readers read documents the
book already keeps (``filing_sections``) and join once their own re-read rule is merged.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import pathlib
import sqlite3
import sys
import tempfile
import zlib

import db

BACKEND = pathlib.Path(__file__).resolve().parent
COMPANYFACTS = "companyfacts"
# The rows of one run recorded one by one; past it, the rest are one count.
DETAIL_CAP = 2000
# How a reader stands against the payloads the book keeps for it.
CURRENT, NEWER, CHANGED, OLDER, NO_PAYLOADS = (
    "current", "newer", "changed", "older", "no payloads")


@dataclasses.dataclass(frozen=True)
class Reader:
    """A parser that can be run again over what the book keeps.

    ``version``: a date, raised when a change to ``files`` can change the rows parsed from
    the same payload. ``table``, ``where``: the rows it owns. ``key``, ``value``: what
    makes a row the same row and what is compared. ``derive``: (db_path, key) -> rows
    written, for one stored payload."""
    name: str
    version: str
    files: tuple
    table: str
    where: str
    key: tuple
    value: tuple
    derive: object
    what: str


def _derive_companyfacts(db_path, key: str, body: bytes) -> int:
    """One filer's financial statements from its stored EDGAR company facts, written as
    the fetch writes them: the fetcher's own ``normalise`` and ``upsert``."""
    from fetchers.financials_edgar import FinancialsEdgarFetcher
    fetcher = FinancialsEdgarFetcher(key, db_path)
    rows = fetcher.normalise(json.loads(body.decode("utf-8")))
    return fetcher.upsert(rows).rows_fetched


READERS = {
    COMPANYFACTS: Reader(
        name=COMPANYFACTS,
        # 2026-12-26: acquired in-process R&D netted out of each year-to-date R&D period
        # the filer tags it for (PR #62; ResearchLessExpensedIprd, 6 and 9 months).
        version="2026-12-26",
        files=("companyfacts.py", "statements.py"),
        table="financials",
        where="source = 'edgar_companyfacts'",
        key=("company_id", "metric", "period_end", "period_type"),
        value=("value", "unit", "fiscal_year", "fiscal_period"),
        derive=_derive_companyfacts,
        what="financial statements from EDGAR company facts"),
}


# --- the payloads -------------------------------------------------------------------------

def code_sha(reader: Reader) -> str:
    """A hash of the reader's own source files, as the checkout has them."""
    digest = hashlib.sha256()
    for name in reader.files:
        digest.update(name.encode())
        digest.update((BACKEND / name).read_bytes())
    return digest.hexdigest()[:16]


def keep(conn, source: str, key: str, body: bytes) -> None:
    """Keep the bytes a parser has just derived rows from, stamped with the reader as it
    is now. Called by the fetcher inside the write of those rows; no commit here."""
    reader = READERS.get(source)
    conn.execute(
        """INSERT INTO source_payloads (source, key, fetched_at, sha256, bytes, body,
                                        derived_version, derived_sha, derived_at)
           VALUES (?, ?, datetime('now'), ?, ?, ?, ?, ?, datetime('now'))
           ON CONFLICT(source, key) DO UPDATE SET
               fetched_at = excluded.fetched_at, sha256 = excluded.sha256,
               bytes = excluded.bytes, body = excluded.body,
               derived_version = excluded.derived_version,
               derived_sha = excluded.derived_sha, derived_at = excluded.derived_at""",
        (source, key, hashlib.sha256(body).hexdigest(), len(body),
         zlib.compress(body, 6), reader.version if reader else None,
         code_sha(reader) if reader else None))


def payload(conn, source: str, key: str) -> bytes | None:
    row = conn.execute("SELECT body FROM source_payloads WHERE source = ? AND key = ?",
                       (source, key)).fetchone()
    return zlib.decompress(row[0]) if row else None


def _has_table(conn) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'"
                        " AND name = 'source_payloads'").fetchone() is not None


def standing(conn, reader: Reader) -> dict:
    """How the reader stands against the payloads kept for it: ``state`` and the keys of
    the payloads its rows were derived from by another version or other code.

    ``older`` where any payload was derived by a later version than this checkout's: the
    checkout is behind, and deriving again would undo what the later code read. ``newer``
    where this version is above a payload's. ``changed`` where the versions agree and the
    code does not: an edit that did not raise the version. ``no payloads`` where none is
    kept, which is every book from before migration 202612271040 until its next fetch."""
    if not _has_table(conn):
        return {"state": NO_PAYLOADS, "payloads": 0, "stale": [], "derived_by": []}
    rows = conn.execute(
        "SELECT key, derived_version, derived_sha FROM source_payloads WHERE source = ?"
        " ORDER BY key", (reader.name,)).fetchall()
    sha = code_sha(reader)
    ahead = [r["key"] for r in rows if (r["derived_version"] or "") > reader.version]
    behind = [r["key"] for r in rows if (r["derived_version"] or "") < reader.version]
    edited = [r["key"] for r in rows if (r["derived_version"] or "") == reader.version
              and r["derived_sha"] != sha]
    state = (NO_PAYLOADS if not rows else OLDER if ahead else NEWER if behind
             else CHANGED if edited else CURRENT)
    return {"state": state, "payloads": len(rows),
            "stale": behind + edited if state in (NEWER, CHANGED) else [],
            "derived_by": sorted({r["derived_version"] or "unstamped" for r in rows})}


def status(db_path=None) -> list:
    """Each reader's version, code and standing, for a tile or a run's health."""
    conn = db.get_connection(db_path)
    try:
        out = []
        for reader in READERS.values():
            stands = standing(conn, reader)
            out.append({"reader": reader.name, "what": reader.what,
                        "version": reader.version, "code_sha": code_sha(reader),
                        "state": stands["state"], "payloads": stands["payloads"],
                        "stale": len(stands["stale"]), "derived_by": stands["derived_by"]})
        return out
    finally:
        conn.close()


# --- deriving again -----------------------------------------------------------------------

def _rows(conn, reader: Reader) -> dict:
    columns = ", ".join(reader.key + reader.value)
    return {tuple(r[k] for k in reader.key): tuple(r[v] for v in reader.value)
            for r in conn.execute(
                f"SELECT {columns} FROM {reader.table} WHERE {reader.where}")}


def _record(conn, reader: Reader, came_from, before: dict, after: dict) -> dict:
    new = sorted(k for k in after if k not in before)
    moved = sorted(k for k in after if k in before and after[k] != before[k])
    changes = [("new", k) for k in new] + [("changed", k) for k in moved]
    for change, key in changes[:DETAIL_CAP]:
        conn.execute(
            """INSERT INTO rederivations (reader, from_version, to_version, table_name,
                                          row_key, change, old_value, new_value)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (reader.name, came_from, reader.version, reader.table,
             json.dumps(dict(zip(reader.key, key))), change,
             json.dumps(dict(zip(reader.value, before[key]))) if key in before else None,
             json.dumps(dict(zip(reader.value, after[key])))))
    if len(changes) > DETAIL_CAP:
        conn.execute(
            """INSERT INTO rederivations (reader, from_version, to_version, table_name,
                                          row_key, change, new_value)
               VALUES (?, ?, ?, ?, '{}', 'more', ?)""",
            (reader.name, came_from, reader.version, reader.table,
             json.dumps({"rows": len(changes) - DETAIL_CAP})))
    return {"new": len(new), "changed": len(moved),
            "rows": [{"change": change, **dict(zip(reader.key, key)),
                      "before": dict(zip(reader.value, before[key])) if key in before else None,
                      "after": dict(zip(reader.value, after[key]))}
                     for change, key in changes]}


def _due(state: str, when: str, force: bool) -> bool:
    if force:
        return state != NO_PAYLOADS
    return state == NEWER or (state == CHANGED and when == "changed")


def _derive(path, reader: Reader, force: bool) -> dict:
    conn = db.get_connection(path)
    try:
        stands = standing(conn, reader)
        keys = ([r["key"] for r in conn.execute(
            "SELECT key FROM source_payloads WHERE source = ? ORDER BY key",
            (reader.name,))] if force else stands["stale"])
        came_from = ", ".join(v for v in stands["derived_by"] if v != reader.version) or None
        before = _rows(conn, reader)
    finally:
        conn.close()
    sha, written, errors = code_sha(reader), 0, []
    for key in keys:
        conn = db.get_connection(path)
        try:
            body = payload(conn, reader.name, key)
        finally:
            conn.close()
        try:
            written += reader.derive(path, key, body) or 0
        except Exception as exc:                                   # noqa: BLE001
            errors.append(f"{key}: {type(exc).__name__}: {exc}"[:200])
            continue
        conn = db.get_connection(path)
        try:
            conn.execute(
                "UPDATE source_payloads SET derived_version = ?, derived_sha = ?,"
                " derived_at = datetime('now') WHERE source = ? AND key = ?",
                (reader.version, sha, reader.name, key))
            conn.commit()
        finally:
            conn.close()
    conn = db.get_connection(path)
    try:
        moved = _record(conn, reader, came_from, before, _rows(conn, reader))
        conn.commit()
    finally:
        conn.close()
    return {"state": stands["state"], "from": came_from, "to": reader.version,
            "payloads": len(keys), "rows_written": written, "errors": errors, **moved}


def _copy(source: pathlib.Path, target: pathlib.Path) -> None:
    """A consistent copy of a book that may be in use (SQLite's own backup)."""
    src = db.get_connection(source)
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def run(db_path=None, *, apply: bool = False, when: str = "newer", force: bool = False,
        only: str | None = None) -> dict:
    """Derive again every reader that is due, and say what moved.

    ``when``: "newer" derives a reader whose version is above the one its payloads were
    derived at; "changed" also one whose code differs at the same version, which is for a
    refresh. A reader this checkout is behind is never derived again without ``force``.
    Without ``apply`` the work is done on a copy and the book is not written to."""
    path = pathlib.Path(db_path if db_path is not None else db.DB_PATH)
    if not apply:
        with tempfile.TemporaryDirectory(prefix="rederive_") as folder:
            copy = pathlib.Path(folder) / "book.db"
            _copy(path, copy)
            report = run(copy, apply=True, when=when, force=force, only=only)
        report["applied"] = False
        return report
    db.init(path)
    report = {"applied": True, "readers": {}}
    for reader in READERS.values():
        if only and reader.name != only:
            continue
        conn = db.get_connection(path)
        try:
            stands = standing(conn, reader)
        finally:
            conn.close()
        if not _due(stands["state"], when, force):
            report["readers"][reader.name] = {
                "state": stands["state"], "payloads": stands["payloads"],
                "derived": False, "new": 0, "changed": 0, "rows": []}
            continue
        report["readers"][reader.name] = {"derived": True, **_derive(path, reader, force)}
    return report


def summary(report: dict) -> dict:
    """A report without its rows, for a run's record."""
    return {"applied": report.get("applied"),
            "readers": {name: {k: v for k, v in got.items() if k != "rows"}
                        for name, got in (report.get("readers") or {}).items()}}


def _print(report: dict, conn) -> None:
    names = {r["id"]: r["ticker"] for r in conn.execute("SELECT id, ticker FROM companies")}
    for name, got in report["readers"].items():
        reader = READERS[name]
        if not got["derived"]:
            print(f"{name} ({reader.what}): {got['state']}, version {reader.version}, "
                  f"{got['payloads']} payloads kept; nothing derived")
            continue
        verb = "derived again" if report["applied"] else "would be derived again"
        print(f"{name} ({reader.what}): {got['state']}; {got['payloads']} payloads {verb}, "
              f"from {got['from'] or 'an unstamped read'} to {got['to']}: "
              f"{got['new']} new rows, {got['changed']} changed")
        for error in got["errors"]:
            print(f"  could not derive {error}")
        counts: dict = {}
        for row in got["rows"]:
            who = names.get(row.get("company_id"), row.get("company_id"))
            key = (who, row.get("metric"), row["change"])
            counts[key] = counts.get(key, 0) + 1
        for (who, metric, change), n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:60]:
            print(f"  {who}: {n} {change} {metric}")
        if len(counts) > 60:
            print(f"  and {len(counts) - 60} more company and metric pairs")


def main(argv: list) -> int:
    def flag(name: str) -> bool:
        return name in argv

    def value(name: str):
        at = argv.index(name) + 1 if name in argv else len(argv)
        return argv[at] if at < len(argv) else None

    path = value("--db")
    if flag("--status"):
        got = status(path)
        print(json.dumps(got, indent=1) if flag("--json") else "\n".join(
            f"{r['reader']}: {r['state']}; version {r['version']}, code {r['code_sha']}; "
            f"{r['payloads']} payloads kept, {r['stale']} to derive again; derived by "
            f"{', '.join(r['derived_by']) or 'nothing yet'}" for r in got))
        return 0
    report = run(path, apply=flag("--apply"), force=flag("--force"),
                 when=value("--when") or "newer", only=value("--reader"))
    if flag("--json"):
        print(json.dumps(report, indent=1, default=str))
        return 0
    conn = db.get_connection(path)
    try:
        _print(report, conn)
    finally:
        conn.close()
    if not report["applied"]:
        print("nothing was written: this was a copy of the book. Add --apply to write it.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
