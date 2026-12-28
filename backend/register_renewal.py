"""Which curated balance sheet rows a new quarter has overtaken, and the filing to read.

Two registers are dated to one balance sheet and are not carried to the next:

* ``data/no_borrowings.csv`` says a filer had borrowed nothing on a date. ``cashflow``
  takes debt as nil only where a row's date is the balance sheet's own, so the day the
  next quarter's figures arrive the row no longer answers, net cash is not on file and
  the company loses its fair value and every priced gate with it. That is the safe way
  to fail, and it failed silently: on 2026-11-30, 32 of 75 companies had been unvalued
  since their third-quarter reports and nothing said so.
* ``data/other_claims.csv`` holds claims a filing states in words. A claim does not
  lapse, which is the opposite hazard: an amount dated to June stays in the arithmetic
  after the September balance sheet has moved it, or has already taken it in. Ultragenyx's
  voucher proceeds were a claim "not in the 30 June figures" and would have been counted
  twice once a balance sheet held the cash.

A third thing is dated and says nothing when it ages: the debt line itself. ``cashflow``
nets the newest one within 400 days of the cash, so a filer whose newer balance sheets
tag no borrowings the ladder can read goes on being valued on the old line. Ionis's
2025-12-31 line stood against its 2026-09-30 cash after $432.5mm of it had been repaid
(audit BS-1). ``stale_debt`` lists every company whose debt line is more than a quarter
older than its cash, with the report to read: the row to write is the newer balance
sheet's borrowings in ``data/balance_sheet_updates.csv``.

A fourth is a share row with no end. ``data/issued_after_balance_sheet.csv`` adds a
common-equivalent security's shares to the divisor until someone enters the day the
filer's own count holds them, and for a warrant that is exercised over time the number
left moves each quarter: Vor's 2025 Warrants went from 45.9mm to 31.2mm in the nine months
to September 2026. ``open_issues`` lists every such row a periodic report has been filed
after, with the report to read.

A fifth is the balance sheet itself. A company valued on a balance sheet older than a
report it has filed is valued on cash and debt that have moved: on 2026-12-26 nine
companies with a third of the book's equity stood on sheets six to twelve months old
(audit FR-2, BS-3). ``stale_sheets`` names each, with the report to read where the
filing list shows one.

``worklist`` names all five the day they happen. It reads and changes nothing: a row is
a filer's own statement and somebody has to read the filing, since two of the companies
whose rows lapsed in the third quarter of 2026 had borrowed by then (Viking, Autolus).
The scheduled run puts the count in its health summary, so a lapse is a notice the next
morning and not a discovery a month on.

    backend/.venv/bin/python backend/register_renewal.py        # the list, with links
"""

from __future__ import annotations

import csv
import json
import sys

import cashflow
import db
import other_claims

PERIODIC_FORMS = ("10-Q", "10-K", "20-F", "40-F", "6-K")


def _register_rows(path=None) -> dict:
    """{ticker: sorted balance sheet dates on file} from the register of borrowings."""
    source = cashflow.NO_BORROWINGS if path is None else path
    out: dict = {}
    try:
        with open(source, newline="", encoding="utf-8") as handle:
            rows = csv.DictReader(l for l in handle if not l.lstrip().startswith("#"))
            for row in rows:
                ticker = (row.get("ticker") or "").strip().upper()
                day = (row.get("as_of") or "").strip()
                if ticker and day:
                    out.setdefault(ticker, []).append(day)
    except OSError:
        return {}
    return {t: sorted(days) for t, days in out.items()}


def _filing(conn, company_id: int, balance_date: str) -> dict | None:
    """The first periodic report filed on or after a balance sheet date: where the
    statement for that date is, if the company makes one."""
    marks = ",".join("?" * len(PERIODIC_FORMS))
    row = conn.execute(
        f"""SELECT form_type, filed_date, accession, url FROM filings
             WHERE company_id = ? AND form_type IN ({marks}) AND filed_date >= ?
             ORDER BY filed_date, id LIMIT 1""",
        (company_id, *PERIODIC_FORMS, balance_date)).fetchone()
    return dict(row) if row else None


# A periodic report filed this long after a balance sheet is a later period's: every
# filer in the book files the report of a balance sheet within 100 days of it (a 10-K
# within 90, the 20-Fs read in 2026 within 80). And a balance sheet this old is
# overtaken whatever the filing list says: a half year's report comes out within about
# 220 days of the year end before it, and a year's within about 220 of the half year.
OWN_REPORT_DAYS = 100
SHEET_STALE_DAYS = 240
# How long a report has been on file before the book is expected to have read it.
REPORT_SETTLE_DAYS = 15
# Forms that are always a periodic report. A 6-K is a press release as often as a
# results report, so the filing list cannot say which a 6-K is.
REPORT_FORMS = ("10-Q", "10-K", "20-F", "40-F")


def stale_sheets(conn, today=None) -> list:
    """Every company valued on a balance sheet a filed report has overtaken: one whose
    filing list holds a 10-Q, 10-K, 20-F or 40-F filed more than ``OWN_REPORT_DAYS`` after
    the balance sheet and more than ``REPORT_SETTLE_DAYS`` ago, or whose balance sheet is
    more than ``SHEET_STALE_DAYS`` old. ``today`` is a date; the clock where it is None.

    A company whose interim reports are 6-Ks with no XBRL (GSK, Novo) or a workbook
    (Bayer) is caught by its age alone: the remedy there is the report's balance sheet,
    read into data/balance_sheet_updates.csv.
    """
    import datetime as dt
    today = today or dt.date.today()
    marks = ",".join("?" * len(REPORT_FORMS))
    out = []
    for co in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker"):
        anchor = cashflow._instant(conn, co["id"], "CashAndEquivalents")
        if not anchor:
            continue
        sheet = anchor["period_end"]
        try:
            days = (today - dt.date.fromisoformat(str(sheet)[:10])).days
        except ValueError:
            continue
        newer = conn.execute(
            f"""SELECT form_type, filed_date, accession, url FROM filings
                 WHERE company_id = ? AND form_type IN ({marks})
                   AND filed_date > date(?, '+{OWN_REPORT_DAYS} days')
                   AND filed_date <= date(?, '-{REPORT_SETTLE_DAYS} days')
                 ORDER BY filed_date DESC, id DESC LIMIT 1""",
            (co["id"], *REPORT_FORMS, sheet, today.isoformat())).fetchone()
        if newer is not None:
            why = (f"its {newer['form_type']} filed {newer['filed_date']} is for a later "
                   "period")
        elif days > SHEET_STALE_DAYS:
            why = f"the balance sheet is {days} days old"
        else:
            continue
        out.append({"ticker": (co["ticker"] or "").upper(), "balance_date": sheet,
                    "days": days, "why": why, "filing": dict(newer) if newer else None})
    return out


def _open_issues(conn, issues_path=None) -> list:
    """Every share row with no ``in_count_from`` that a periodic report has overtaken: the
    row quotes one filing, and a report filed after it may state a different number
    outstanding, or that the security has converted."""
    import issued_after
    marks = ",".join("?" * len(PERIODIC_FORMS))
    out = []
    for row in issued_after.rows(issues_path):
        if row["in_count_from"] or not row["common_shares"]:
            continue
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (row["ticker"].upper(),)).fetchone()
        if company is None:
            continue
        read = conn.execute("SELECT filed_date FROM filings WHERE company_id = ?"
                            " AND accession = ?", (company["id"], row["source"])).fetchone()
        since = (read["filed_date"] if read and read["filed_date"] else row["closed"])
        newer = conn.execute(
            f"""SELECT form_type, filed_date, accession, url FROM filings
                 WHERE company_id = ? AND form_type IN ({marks}) AND filed_date > ?
                 ORDER BY filed_date DESC, id DESC LIMIT 1""",
            (company["id"], *PERIODIC_FORMS, since)).fetchone()
        if newer is None:
            continue
        out.append({"ticker": row["ticker"].upper(), "security": row["security"],
                    "common_shares": row["common_shares"], "read_from": row["source"],
                    "read_on": since, "filing": dict(newer)})
    return out


def worklist(db_path=None, register_path=None, claims_path=None, issues_path=None,
             today=None) -> dict:
    """{"borrowings": [...], "claims": [...], "counts": {...}}.

    ``borrowings``: every company with cash on a balance sheet, no debt line within a
    year of it and no register row for that date. ``state`` is "lapsed" where an earlier
    balance sheet had a row (the valuation was lost when the quarter rolled) and "never"
    where none ever did. ``claims``: every curated claim dated before its company's
    balance sheet, to be read again against the newer filing. ``stale_debt``: every
    company whose debt line is older than its cash by more than
    ``cashflow.DEBT_STALE_DAYS``. ``open_issues``: every share row with no
    ``in_count_from`` that a periodic report has been filed after (``_open_issues``).
    ``stale_sheets``: every company on a balance sheet a filed report has overtaken
    (``stale_sheets``), dated by ``today`` where given.
    """
    rows = _register_rows(register_path)
    curated = other_claims.curated(claims_path)
    conn = db.get_connection(db_path)
    borrowings, claims, stale = [], [], []
    try:
        for co in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker"):
            ticker = (co["ticker"] or "").upper()
            anchor = cashflow._instant(conn, co["id"], "CashAndEquivalents")
            balance = anchor["period_end"] if anchor else None
            if not balance:
                continue
            for line in curated.get(ticker, []):
                if line.get("as_of") and line["as_of"] < balance:
                    claims.append({"ticker": ticker, "item": line["item"],
                                   "label": line["label"], "as_of": line["as_of"],
                                   "balance_date": balance,
                                   "value": line["value"] * line["sign"]})
            debt = cashflow._instant_at(conn, co["id"], "TotalDebt", balance,
                                        cashflow.DEBT_WITHIN_DAYS)
            if debt:
                days = cashflow._days_between(debt["period_end"], balance)
                if days > cashflow.DEBT_STALE_DAYS:
                    stale.append({"ticker": ticker, "balance_date": balance,
                                  "debt_as_of": debt["period_end"], "days": days,
                                  "value": debt["value"],
                                  "filing": _filing(conn, co["id"], balance)})
                continue
            held = rows.get(ticker, [])
            if balance in held:
                continue
            earlier = [d for d in held if d < balance]
            borrowings.append({
                "ticker": ticker, "balance_date": balance,
                "state": "lapsed" if earlier else "never",
                "last_row": earlier[-1] if earlier else None,
                "filing": _filing(conn, co["id"], balance)})
        open_issues = _open_issues(conn, issues_path)
        sheets = stale_sheets(conn, today)
    finally:
        conn.close()
    lapsed = [b["ticker"] for b in borrowings if b["state"] == "lapsed"]
    return {"borrowings": borrowings, "claims": claims, "stale_debt": stale,
            "open_issues": open_issues, "stale_sheets": sheets,
            "counts": {"lapsed": len(lapsed),
                       "never": sum(1 for b in borrowings if b["state"] == "never"),
                       "claims": len(claims), "stale_debt": len(stale),
                       "open_issues": len(open_issues), "stale_sheets": len(sheets)},
            "lapsed": lapsed}


def _lapsed_last_run(db_path) -> list | None:
    """The lapsed list the last finished run recorded, or None where none did."""
    conn = db.get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT detail FROM refresh_runs WHERE finished_at IS NOT NULL
                ORDER BY id DESC LIMIT 5""").fetchall()
    finally:
        conn.close()
    for row in rows:
        try:
            held = ((json.loads(row["detail"] or "{}").get("health") or {})
                    .get("registers"))
        except ValueError:
            continue
        if held is not None:
            return list(held.get("lapsed") or [])
    return None


def health(db_path=None) -> dict | None:
    """The part of ``worklist`` a run's health summary carries, or None where it cannot
    be read. Never raises: a check on the registers must not cost a run.

    ``new`` is the companies lapsed now that the last run did not list, and is what
    makes a run abnormal: a row that stays lapsed is in every summary, and a notice
    every morning for the same three companies would teach the reader to ignore it.
    The first run to carry the check counts every lapsed row as new."""
    try:
        work = worklist(db_path)
        before = _lapsed_last_run(db_path)
    except Exception:
        return None
    lapsed = work["lapsed"]
    return {"lapsed": lapsed,
            "new": sorted(set(lapsed) - set(before or [])),
            "never": work["counts"]["never"],
            "claims_to_reread": sorted({c["ticker"] for c in work["claims"]}),
            "stale_debt": sorted(s["ticker"] for s in work["stale_debt"]),
            "open_issues": sorted({i["ticker"] for i in work["open_issues"]}),
            # The scorecard's "companies on a balance sheet older than a filed report".
            "stale_sheets": sorted(s["ticker"] for s in work["stale_sheets"])}


def _print(work: dict) -> None:
    counts = work["counts"]
    print(f"register of borrowings: {counts['lapsed']} lapsed, {counts['never']} never "
          f"stated; claims older than their balance sheet: {counts['claims']}; debt "
          f"lines more than a quarter older than their cash: {counts['stale_debt']}")
    for sh in work["stale_sheets"]:
        filing = sh["filing"] or {}
        print(f"  {sh['ticker']:6} sheet  {sh['balance_date']}: {sh['why']}"
              + (f"  read: {filing.get('url') or filing.get('accession')}" if filing else ""))
    for i in work["open_issues"]:
        print(f"  {i['ticker']:6} shares {i['common_shares']:,.0f} of {i['security']}, read from "
              f"{i['read_from']}: read again in {i['filing']['form_type']} "
              f"{i['filing']['filed_date']} {i['filing'].get('url') or ''}".rstrip())
    for s in work["stale_debt"]:
        filing = s["filing"] or {}
        print(f"  {s['ticker']:6} debt   dated {s['debt_as_of']}, {s['days']} days before "
              f"the {s['balance_date']} balance sheet"
              f"  read: {filing.get('form_type') or 'no report on file'} "
              f"{filing.get('filed_date') or ''} {filing.get('url') or ''}".rstrip())
    for b in work["borrowings"]:
        filing = b["filing"] or {}
        print(f"  {b['ticker']:6} {b['state']:6} balance sheet {b['balance_date']}"
              f"  last row {b['last_row'] or 'none'}"
              f"  read: {filing.get('form_type') or 'no report on file'} "
              f"{filing.get('filed_date') or ''} {filing.get('url') or ''}".rstrip())
    for c in work["claims"]:
        print(f"  {c['ticker']:6} claim  {c['item']} dated {c['as_of']}, balance sheet "
              f"{c['balance_date']}: {c['value']:+,.1f}")


if __name__ == "__main__":
    result = worklist()
    if "--json" in sys.argv:
        print(json.dumps(result, indent=1))
    else:
        _print(result)
