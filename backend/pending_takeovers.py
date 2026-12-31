"""A company in the book that has agreed to be bought for cash, and the price agreed.

``pending_acquisitions.py`` is the acquirer's side: a target's product held in the buyer's
book. This is the other side. Curium agreed on 2026-08-03 to buy Lantheus for cash, and from
that day Lantheus traded on the bid, not on its drugs: the size screen of 5 December 2026
read its value at a fraction of the share price and called it a gap, when the price was the
offer less the chance it fails. Since 2026-12-28 the company is carried at the cash agreed
until the deal closes (accuracy plan D5), and is not rated. The company's own value is still
worked out and stated beside it, because it is what a holder is left with if the deal
breaks, and every page says first that the price is a bid.

``data/pending_takeovers.csv`` holds the deals, one row a target, each quoting the Item
1.01. A row comes out when the target files its Item 2.01, or when the deal breaks.
A contingent value right is stated at its most and never added to the cash: what it pays
waits on milestones the book does not price.
"""

from __future__ import annotations

import csv
import pathlib

import db

DATA = db.BACKEND_DIR.parent / "data" / "pending_takeovers.csv"
FIELDS = ("target", "acquirer", "announced", "cash_per_share", "cvr_max_per_share",
          "currency", "terms", "accession", "expected_close")


def _float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def rows(path=None) -> list[dict]:
    """The register's rows, comment lines skipped. A missing file is an empty register."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(lines):
        entry = {k: (r.get(k) or "").strip() for k in FIELDS}
        entry["cash_per_share"] = _float(entry["cash_per_share"])
        entry["cvr_max_per_share"] = _float(entry["cvr_max_per_share"])
        if entry["target"] and entry["cash_per_share"]:
            entry["target"] = entry["target"].upper()
            out.append(entry)
    return out


def for_target(ticker: str, path=None) -> dict | None:
    return next((r for r in rows(path) if r["target"] == (ticker or "").upper()), None)


def sentence(entry: dict, target_name: str | None = None) -> str:
    """The one sentence the company's note leads with."""
    who = target_name or entry["target"]
    cvr = (f" plus a contingent value right of up to ${entry['cvr_max_per_share']:,.2f}"
           if entry.get("cvr_max_per_share") else "")
    when = f", expected to close {entry['expected_close']}" if entry.get("expected_close") else ""
    return (f"{who} has agreed to be bought by {entry['acquirer']} for "
            f"${entry['cash_per_share']:,.2f} a share in cash{cvr} (agreed "
            f"{entry['announced']}{when}), so its share price is the bid less the chance "
            f"the deal fails, not a view of its drugs. Its value here is the cash agreed "
            f"until the deal closes. The sum of its parts, stated beside it, is what a "
            f"holder keeps if the deal breaks.")


def bid(ticker: str, close: float | None, target_name: str | None = None,
        path=None) -> dict | None:
    """The bid as the verdict carries it: the cash, the contingent right at its most, the
    price's discount to the cash, and the note's sentence. None with no bid on file."""
    entry = for_target(ticker, path)
    if entry is None:
        return None
    cash = entry["cash_per_share"]
    return {**entry,
            "spread_pct": (cash / close - 1) if close else None,
            "sentence": sentence(entry, target_name)}
