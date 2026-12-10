"""A readout resolution a person found wrong, overturned from a committed file.

``catalyst_outcomes.reopen`` overturns a resolution in one book, the one it is run on, and
the reopening travels to the published book through ``local_resolutions.csv``. That
serves a finding made on the Mac. It does not serve one made from the repository, and it
cannot say what the result was instead: it puts the readout back to pending.

``data/readout_corrections.csv`` is the record of those findings, one row a wrong
resolution: the study by registry number, the outcome the book holds (``overturns``), the
outcome the source states (``outcome``, blank where the study has not read out), the day
of the result that was misread, the sentence and page that settle it, and why. The
refresh applies it after the hand-entered results, to whatever book it builds, so the
correction reaches the published book and survives a rebuild.

Nothing is rewritten. The wrong resolution stays on the ledger; a ``reopened`` row is
appended after it, through the same ``reopen_row`` a person's reopening uses, and the
odds step it made, if any, is undone (``undo_step``). Where the source states the result,
it is recorded by hand after the reopening, through ``announced_readouts.record``. The
change feed says so in a row of its own, and the readout report that landed the wrong
outcome is set aside with the reason.

A row acts only on a catalyst that stands at ``overturns`` on a resolution dated
``event_date``. A later result, read by a rule or a person, carries another day and is
never overturned by this file, so the file is applied every run and acts once.

The first rows are Bristol's release of 2026-11-25 on POETYK SLE-1 and SLE-2. Its
headline names both studies and the reader quoted the SLE-1 sentence, so on 2026-11-26
both studies landed met, and the window rule closed POETYK SjS-1, a Sjogren's study of
the same drug and phase, met on the same release.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

import announced_readouts
import catalyst_outcomes

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "readout_corrections.csv"
CTGOV = "https://clinicaltrials.gov/study/"
OUTCOMES = ("met", "missed")
CHANGED_BY = "data/readout_corrections.csv"
BASIS = ("a person read the company's release and found the resolution before this one "
         "wrong; the outcome is the one the release states, entered by hand with the "
         "sentence that states it")
_NCT = re.compile(r"NCT\d{8}")


def rows(path: Path | None = None) -> list[dict]:
    try:
        with open(path or CSV_PATH, newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
    except FileNotFoundError:
        return []
    return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(lines)]


def problem(row: dict, today: dt.date | None = None) -> str | None:
    """Why a row cannot be taken, or None."""
    if not _NCT.fullmatch(row.get("nct_id") or ""):
        return "a correction must name its study by registry number"
    if row.get("overturns") not in OUTCOMES:
        return "overturns must be the met or missed the book holds"
    if row.get("outcome") and row["outcome"] not in OUTCOMES:
        return "the outcome must be met, missed, or blank where the study has not read out"
    if row.get("outcome") == row["overturns"]:
        return "the outcome must differ from the one it overturns"
    try:
        day = dt.date.fromisoformat(row.get("event_date") or "")
    except ValueError:
        return "the correction must carry the day of the result it overturns"
    if day > (today or dt.date.today()):
        return "the result is dated ahead of today"
    if not (row.get("source_url") or "").startswith("http"):
        return "a correction must carry the page that settles it"
    if not row.get("reason"):
        return "a correction must say why the resolution was wrong"
    if row.get("outcome") and not row.get("quote"):
        return "an outcome must carry the sentence that states it"
    return None


def _label(conn, cat) -> str:
    """ "Sotyktu: POETYK SLE-2 (NCT05620407)", or as much of it as the book holds."""
    nct = (cat["source_url"] or "")[len(CTGOV):] or cat["description"]
    trial = conn.execute("SELECT acronym FROM trials WHERE nct_id = ?", (nct,)).fetchone()
    asset = conn.execute("SELECT brand_name, generic_name FROM assets WHERE id = ?",
                         (cat["asset_id"],)).fetchone() if cat["asset_id"] else None
    drug = (asset["brand_name"] or asset["generic_name"]) if asset else None
    study = f"{trial['acronym']} ({nct})" if trial and trial["acronym"] else nct
    return f"{drug}: {study}" if drug else study


def _feed(conn, ticker: str, nct: str, was: str, text: str) -> None:
    key = f"{ticker}|corrected:{nct}"
    if conn.execute("SELECT 1 FROM changes WHERE entity_type = 'company' AND entity_key = ?"
                    " AND change_type = 'readout_corrected'", (key,)).fetchone():
        return
    conn.execute(
        "INSERT INTO changes (entity_type, entity_key, field, old_value, new_value,"
        " change_type, significance) VALUES ('company', ?, 'readout', ?, ?,"
        " 'readout_corrected', 'high')",
        (key, was, text))


def apply(conn, path: Path | None = None, today: dt.date | None = None) -> dict:
    """Overturn each resolution the file names that the book still holds. The caller
    commits. {"corrected", "reopened", "already", "skipped"}."""
    today = today or dt.date.today()
    out = {"corrected": 0, "reopened": 0, "already": 0, "skipped": []}

    def skip(row, why):
        out["skipped"].append({"nct_id": row.get("nct_id"), "why": why})

    for r in rows(path):
        why = problem(r, today)
        if why:
            skip(r, why)
            continue
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (r["ticker"],)).fetchone()
        if company is None:
            skip(r, f"no company {r['ticker']}")
            continue
        found = conn.execute(
            "SELECT id, company_id, asset_id, status, description, source_url FROM catalysts"
            " WHERE catalyst_type = 'data readout' AND company_id = ?"
            "   AND (source_url = ? OR description = ?) ORDER BY id",
            (company["id"], CTGOV + r["nct_id"], r["nct_id"])).fetchall()
        if not found:
            skip(r, f"no readout on the calendar for {r['nct_id']}")
            continue
        acted = False
        for cat in found:
            if cat["status"] != r["overturns"]:
                continue
            res = conn.execute(
                f"""SELECT * FROM catalyst_resolutions res WHERE catalyst_id = ?
                      AND outcome = ? AND {catalyst_outcomes.standing()}
                    ORDER BY id DESC LIMIT 1""", (cat["id"], r["overturns"])).fetchone()
            if res is None or str(res["event_date"] or "")[:10] != r["event_date"]:
                continue
            acted = True
            evidence = (f"{r['reason']} (overturns the {res['outcome']} read from "
                        f"{(res['evidence'] or res['source'] or '')[:240]})")
            catalyst_outcomes.reopen_row(conn, cat["id"], evidence, res["event_date"], today)
            catalyst_outcomes.undo_step(
                conn, cat["id"], cat["asset_id"], r["reason"], CHANGED_BY,
                res["event_id"] if "event_id" in res.keys() else None)
            label = _label(conn, cat)
            read_on = str(res["resolved_at"] or "")[:10]
            if r["outcome"]:
                announced_readouts.record(
                    conn, cat["id"], r["outcome"], r["event_date"],
                    f"{r['source_url']}: {r['quote']}", BASIS, announced_readouts.SOURCE,
                    automated=False, today=today)
                said = ("met its primary endpoint" if r["outcome"] == "met"
                        else "did not meet its primary endpoint")
                text = (f"{label} {said}, announced {r['event_date']}; corrected by hand, "
                        f"overturning the {r['overturns']} read on {read_on}.")
                out["corrected"] += 1
            else:
                text = (f"{label} has not read out; the {r['overturns']} read on {read_on} "
                        f"from a result announced {r['event_date']} is overturned and the "
                        f"readout is pending again.")
                out["reopened"] += 1
            _feed(conn, r["ticker"], r["nct_id"], r["overturns"], text)
            # The report that landed the wrong outcome is current state, not history:
            # it leaves the Catalysts tab with the reason instead of reading as landed.
            conn.execute(
                "UPDATE readout_reports SET state = 'set_aside', reason = ?, updated_at = ?"
                " WHERE catalyst_id = ? AND state = 'landed' AND outcome = ?",
                (f"a person overturned this: {r['reason']} ({r['source_url']})",
                 today.isoformat(), cat["id"], r["overturns"]))
        if not acted:
            out["already"] += 1
    return out
