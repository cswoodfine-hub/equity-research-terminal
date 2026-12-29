"""The Medicare prices CMS has negotiated, and what each one puts at risk.

The Inflation Reduction Act lets Medicare set the price of a drug it spends heavily on.
CMS publishes the result as a Maximum Fair Price per thirty-day equivalent supply, one
per national drug code, with the year it takes effect: ten drugs from 2026, fifteen more
from 2027, fifteen selected for 2028 (thirteen priced, CMS's fact sheet of November
2026). The book holds most of them.

This is the CMS file turned into one row per drug, per code, per price period, and the
join from a selected drug to the asset it is. Since 2026-12-24 it also says what the base
case takes off each selected product (``price_step``, roadmap R8 of the 2026-12-18
audit): until then the price was a bear case beside the value and never in it.

What the data cannot say. The MFP is a net price, and the price it replaces is also net,
because manufacturers already rebate a large share of a Part D drug's list price back to
the plans. Those rebates are confidential, so no drug's own fall from its net price to the
MFP is published, and it varies enormously by drug: an insulin rebates most of its list
price, an oncology pill close to none of it. What CMS does publish is each cycle's net
saving in aggregate (``data/ira_cohorts.csv``), and the base case uses that average for
every drug of the cycle and says so. CMS's own gross spending per prescription gives an
upper bound on one drug's cut and nothing tighter; ``exposure`` reports that bound and the
revenue standing behind it.

Two things in the file are signals in their own right. An MFP row carrying an end date
has been superseded, either by the annual inflation adjustment or because CMS deselected
the drug, and CMS deselects a drug when a generic or biosimilar arrives, which is a dated
statement about exclusivity from the agency that pays for it.
"""

from __future__ import annotations

import csv
import io
import pathlib
import re

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
COHORTS = DATA_DIR / "ira_cohorts.csv"
NO_PRICE = DATA_DIR / "ira_no_price.csv"

# CMS names a selected drug by every brand the price covers, semicolon separated:
# "OZEMPIC; RYBELSUS; WEGOVY" is one negotiation over three brands, and
# "JANUMET; JANUMET XR" is one over a formulation pair.
_SPLIT = re.compile(r"\s*;\s*")
_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def _iso(value: str) -> str | None:
    """CMS writes dates as MM/DD/YYYY. Anything else is no date."""
    match = _DATE.match((value or "").strip())
    return f"{match.group(3)}-{match.group(1)}-{match.group(2)}" if match else None


def _number(value: str) -> float | None:
    text = (value or "").strip().replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def brands(selected_drug_name: str) -> list[str]:
    """The brands one negotiated price covers."""
    return [b.strip() for b in _SPLIT.split(selected_drug_name or "") if b.strip()]


def parse(text: str) -> list[dict]:
    """One row per drug, code and price period from the CMS selected-drug file.

    Deduplicated to the nine-digit code: CMS repeats a price for every package size of
    the same product, and the package is not something the model has a view on. Pure.
    """
    seen, out = set(), []
    for row in csv.DictReader(io.StringIO(text)):
        drug = (row.get("Selected Drug Name") or "").strip()
        ndc9 = (row.get("NDC-9") or "").strip()
        ipay = _number(row.get("IPAY") or "")
        effective_from = _iso(row.get("MFP Effective Date") or "")
        if not drug or not ipay or not effective_from:
            continue
        key = (drug, ndc9, effective_from)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "drug": drug,
            "ingredient": (row.get("Active Ingredient Name or Active Moiety Name")
                           or "").strip() or None,
            "ipay": int(ipay),
            "ndc9": ndc9 or None,
            "hcpcs": (row.get("HCPCS Code") or "").strip() or None,
            "mfp_30des": _number(row.get("Single MFP per 30 DES") or ""),
            "unit_price": _number(row.get("NDC-9 MFP per Unit Price") or ""),
            "effective_from": effective_from,
            "effective_to": _iso(row.get("MFP End Date") or ""),
            "as_of": _iso(row.get("As of Date") or ""),
            "update_kind": (row.get("Type of Update") or "").strip() or None,
            "remarks": (row.get("Remarks") or "").strip() or None,
        })
    return out


def current(rows: list[dict], drug: str) -> dict | None:
    """The price in force for a drug: the row with no end date, latest effective date.

    A drug whose every row is end dated has no price in force. That is either a cycle
    whose prices CMS has not announced yet, or a drug CMS has deselected.
    """
    live = [r for r in rows if r["drug"] == drug and not r["effective_to"]
            and r["mfp_30des"]]
    return max(live, key=lambda r: r["effective_from"]) if live else None


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def selected(conn) -> list[dict]:
    """Every selected drug the book models, with the price in force and the asset it is.

    The match is an exact brand name, the same rule the demand fetcher uses, so a drug
    binds to its own asset and nothing is guessed. A brand CMS names that the book does
    not model is reported with no asset rather than dropped, because it is a real gap.
    """
    rows = [dict(r) for r in conn.execute(
        "SELECT drug, ingredient, ipay, mfp_30des, effective_from, effective_to,"
        "       update_kind, remarks FROM negotiated_prices")]
    assets = {}
    for row in conn.execute(
        "SELECT a.id AS asset_id, a.brand_name, c.ticker FROM assets a"
        " LEFT JOIN companies c ON c.id = a.owner_company_id"
        " WHERE a.brand_name IS NOT NULL"):
        assets.setdefault(_norm(row["brand_name"]), (row["asset_id"], row["ticker"]))
    # One row per drug, brand and selection year. It used to take the first ipay it
    # found per drug through next(...), which happens to be right today because no drug
    # yet spans two cycles, and would silently hide the second the moment one does.
    # CMS reselects: a 2026 drug can appear again for a later year at a new price.
    out = []
    for drug, ipay in sorted({(r["drug"], r["ipay"]) for r in rows}):
        for_year = [r for r in rows if r["drug"] == drug and r["ipay"] == ipay]
        price = current(for_year, drug)
        for brand in brands(drug):
            asset_id, ticker = assets.get(_norm(brand), (None, None))
            out.append({"drug": drug, "brand": brand, "asset_id": asset_id,
                        "ticker": ticker, "ipay": ipay,
                        "mfp_30des": (price or {}).get("mfp_30des"),
                        "effective_from": (price or {}).get("effective_from"),
                        "effective_to": (price or {}).get("effective_to"),
                        "in_force": bool(price)})
    return out


def company_exposure(conn, ticker: str, rates: dict | None = None) -> dict:
    """What Medicare's gross spending on a company's selected drugs is worth to it.

    Part D gross spending summed over the selected assets the company owns, against its
    latest reported revenue in dollars. It is a share of revenue exposed to a
    negotiated price, not a cut: the price CMS replaced was net of rebates nobody
    publishes, so how much of that spending actually falls is not knowable from free
    data. ``ceiling_cut`` gives the upper bound on the price and this gives the base it
    would apply to, and the two are deliberately not multiplied.

    Gross spending is Medicare's, in dollars, and revenue is the company's worldwide
    total converted to dollars, so the share is Medicare Part D against the world. That
    is the comparison a reader wants for a US policy, and it is stated rather than
    implied.

    ``assets_without_part_d`` is the count of selected assets carrying no Part D row.
    They are a gap in the figure, not a zero, so the share is a floor whenever it is
    above nil.
    """
    import fx as fx_module
    import productivity

    company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
    if company is None:
        return {"reason": f"unknown ticker {ticker}"}
    mine = [s for s in selected(conn)
            if (s["ticker"] or "").upper() == ticker.upper() and s["asset_id"]]
    if not mine:
        return {"reason": "no selected drug the book models belongs to this company"}

    # One asset can carry several selected brands (Ozempic, Rybelsus and Wegovy are one
    # asset), and Part D spending is per asset, so counting it once per brand would
    # multiply the exposure by the number of trade names.
    spending, missing, years = 0.0, 0, set()
    for asset_id in sorted({s["asset_id"] for s in mine}):
        got = exposure(conn, asset_id)
        if got.get("reason"):
            missing += 1
            continue
        spending += got["part_d_spending"] or 0.0
        years.add(got["year"])

    if rates is None:
        # fx takes a path, so ask the connection which file it is open on. With no path
        # the rates came from the default database whatever database the caller held.
        row = conn.execute("PRAGMA database_list").fetchone()
        rates = fx_module.latest_usd_rates((row["file"] or None) if row is not None
                                           else None)
    revenue = productivity.latest_revenue(conn, company["id"], rates)
    share = (spending / revenue) if (revenue and spending) else None
    return {"ticker": ticker.upper(), "part_d_spending": spending or None,
            "revenue_usd": revenue, "share": share,
            "brands": len(mine), "assets": len({s["asset_id"] for s in mine}),
            "assets_without_part_d": missing,
            "spending_years": sorted(years),
            "ipay_years": sorted({s["ipay"] for s in mine}),
            "reason": None if share is not None else
            ("no Part D spending on file for any selected asset" if not spending
             else "no reported revenue to read the spending against")}


def exposure(conn, asset_id: int, year: int | None = None) -> dict:
    """What a negotiated price puts at risk on one asset, and the most it could cut.

    Medicare's gross spending on the drug, from the CMS spending tables already on file,
    against its gross spending per prescription and the MFP. The fall in gross price is
    the ceiling on the fall in revenue, never the expected fall: the price CMS replaced
    was net of rebates nobody publishes, so the true cut is smaller by an amount that is
    not knowable from free data.
    """
    row = conn.execute(
        "SELECT year, total_spending, total_claims FROM drug_demand"
        " WHERE asset_id = ? AND part = 'D' AND total_spending IS NOT NULL"
        "   AND (? IS NULL OR year = ?) ORDER BY year DESC LIMIT 1",
        (asset_id, year, year)).fetchone()
    if not row or not row["total_claims"]:
        return {"reason": "no Part D spending on file for the asset"}
    gross_per_claim = row["total_spending"] / row["total_claims"]
    return {"year": row["year"], "part_d_spending": row["total_spending"],
            "claims": row["total_claims"], "gross_per_claim": gross_per_claim,
            "reason": None}


def ceiling_cut(gross_per_claim: float | None, mfp_30des: float | None) -> float | None:
    """The most a negotiated price could cut a drug's price: one less the MFP over gross
    spending per prescription. None where either side is missing, and never below nil,
    since a negotiated price above what Medicare already pays cuts nothing."""
    if not gross_per_claim or not mfp_30des:
        return None
    return max(0.0, 1.0 - mfp_30des / gross_per_claim)


# The share of latest reported revenue that Medicare's gross Part D spending on a
# company's selected drugs has to reach before a note says anything about it. Below
# this the selection is a fact for the feed and not a paragraph in a morning note.
NOTE_GATE = 0.01

# CMS marks why a row was end dated. "Deselect" is a drug leaving the programme because
# a generic or biosimilar is being sold; "Inflation" and "End Date" are the annual
# rebasing and administrative housekeeping, which are not events. The column says which
# directly, so nothing here reads the Remarks prose to tell them apart.
DESELECT_KIND = "Deselect"


def signals(conn) -> dict:
    """{"selections": [...], "deselections": [...]} worth flagging.

    Pure of side effects. The caller decides what to write and what to anchor.
    """
    chosen = [s for s in selected(conn) if s["ticker"]]
    years: dict = {}
    for row in chosen:
        years.setdefault((row["ticker"], row["ipay"]), []).append(row)
    selections = [{"ticker": t, "ipay": y, "brands": sorted(r["brand"] for r in rows),
                   "assets": sorted({r["asset_id"] for r in rows if r["asset_id"]}),
                   "key": f"IRA:{t}:{y}"}
                  for (t, y), rows in sorted(years.items())]

    by_brand = {}
    for row in chosen:
        by_brand.setdefault(row["drug"], row)
    dropped = []
    for drug, count in conn.execute(
            "SELECT drug, COUNT(*) FROM negotiated_prices WHERE update_kind = ?"
            " GROUP BY drug", (DESELECT_KIND,)):
        row = by_brand.get(drug)
        dropped.append({"drug": drug, "ndcs": count,
                        "ticker": (row or {}).get("ticker"),
                        "key": f"IRA:DESELECT:{drug}"})
    return {"selections": selections, "deselections": sorted(
        dropped, key=lambda d: d["drug"])}


def sentence(conn, ticker: str, ipay: int, rates: dict | None = None) -> str | None:
    """The paragraph for one company's selection year, or None below the gate.

    Every figure is read rather than asserted, and the one thing it refuses to do is
    multiply the ceiling cut by the exposure. The ceiling is the most a list price
    could fall and the exposure is gross spending at list, so their product would be a
    loss estimate built from two numbers that are both gross of rebates nobody
    publishes.
    """
    got = company_exposure(conn, ticker, rates)
    if got.get("share") is None or got["share"] < NOTE_GATE:
        return None
    names = [s["brand"] for s in selected(conn)
             if (s["ticker"] or "").upper() == ticker.upper() and s["ipay"] == ipay]
    count = len(set(names))
    noun = "drug" if count == 1 else "drugs"
    gap = ""
    if got["assets_without_part_d"]:
        gap = (f" {got['assets_without_part_d']} of them carry no Part D row, so the "
               "share is a floor.")
    return (f"CMS lists {count} {ticker.upper()} {noun} for IPAY {ipay}: "
            f"{', '.join(sorted(set(names)))}. Medicare's gross Part D spending on this "
            f"company's selected drugs was ${got['part_d_spending'] / 1e9:,.1f}bn, "
            f"{got['share']:.1%} of its latest reported revenue.{gap} That is gross "
            "spending at list against net revenue, not revenue at risk: the rebates a "
            "maximum fair price replaces are confidential, so the realised cut is "
            "smaller by an amount free data cannot show.")


def company_view(conn, ticker: str, rates: dict | None = None) -> dict:
    """One company's Medicare selection, for a strip: what, when, at what price.

    The ceiling cut and the exposure are both carried and neither is multiplied by the
    other. Each is an upper bound built from a gross figure, and their product would
    read as a loss estimate that free data cannot support.
    """
    mine = [s for s in selected(conn)
            if (s["ticker"] or "").upper() == ticker.upper()]
    if not mine:
        return {"ticker": ticker.upper(), "selected": [], "reason":
                "no drug CMS has selected belongs to this company"}
    got = company_exposure(conn, ticker, rates)
    drugs = []
    for row in sorted(mine, key=lambda r: (r["ipay"], r["brand"])):
        bound = None
        if row["asset_id"]:
            spend = exposure(conn, row["asset_id"])
            bound = ceiling_cut(spend.get("gross_per_claim"), row["mfp_30des"])
        drugs.append({**row, "ceiling_cut": bound})
    priced = [d["mfp_30des"] for d in drugs if d["mfp_30des"]]
    return {"ticker": ticker.upper(), "selected": drugs,
            "count": len({d["brand"] for d in drugs}),
            "earliest_ipay": min(d["ipay"] for d in drugs),
            "mfp_30des_low": min(priced) if priced else None,
            "mfp_30des_high": max(priced) if priced else None,
            "exposure": got, "reason": None}


# --- The negotiated price in the base case (roadmap R8 of the 2026-12-18 audit) -------
#
# A selected drug takes a cut on its US line from 1 January of the year its price
# applies: the cycle's net cut, as CMS states it, on the drug's Medicare share. Two
# numbers, each with its source:
#
# - The net cut is CMS's own figure for the cycle: what the negotiated prices would have
#   saved against Medicare's spending net of all rebates, in aggregate. The discount on
#   list price CMS prints beside each drug is not used, because it is measured against
#   list and so overstates the fall from a net price. Where CMS also states the saving
#   with the manufacturer's discount programme counted (the coverage gap discount for the
#   2027 cycle, the manufacturer discount for 2028), that figure is the one taken: a
#   company's reported net revenue is net of those discounts, and a selected drug pays no
#   manufacturer discount while its negotiated price applies (CMS's 2028 fact sheet: 45%
#   without it, 33% with it). The 2026 fact sheet states only the one figure, 22%.
# - The Medicare share is Medicare's gross spending on the drug (CMS Spending by Drug, in
#   ``drug_demand``), put on a net footing at the cycle's own ratio of net to gross
#   spending, against the product's US revenue in the same year (the nearest year on
#   file within one where the same year is not). It is never more than the whole line:
#   where the cycle's ratio puts Medicare's net above the US revenue on file, the drug
#   rebates more deeply than its cycle or the line is a partner's share, the figures
#   cannot say the share, and the whole line is taken (the conservative default, named in
#   ``share_basis``). The same default stands where no Medicare spending is on file.
#
# What the engine does with it (forecast.build): the cut runs until the line's loss of
# exclusivity and not after it, since a marketed generic or biosimilar ends the selection
# (42 U.S.C. 1320f-1(c)); a line with a copy already on the US market takes none; and a
# base that runs past the day the price started already carries it for those months.
# Not modelled: a drug not yet selected that will become eligible (Neurocrine's Ingrezza,
# Praxis's relutrigine). Nothing here says which drugs CMS will choose.

# The first cycle whose prices may cover a drug paid under Part B. The 2026 and 2027
# cycles negotiated Part D drugs only (42 U.S.C. 1320f-1(a)).
FIRST_PART_B_CYCLE = 2028

_CACHE: dict = {}


def _commented_csv(path) -> list[dict]:
    """The rows of a register whose header comment lines start with '#'."""
    source = pathlib.Path(path)
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


def cohorts(path=None) -> dict:
    """{ipay: {...}}: what CMS says each cycle's negotiated prices would have saved.

    Each row carries CMS's headline saving and, where CMS states it, the saving with the
    manufacturer's discount programme counted. Derived: ``savings_share``, the headline
    saving over the cycle's gross spending (what the old bear case took off); ``net_cut``,
    the cut on a manufacturer's net revenue, the discount-counted figure where stated and
    the headline otherwise; ``net_to_gross``, Medicare's net spending (the saving over
    its percentage) against gross; ``cut_on_gross``, the same saving over gross.
    """
    out = {}
    for row in _commented_csv(path or COHORTS):
        gross = float(row["gross_usd_bn"])
        saved, pct = float(row["net_savings_usd_bn"]), float(row["net_savings_pct"])
        with_saved = _number(row.get("with_discount_usd_bn") or "")
        with_pct = _number(row.get("with_discount_pct") or "")
        counts = bool(with_saved and with_pct)
        cut_saved, cut = (with_saved, with_pct) if counts else (saved, pct)
        net = cut_saved / cut if cut else None
        out[int(row["ipay"])] = {
            **row, "base_year": int(row["base_year"]),
            "savings_share": saved / gross if gross else None,
            "net_cut": cut, "counts_discount": counts,
            "net_to_gross": (net / gross) if (net and gross) else None,
            "cut_on_gross": (cut_saved / gross) if gross else None}
    return out


def no_price(path=None) -> dict:
    """{(drug, ipay): reason} for selections CMS's own publications say take no price,
    read after the CMS file the book holds (``data/ira_no_price.csv``)."""
    return {((row.get("drug") or "").strip(), int(row["ipay"])): (row.get("reason") or "")
            for row in _commented_csv(path or NO_PRICE)
            if (row.get("drug") or "").strip() and (row.get("ipay") or "").strip()}


def _brand_cycles(conn) -> dict:
    """{normalised brand: [{drug, ipay, deselected}]} from the CMS file the book holds.

    ``deselected``: CMS marked a row of the drug "Deselect", or every priced row of it is
    end dated, so no price stands (a cycle not yet priced has no priced row and stays).
    Read once per state of the table, since every asset the engine loads asks: the key is
    the database file and the table's row count and newest fetch."""
    where = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    stamp = tuple(conn.execute(
        "SELECT COUNT(*), MAX(fetched_at) FROM negotiated_prices").fetchone())
    key = (where, stamp)
    if key not in _CACHE:
        _CACHE.clear()
        rows = conn.execute("SELECT drug, ipay, mfp_30des, effective_to, update_kind"
                            "  FROM negotiated_prices WHERE ipay IS NOT NULL").fetchall()
        dropped = {r["drug"] for r in rows if (r["update_kind"] or "") == DESELECT_KIND}
        for drug in {r["drug"] for r in rows}:
            priced = [r for r in rows if r["drug"] == drug and r["mfp_30des"]]
            if priced and all(r["effective_to"] for r in priced):
                dropped.add(drug)
        found: dict = {}
        for drug, ipay in sorted({(r["drug"], int(r["ipay"])) for r in rows}):
            for brand in brands(drug):
                found.setdefault(_norm(brand), []).append(
                    {"drug": drug, "ipay": ipay, "deselected": drug in dropped})
        _CACHE[key] = found
    return _CACHE[key]


def _split_on_file(regions) -> tuple[bool, float]:
    """(whether a US share is on file, the US share): a split into regions, or one that
    gives every region outside the US nothing, which says the line is all American. The
    rule forecast.build reads, so a US-only price lands only where a copy would."""
    import forecast
    usable, us_share = forecast.regional_split(regions)
    all_us = bool(regions) and all(r.get("share") is not None and float(r["share"]) == 0.0
                                   for r in regions)
    return bool(usable) or all_us, us_share


def _us_line(conn, asset_id: int, year: int, regions, rates: dict) -> dict | None:
    """The product's US revenue in dollars for ``year``, the nearest year on file within
    one where that year is not: the reported US figure, else the worldwide year times the
    US share on file. None where neither is on file.

    The dollars are the ones the filer sold for. Medicare's spending is in the dollars of
    its year, so a filer of another currency is turned back at the average rate of that
    year, the one it turned its own dollar sales at, and not at today's (exchange_basis,
    2026-12-28)."""
    import exchange_basis
    import fx
    import regional_loe

    def dollars(value, unit, in_year):
        unit = (unit or "USD").strip().upper()
        then = exchange_basis.average(conn, unit, exchange_basis.year_months(in_year))
        return fx.to_usd(value, unit, {**rates, "USD": 1.0,
                                       **({unit: then} if then else {})})
    reported = regional_loe.us_series(conn, asset_id)
    # The share of what was reported, not of what the loader makes of it at today's rates.
    on_file, us_share = _split_on_file(
        [{**r, "share": r.get("share_reported", r.get("share"))} for r in regions or []])
    for y in (year, year + 1, year - 1):
        got = reported.get(y)
        if got and got[0]:
            usd = dollars(got[0], got[1], y)
            if usd:
                return {"usd": usd, "year": y, "how": "reported US revenue"}
        if not on_file:
            continue
        row = conn.execute(
            "SELECT value, unit FROM asset_revenue WHERE asset_id = ? AND fiscal_year = ?"
            "   AND period = 'FY' AND value IS NOT NULL", (asset_id, y)).fetchone()
        if row and row["value"]:
            usd = dollars(row["value"] * us_share, row["unit"], y)
            if usd:
                return {"usd": usd, "year": y,
                        "how": f"worldwide revenue at the {us_share:.0%} US share on file"}
    return None


def price_step(conn, asset_id: int, regions=None, rates: dict | None = None) -> dict | None:
    """The Medicare negotiated price as the base case carries it, for forecast.build's
    ``price_step``: {drug, ipay, from_year, factor, net_cut, medicare_share, ...}.

    None where the asset is not a selected drug. A selection that takes no cut carries a
    nil factor and a ``reason``: CMS deselected it, CMS says it takes no price, CMS has
    published no net figure for its cycle, or no US share of its revenue is on file (a
    price paid in the US is put on the US line, and a line with no split has none).

    ``factor`` is ``net_cut`` times ``medicare_share`` (see the block comment above), on a
    year before the line's loss of exclusivity; forecast.build applies it from
    ``from_year`` and stops it at the cliff.
    """
    asset = conn.execute(
        "SELECT a.brand_name FROM assets a WHERE a.id = ?", (asset_id,)).fetchone()
    if asset is None or not (asset["brand_name"] or "").strip():
        return None
    brand = _norm(asset["brand_name"])
    cycles = _brand_cycles(conn).get(brand)
    if not cycles:
        return None
    first = min(cycles, key=lambda c: c["ipay"])
    shell = {"drug": first["drug"], "ipay": first["ipay"], "from_year": first["ipay"],
             "factor": 0.0}
    refused = no_price()
    usable = [c for c in cycles if not c["deselected"]
              and (c["drug"], c["ipay"]) not in refused]
    if not usable:
        why = next((refused.get((c["drug"], c["ipay"])) for c in cycles
                    if (c["drug"], c["ipay"]) in refused), None)
        return {**shell, "reason": (f"CMS says {first['drug']} takes no negotiated price: "
                                    f"{why}" if why else
                                    f"CMS deselected {first['drug']} (a generic or "
                                    "biosimilar is marketed) or ended its every price")}
    chosen = min(usable, key=lambda c: c["ipay"])
    ipay = chosen["ipay"]
    shell = {"drug": chosen["drug"], "ipay": ipay, "from_year": ipay, "factor": 0.0}
    cohort = cohorts().get(ipay)
    if not cohort or not cohort.get("net_cut") or not cohort.get("net_to_gross"):
        return {**shell, "reason": f"CMS has published no net saving for the {ipay} cycle"}
    if regions is None:
        import regional_loe
        regions = regional_loe.for_asset(conn, asset_id)
    if not _split_on_file(regions)[0]:
        return {**shell, "reason": "no US share of the product's revenue is on file, so a "
                                   "price paid in the US has no line to land on"}
    if rates is None:
        import fx
        row = conn.execute("PRAGMA database_list").fetchone()
        rates = fx.latest_usd_rates((row["file"] or None) if row is not None else None)

    # Medicare's gross on the brand: CMS keys it to one asset record, which may be another
    # company's (Eliquis sits on Bristol Myers' and Pfizer's books, its spending on one).
    parts = ("D",) if ipay < FIRST_PART_B_CYCLE else ("D", "B")
    peers = [r["id"] for r in conn.execute(
        "SELECT id, brand_name FROM assets WHERE brand_name IS NOT NULL")
        if _norm(r["brand_name"]) == brand]
    holes = ",".join("?" * len(peers))
    marks = ",".join("?" * len(parts))
    spend = conn.execute(
        f"SELECT asset_id, year, SUM(total_spending) AS gross FROM drug_demand"
        f" WHERE asset_id IN ({holes}) AND part IN ({marks})"
        f"   AND total_spending IS NOT NULL"
        f" GROUP BY asset_id, year ORDER BY year DESC, gross DESC LIMIT 1",
        (*peers, *parts)).fetchone()
    gross = spend["gross"] if spend and spend["gross"] else None
    year = spend["year"] if gross else None

    # The product's US revenue: the largest US line among the assets carrying the brand,
    # which is the company that books the US sales (Amgen's Enbrel, not Pfizer's).
    line = None
    if gross:
        import regional_loe
        for peer in peers:
            got = _us_line(conn, peer, year, regions if peer == asset_id
                           else regional_loe.for_asset(conn, peer), rates)
            if got and (line is None or got["usd"] > line["usd"]):
                line = {**got, "asset_id": peer}
    cut = float(cohort["net_cut"])
    raw = (gross * float(cohort["net_to_gross"]) / line["usd"]) if (gross and line) else None
    share = min(1.0, raw) if raw is not None else 1.0
    if raw is None:
        share_basis = ("no Medicare spending on file for the drug" if not gross else
                       f"no US revenue on file near {year}") + \
            ": the whole US line, the conservative default"
    elif raw > 1.0:
        share_basis = (f"Medicare's {year} gross at the cycle's net-to-gross is "
                       f"{raw:.0%} of the US line, more than the line: the drug rebates "
                       "more deeply than its cycle or the line is a partner's share, so "
                       "the whole line is taken, the conservative default")
    else:
        share_basis = (f"Medicare's {year} gross (Part {' and '.join(parts)}, CMS) at the "
                       f"cycle's {float(cohort['net_to_gross']):.0%} net-to-gross, against "
                       f"the {line['year']} US line ({line['how']})")
    cut_basis = (f"the {ipay} cycle's net saving with the "
                 f"{(cohort.get('discount_program') or 'manufacturer discount').lower()} "
                 "counted" if cohort["counts_discount"] else
                 f"the {ipay} cycle's net saving") + " (CMS)"
    return {**shell, "factor": cut * share, "net_cut": cut, "net_cut_basis": cut_basis,
            "medicare_share": share, "share_basis": share_basis,
            "share_default": raw is None or raw > 1.0,
            "medicare_gross_usd": gross, "medicare_year": year,
            "us_line_usd": line["usd"] if line else None,
            "us_year": line["year"] if line else None,
            "basis": f"Medicare negotiated price, CMS: a {share:.0%} Medicare share times "
                     f"a {cut:.0%} net cut, {cut_basis.replace(' (CMS)', '')}"}
