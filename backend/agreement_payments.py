"""Cash paid or received under a licence after the newest balance sheet.

Net cash is the newest balance sheet's. The acquisition ledger takes off what a company
paid for another since (acquisitions.paid_after) and the issue register adds what it raised
(issued_after), and an upfront under a licence was in neither: Sanofi paid Regeneron $1.0bn
in October 2026, days after the balance sheet Regeneron is valued on.

``data/agreement_payments.csv`` holds one row a company and payment, quoted from the filing.
A row lapses by itself the day a balance sheet dated on or after the payment arrives.
"""

from __future__ import annotations

import csv
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "agreement_payments.csv"


def rows(path=None) -> list[dict]:
    """The register's rows. One with no full date, no amount or no quote is left out."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(lines):
        row = {k: (v or "").strip() for k, v in r.items() if k}
        try:
            row["amount_usd"] = float(row["amount_usd"])
            row["tax_rate"] = float(row["tax_rate"]) if row["tax_rate"] else None
        except ValueError:
            continue
        if row["ticker"] and len(row["paid"]) == 10 and row["quote"]:
            row["net_usd"] = row["amount_usd"] * (1.0 - (row["tax_rate"] or 0.0))
            out.append(row)
    return out


def after(ticker: str, balance_sheet_as_of, path=None) -> dict:
    """{received, paid}: the company's rows after this balance sheet date. Neither where the
    date is not a full day: a payment cannot be placed against it."""
    as_of = str(balance_sheet_as_of or "")[:10]
    got = [r for r in rows(path) if r["ticker"].upper() == (ticker or "").upper()
           and len(as_of) == 10 and r["paid"] > as_of]
    return {"received": [r for r in got if r["amount_usd"] > 0],
            "paid": [r for r in got if r["amount_usd"] < 0]}
