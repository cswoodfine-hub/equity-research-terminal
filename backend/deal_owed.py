"""What a company still owes on its deals, risk-weighted on the bought asset's own forecast.

A deal's contingent payments are tranches (deal_payments.py), each tied to the book's
asset it rides on and to an event a forecast can place. The asset's own model already
says when it is expected to sell and how likely it is to get there, and a milestone paid
on that approval is the same event on the same odds. So a tranche is valued off the
asset's line in the company sum and nothing new is assumed:

- approval, or a first sale: the amount, times the asset's probability, in the first
  year the model has it selling. Worth nothing where the deadline falls before then.
- annual net sales passing a stated threshold: the amount, times the same probability,
  in the first year the model's revenue for the product passes it. Nothing where it never
  does inside the model's years.
- a deferred payment: owed in full on its date.
- anything else (a trial phase starting, an event the filing does not name, a programme
  the book does not hold, a tranche stated by the share and not in dollars) is listed with
  the reason and not deducted: the approval odds are the wrong odds for a Phase 3 start,
  and a figure the book would have to estimate is left out rather than guessed.

Each value is discounted at the asset's own rate to the date every rNPV stands at (the
last fiscal year end, mid-year convention), so it sits beside the asset's value on the
same footing. It is computed beside the engine, not inside it: the asset's rNPV and its
gate arithmetic do not move, and the payments arrive as a claim of their own.

Only a closed deal's tranches are owed. A pending deal is not in the company's value
until it closes (pending_acquisitions.py), so neither is what it would owe.
"""

from __future__ import annotations

import datetime as dt

import acquisitions
import deal_payments

# The events a tranche can be valued on, and the reason every other one is listed only.
VALUED = ("approval", "first_sale", "sales")
LISTED_BECAUSE = {
    "phase_start": "a trial phase starting: the asset's approval odds are not the odds of "
                   "this event",
    "unstated": "the filing gives the money and not the event",
    None: "the event is not recorded",
}
# Where the model's launch year stands for an approval: a model dates one launch, the
# main market's, and a tranche on another region's approval is listed.
LAUNCH_REGIONS = (None, "US")


def _first_year(line: dict, at_least: float = 0.0):
    """The first forecast year whose revenue for the whole product is above ``at_least``
    (above nothing: the first year it sells). The line carries the company's share of the
    revenue, so the whole product is that over the share."""
    share = line.get("share") or 1.0
    for year, value in zip(line.get("years") or [], line.get("revenue_share") or []):
        if value is not None and value / share > at_least:
            return year
    return None


def _us_part(line: dict) -> float:
    """The US line's share of the product's revenue: what the regions split off leave."""
    regions = line.get("regions") or []
    return max(0.0, 1.0 - sum(r.get("share") or 0.0 for r in regions))


def _deadline_passed(deadline, year: int) -> bool:
    """A payment the model places mid-way through ``year``, against a deadline date."""
    if not deadline:
        return False
    try:
        day = dt.date.fromisoformat(str(deadline)[:10])
    except ValueError:
        return False
    return day < dt.date(year, 7, 1)


def value_tranche(t: dict, lines: dict, anchor_year: int) -> dict:
    """One tranche: {status, reason, year, probability, pv_musd, amount_musd, ...}.

    ``status`` is "owed" (valued), "lapsed" (the model has the event after the
    deadline, so nothing is owed), "not reached" (a sales threshold the model never
    passes), "paid or due" (the asset already sells, so the event has happened and the
    filing says whether it was paid) or "listed" (not valued, with the reason).
    ``lines`` maps asset id to the asset's line in the company sum."""
    out = {"target": t.get("target"), "kind": t.get("kind"), "trigger": t.get("trigger"),
           "amount_musd": t.get("amount_musd"), "amount_text": t.get("amount_text"),
           "asset_id": t.get("asset_id"), "event": t.get("event"),
           "deadline": t.get("deadline"), "status": "listed", "reason": None,
           "year": None, "probability": None, "pv_musd": None}

    def listed(reason):
        out["reason"] = reason
        return out

    if t.get("kind") == "deferred":
        if t.get("amount_musd") is None or not t.get("deadline"):
            return listed("a deferred payment with no amount or date in dollars")
        # Owed whatever happens, so no asset's odds apply to it. One that falls due in or
        # before the year the book stands at is past, and whether it was paid is the
        # acquirer's filing to say. The rest is discounted from its year like every other
        # tranche, at the bought asset's rate where the book models it, and at face where
        # it does not. Until 2026-12-22 every deferred payment was at face at the anchor
        # and then compounded to the close (audit W1-11). A payment certain to be made
        # merits a lower rate than a drug's, so the asset's rate understates it slightly.
        year = int(str(t["deadline"])[:4])
        if year <= anchor_year:
            out.update(status="paid or due", year=year)
            out["reason"] = ("it fell due before the year the book stands at; whether it "
                             "was paid is the acquirer's filing to say")
            return out
        line = lines.get(t.get("asset_id")) if t.get("asset_id") is not None else None
        rate = line.get("wacc") if line else None
        if rate is None:
            out.update(status="owed", year=year, probability=1.0, pv_musd=t["amount_musd"])
            return out
        out.update(status="owed", year=year, probability=1.0, rate=rate,
                   pv_musd=t["amount_musd"] / (1.0 + rate) ** ((year - anchor_year) - 0.5))
        return out
    if t.get("asset_id") is None:
        return listed("rides on a programme the book does not hold")
    if t.get("amount_musd") is None:
        return listed("stated by the share, not in dollars")
    if t.get("event") not in VALUED:
        return listed(LISTED_BECAUSE.get(t.get("event"), LISTED_BECAUSE[None]))
    line = lines.get(t["asset_id"])
    if line is None:
        return listed("the asset is not valued in the book")
    if line.get("held_at_price"):
        return listed("the deal has not closed, so it is carried at its price")
    if not line.get("counted", True):
        return listed("the asset's model is a placeholder and is not counted")
    probability = line.get("pos") if line.get("pos") is not None else 1.0
    rate = line.get("wacc")
    if rate is None:
        return listed("the asset's model has no discount rate")
    if t["event"] in ("approval", "first_sale"):
        if t.get("region") not in LAUNCH_REGIONS:
            what = "an approval" if t["event"] == "approval" else "a first sale"
            return listed(f"{what} in {t['region']}: the model dates the main market's "
                          "launch only")
        year = _first_year(line)
        if year is None:
            return listed("the model has the asset selling in none of its years")
        if line.get("is_marketed") or year <= anchor_year:
            out.update(status="paid or due", year=year)
            out["reason"] = ("the asset already sells, so the event has happened; whether "
                             "it was paid is the acquirer's filing to say")
            return out
        if _deadline_passed(t.get("deadline"), year):
            out.update(status="lapsed", year=year, probability=probability, pv_musd=0.0)
            out["reason"] = (f"the model has it selling from {year}, after the "
                             f"{str(t['deadline'])[:10]} deadline")
            return out
    else:
        if t.get("sales_musd") is None:
            return listed("no sales threshold is stated")
        threshold = t["sales_musd"]
        if t.get("region") == "US":
            part = _us_part(line)
            threshold = threshold / part if part else float("inf")
        year = _first_year(line, at_least=threshold)
        if year is None:
            out.update(status="not reached", probability=probability, pv_musd=0.0)
            out["reason"] = (f"the model's revenue never passes the "
                             f"${t['sales_musd']:,.0f}mm threshold")
            return out
        if year <= anchor_year:
            out.update(status="paid or due", year=year)
            out["reason"] = ("the model's revenue already passes the threshold; whether it "
                             "was paid is the acquirer's filing to say")
            return out
        if _deadline_passed(t.get("deadline"), year):
            out.update(status="lapsed", year=year, probability=probability, pv_musd=0.0)
            out["reason"] = f"the threshold is passed in {year}, after the deadline"
            return out
    # Mid-year in the year it falls due, from the year end every rNPV stands at.
    period = (year - anchor_year) - 0.5
    out.update(status="owed", year=year, probability=probability, rate=rate,
               pv_musd=t["amount_musd"] * probability / (1.0 + rate) ** period)
    return out


def for_company(ticker: str, lines: list, anchor, payments_path=None,
                ledger_path=None) -> dict:
    """{total_musd, rows}: the company's closed deals' tranches, each valued or listed.

    ``total_musd`` is the risk-weighted present value of what is owed, in US dollars'
    millions at the valuation anchor, or None where nothing is owed. ``lines`` is the
    company sum's asset lines."""
    anchor_year = int(str(anchor)[:4]) if anchor else dt.date.today().year - 1
    closed = [r["target"] for r in acquisitions.rows(ledger_path)
              if r["ticker"].upper() == (ticker or "").upper()
              and (r.get("status") or "").lower() == "completed"]
    by_asset = {l["asset_id"]: l for l in lines or [] if l.get("asset_id") is not None}
    rows = []
    for t in deal_payments.rows(payments_path):
        if t["ticker"].upper() != (ticker or "").upper():
            continue
        # A licence owes from the day it is signed and has no closing in the ledger to
        # wait for, so its milestones are always in the list: valued where the register
        # places them on an asset and an event the book holds, listed with the reason
        # where it does not (audit BS-8).
        if t["kind"] != "licence" and not any(
                acquisitions.same_target(t["target"], c) for c in closed):
            continue
        rows.append(value_tranche(t, by_asset, anchor_year))
    owed = [r["pv_musd"] for r in rows if r["status"] == "owed" and r["pv_musd"]]
    return {"total_musd": sum(owed) if owed else None, "rows": rows}
