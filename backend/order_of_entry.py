"""The order drugs enter a shared pool, and the hook that lets it split a short year.

pool_crowding counts a population once and, where the claims on it run past what is
left in a year, cuts every claimant by the same factor. That neutral rule says the pool
ran out without saying who wins. The one differentiator that needs no clinical data is
who arrives first (docs/pool_share_by_evidence.md, build 4), and the shared solve already
rewards it incidentally: a later entrant finds the pool drawn down.

This module makes the order explicit. Each claimant's place is its entry year among the
claimants of its population: the first US approval where the drug is approved for the
disease, else the launch year its forecast uses (``forecast_start_year``). Places are
always reported (``entry_position`` on each asset ``pool_crowding.solve`` returns).

What the book holds as a basis for turning a place into a share is one published
figure, cited in three seeds and nowhere as a table: Urban et al., Management Science
1986, a later entrant's share about entry order to the power of -0.49 of the pioneer's
(data/assumptions/biib_felzartamab.csv, nvs_zigakibart.csv, gsk_velzatinib.csv). It is
kept in ``data/order_of_entry.csv`` with those citations, as the seeds give it; the
paper itself was not re-read for this row.

The split is off unless ``ER_TOOL_ORDER_OF_ENTRY=1``. Two reasons, both from the book:
the three seeds that cite Urban already cut their own peak share by it, so applying it
again in the solve would charge those drugs twice; and the figure was measured on
consumer brands, which the seeds call a judgement when they use it. Switched on, only a
short year is split by it, and only in a population where every claimant has an entry
year; the analyst's stated peaks still decide every year the pool does not run short.
"""
from __future__ import annotations

import csv
import os
import pathlib

REGISTER = pathlib.Path(__file__).resolve().parent.parent / "data" / "order_of_entry.csv"
ENV = "ER_TOOL_ORDER_OF_ENTRY"


def basis(path: pathlib.Path | None = None) -> dict | None:
    """The register's row for the split, or None where the register holds none."""
    target = path or REGISTER
    if not target.exists():
        return None
    with target.open(newline="") as handle:
        lines = [line for line in handle if not line.startswith("#")]
        for row in csv.DictReader(lines):
            try:
                row["exponent"] = float(row["exponent"])
            except (TypeError, ValueError, KeyError):
                continue
            return row
    return None


def enabled() -> bool:
    return os.getenv(ENV) == "1"


def exponent() -> float | None:
    """The exponent the solve splits a short year by, or None for the neutral rule: the
    switch is off, or the register holds no figure."""
    if not enabled():
        return None
    row = basis()
    return row["exponent"] if row else None


def first_us_approval(conn, asset_id: int, indication_id: int | None) -> int | None:
    """The year of the asset's first US approval, where the book's label check puts this
    indication on its label. None for anything not approved for it."""
    if indication_id is None:
        return None
    try:
        import approved_indications
        if indication_id not in approved_indications.indication_ids(conn, asset_id):
            return None
    except Exception:                                               # noqa: BLE001
        return None
    row = conn.execute(
        "SELECT MIN(approval_date) FROM approvals WHERE asset_id = ? AND region = 'US'"
        " AND approval_date IS NOT NULL", (asset_id,)).fetchone()
    if not row or not row[0]:
        return None
    try:
        return int(str(row[0])[:4])
    except ValueError:
        return None


def annotate(conn, claims: list[dict]) -> list[dict]:
    """Set ``entry_year`` on each claim: its first US approval year where it is approved
    for the disease and that is earlier than its modelled launch, else the launch year."""
    for claim in claims:
        start = claim.get("start")
        approved = first_us_approval(conn, claim["asset_id"], claim.get("indication_id"))
        years = [int(y) for y in (start, approved) if y]
        claim["entry_year"] = min(years) if years else None
    return claims


def shares(positions: list[int], exp: float) -> list[float]:
    """Each place's share of a class whose members hold these places, by order^-exp."""
    pulls = [p ** -exp for p in positions]
    total = sum(pulls)
    return [x / total for x in pulls] if total else []
