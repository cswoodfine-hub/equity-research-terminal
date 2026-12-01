"""Cash raised and shares issued that the newest balance sheet and share count do not hold.

A valuation takes a company's cash from its newest balance sheet and divides by its newest
filed share count. An issue that closes after both is in neither, and where it is large the
value per share is wrong by the whole of it. Summit sold AstraZeneca $2.0bn of Class A
convertible preferred stock on 5 October 2026, convertible into 108,955,369 common shares:
on 1 December 2026 the book held $629.8mm of cash at 30 September, none of the proceeds and
none of the shares.

``data/issued_after_balance_sheet.csv`` carries each such issue in one row, cash and shares
together, read off the filing with a quote. The two halves lapse apart, because they are
caught up by different filings:

- the proceeds are added while the issue closed after the balance sheet in use, and stop
  the day a balance sheet dated on or after the closing arrives, since its cash holds them;
- the shares are added while the share count in use ends before ``in_count_from``. For
  common stock that is the closing date. For a security that is common stock in all but
  name and has not converted it is blank, and the shares are added until someone enters
  the day it converted: a loss-making filer leaves it out of its diluted count for as long
  as it stands, since it would be anti-dilutive.

Only a security that shares with the common as if converted belongs here. One with a claim
of its own ahead of the common (a liquidation preference at what was paid, a mandatory
redemption at a fixed amount) is a claim, and ``data/other_claims.csv`` is its place.

``financings.py`` reads raises out of filing text by itself and adds one only where the
share count already holds its shares. A raise entered here is taken from here alone
(``month_closed``), so it is never counted twice.
"""

from __future__ import annotations

import csv
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "issued_after_balance_sheet.csv"
FIELDS = ("ticker", "security", "closed", "proceeds_usd", "common_shares", "in_count_from",
          "source", "quote", "note")


def rows(path=None) -> list[dict]:
    """The register's rows, comment lines skipped. A row without a ticker, a closing date
    or a quote is left out: it cannot be checked against a filing."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(lines):
        row = {k: (r.get(k) or "").strip() for k in FIELDS}
        if not (row["ticker"] and len(row["closed"]) == 10 and row["quote"]):
            continue
        row["proceeds_usd"] = _number(row["proceeds_usd"])
        row["common_shares"] = _number(row["common_shares"])
        out.append(row)
    return out


def _number(text: str) -> float | None:
    try:
        return float(text.replace(",", "")) if text else None
    except ValueError:
        return None


def for_company(ticker: str, path=None) -> list[dict]:
    return [r for r in rows(path) if r["ticker"].upper() == (ticker or "").upper()]


def cash(ticker: str, balance_sheet_as_of: str | None, path=None) -> dict:
    """{total, rows} of proceeds from issues that closed after this balance sheet date.
    Nothing where the date is unknown: an issue cannot be placed against it."""
    if not balance_sheet_as_of or len(str(balance_sheet_as_of)) < 10:
        return {"total": None, "rows": []}
    got = [r for r in for_company(ticker, path)
           if r["proceeds_usd"] and r["closed"] > str(balance_sheet_as_of)[:10]]
    return {"total": sum(r["proceeds_usd"] for r in got) or None, "rows": got}


def shares(ticker: str, count_period_end: str | None, path=None) -> dict:
    """{total, rows} of common shares, as converted, that a share count ending on this day
    does not hold. A count with no date is taken to hold none of them."""
    end = str(count_period_end or "")[:10]
    got = [r for r in for_company(ticker, path) if r["common_shares"]
           and (not r["in_count_from"] or not end or end < r["in_count_from"])]
    return {"total": sum(r["common_shares"] for r in got) or None, "rows": got}


def month_closed(ticker: str, path=None) -> set:
    """The closing months of this company's rows, for the reader that finds raises in
    filing text to leave alone."""
    return {r["closed"][:7] for r in for_company(ticker, path)}
