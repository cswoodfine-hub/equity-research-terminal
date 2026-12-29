"""What a product carries in costs, and what its company carries above it (roadmap R2 and R3
of the 2026-12-18 audit, built 2026-12-23).

Until then every cost, R&D included, was a fixed share of each product's own revenue for
its whole life, and 41 companies carried another company's whole stack: Praxis was a slice
of Biogen, R&D intensity, other-costs charge and tax rate included (audit W4-02, W4-03,
W4-04). Two layers replace it.

**The product** (``for_asset``, at load, so every trial a break-point runs inherits it):

- no R&D ratio. Research is the company's budget (company_costs below and
  future_pipeline.programme), and a pipeline product carries its own development
  (dev_costs). A line that sells no medicine keeps its own stack, R&D included;
- selling, split into a variable share of revenue (``sga_pct`` from here on) and a fixed
  share (``selling_fixed_pct``) that forecast.build turns into dollars: on a product on sale
  sized on its anchor-year revenue, on a launch on its own peak, held in real terms to its
  loss of exclusivity and halving each year after. The selling ratio is the company's own
  less its general and administrative share, which the company carries in dollars; a
  launch by a company whose filings show no profitable selling business takes the launch
  analogue instead of a ratio read off its launch years;
- for a comparator stack (data/cost_stacks.csv), nothing of the donor's but what it
  genuinely represents: cost of sales by modality (data/cogs_by_modality.csv) unless the
  company's own or a built cost of sales is on file, no other-costs charge, and the
  domicile's statutory tax rate;
- for the company's own stack, its own cost of sales, charge and tax, with stock pay
  charged where a positive charge, solved on operating cash flow that adds it back, had
  credited it (audit W4-12).

**The company** (``company``): its filed lines, read once and cached, from which the
general and administrative line and the R&D budget are struck (forecast_view).
"""

from __future__ import annotations

import csv
import functools
import pathlib
import re
import time

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
PARAMS = DATA_DIR / "cost_structure.csv"
STACKS = DATA_DIR / "cost_stacks.csv"
COGS = DATA_DIR / "cogs_by_modality.csv"
TAX = DATA_DIR / "statutory_tax.csv"
TAX_FORWARD = DATA_DIR / "tax_forward.csv"
GA_SPLIT = DATA_DIR / "ga_split.csv"
CASH_CHARGE = DATA_DIR / "cash_charge.csv"
PARTNER_PROFIT = DATA_DIR / "partner_profit_share.csv"
PARTNER_BOOKED = DATA_DIR / "partner_booked_sales.csv"
SELLING_MARKER = "with selling costs"           # selling_costs.MARKER
PEPTIDE = re.compile(r"tide\b", re.I)
_PARTIALS = {"3M": 3, "6M": 6, "9M": 9}
_CACHE_SECONDS = 3600


def _rows(path: pathlib.Path) -> list:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return [{k: (v or "").strip() for k, v in row.items()}
                for row in csv.DictReader(line for line in handle
                                          if not line.lstrip().startswith("#"))]


@functools.lru_cache(maxsize=1)
def params() -> dict:
    """{key: {"value": float, "source": str}} from data/cost_structure.csv."""
    out = {}
    for row in _rows(PARAMS):
        try:
            out[row["key"]] = {"value": float(row["value"]), "source": row.get("source", ""),
                               "note": row.get("note", "")}
        except (KeyError, ValueError):
            continue
    return out


def value(key: str, default: float | None = None) -> float | None:
    got = params().get(key)
    return got["value"] if got else default


@functools.lru_cache(maxsize=1)
def ga_splits() -> dict:
    """{ticker: {share, administration, selling, amortisation, cash_share, basis, ...}}: the
    general and administrative share of SG&A at a company whose own report shows it, from
    data/ga_split.csv. The share is worked out here from the filed lines, never typed, and on
    cash cost: amortisation of acquired intangibles booked inside administration is not
    overhead. ``cash_share`` is the SG&A left once it is out."""
    out = {}
    for row in _rows(GA_SPLIT):
        try:
            admin, selling = float(row["administration"]), float(row["selling"])
        except (KeyError, ValueError):
            continue
        noncash = float(row.get("amortisation") or 0.0)
        outside = float(row.get("distribution") or 0.0)
        cash, sold = admin - noncash, selling + outside
        if row.get("ticker") and cash > 0 and selling > 0:
            out[row["ticker"].upper()] = {
                **row, "administration": admin, "selling": selling, "amortisation": noncash,
                "share": cash / (cash + sold),
                # Of the products' seeds, which carry the distribution line, and of the
                # filed SG&A, which does not.
                "cash_share": (cash + sold) / (admin + sold),
                "filed_share": (cash + sold) / (admin + selling),
                "credit": noncash / float(row["revenue"]) if noncash else 0.0}
    return out


@functools.lru_cache(maxsize=1)
def ga_large() -> tuple:
    """(share, the companies that take it, the companies it is measured on). The mean share of
    the large companies that show one, for the large companies that do not: the pooled
    ``ga_share`` is measured on eighteen filers of which two sell over $5bn a year."""
    shown = ga_splits()
    takes = {r["ticker"].upper() for r in _rows(GA_SPLIT) if r.get("basis") == "pool"}
    if not shown:
        return None, takes, []
    return sum(r["share"] for r in shown.values()) / len(shown), takes, sorted(shown)


def ga_share_for(ticker: str | None) -> tuple:
    """(share, basis): the general and administrative share of a company's SG&A: its own
    where its report shows the split (accuracy plan D2, decided 2026-12-27), else the large
    companies' mean where it is one of them, else the share of the mid-size filers that
    report it apart.

    It is a share, not the filed line itself. Bayer's administration is the group's, crop
    and consumer businesses included, and those lines carry their own SG&A in their own
    stack: the filed 2,160mm less the pooled share of their 6,386mm would be below nil."""
    ticker = (ticker or "").upper()
    got = ga_splits().get(ticker)
    if got and got["basis"] != "read":
        what = ("the company's own split" if got["basis"] == "own" else
                "what its commercial units do not spend")
        return got["share"], (f"{what}, {got['period']}: administration "
                              f"{got['currency']} {got['administration']:,.0f}mm"
                              + (f", {got['amortisation']:,.0f}mm of it amortisation left out,"
                                 if got["amortisation"] else "")
                              + f" against selling {got['selling']:,.0f}mm ({got['source']})")
    share, takes, measured = ga_large()
    if ticker in takes and share is not None:
        return share, (f"the mean of the {len(measured)} large companies whose reports show "
                       f"it ({', '.join(measured)})")
    return value("ga_share", 0.407), ("the share measured on the filers that report it "
                                      "apart")


def cash_costs(ticker: str | None, sga: float | None, other: float | None) -> tuple:
    """(SG&A, other-costs charge) with the amortisation booked inside administration taken
    out of both. AstraZeneca books $4.1bn a year there. As SG&A it was carried for sixty
    years as overhead, while the credit that offset it (charge_floor.py) sat on the products
    and faded with them."""
    got = ga_splits().get((ticker or "").upper())
    if not got or not got["amortisation"]:
        return sga, other
    return (sga * got["cash_share"] if sga is not None else None,
            other + got["credit"] if other is not None else None)


@functools.lru_cache(maxsize=1)
def cash_charges() -> dict:
    """{ticker: {charge, replaces, ...}} from data/cash_charge.csv, worked out by cash_charge.py."""
    out = {}
    for row in _rows(CASH_CHARGE):
        try:
            out[row["ticker"].upper()] = {
                **row, "charge": float(row["charge"]),
                "replaces": tuple(float(v) for v in row["replaces"].split(";"))}
        except (KeyError, ValueError):
            continue
    return out


def charge_for(ticker: str | None, seeded: float | None) -> tuple:
    """(other-costs charge, basis): the one solved on matching years and on the business's own
    pre-tax cash, stock pay in it, where the seed is one it was worked out to replace.
    ``basis`` is None where the seed stands."""
    got = cash_charges().get((ticker or "").upper())
    if got is None or seeded is None or not any(abs(seeded - v) < 1e-3 for v in got["replaces"]):
        return seeded, None
    span = got["first"] if got["first"] == got["last"] else f"{got['first']} to {got['last']}"
    return got["charge"], (
        f"{got['charge']:.2%}: what the company's cost lines over {span} leave, less the pre-tax "
        f"cash its business made in the same years, stock pay counted as a cost, in place of the "
        f"seeded {seeded:.2%} (data/cash_charge.csv)"
        + (f"; {got['note']}" if got.get("note") else ""))


@functools.lru_cache(maxsize=1)
def partner_profits() -> dict:
    """{ticker: [{products, partner, cut, royalty}]} from data/partner_profit_share.csv: ``royalty``
    is the share of the products' sales the partner takes from here on, and ``cut`` the share of
    company revenue that leaves cost of sales. Where the company books it on another line it was
    in the other-costs charge, and cash_charge.py has it out."""
    out: dict = {}
    for row in _rows(PARTNER_PROFIT):
        in_cogs = row["booked_in"] == "cost_of_sales"
        out.setdefault(row["ticker"].upper(), []).append(
            {**row, "products": [p.strip().lower() for p in row["products"].split(";")],
             "cut": float(row["amount"]) / float(row["company_revenue"]) if in_cogs else 0.0,
             "royalty": float(row["amount"]) / float(row["product_sales"])})
    return out


@functools.lru_cache(maxsize=1)
def partner_booked() -> dict:
    """The products whose cost of sales is not the company's rate (data/partner_booked_sales.csv), by
    ticker. ``free`` is the share of a product's sales a partner books, which costs the company
    nothing, and ``lift`` how much more everything the company makes then carries. ``own`` is a
    product's own rate where the filings show or imply one, ``why`` its source, and ``rest`` how
    much more the other products on sale then carry. Both moves leave the company's total for the
    year where it was."""
    grouped: dict = {}
    for row in _rows(PARTNER_BOOKED):
        grouped.setdefault(row["ticker"].upper(), []).append(row)
    out = {}
    for ticker, rows in grouped.items():
        cut = sum(r["cut"] for r in partner_profits().get(ticker, []))
        known = [r for r in rows if r["own_rate"]]
        shared = [r for r in rows if not r["own_rate"]]

        def held(group):
            return sum((float(r["cost_rate"]) - cut) * float(r["amount"]) for r in group)
        whole = (float(rows[0]["company_rate"]) - cut) * float(rows[0]["company_revenue"])
        lift = whole / (whole - held(shared))
        out[ticker] = {
            "lift": lift,
            "rest": ((whole - sum(float(r["own_rate"]) * float(r["amount"]) for r in known))
                     / (whole - lift * held(known))),
            "free": {name.strip().lower(): min(1.0, float(r["amount"]) / float(r["product_sales"]))
                     for r in shared for name in r["products"].split(";")},
            "own": {name.strip().lower(): float(r["own_rate"])
                    for r in known for name in r["products"].split(";")},
            "why": {name.strip().lower(): r["source"]
                    for r in known for name in r["products"].split(";")}}
    return out


def partner_booked_share(ticker: str | None, name: str | None) -> float:
    """The share of a product's or line's sales that a partner makes and books."""
    booked = partner_booked().get((ticker or "").upper()) or {"free": {}}
    return booked["free"].get((name or "").strip().lower(), 0.0)


def usual_cost_of_sales(ticker: str | None, cogs: float | None, name: str | None = None
                        ) -> float | None:
    """The cost of sales a product carries where nothing of its own is known: the company's without
    the profit it hands a partner, over the revenue that has one, on the part of ``name``'s sales
    it makes itself. A product not sold yet and a launch still to be found take this."""
    if cogs is None:
        return None
    ticker = (ticker or "").upper()
    own = max(0.0, cogs - sum(r["cut"] for r in partner_profits().get(ticker, [])))
    booked = partner_booked().get(ticker)
    if booked is None:
        return own
    return own * booked["lift"] * (1.0 - partner_booked_share(ticker, name))


def own_cost_of_sales(ticker: str | None, cogs: float | None, name: str | None = None
                      ) -> float | None:
    """The cost of sales a product or line on sale carries: its own where the register has one, and
    otherwise the usual one with what those products do not carry on top, since the company's
    filed cost is made up of what it sells."""
    usual = usual_cost_of_sales(ticker, cogs, name)
    booked = partner_booked().get((ticker or "").upper())
    if usual is None or booked is None:
        return usual
    return booked["own"].get((name or "").strip().lower(), usual * booked["rest"])


@functools.lru_cache(maxsize=1)
def stacks() -> dict:
    """{ticker: {stack, donor, cogs, domicile, note}} from data/cost_stacks.csv."""
    return {row["ticker"].upper(): row for row in _rows(STACKS) if row.get("ticker")}


def stack(ticker: str | None) -> dict:
    return stacks().get((ticker or "").upper()) or {"stack": "own", "cogs": "seed"}


@functools.lru_cache(maxsize=1)
def cogs_rates() -> dict:
    out = {}
    for row in _rows(COGS):
        try:
            out[row["modality"]] = {"value": float(row["cogs_pct"]),
                                    "source": row.get("source", ""),
                                    "filers": row.get("filers", "")}
        except (KeyError, ValueError):
            continue
    return out


def modality_class(modality: str | None, name: str | None) -> str:
    """The cost class: a peptide by its INN stem unless it is tagged a biologic, else the
    register's modality, small molecule where nothing is on file (the commonest class,
    and an NDA's)."""
    mod = (modality or "").strip().lower()
    if mod != "biologic" and name and PEPTIDE.search(name):
        return "peptide"
    if mod.startswith("small molecule") or not mod:
        return "small molecule"
    return mod


def cogs_rate(modality: str | None, name: str | None) -> tuple:
    """(rate, basis) for a product whose company's own cost of sales says nothing about it."""
    cls = modality_class(modality, name)
    rates = cogs_rates()
    row = rates.get(cls) or rates.get("small molecule")
    if row is None:
        return None, None
    return row["value"], f"{cls} cost of sales, {row['value']:.1%}: {row['source']}"


@functools.lru_cache(maxsize=1)
def statutory() -> dict:
    out = {}
    for row in _rows(TAX):
        try:
            out[row["country"].upper()] = {"value": float(row["rate"]),
                                           "source": row.get("source", ""),
                                           "year": row.get("year", "")}
        except (KeyError, ValueError):
            continue
    return out


def statutory_rate(domicile: str | None) -> tuple:
    got = statutory().get((domicile or "US").upper()) or statutory().get("US")
    if got is None:
        return None, None
    return got["value"], (f"the {(domicile or 'US').upper()} combined statutory rate, "
                          f"{got['value']:.1%} ({got['year']}): {got['source']}")


@functools.lru_cache(maxsize=1)
def forward_tax() -> dict:
    """{ticker: {rate, low, high, kind, guided_for, form, filed, accession, quote}}: the
    effective tax rate each company guides, from data/tax_forward.csv."""
    out = {}
    for row in _rows(TAX_FORWARD):
        try:
            rate = float(row["rate"])
        except (KeyError, ValueError):
            continue
        if row.get("ticker") and 0.0 < rate < 1.0:
            out[row["ticker"].upper()] = {**row, "rate": rate}
    return out


def tax_rate_for(ticker: str | None, seeded: float | None) -> tuple:
    """(rate, basis) a company's own products and lines are taxed at (accuracy plan D3,
    decided 2026-12-27): the rate it guides where its filings give one, else the seeded
    rate, and never below the floor.

    The seeds are aggregates of four to six past years and nothing renews them: on the
    2026-12-27 book they read 2.9% for Alnylam, 5.0% for Pfizer and 10.4% for GSK, held
    for the life of every product, against guided rates of about 15% and 17.5% and a 15%
    minimum the filers' own reports describe. ``basis`` is None where the seed stands."""
    if seeded is None:
        return None, None
    floor = value("tax_floor")
    guided = forward_tax().get((ticker or "").upper())
    rate, basis = seeded, None
    if guided is not None:
        rate = guided["rate"]
        basis = (f"the {guided.get('kind') or 'effective'} tax rate the company guides for "
                 f"{guided.get('guided_for') or 'the year'}, {rate:.1%} ({guided.get('form')} "
                 f"{guided.get('accession')}, filed {guided.get('filed')}: "
                 f"\"{guided.get('quote')}\"), in place of the seeded {seeded:.1%}")
    if floor is not None and rate < floor:
        basis = ((basis + "; " if basis else f"the seeded {seeded:.1%} ")
                 + f"raised to the {floor:.0%} minimum (data/cost_structure.csv, tax_floor)")
        rate = floor
    return rate, basis


def _db_path(conn) -> str:
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        return str(row[2]) if row else ""
    except Exception:                                       # noqa: BLE001
        return ""


def trailing(conn, company_id: int, metric: str) -> dict:
    """{value (millions), basis, as_of}: twelve months to the latest filing, rebuilt as
    runway.trailing_burn does (the last full year plus the current partial less the same
    partial a year earlier), else the last full year. None values where nothing is on
    file."""
    latest = conn.execute(
        "SELECT period_end, period_type, fiscal_year, fiscal_period, value"
        "  FROM financials WHERE company_id = ? AND metric = ?"
        "   AND value IS NOT NULL AND period_type IN ('YTD', 'FY')"
        " ORDER BY period_end DESC, CASE period_type WHEN 'FY' THEN 0 ELSE 1 END LIMIT 1",
        (company_id, metric)).fetchone()
    if latest is None:
        return {"value": None, "basis": None, "as_of": None}
    if latest["period_type"] == "FY" or latest["fiscal_period"] in ("12M", "FY"):
        return {"value": latest["value"] / 1e6, "basis": f"FY{latest['fiscal_year']}",
                "as_of": latest["period_end"]}
    prior_fy = conn.execute(
        "SELECT value FROM financials WHERE company_id = ? AND metric = ?"
        "  AND period_type = 'FY' AND fiscal_year = ? AND value IS NOT NULL LIMIT 1",
        (company_id, metric, (latest["fiscal_year"] or 0) - 1)).fetchone()
    prior_partial = conn.execute(
        "SELECT value FROM financials WHERE company_id = ? AND metric = ?"
        "  AND period_type = 'YTD' AND fiscal_year = ? AND fiscal_period = ?"
        "  AND value IS NOT NULL LIMIT 1",
        (company_id, metric, (latest["fiscal_year"] or 0) - 1,
         latest["fiscal_period"])).fetchone()
    if prior_fy and prior_partial:
        return {"value": (prior_fy["value"] - prior_partial["value"] + latest["value"]) / 1e6,
                "basis": f"twelve months to {latest['period_end']}",
                "as_of": latest["period_end"]}
    if prior_fy:
        return {"value": prior_fy["value"] / 1e6,
                "basis": f"FY{(latest['fiscal_year'] or 0) - 1}",
                "as_of": latest["period_end"]}
    return {"value": None, "basis": None, "as_of": latest["period_end"]}


def _same_twelve_months(net: dict, filed: dict) -> bool:
    """True where the net R&D series' trailing figure covers the same twelve months, read
    the same way, as the filed line's, and is no larger than it.

    A span the filer tags no in-process amount for has no net row, so the net series then
    stops at an earlier period, or falls back to the last full year, and reads another
    twelve months: the filed line's basis is the test. A net figure above the filed one has
    taken more out of the prior year's span than out of that whole year, which no
    consistent tagging gives, so it is refused as well."""
    if net.get("value") is None or filed.get("value") is None:
        return False
    return (net.get("basis") == filed.get("basis") and net.get("as_of") == filed.get("as_of")
            and 0 < net["value"] <= filed["value"] + 1e-6)


def _fy(conn, company_id: int, metric: str, year: int | None) -> float | None:
    if year is None:
        return None
    row = conn.execute(
        "SELECT value FROM financials WHERE company_id = ? AND metric = ?"
        "  AND period_type = 'FY' AND fiscal_year = ? AND value IS NOT NULL"
        " ORDER BY period_end DESC LIMIT 1", (company_id, metric, year)).fetchone()
    return row["value"] / 1e6 if row else None


def _latest_fy_year(conn, company_id: int, metric: str, up_to: int | None) -> int | None:
    row = conn.execute(
        "SELECT MAX(fiscal_year) FROM financials WHERE company_id = ? AND metric = ?"
        "  AND period_type = 'FY' AND value IS NOT NULL"
        + (" AND fiscal_year <= ?" if up_to else ""),
        (company_id, metric, up_to) if up_to else (company_id, metric)).fetchone()
    return row[0] if row and row[0] else None


_COMPANY: dict = {}
# Millions within which a filer's two halves add up to its SG&A: the halves are read off the
# same twelve months as the whole, so they add up exactly where the whole is their sum.
_HALVES_TOLERANCE = 0.5


def own_halves(conn, company_id: int, sga: dict) -> dict | None:
    """{admin, selling, basis} where the trailing SG&A is the sum of the general and
    administrative and the selling and marketing lines the filer tags apart, each read off
    the same twelve months; else None."""
    if sga.get("value") is None:
        return None
    admin = trailing(conn, company_id, "GeneralAndAdministrativeExpense")
    selling = trailing(conn, company_id, "SellingAndMarketingExpense")
    if admin["value"] is None or selling["value"] is None:
        return None
    if not (admin["basis"] == selling["basis"] == sga.get("basis")
            and admin["as_of"] == selling["as_of"] == sga.get("as_of")):
        return None
    if abs(admin["value"] + selling["value"] - sga["value"]) > _HALVES_TOLERANCE:
        return None
    return {"admin": admin["value"], "selling": selling["value"],
            "basis": f"the filer's own general and administrative line, {admin['basis']}"}


def company(conn, company_id: int, ticker: str, anchor_year: int | None) -> dict:
    """What the company's own filings say about its cost structure, read once an hour.

    - ``rd``: R&D run-rate in millions: the trailing twelve months less the acquired IPR&D
      the filer expensed inside them, built from the net series
      (statements, ResearchLessExpensedIprd) where it reaches the same twelve months as the
      filed line. Where it does not (a filer that tags no in-process amount for a
      year-to-date span), as before: the anchor year's R&D less its expensed acquired
      IPR&D where it carried any, else the filed trailing twelve months. ``rd_trailing``
      stays the filed trailing twelve months, in-process R&D and all;
    - ``sga``: SG&A over the trailing twelve months, and ``admin_only`` where the company
      carries an administration line of its own, ``admin``: the filed line where it is
      administration alone because the filer tags selling apart (Novo: the seed's SG&A
      carries the selling line, selling_costs.py), or the general and administrative half
      where the SG&A is the sum of two halves the filer tags (own_halves);
    - ``revenue``, ``cogs``; ``mature`` where revenue covers cost of sales, R&D and SG&A,
      so that a selling ratio read off the filings describes a business at scale;
    - ``sbc_share``: stock pay over revenue across the three years to the anchor."""
    key = (_db_path(conn), (ticker or "").upper(), anchor_year)
    hit = _COMPANY.get(key)
    if hit and time.time() - hit[0] < _CACHE_SECONDS:
        return hit[1]
    reg = stack(ticker)
    revenue = trailing(conn, company_id, "Revenues")
    sga = trailing(conn, company_id, "SellingGeneralAndAdministrative")
    rd_total = trailing(conn, company_id, "ResearchAndDevelopmentExpense")
    rd_net = trailing(conn, company_id, "ResearchLessExpensedIprd")
    cogs = trailing(conn, company_id, "CostOfRevenue")
    operating = trailing(conn, company_id, "OperatingIncomeLoss")
    fy = _latest_fy_year(conn, company_id, "ResearchAndDevelopmentExpense", anchor_year)
    rd_fy = _fy(conn, company_id, "ResearchAndDevelopmentExpense", fy)
    rd_clean = _fy(conn, company_id, "ResearchLessExpensedIprd", fy)
    if _same_twelve_months(rd_net, rd_total):
        # Merck charged $13.8bn of Cidara and Terns to R&D in the first half of 2026,
        # against $15.8bn of R&D for all of 2025.
        expensed = rd_total["value"] - rd_net["value"]
        if expensed < 0.5:
            basis = f"R&D, {rd_total['basis']}"
        elif rd_total["basis"].startswith("FY"):
            basis = (f"{rd_total['basis']} R&D less ${expensed:,.0f}mm of expensed "
                     "acquired IPR&D")
        else:
            # The gap is what the filed line's twelve months carry, not always what was
            # expensed inside them: BioMarin's spans take the excluding concept and its
            # years the plain one, so its filed twelve months keep the $221mm of Q3 2025.
            basis = (f"R&D net of expensed acquired IPR&D, {rd_total['basis']}, "
                     f"${expensed:,.0f}mm below the filed line's")
        rd = {"value": rd_net["value"], "basis": basis}
    elif rd_fy and rd_clean is not None and rd_clean < rd_fy - 1e-6:
        rd = {"value": rd_clean, "basis": f"FY{fy} R&D less ${rd_fy - rd_clean:,.0f}mm of "
                                          "expensed acquired IPR&D"}
    elif rd_total["value"] is not None:
        rd = {"value": rd_total["value"], "basis": f"R&D, {rd_total['basis']}"}
    else:
        rd = {"value": rd_fy, "basis": f"R&D, FY{fy}" if fy else None}
    rev = revenue["value"] or 0.0
    lines = (cogs["value"] or 0.0) + (rd["value"] or 0.0) + (sga["value"] or 0.0)
    mature = bool(rev > 0 and rev >= lines)
    # Stock pay over revenue, three years to the anchor.
    sbc_share = None
    if anchor_year:
        paid = [_fy(conn, company_id, "ShareBasedCompensation", y)
                for y in range(anchor_year - 2, anchor_year + 1)]
        sold = [_fy(conn, company_id, "Revenues", y)
                for y in range(anchor_year - 2, anchor_year + 1)]
        pairs = [(p, s) for p, s in zip(paid, sold) if p is not None and s]
        if pairs:
            sbc_share = sum(abs(p) for p, _ in pairs) / sum(s for _, s in pairs)
    admin_only = False
    seed_selling = conn.execute(
        """SELECT s.value FROM assumptions s JOIN assets a ON a.id = s.asset_id
            WHERE a.owner_company_id = ? AND s.key = 'sga_pct' AND s.scenario = 'base'
              AND s.source LIKE ? LIMIT 1""", (company_id, f"%{SELLING_MARKER}%")).fetchone()
    if seed_selling and seed_selling["value"] and rev and sga["value"] is not None:
        admin_only = sga["value"] < 0.5 * seed_selling["value"] * rev
    admin = sga["value"] if admin_only else None
    filed_sga = sga["value"]
    split = ga_splits().get((ticker or "").upper())
    if split and split["amortisation"] and filed_sga is not None:
        sga = {**sga, "value": filed_sga * split["filed_share"]}
    selling_own = ((1.0 - ga_share_for(ticker)[0]) * sga["value"] / rev
                   if (rev and sga["value"] is not None and not admin_only) else None)
    # A filer whose SG&A is the sum of the two halves it tags apart (BioNTech and Lantheus:
    # companyfacts.sga_from_parts) files its own general and administrative line. The
    # company carries that line and its products the selling rest, in place of the pooled
    # share: decision D2, brought forward for these filers by the owner on 2026-12-27.
    # Where the whole holds more than the halves (Axsome's carries $67mm beside them), what
    # the rest is is not filed and the pooled share stays. Whether the business is at scale
    # is still read on the whole SG&A (``mature`` above).
    halves = own_halves(conn, company_id, sga)
    if halves:
        admin_only, admin = True, halves["admin"]
        selling_own = halves["selling"] / rev if rev else None
    out = {"ticker": (ticker or "").upper(), "stack": reg.get("stack") or "own",
           "donor": reg.get("donor") or None, "cogs_rule": reg.get("cogs") or "seed",
           "domicile": reg.get("domicile") or None,
           "revenue": revenue["value"], "revenue_basis": revenue["basis"],
           "sga": sga["value"], "sga_filed": filed_sga,
           "sga_basis": sga["basis"], "admin_only": admin_only,
           "admin": admin, "admin_basis": (halves["basis"] if halves else
                                           ("the filed SG&A, administration alone"
                                            if admin_only else None)),
           "rd": rd["value"], "rd_basis": rd["basis"],
           "cogs": cogs["value"], "cogs_basis": cogs["basis"],
           "operating": operating["value"], "operating_basis": operating["basis"],
           "rd_trailing": rd_total["value"], "rd_trailing_basis": rd_total["basis"],
           "mature": mature, "sbc_share": sbc_share, "selling_own": selling_own}
    _COMPANY[key] = (time.time(), out)
    return out


def clear_cache() -> None:
    _COMPANY.clear()


COST_KEYS = ("cogs_pct", "sga_pct", "rd_pct", "other_costs_pct", "tax_rate")


def _still_to_be_bought(ticker: str | None, name: str | None) -> bool:
    """Whether the product is one the company has agreed to buy (data/pending_acquisitions.csv): on
    sale, and in none of the cost lines the company has filed."""
    import pending_acquisitions
    return any((r["acquirer"].upper(), r["asset"].lower())
               == ((ticker or "").upper(), (name or "").strip().lower())
               for r in pending_acquisitions.rows(include_closed=True))


def for_asset(conn, company_id: int | None, ticker: str | None, scalars: dict, *,
              modality: str | None, name: str | None, is_marketed: bool | None,
              anchor_year: int | None, brand: str | None = None) -> dict:
    """The scalars the engine costs the product on, with ``cost_basis`` saying what was
    done. The seed's own figures are kept under ``<key>_seed`` for the record."""
    if company_id is None or not any(scalars.get(k) is not None for k in COST_KEYS):
        return scalars
    out = dict(scalars)
    for key in COST_KEYS:
        if scalars.get(key) is not None:
            out[f"{key}_seed"] = scalars[key]
    basis: dict = {}
    # A line that is not a medicine (a device a drug company sells, a crop or consumer
    # business) is a business of its own with its own stack, R&D included.
    if scalars.get("buys_launches", 1) == 0:
        out["cost_basis"] = {"rule": "not a medicine: its own stack, R&D included"}
        return out
    co = company(conn, company_id, ticker or "", anchor_year)
    g = ga_share_for(ticker)[0]
    v = value("variable_selling_pct", 0.08)
    launch = value("launch_selling_pct", 0.18)
    out["rd_pct"] = 0.0
    basis["rd"] = ("none on the product: research is the company's budget, and a "
                   "pipeline product carries its own development")
    mode = (scalars.get("therapy_mode") or "").strip()
    if co["stack"] == "comparator":
        if co["cogs_rule"] == "modality" and not (
                mode == "one_time" and scalars.get("cogs_per_patient") is not None):
            rate, why = cogs_rate(modality, name)
            if rate is not None:
                out["cogs_pct"] = rate
                basis["cogs"] = why
        else:
            basis["cogs"] = "the company's own or a built cost of sales, as seeded"
        out["other_costs_pct"] = 0.0
        basis["other"] = (f"none: {co['donor'] or 'the donor'}'s charge reconciles "
                          f"{co['donor'] or 'its'} own lines to its own cash")
        rate, why = statutory_rate(co["domicile"])
        if rate is not None:
            out["tax_rate"] = rate
            basis["tax"] = why
        # The company's own ratio only where its filings show a business at scale. A
        # company still launching spends far ahead of its sales (Revolution Medicines'
        # selling was 130% of its first year's revenue), so its products, on sale or not,
        # take the launch analogue struck on their own peak, as a launch does.
        if co["mature"] and co["selling_own"] is not None:
            selling, how = co["selling_own"], "the company's own filed selling ratio"
        else:
            selling, how = launch, "the launch analogue (data/cost_structure.csv)"
            if is_marketed:
                out["selling_base"] = "peak"
                how += (", struck on the product's own peak: the company is still "
                        "launching, so its filed ratio is a launch's")
    else:
        solved, rebuilt = charge_for(ticker, scalars.get("other_costs_pct"))
        cash_sga, charge = cash_costs(ticker, scalars.get("sga_pct"), solved)
        if rebuilt:
            out["other_costs_pct"] = charge
            basis["other"] = rebuilt
        if charge != solved:
            out["other_costs_pct"] = charge
            basis["other"] = ((basis["other"] + ". " if rebuilt else "")
                              + "Less the company's credit for amortisation booked in "
                              "administration, which is out of the overhead too")
        if (charge is not None and not rebuilt and not scalars.get("other_costs_floored")
                and co["sbc_share"]):
            out["other_costs_pct"] = charge + co["sbc_share"]
            basis["other"] = (f"the company's own charge plus stock pay, "
                              f"{co['sbc_share']:.2%} of revenue over the three years to "
                              f"the anchor: the charge was solved on operating cash flow, "
                              "which adds stock pay back, and was not floored (audit "
                              "W4-12)")
        shared = partner_profits().get((ticker or "").upper(), [])
        booked = partner_booked().get((ticker or "").upper()) or {"free": {}, "own": {}}
        usual = cogs = usual_cost_of_sales(ticker, scalars.get("cogs_pct"), brand)
        if mode == "marketed" and not _still_to_be_bought(ticker, brand):
            cogs = own_cost_of_sales(ticker, scalars.get("cogs_pct"), brand)
        if cogs != scalars.get("cogs_pct"):
            out["cogs_pct"] = cogs
            handed = [r["partner"] for r in shared if r["cut"]]
            if (brand or "").strip().lower() in booked["own"]:
                basis["cogs"] = (f"{cogs:.1%} of sales, its own (data/partner_booked_sales.csv): "
                                 + booked["why"][brand.strip().lower()])
            else:
                basis["cogs"] = (
                    "the company's own cost of sales"
                    + (f" without the profit it hands {' and '.join(handed)}" if handed else "")
                    + (", over the revenue that carries one and on the sales it makes itself: "
                       "a partner's sales it only shares in have none "
                       "(data/partner_booked_sales.csv)" if booked["free"] else "")
                    + (f", with what {', '.join(n.title() for n in booked['own'])} do not carry "
                       "on top, so that the filed total holds "
                       "(data/partner_booked_sales.csv)" if booked["own"] else ""))
        if cogs != usual:
            out["cogs_usual"] = usual
        if partner_booked_share(ticker, brand):
            out["partner_booked"] = partner_booked_share(ticker, brand)
        for r in shared:
            if (brand or "").strip().lower() in r["products"]:
                out["royalty_pct"] = (scalars.get("royalty_pct") or 0.0) + r["royalty"]
                basis["royalty"] = (f"{r['partner']}'s share of the profit, {r['royalty']:.1%} of "
                                    f"sales ({r['source']})")
        rate, why = tax_rate_for(ticker, scalars.get("tax_rate"))
        if why:
            out["tax_rate"] = rate
            basis["tax"] = why
        seeded = cash_sga
        if seeded is None:
            selling, how = None, None
        elif not (is_marketed or co["mature"]):
            selling, how = launch, "the launch analogue (data/cost_structure.csv)"
        elif co["admin_only"] and co["revenue"]:
            admin = co.get("admin")
            if admin is None:
                admin = co.get("sga") or 0.0
            selling = max(0.0, seeded - admin / co["revenue"])
            how = "the company's own SG&A less its own administration line"
        else:
            selling, how = (1.0 - g) * seeded, (f"the company's own SG&A less the "
                                                f"{g:.0%} that is general and "
                                                "administrative, carried by the company")
    if selling is not None:
        variable = min(v, selling)
        out["sga_pct"] = variable
        out["selling_pct"] = selling
        out["selling_fixed_pct"] = selling - variable
        basis["selling"] = (f"{selling:.1%} of revenue at its base, {how}: {variable:.1%} "
                            f"variable and {selling - variable:.1%} fixed in dollars, held "
                            "in real terms to the loss of exclusivity and halving each "
                            "year after")
    out["cost_basis"] = basis
    out["cost_stack"] = co["stack"]
    return out
