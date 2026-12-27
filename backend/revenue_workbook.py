"""Product quarters from a company's own workbook (audit FR-1, 2026-12-27).

Roche files nothing with the SEC, so no results release of its reaches the earnings
exhibit reader, and its products had no quarter on file: R5's ceiling rule could not test
Ocrevus, Hemlibra or Vabysmo, and nothing dated their bases. Roche's Finance Information
Tool workbook prints them. Its product sheet carries two blocks (``roche.parse_products``
reads the first for the year):

- year to date, each product's first quarter, half year, nine months and year:
  "Q1 2025 / H1 2025 / YTD Sep 25 / 2025 / Q1 2026 / H1 2026 / YTD Sep 26 / 2026";
- after the blank rows, "Global - Quarterly", the same products a quarter to a column:
  "Q1 2025 / Q2 2025 / ... / Q4 2026".

A quarter is taken from the second block only where the first block's own figures prove
it: the first quarter is the first-quarter column, the first two add to the half year,
the first three to the nine months and all four to the year, each within the rounding of
whole millions. A quarter that does not reconcile, or whose year to date is not printed
yet, is left out, never estimated.
"""
from __future__ import annotations

import datetime as dt
import re

MILLION = 1_000_000.0
_QUARTER_LABEL = re.compile(r"^\s*Q([1-4])\s+((?:19|20)\d\d)\s*$")
_YTD_LABEL = {
    "Q1": re.compile(r"^\s*Q1\s+((?:19|20)\d\d)\s*$"),
    "H1": re.compile(r"^\s*H1\s+((?:19|20)\d\d)\s*$"),
    "9M": re.compile(r"^\s*YTD\s+Sep\s+(\d\d)\s*$", re.I),
}
_QUARTERLY_TITLE = re.compile(r"quarterly", re.I)


def _label(cell) -> str:
    return "" if cell is None else str(cell).strip()


def _number(cell):
    return float(cell) if isinstance(cell, (int, float)) and not isinstance(cell, bool) else None


def _ytd_columns(header: list) -> dict:
    """{(kind, year): column} for the year-to-date block's header: Q1, H1, 9M and FY.
    The first time each appears, since the growth-rate block repeats the labels."""
    out = {}
    for index, cell in enumerate(header):
        if isinstance(cell, int) and 1990 < cell < 2100:
            out.setdefault(("FY", cell), index)
            continue
        text = _label(cell)
        for kind, pattern in _YTD_LABEL.items():
            found = pattern.match(text)
            if found:
                year = int(found.group(1))
                year = 2000 + year if year < 100 else year
                out.setdefault((kind, year), index)
    return out


def _quarter_columns(header: list) -> dict:
    """{(quarter, year): column} for the quarterly block's header."""
    out = {}
    for index, cell in enumerate(header):
        found = _QUARTER_LABEL.match(_label(cell))
        if found:
            out.setdefault((int(found.group(1)), int(found.group(2))), index)
    return out


def _products(rows: list, start: int, stop: int) -> dict:
    """{product: row} for the global rows of one block: a product's own line, not the
    "thereof" regions under it, between ``start`` and ``stop``."""
    out = {}
    for row in rows[start:stop]:
        name = _label(row[0] if row else None)
        if not name or name.lower().startswith(("thereof", "pharma products")):
            continue
        out.setdefault(name, row)
    return out


def _agree(total, parts) -> bool:
    """Whether whole-million ``parts`` add to a whole-million ``total`` within rounding."""
    return abs(sum(parts) - total) <= 0.5 * (len(parts) + 1) + 1e-9


def roche_quarters(rows: list) -> tuple:
    """(records, notes): each product's quarters the workbook prints and proves, as
    product records for ``fetchers.financials_ir``: product, region None, fiscal_year,
    period "Q1" to "Q4", period_end, value in francs, unit CHF."""
    title = next((i for i, row in enumerate(rows)
                  if any(_QUARTERLY_TITLE.search(_label(c)) for c in (row or [])[:3])), None)
    if title is None or title + 1 >= len(rows):
        return [], ["the product sheet carries no quarterly block, so no quarter was read"]
    quarter_cols = _quarter_columns(rows[title + 1])
    ytd_cols = _ytd_columns(rows[1] if len(rows) > 1 else [])
    if not quarter_cols or not ytd_cols:
        return [], ["the product sheet's quarterly or year-to-date header could not be read"]
    ytd = _products(rows, 2, title)
    quarterly = _products(rows, title + 2, len(rows))
    records, refused = [], []
    for product, row in quarterly.items():
        own = ytd.get(product)
        if own is None:
            continue
        for year in sorted({y for _q, y in quarter_cols}):
            got = {}
            for q in (1, 2, 3, 4):
                column = quarter_cols.get((q, year))
                value = _number(row[column]) if column is not None and column < len(row) else None
                if value is None:
                    break
                got[q] = value
            checks = {1: ("Q1", year), 2: ("H1", year), 3: ("9M", year), 4: ("FY", year)}
            for q in sorted(got):
                column = ytd_cols.get(checks[q])
                total = _number(own[column]) if column is not None and column < len(own) else None
                parts = [got[k] for k in range(1, q + 1)]
                if total is None:
                    break
                if not _agree(total, parts):
                    refused.append(f"{product} Q{q} {year}")
                    break
                month = q * 3
                records.append({
                    "product": product, "region": None, "fiscal_year": year,
                    "period": f"Q{q}",
                    "period_end": dt.date(year, month, 30 if month in (6, 9) else 31).isoformat(),
                    "value": got[q] * MILLION, "unit": "CHF",
                    "note": (f"quarterly block, Q{q} {year} {got[q]:,.0f}mm, proven against the "
                             f"year to date ({checks[q][0]} {year} {total:,.0f}mm)")})
    notes = []
    if refused:
        notes.append(f"{len(refused)} product quarters did not reconcile with the year to "
                     f"date and were not written: {', '.join(refused[:12])}")
    return records, notes
