"""Seed rows that never reach the book, named, and a check that fails on a new one.

Read back on 2026-12-26 (accuracy swarm, SM-2): ten seed files, 236 rows, resolved to no
asset and so never loaded, and seven corrections a file made were withheld because their
rows had no ledger entry or had been changed since. ``assumptions.load_seeds`` returned
both lists and the refresh kept only the count it wrote. Among them: Roche's Wilserdly
cost rows (+$2.0bn on a clone), Gilead's Symtuza share (+$1.1bn), BMY's pumitamig (not
valued at all), and a UTHR file that would double Tyvaso's fibrosis layer (+30%) the day
its asset came back.

Two registers say what is known:

* ``data/unloaded_seed_files.txt``: the seed files that load nothing (already checked by
  ``tests/test_assumptions.py`` against the day's book);
* ``data/withheld_seed_rows.csv``: the rows a file states differently and the book keeps.

``compare`` names what a load found against them. The refresh carries it into the run's
health, which is abnormal on a new one. ``python backend/seed_check.py CLONE`` loads the
branch's seeds onto a copy of a book and exits 1 on a new orphan or a new withheld row:
the check a pull request's seed changes never had, since the hook tests the day's book
and a seed reaches the book only at the next refresh.
"""

from __future__ import annotations

import csv
import json
import pathlib
import sys

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
ORPHANS_FILE = DATA / "unloaded_seed_files.txt"
WITHHELD_FILE = DATA / "withheld_seed_rows.csv"
LIVE_BOOK = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "book"
WITHHELD_KEY = ("ticker", "asset", "indication", "region", "scenario", "key", "year")


def known_orphans(path: pathlib.Path | None = None) -> set:
    try:
        lines = (path or ORPHANS_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def known_withheld(path: pathlib.Path | None = None) -> set:
    """The register's rows, each as its key (``WITHHELD_KEY``)."""
    try:
        text = (path or WITHHELD_FILE).read_text(encoding="utf-8")
    except OSError:
        return set()
    rows = csv.DictReader(line for line in text.splitlines()
                          if line.strip() and not line.startswith("#"))
    return {tuple((row.get(k) or "").strip() for k in WITHHELD_KEY) for row in rows}


def named(conn, withheld: list) -> list[dict]:
    """``reconcile_seeds``' withheld rows with the company, asset and indication by name,
    so a register can be read and survives an id that moves."""
    out = []
    for row in withheld or []:
        asset = conn.execute(
            "SELECT c.ticker, COALESCE(a.brand_name, a.generic_name) AS name FROM assets a"
            " JOIN companies c ON c.id = a.owner_company_id WHERE a.id = ?",
            (row.get("asset_id"),)).fetchone()
        indication = None
        if row.get("indication_id") is not None:
            got = conn.execute("SELECT name FROM indications WHERE id = ?",
                               (row["indication_id"],)).fetchone()
            indication = got[0] if got else None
        out.append({"ticker": asset[0] if asset else "", "asset": asset[1] if asset else "",
                    "asset_id": row.get("asset_id"), "indication": indication or "",
                    "region": row.get("region") or "", "scenario": row.get("scenario") or "",
                    "key": row.get("key") or "",
                    "year": "" if row.get("year") is None else str(row["year"]),
                    "book": row.get("book"), "file": row.get("file"), "why": row.get("why")})
    return out


def _key(row: dict) -> tuple:
    return tuple(str(row.get(k) or "").strip() for k in WITHHELD_KEY)


def _file(path: pathlib.Path) -> tuple[set, int]:
    """The tickers a seed file names and its row count."""
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(line for line in handle
                                       if not line.lstrip().startswith("#")))
    except OSError:
        return set(), 0
    return {(row.get("ticker") or "").strip().upper() for row in rows} - {""}, len(rows)


def judged(conn, names, seed_dir=None) -> tuple[list, int]:
    """The orphan files that say a name is wrong: those whose company the book holds
    assets for. A file for a company with no asset in the book cannot be judged by it,
    as in a book that is not built yet, where every file loads nothing. Returns the
    files and their rows."""
    import assumptions
    folder = pathlib.Path(seed_dir) if seed_dir else assumptions.SEED_DIR
    held = {row[0] for row in conn.execute(
        "SELECT DISTINCT c.ticker FROM assets a JOIN companies c ON c.id = a.owner_company_id")}
    files, rows = [], 0
    for name in sorted(names or []):
        tickers, count = _file(folder / name)
        if tickers & held:
            files.append(name)
            rows += count
    return files, rows


def compare(conn, loaded: dict, orphans_path=None, withheld_path=None,
            seed_dir=None) -> dict:
    """What ``assumptions.load_seeds`` found, against the registers: every orphan file
    (``judged``) and withheld row, the ones the registers do not list (``new_*``), and
    the register rows that no longer hold (``fixed_*``)."""
    orphans, orphan_rows = judged(conn, loaded.get("unresolved_files"), seed_dir)
    withheld = named(conn, loaded.get("withheld") or [])
    known_files, known_rows = known_orphans(orphans_path), known_withheld(withheld_path)
    return {"orphans": orphans, "orphan_rows": orphan_rows,
            "unjudged": len(loaded.get("unresolved_files") or []) - len(orphans),
            "withheld": withheld,
            "new_orphans": [f for f in orphans if f not in known_files],
            "new_withheld": [w for w in withheld if _key(w) not in known_rows],
            # A listed file the book cannot judge is not fixed: it says nothing either way.
            "fixed_orphans": sorted(known_files - set(orphans)
                                    - set(loaded.get("unresolved_files") or [])),
            "fixed_withheld": sorted(known_rows - {_key(w) for w in withheld})}


def summary(found: dict) -> dict:
    """The compact block a run's health carries."""
    return {"orphans": found["orphans"], "orphan_rows": found["orphan_rows"],
            "withheld": [{k: w[k] for k in (*WITHHELD_KEY, "book", "file", "why")}
                         for w in found["withheld"]],
            "new_orphans": found["new_orphans"],
            "new_withheld": [f"{w['ticker']} {w['asset']} {w['key']}"
                             + (f" {w['year']}" if w["year"] else "")
                             for w in found["new_withheld"]]}


def lines(found: dict) -> list[str]:
    out = [f"seeds: {len(found['orphans'])} file(s) load nothing ({found['orphan_rows']} rows),"
           f" {len(found['withheld'])} correction(s) withheld; new: "
           f"{len(found['new_orphans'])} file(s), {len(found['new_withheld'])} row(s)"]
    for name in found["new_orphans"]:
        out.append(f"  new orphan: {name}: no row resolves to an asset in this book. Fix the"
                   " brand to the asset's name, or list the file in data/unloaded_seed_files.txt"
                   " with why")
    for w in found["new_withheld"]:
        out.append(f"  new withheld: {w['ticker']} {w['asset']} {w['key']}"
                   + (f" {w['year']}" if w["year"] else "")
                   + f": the file says {w['file']}, the book keeps {w['book']} ({w['why']})")
    for name in found["fixed_orphans"]:
        out.append(f"  now loads: {name}: take it out of data/unloaded_seed_files.txt")
    for key in found["fixed_withheld"]:
        out.append(f"  no longer withheld: {' '.join(k for k in key if k)}: take it out of"
                   " data/withheld_seed_rows.csv")
    return out


def _is_live(path: pathlib.Path) -> bool:
    real = path.resolve()
    return real == LIVE_BOOK.resolve() or LIVE_BOOK.resolve() in real.parents


def main(argv: list) -> int:
    """``seed_check.py CLONE [--json]``: load this checkout's seeds onto a copy of a book
    and fail on a new orphan file or a new withheld row. Writes to CLONE, so it refuses
    the live book: clone it first (``cp -c``)."""
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print("usage: seed_check.py CLONE [--json]   (CLONE is a copy of a book; it is written)")
        return 64
    path = pathlib.Path(args[0])
    if not path.exists():
        print(f"seed_check: no book at {path}")
        return 66
    if _is_live(path):
        print(f"seed_check: {path} is the live book; clone it first (cp -c) and check the clone")
        return 2
    import assumptions
    import db
    conn = db.get_connection(str(path))
    try:
        found = compare(conn, assumptions.load_seeds(conn))
    finally:
        conn.close()
    if found["unjudged"]:
        print(f"seed_check: {found['unjudged']} file(s) name a company this book holds no"
              " asset for, so it cannot say whether they load")
    if "--json" in argv:
        print(json.dumps(found, indent=1, default=str))
    else:
        for line in lines(found):
            print(line)
    return 1 if found["new_orphans"] or found["new_withheld"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
