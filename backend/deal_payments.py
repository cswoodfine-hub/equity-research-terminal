"""The payments a deal is made of, one row a tranche (data/deal_payments.csv).

The acquisition ledger (acquisitions.py) holds a deal's upfront and contingent totals.
What the contingent part is made of sits in a filing's note: which milestone, how much,
by when. A total cannot be placed in a forecast, since a payment owed on approval and one
owed on a sales threshold fall in different years and on different odds. This register
breaks a deal's contingent total into its tranches, each with the filing's own words.

A deal with no rows here still has its two totals from the ledger, and a reader of it is
told the tranches have not been broken out. Nothing is derived: a tranche the filing
states a share at (a CVR at $4.60 a share) keeps that wording in ``amount_text`` and
leaves ``amount_musd`` empty until a filing gives the dollars.
"""

from __future__ import annotations

import csv
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "deal_payments.csv"
FIELDS = ("ticker", "target", "kind", "amount_musd", "amount_text", "trigger", "deadline",
          "asset_id", "event", "phase", "region", "sales_musd", "source", "quote", "note")
# What a tranche is paid on. A deferred payment is owed whatever happens.
# ``milestone`` is a payment the filing does not say the kind of ("contingent milestone
# payments"; Gilead's Tubulis, Lilly's Curevo): named as the filing names it rather than
# filed under a kind it does not state.
# ``licence`` is the milestones a company owes on a product it licensed in, which
# company_events.py writes here when it reads the announcement. The kind was missing from
# this list until 2026-12-27, so ``rows`` dropped every such row without a word while the
# review list said it had been written: Amgen's up to $6.35bn to Soufflé Therapeutics,
# written 2026-12-21, reached no page (audit BS-8).
KINDS = ("development", "regulatory", "commercial", "cvr", "deferred", "milestone",
         "licence")
# The event a tranche waits on, in a form a forecast can place: a trial phase starting
# (``phase`` names it; dosing the first or fifth participant is a start), an approval
# (``region`` names where), annual net sales passing ``sales_musd``, a first commercial
# sale, or ``unstated`` where the filing gives the money and not the event ("development
# and regulatory milestones"). ``trigger`` keeps the filing's own words in every case.
EVENTS = ("phase_start", "approval", "first_sale", "sales", "unstated")
# The asset a tranche rides on is the book's asset id, so its own odds can weigh it.
# Empty where the tranche rides on a programme the book does not hold, or on any of
# several, and then the tranche is listed and never valued.


def rows(path=None) -> list[dict]:
    """The register's rows, comment lines skipped. A row without a deal, a kind the
    register knows, a trigger and a quote is left out."""
    source = pathlib.Path(path) if path else DATA
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(lines):
        row = {k: (r.get(k) or "").strip() for k in FIELDS}
        if not (row["ticker"] and row["target"] and row["kind"] in KINDS
                and row["trigger"] and row["quote"]):
            continue
        for key in ("amount_musd", "sales_musd"):
            try:
                row[key] = float(row[key]) if row[key] else None
            except ValueError:
                row[key] = None
        try:
            row["asset_id"] = int(row["asset_id"]) if row["asset_id"] else None
        except ValueError:
            row["asset_id"] = None
        if row["event"] not in EVENTS:
            row["event"] = None
        for key in ("phase", "region", "deadline"):
            row[key] = row[key] or None
        out.append(row)
    return out


def for_deal(ticker: str, target: str, path=None) -> list[dict]:
    """A deal's tranches in the order the register gives them."""
    import acquisitions
    return [r for r in rows(path) if r["ticker"].upper() == (ticker or "").upper()
            and acquisitions.same_target(r["target"], target)]
