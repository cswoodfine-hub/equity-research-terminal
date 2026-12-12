"""Companies with no programme left that carries value, and what they are worth instead.

A company with no modelled asset has an enterprise value of nil, and the fair value
refuses it: "enterprise value is not on file". That is right for a company whose live
programmes the book has not modelled yet, since net cash alone would call the pipeline
worthless. It is wrong for a company whose own filings say there is no pipeline: Caribou
stopped both of its clinical programmes on 2026-10-02 to weigh alternatives up to
dissolution, Sangamo sold its programmes in Chapter 11, Adaptimmune sold its products and
keeps a shell to collect milestones. For those the refusal hides the one figure that can
be stated: what is left on the balance sheet.

``data/no_programme_left.csv`` names each such company with the filing that shows it.
A row does not add a pipeline or change a single input. It lets ``breakpoints.Book`` take
a nil enterprise value for that company, and ``fair_value.company`` state the value the
row chooses: the net cash the sum of the parts already works out, or a liquidation figure,
cash less every stated liability less the stated cost of stopping, over the same share
count, floored at nil. ``none`` names the company and gives no value where neither figure
can be stated honestly.

A proposed rule (2026-12-11), waiting on the analyst's approval.
"""

from __future__ import annotations

import csv
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "no_programme_left.csv"
VALUE_ON = ("net_cash", "liquidation", "none")


def _number(text):
    text = (text or "").strip()
    return float(text) if text else None


def load(path=None) -> dict[str, dict]:
    """{ticker: row}, the newest ``liq_as_of`` (then ``stated_on``) for each ticker. A row
    whose ``value_on`` is not one of VALUE_ON is skipped, so a typo cannot value a company
    on a figure nobody chose."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return {}
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle
                                   if not line.lstrip().startswith("#")))
    out: dict[str, dict] = {}
    for row in rows:
        ticker = (row.get("ticker") or "").strip().upper()
        value_on = (row.get("value_on") or "").strip()
        if not ticker or value_on not in VALUE_ON:
            continue
        entry = {
            "ticker": ticker, "state": (row.get("state") or "").strip(),
            "stated_on": (row.get("stated_on") or "").strip() or None,
            "accession": (row.get("accession") or "").strip(),
            "quote": (row.get("quote") or "").strip(), "value_on": value_on,
            "liq_as_of": (row.get("liq_as_of") or "").strip() or None,
            "cash": _number(row.get("liq_cash_musd")),
            "liabilities": _number(row.get("liq_liabilities_musd")),
            "costs_low": _number(row.get("liq_costs_low_musd")),
            "costs_high": _number(row.get("liq_costs_high_musd")),
            "liq_source": (row.get("liq_source") or "").strip(),
            "note": (row.get("note") or "").strip(),
        }
        key = (entry["liq_as_of"] or "", entry["stated_on"] or "")
        held = out.get(ticker)
        if held is None or key >= (held["liq_as_of"] or "", held["stated_on"] or ""):
            out[ticker] = entry
    return out


def for_company(ticker: str, path=None) -> dict | None:
    """The register's row for one ticker, or None."""
    return load(path).get((ticker or "").upper())


def liquidation(row: dict, shares: float | None) -> dict | None:
    """Cash less every stated liability less the stated cost of stopping, a share, at the
    low and high end of the cost range, floored at nil. None where the row states no cash
    or no liabilities, or there is no share count. A cost the filing does not state is
    nil here, and the row's note says so."""
    if not row or row.get("cash") is None or row.get("liabilities") is None or not shares:
        return None
    low_cost = row.get("costs_high")
    high_cost = row.get("costs_low")
    if low_cost is None:
        low_cost = high_cost
    if high_cost is None:
        high_cost = low_cost

    def per_share(cost):
        left = row["cash"] - row["liabilities"] - (cost or 0.0)
        return max(left, 0.0) * 1e6 / shares

    low, high = per_share(low_cost), per_share(high_cost)
    return {"low": low, "mid": (low + high) / 2.0, "high": high,
            "as_of": row.get("liq_as_of"),
            "floored": row["cash"] - row["liabilities"] - (low_cost or 0.0) < 0}


def reason(row: dict) -> str:
    """One sentence naming the state and the filing, for the page and the refusal."""
    when = f" ({row['stated_on']})" if row.get("stated_on") else ""
    return (f"no programme left that carries value: {row['state']}{when}, "
            f"{row['accession']}")
