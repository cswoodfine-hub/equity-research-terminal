"""How long a company that sells nothing can keep going.

For a commercial pharma the question is revenue durability: what comes off patent, what
replaces it. None of that machinery means anything for a clinical-stage biotech. It has
no product revenue, no exclusivity to lose and no margin to defend, and 52 of the 70
companies in this universe have no exclusivity row at all. What it has instead is a pile
of cash, a rate of spending it, and a set of dates it has to reach before the pile runs
out. Runway is the number every other question hangs off: it sets dilution risk, it sets
negotiating position in a partnering talk, and it decides whether a readout eighteen
months away is financeable.

Three things this is careful about.

Cash is not the cash line. A biotech parks its runway in marketable securities, so
short-term investments are added where the filer tags them. Reading the cash line alone
understated Intellia by roughly half. Where a filer does not tag short-term investments
the figure is cash only, and the row says so rather than quietly reporting a shorter
runway than the company has. And a balance sheet is one day: money raised after it is
added from what the filing says in words, because no XBRL fact will carry a July raise
until the November statements.

Burn is trailing, not annualised. EDGAR reports cash flow cumulatively from the start of
the year, so a Q3 filing carries nine months and a Q1 filing three. Annualising whichever
partial arrived last turns one heavy quarter into a year of it. The trailing twelve
months is reconstructed instead, from the last full year plus the current partial minus
the same partial a year earlier.

And it is a rate, not a forecast. Runway here is months at the current burn, which is
what the filings support. It is not a prediction: companies raise, cut, and partner, and
the number moves the day they do. Nothing here models that.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib

import db
import financings
import vouchers

# What marks a company that sells something. A firm that manufactures and sells a drug
# carries inventory and reports a cost of revenue; a clinical-stage one does neither.
# Both are read rather than either alone, because a filer can tag one and not the other.
#
# The obvious alternative, "does it have product revenue rows", is a fact about our own
# extraction rather than about the company, and it put AbbVie in the clinical bucket.
_COMMERCIAL_METRICS = ("Inventory", "CostOfRevenue")

COMMERCIAL = "commercial"
CLINICAL = "clinical"
UNKNOWN = "unknown"

# Cumulative periods, in months, as EDGAR labels them.
_PARTIALS = {"3M": 3, "6M": 6, "9M": 9}

# Below this share of R&D spend, a trailing cash burn is being offset by a receipt
# rather than describing what the company costs to run. Half is the line: a normal
# biotech burns somewhat less cash than its accrued R&D, because of working capital and
# collaboration income, and the companies here sit between 0.5 and 0.9. Arrowhead sits
# at 0.06.
BURN_VS_RD = 0.5


def stage(conn, company_id: int) -> str:
    """Whether a company sells a product, on the evidence of its own filings.

    Returns "unknown" rather than "clinical" when there are no financials at all. Roche
    and Bayer are not SEC registrants, and reading their silence as a company with no
    product would be badly wrong about two of the largest drugmakers alive.
    """
    any_financials = conn.execute(
        "SELECT 1 FROM financials WHERE company_id = ? LIMIT 1", (company_id,)).fetchone()
    if not any_financials:
        return UNKNOWN
    marks = ",".join("?" * len(_COMMERCIAL_METRICS))
    sells = conn.execute(
        f"SELECT 1 FROM financials WHERE company_id = ? AND metric IN ({marks})"
        "  AND value > 0 LIMIT 1", (company_id, *_COMMERCIAL_METRICS)).fetchone()
    return COMMERCIAL if sells else CLINICAL


# The money fields, so a conversion covers all of them or none. A total converted while
# its parts were not would be a balance sheet that does not add up.
_MONEY_KEYS = ("cash", "short_term", "long_term", "cash_only", "raised_since",
               "voucher_since", "available")


def liquidity(conn, company_id: int, rates: dict | None = None) -> dict:
    """Cash plus short-term investments at the most recent balance sheet date.

    Both are read at the same date, so the total is a balance sheet rather than two
    dates added together.

    ``rates`` converts every money field to dollars, and is how a caller ranking
    companies against each other asks for figures it can rank. Without it the figures
    stay in the currency the accounts were filed in, which is what a reader looking at
    one company wants. The treemap sized by cash was ranking Novo's kroner against
    Lilly's dollars while the same treemap sized by revenue converted properly, and a
    krone is 0.15 of a dollar.

    A currency with no stored rate converts to None rather than being passed through
    unconverted, so an unconvertible company drops out of a ranking instead of joining
    it at the wrong size.
    """
    cash_row = conn.execute(
        "SELECT period_end, value FROM financials"
        "  WHERE company_id = ? AND metric = 'CashAndEquivalents' AND value IS NOT NULL"
        "  ORDER BY period_end DESC LIMIT 1", (company_id,)).fetchone()
    if cash_row is None:
        return {"cash": None, "as_of": None, "includes_investments": False,
                "short_term": None, "long_term": None, "cash_only": None,
                "raised_since": None, "raises": [],
                "voucher_since": None, "vouchers": [], "available": None,
                "currency": None, "converted": False}
    as_of = cash_row["period_end"]
    # Both maturities, because that is what a company's own runway guidance counts when
    # it says "cash, cash equivalents and marketable securities sufficient to fund
    # operations into". Long-term securities are reachable and routinely liquidated; the
    # split is kept in the row so a reader can be more conservative if they want to be.
    parts = {}
    for metric in ("ShortTermInvestments", "LongTermInvestments"):
        row = conn.execute(
            "SELECT value FROM financials WHERE company_id = ? AND metric = ?"
            "  AND period_end = ?", (company_id, metric, as_of)).fetchone()
        if row and row["value"]:
            parts[metric] = row["value"]
    total = cash_row["value"] + sum(parts.values())
    # Money raised after this balance sheet date, which no XBRL fact carries until the
    # next quarter's statements. Kept as its own field rather than folded into cash, so
    # the balance sheet figure stays exactly what the balance sheet says and a reader can
    # see which part of the total came from a sentence.
    raised = financings.since_balance_sheet(conn, company_id, as_of)
    # A priority review voucher sold after the balance sheet date is the same problem and
    # the larger number: Abeona's was 155m against a 226m balance sheet. Kept separate
    # from the raises because it is not one. Nobody was diluted, and a reader comparing
    # two companies' runways should see which of them had to sell equity for it.
    voucher = vouchers.since_balance_sheet(conn, company_id, as_of)
    out = {"cash": total, "as_of": as_of,
           "includes_investments": bool(parts),
           "short_term": parts.get("ShortTermInvestments"),
           "long_term": parts.get("LongTermInvestments"),
           "cash_only": cash_row["value"],
           "raised_since": raised["total"],
           "raises": raised["rows"],
           "voucher_since": voucher["total"],
           "vouchers": voucher["rows"],
           "available": total + (raised["total"] or 0) + (voucher["total"] or 0)}
    return _in_dollars(conn, company_id, out, rates)


def _in_dollars(conn, company_id: int, out: dict, rates: dict | None) -> dict:
    """Every money field converted, or none of them, with the currency named."""
    import fx as fx_module

    row = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                       (company_id,)).fetchone()
    currency = (row["reporting_currency"] if row else None) or "USD"
    out = {**out, "currency": currency, "converted": False}
    if rates is None or currency == "USD":
        return out
    for key in _MONEY_KEYS:
        out[key] = fx_module.to_usd(out.get(key), currency, rates)
    out["currency"], out["converted"] = "USD", True
    out["filed_currency"], out["fx_as_of"] = currency, rates.get("as_of")
    return out


def trailing_burn(conn, company_id: int) -> dict:
    """Operating cash flow over the trailing twelve months, and how it was built.

    EDGAR states cash flow from the start of the fiscal year, so the latest filing is a
    3, 6, 9 or 12 month figure. Twelve months is reconstructed as the last full year plus
    the current partial minus the same partial a year earlier. When the newest figure is
    itself a full year, that is used unchanged.
    """
    latest = conn.execute(
        "SELECT period_end, period_type, fiscal_year, fiscal_period, value"
        "  FROM financials WHERE company_id = ? AND metric = 'CashFlowOperating'"
        "    AND value IS NOT NULL AND period_type IN ('Q', 'YTD', 'FY')"
        "  ORDER BY period_end DESC LIMIT 1", (company_id,)).fetchone()
    if latest is None:
        return {"burn": None, "basis": None, "as_of": None}

    if latest["period_type"] == "FY" or latest["fiscal_period"] == "12M":
        return {"burn": latest["value"], "basis": "last full year",
                "as_of": latest["period_end"]}

    months = _PARTIALS.get(latest["fiscal_period"] or "")
    prior_fy = conn.execute(
        "SELECT value FROM financials WHERE company_id = ?"
        "  AND metric = 'CashFlowOperating' AND period_type = 'FY'"
        "  AND fiscal_year = ? AND value IS NOT NULL LIMIT 1",
        (company_id, (latest["fiscal_year"] or 0) - 1)).fetchone()
    prior_partial = conn.execute(
        "SELECT value FROM financials WHERE company_id = ?"
        "  AND metric = 'CashFlowOperating' AND fiscal_year = ?"
        "  AND fiscal_period = ? AND value IS NOT NULL LIMIT 1",
        (company_id, (latest["fiscal_year"] or 0) - 1, latest["fiscal_period"])).fetchone()

    if prior_fy and prior_partial:
        return {"burn": prior_fy["value"] - prior_partial["value"] + latest["value"],
                "basis": f"trailing twelve months to {latest['period_end']}",
                "as_of": latest["period_end"]}
    if prior_fy:
        # No matching partial a year back, so the full year is the honest answer. It is
        # staler than a trailing figure and is labelled as such rather than patched with
        # an annualised quarter, which would read one heavy quarter as a whole year.
        return {"burn": prior_fy["value"], "basis": "last full year",
                "as_of": latest["period_end"]}
    if months:
        return {"burn": latest["value"] * 12 / months,
                "basis": f"{months} months annualised, no prior year to compare",
                "as_of": latest["period_end"]}
    return {"burn": None, "basis": None, "as_of": latest["period_end"]}


def for_company(db_path=None, ticker: str = "", today=None) -> dict | None:
    """Runway and its inputs for one company, or None when the ticker is unknown."""
    today = today or dt.date.today()
    conn = db.get_connection(db_path)
    try:
        company = conn.execute(
            "SELECT id, ticker, name FROM companies WHERE ticker = ?",
            (ticker.upper(),)).fetchone()
        if company is None:
            return None
        return _row(conn, company, today)
    finally:
        conn.close()


DILUTION_CSV = (pathlib.Path(__file__).resolve().parent.parent / "data"
                / "runway_dilution.csv")


def dilution_table(path=None) -> list[dict]:
    """The measured raise rates by months of cash (data/runway_dilution.csv)."""
    source = pathlib.Path(path) if path else DILUTION_CSV
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    out = []
    for row in csv.DictReader(rows):
        out.append({"from": float(row["months_from"]),
                    "to": float(row["months_to"]) if row["months_to"] else None,
                    "n": int(row["n"]), "p_raise_12m": float(row["p_raise_12m"]),
                    "extra_shares_12m": float(row["extra_shares_12m"])})
    return out


def expected_raise(months, table=None) -> dict | None:
    """What this many months of cash predicted over the next twelve months, measured on
    573 company-quarters: the chance of a raise and the extra shares beyond employee
    stock. None where there is no runway figure."""
    if months is None:
        return None
    for row in table if table is not None else dilution_table():
        if months >= row["from"] and (row["to"] is None or months < row["to"]):
            return {"p_raise_12m": row["p_raise_12m"],
                    "extra_shares_12m": row["extra_shares_12m"], "n": row["n"]}
    return None


def date_window(expected_date) -> tuple[str, str] | None:
    """The first and last day a catalyst's date could mean.

    A quarter of the register's dates are a month, "2026-11", and a string compare
    reads that as sorting before "2026-11-07", so a readout due this month fell out of
    the runway list as if it were past, and "2027-12" compared against a cash-out date
    as if it were the first of December, which made funded_to_readout optimistic by up
    to thirty days. The window puts both right: a month runs from its first day to its
    last, and a day is itself.
    """
    if not expected_date:
        return None
    text = str(expected_date)[:10]
    if len(text) == 7:
        year, month = int(text[:4]), int(text[5:7])
        last = (dt.date(year + (month == 12), (month % 12) + 1, 1)
                - dt.timedelta(days=1))
        return f"{text}-01", last.isoformat()
    return text, text


DAYS_A_MONTH = 365.25 / 12


def cash_out_date(balance_date, months) -> str | None:
    """The day the cash runs out at the trailing burn: the balance sheet's date plus the
    months of cash it held.

    Counted from the balance sheet, never from today. The money is what the company had on
    that day (with anything raised since added), so the spending since then comes out of
    it. Counted from today until 2026-12-30, every company burning cash read about a
    quarter late: Dyne's cash at 30 September ran to 31 December 2028 where it is mid
    October."""
    if not balance_date or months is None:
        return None
    start = dt.date.fromisoformat(str(balance_date)[:10])
    return (start + dt.timedelta(days=int(months * DAYS_A_MONTH))).isoformat()


def _row(conn, company, today) -> dict:
    money = liquidity(conn, company["id"])
    burn = trailing_burn(conn, company["id"])
    months = None
    # Only a company spending cash has a runway. A cash generative one is not months
    # from anything, and dividing by a positive number would print a negative figure
    # that reads like an emergency.
    # Against what the company has now, which is the balance sheet plus anything it has
    # raised since. A runway is a question about today, and a July raise reported in July
    # is money in the bank whatever quarter the last tagged balance sheet belongs to.
    if money["available"] and burn["burn"] is not None and burn["burn"] < 0:
        months = money["available"] / (abs(burn["burn"]) / 12)

    catalysts = []
    cash_out = None
    if months:
        cash_out = cash_out_date(money["as_of"], months)
        catalysts = [dict(r) for r in conn.execute(
            "SELECT title, expected_date, catalyst_type, date_confidence FROM catalysts"
            "  WHERE company_id = ? AND expected_date IS NOT NULL"
            "  ORDER BY expected_date", (company["id"],))]
        # Inside the runway if any day the date could mean falls between today and the
        # cash-out: a month-precision readout due this month is a readout this month.
        catalysts = [c for c in catalysts
                     if (w := date_window(c["expected_date"]))
                     and w[1] >= today.isoformat() and w[0] <= cash_out]

    # The next dated readout whether or not it falls inside the runway. An empty
    # catalyst list is two completely different situations, and printing a bare zero
    # for both hides the more important one: a company with no readout scheduled at all,
    # and a company whose readout is real but lands after its money runs out. The second
    # is the one worth acting on, because it has to finance on no new data.
    ahead = []
    for r in conn.execute(
            "SELECT title, expected_date, catalyst_type, date_confidence FROM catalysts"
            "  WHERE company_id = ? AND expected_date IS NOT NULL ORDER BY expected_date",
            (company["id"],)):
        w = date_window(r["expected_date"])
        if w and w[1] >= today.isoformat():
            ahead.append((w, dict(r)))
    ahead.sort(key=lambda x: x[0][0])
    next_catalyst = None
    funded_to_readout = None
    if ahead:
        window, next_catalyst = ahead[0]
        next_catalyst["window"] = {"from": window[0], "to": window[1]}
        # Funded to the last day the date could mean, not the first: a month-precision
        # readout and a cash-out in the same month is a coin, and the sign test should
        # not call it funded. The confidence travels with the answer, since 561 of the
        # 814 dates on file are the registry's estimate and slip, and a reader should
        # see an estimated sign test for what it is.
        if cash_out:
            funded_to_readout = window[1] <= cash_out

    rd = conn.execute(
        "SELECT value FROM financials WHERE company_id = ?"
        "  AND metric = 'ResearchAndDevelopmentExpense' AND period_type = 'FY'"
        "  ORDER BY period_end DESC LIMIT 1", (company["id"],)).fetchone()
    rd_value = rd["value"] if rd else None

    return {
        "ticker": company["ticker"], "name": company["name"],
        "stage": stage(conn, company["id"]),
        "cash": money["cash"], "cash_as_of": money["as_of"],
        "includes_investments": money["includes_investments"],
        "cash_only": money["cash_only"],
        "short_term": money.get("short_term"), "long_term": money.get("long_term"),
        # The balance sheet, what has been raised since, and the sum the runway is
        # measured against. All three, because a reader has to be able to see which part
        # of the total was tagged and which part was read out of a sentence.
        "raised_since": money.get("raised_since"), "raises": money.get("raises") or [],
        "voucher_since": money.get("voucher_since"),
        "vouchers": money.get("vouchers") or [],
        "available": money.get("available"),
        "burn_annual": burn["burn"], "burn_basis": burn["basis"],
        "runway_months": months,
        # What the money is being spent on. R&D running at most of the burn is a company
        # spending on science; well under it is one spending on everything else.
        "rd_annual": rd_value,
        # Cash burn well below R&D spend means a receipt is paying for the research: an
        # upfront licence payment, a milestone, an equity partner's share. Arrowhead
        # burned 36m against 607m of R&D after a large licensing deal, which prints a
        # runway of 49 years. The number is what the filings say and is left standing;
        # the flag says not to read it as the underlying rate.
        "burn_flattered": (rd_value is not None and burn["burn"] is not None
                           and burn["burn"] < 0
                           and abs(burn["burn"]) < BURN_VS_RD * rd_value),
        "catalysts_in_runway": catalysts,
        "catalyst_count": len(catalysts),
        "cash_out": cash_out,
        "next_catalyst": next_catalyst,
        # True when the next readout lands before the cash does, False when it lands
        # after, None when nothing is scheduled or there is no runway figure.
        "funded_to_readout": funded_to_readout,
        # What companies with this much cash went on to do (data/runway_dilution.csv).
        "expected_raise": expected_raise(months),
    }


def build(db_path=None, today=None, stage_filter: str | None = CLINICAL) -> list:
    """Every company, or every clinical-stage one, ranked by how little runway is left.

    Shortest first, because that is the order the risk sits in.
    """
    today = today or dt.date.today()
    conn = db.get_connection(db_path)
    try:
        rows = []
        for company in conn.execute("SELECT id, ticker, name FROM companies"):
            row = _row(conn, company, today)
            if stage_filter and row["stage"] != stage_filter:
                continue
            rows.append(row)
    finally:
        conn.close()
    # A company with no runway figure sorts last rather than first: absence of data is
    # not urgency, and putting it at the top of a risk-ordered list would read as such.
    return sorted(rows, key=lambda r: (r["runway_months"] is None,
                                       r["runway_months"] or 0))
