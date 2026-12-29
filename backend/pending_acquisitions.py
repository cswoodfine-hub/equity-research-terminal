"""An acquisition agreed and not completed, stated wherever the asset is valued.

The book holds Palsonify in Vertex's valuation, and on 2026-11-16 Vertex did not own it:
its 8-K of 2026-07-07 is an Item 1.01, the merger agreement, and no Item 2.01, the
completion, has been filed. Keeping the product in the acquirer's book anyway is a
deliberate choice, and this module exists so that the choice is visible on the page
rather than passing as ownership: the asset's forecast note and the company's both say
the deal is pending, on what terms, and that the price the acquirer has agreed to pay
is not in the valuation beside the asset it is buying.

``data/pending_acquisitions.csv`` holds the deals. A row comes out when the Item 2.01 is
filed, and keying by the acquirer's ticker and the asset's name means it survives the
database being rebuilt.
"""

from __future__ import annotations

import csv
import pathlib

import db

DATA = db.BACKEND_DIR.parent / "data" / "pending_acquisitions.csv"
FIELDS = ("acquirer", "asset", "target", "announced", "terms", "basis", "target_cik")


def rows(path=None, include_closed: bool = False, closings=None) -> list[dict]:
    """The register's rows, comment lines skipped. A missing file is an empty register.

    A deal the watcher has found completed (deal_closings.py: the target's 8-K with Item
    2.01) is left out, so its assets count as the acquirer's from that day, unless
    ``include_closed``. ``closings`` is that record, read from the book when not given;
    a register read from another path is read as it stands."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    out = [{k: (r.get(k) or "").strip() for k in FIELDS}
           for r in csv.DictReader(lines)
           if (r.get("acquirer") or "").strip() and (r.get("asset") or "").strip()]
    if include_closed:
        return out
    if closings is None and path is None:
        import deal_closings
        closings = deal_closings.closed_default()
    if not closings:
        return out
    return [r for r in out if (r["acquirer"].upper(), r["target"]) not in closings]


def for_company(ticker: str, path=None) -> list[dict]:
    return [r for r in rows(path) if r["acquirer"].upper() == (ticker or "").upper()]


def for_asset(ticker: str, asset_name: str | None, path=None) -> dict | None:
    name = (asset_name or "").strip().lower()
    return next((r for r in for_company(ticker, path)
                 if name and r["asset"].strip().lower() == name), None)


def sentence(entry: dict, acquirer_name: str | None = None) -> str:
    """The one sentence both notes carry, so the asset page and the company page cannot
    describe the same deal two ways."""
    who = acquirer_name or entry["acquirer"]
    return (f"{entry['asset']} is held in {who}'s book, but {who} has not completed its "
            f"acquisition of {entry['target']}: the deal was agreed on "
            f"{entry['announced']} for {entry['terms']}, and no completion has been "
            f"filed. Until it closes the company's value holds the deal at its price on "
            f"both sides, so it adds and takes nothing; what the book makes of the assets "
            f"is stated beside it.")


_FORMS = {"inc", "incorporated", "corp", "corporation", "co", "company", "plc", "ag",
          "sa", "se", "nv", "a/s", "ltd", "limited", "llc", "holding", "holdings", "group",
          "and", "&"}
_TRADES = {"pharmaceuticals", "pharmaceutical", "therapeutics", "biosciences",
           "biotherapeutics", "pharma"}
_PLAIN = {"united", "structure", "solid", "century", "fate"}    # words before they are companies


def short_name(name: str | None) -> str | None:
    """A company as a sentence names it: "Vertex Pharmaceuticals Inc" reads "Vertex",
    "Merck & Co Inc" reads "Merck", and United Therapeutics keeps both its words."""
    words = (name or "").replace(",", " ").split()
    while words and words[-1].lower().replace(".", "") in _FORMS:
        words.pop()
    if len(words) > 1 and words[-1].lower() in _TRADES and " ".join(words[:-1]).lower() not in _PLAIN:
        words.pop()
    return " ".join(words) or name


def _company_name(ticker: str) -> str | None:
    conn = db.get_connection()
    try:
        row = conn.execute("SELECT name FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
        return short_name(row["name"]) if row else None
    finally:
        conn.close()


def lines_for_company(ticker: str, path=None) -> list[str]:
    """The sentences a company's note carries, one per pending deal."""
    entries = for_company(ticker, path)
    if not entries:
        return []
    who = _company_name(ticker)
    return [sentence(e, who) for e in entries]


def lines_for_asset(ticker: str, asset_name: str | None, path=None) -> list[str]:
    entry = for_asset(ticker, asset_name, path)
    return [sentence(entry, _company_name(ticker))] if entry else []
