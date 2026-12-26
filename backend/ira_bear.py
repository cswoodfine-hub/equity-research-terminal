"""The Medicare negotiated price on one product: what the base case takes off it.

Until 2026-12-24 this was the bear case for a negotiated price, beside the value and never
in it: the cycle's average saving on the drug's Part D gross, as a step on its US line
from the year the price applies. The base case now carries the price (``ira.price_step``,
roadmap R8 of the 2026-12-18 audit), so this says what the base takes off the product:
the cut, its two halves with their sources, how long it runs, and the product's NPV
without the price and with it. The module keeps its name so the product profile's
``ira_bear`` key and its readers stay where they were.
"""

from __future__ import annotations

import math

import assumptions as assumptions_module
import forecast
import ira


def cohorts(path=None) -> dict:
    """{ipay: {...}}: each cycle's net saving as CMS states it (``ira.cohorts``)."""
    return ira.cohorts(path)


def for_asset(conn, asset_id: int) -> dict | None:
    """The negotiated price the base case carries for one asset, or None where it carries
    none: not selected, a selection that takes no cut (its reason is in the forecast's
    notes), or no forecast. {ipay, drug, factor, net_cut, net_cut_basis, medicare_share,
    share_basis, share_default, medicare_year, applied, carried, cut, until_year,
    npv_without, npv_with, currency}."""
    inputs = assumptions_module.load(conn, asset_id, "base")
    step = (inputs or {}).get("price_step")
    if not step or not step.get("factor") or not (inputs or {}).get("scalars"):
        return None
    try:
        with_price = forecast.build(inputs)
        without = forecast.build({**inputs, "price_step": None})
    except forecast.ForecastError:
        return None
    built = with_price.get("price_step") or {}
    until = built.get("until")
    currency = conn.execute(
        "SELECT c.reporting_currency FROM assets a JOIN companies c"
        " ON c.id = a.owner_company_id WHERE a.id = ?", (asset_id,)).fetchone()
    return {**{key: step.get(key) for key in (
                "ipay", "drug", "factor", "net_cut", "net_cut_basis", "medicare_share",
                "share_basis", "share_default", "medicare_year")},
            "applied": bool(built.get("applied")), "carried": built.get("carried") or 0.0,
            "cut": built.get("cut"),
            "until_year": (math.ceil(until) - 1 if isinstance(until, (int, float))
                           else until),
            "npv_without": without["npv"], "npv_with": with_price["npv"],
            "currency": (currency[0] if currency else None) or "USD"}
