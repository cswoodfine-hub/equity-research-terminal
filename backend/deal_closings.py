"""When a pending acquisition closes, from the target's own filing (deal step 7).

A deal agreed and not completed is a row in data/pending_acquisitions.csv, and until
2026-12-04 the row came out only when someone read the target's filings and saw the
Item 2.01 ("Completion of Acquisition or Disposition of Assets"). Vertex filed none for
Crinetics and the register carried Palsonify as open for weeks after it closed.

This reads each pending target's EDGAR filing list by its CIK (the register's
``target_cik``), which states every 8-K's items, and records the first 8-K carrying 2.01
filed on or after the announcement as the closing. From then on the deal reads as
completed on that day: the pending register leaves it out, and the acquisition ledger reads
it as completed, so its upfront comes off net cash until a balance sheet dated after the
closing arrives (acquisitions.paid_after). The register row stays in the file: the deal is
held at the price paid until the first evidence after closing (deal_carry.py), and the row is
what says so.

It is run by the hourly watch and by the refresh. One request a pending target, and a
pass that finds no completion writes nothing, as the watch requires. The day recorded is
the filing date: the 8-K is due within four business days of the closing, so the deal
closed on or a little before it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request

import db

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
COMPLETION = "2.01"
FORMS = ("8-K", "8-K/A")
TIMEOUT_S = 30


def _get(url: str) -> dict:
    import contact
    req = urllib.request.Request(url, headers={"User-Agent": contact.sec_agent()})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


def completion(submissions: dict, since: str):
    """(filing date, accession, items) of the first 8-K with Item 2.01 filed on or after
    ``since``, or None. EDGAR lists recent filings newest first."""
    recent = ((submissions or {}).get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    found = None
    for i, form in enumerate(forms):
        items = [x.strip() for x in str((recent.get("items") or [""] * len(forms))[i]).split(",")]
        filed = str((recent.get("filingDate") or [""] * len(forms))[i])
        if form in FORMS and COMPLETION in items and filed >= since:
            found = (filed, recent["accessionNumber"][i], ",".join(items))
    return found


def closed(conn) -> dict:
    """{(ACQUIRER, target): closing row} for every closing the watcher has recorded."""
    try:
        return {(r["ticker"].upper(), r["target"]): dict(r)
                for r in conn.execute("SELECT * FROM deal_closings")}
    except Exception:
        return {}


def closed_default() -> dict:
    """``closed`` on the book at the default path, or {} where there is none."""
    try:
        if not db.DB_PATH.exists():
            return {}
        conn = db.get_connection()
        try:
            return closed(conn)
        finally:
            conn.close()
    except Exception:
        return {}


def check(db_path=None, get=None, register_path=None) -> dict:
    """Read each pending target's filings once; record a completion where one is filed.
    {asked, found: [...], errors: [...]}."""
    import pending_acquisitions
    if get is None and os.environ.get("ER_TOOL_DEAL_CLOSINGS", "1") == "0":
        # The suite's setting (tests/conftest.py): a test that runs the watch or the
        # refresh does not ask EDGAR about the real register's targets.
        return {"asked": 0, "found": [], "errors": [], "skipped": "off"}
    get = get or _get
    targets = {}
    for r in pending_acquisitions.rows(register_path, include_closed=True):
        if r.get("target_cik"):
            targets.setdefault((r["acquirer"].upper(), r["target"]),
                               (int(r["target_cik"]), r["announced"] or "0000-00-00"))
    conn = db.get_connection(db_path)
    try:
        done = closed(conn)
        found, errors, asked = [], [], 0
        for (ticker, target), (cik, since) in sorted(targets.items()):
            if (ticker, target) in done:
                continue
            asked += 1
            try:
                hit = completion(get(SUBMISSIONS.format(cik=cik)), since)
            except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
                errors.append(f"{target}: {exc}")
                continue
            if hit is None:
                continue
            filed, accession, items = hit
            conn.execute(
                """INSERT OR IGNORE INTO deal_closings
                       (ticker, target, target_cik, closed_on, accession, items, found_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (ticker, target, cik, filed, accession, items,
                 dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
            # Committed before the next target is asked: left open, the book's write lock
            # was held through every later EDGAR request.
            conn.commit()
            found.append({"ticker": ticker, "target": target, "closed_on": filed,
                          "accession": accession})
        return {"asked": asked, "found": found, "errors": errors}
    finally:
        conn.close()
