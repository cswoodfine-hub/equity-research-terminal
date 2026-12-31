"""Cash generation and leverage, derived from figures already filed.

Nothing here is a new source. Operating cash flow and capital expenditure are both
stored and were never subtracted, which left the app showing what a company earned but
never what it kept. These are the first figures an analyst reaches for, and the two that
decide who can afford the next acquisition.

Every ratio is null when any of its inputs is missing, and the inputs travel with the
result so a blank is explained by the line that was absent rather than looking like a
zero. Debt and cash are balance sheet instants, so they are taken at the latest date
available; cash flow and earnings are the latest full year, since a quarter of cash flow
against a year of debt would compare two different things.
"""

from __future__ import annotations

import csv
import pathlib

import db
import fx

# Net debt is debt less the cash that could repay it. Short-term investments are counted
# when the filer reports them, since they are cash in all but name at this horizon, and so
# are marketable debt securities held beyond a year, which the filer counts in its own
# liquidity: Vertex's $5.8bn of them was left out of a balance sheet it describes as $13.6bn
# of cash and marketable securities. Long-term investments at large are not, since they
# carry equity stakes. The result records which lines were included.
_CASH_LINES = ("CashAndEquivalents", "ShortTermInvestments", "MarketableSecuritiesNoncurrent")

# A filer that has no borrowings tags no debt line, which reads the same as a filer whose
# debt line is missing. Where the filer states in a filing that nothing is drawn, a curated
# row says so, dated to the balance sheet it describes, and debt is taken as nil on that
# date only. Leases are not debt here, as they are not in any filer's debt line.
NO_BORROWINGS = pathlib.Path(__file__).resolve().parent.parent / "data" / "no_borrowings.csv"


def stated_no_borrowings(ticker: str, balance_date: str | None, path=None) -> dict | None:
    """The curated statement that a filer had nothing drawn on ``balance_date``, or None."""
    source = pathlib.Path(path) if path else NO_BORROWINGS
    if not balance_date or not source.exists():
        return None
    with source.open(newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.lstrip().startswith("#"))
        for row in rows:
            if ((row.get("ticker") or "").strip().upper() == ticker.upper()
                    and (row.get("as_of") or "").strip() == balance_date):
                return row
    return None


# Some filers tag their marketable debt securities held beyond a year as long-term
# investments, the tag that can also carry equity stakes, so the valuation left Krystal's,
# Vaxcyte's and Sarepta's bonds out of cash every quarter a curated row did not stand in
# for them. Where a filing says what the line holds and it is debt securities only, a row
# here lets the valuation read it as the long-term marketable securities line, from the
# balance sheet the row was read on onwards. A filer that also tags the long-term
# marketable securities line is read from that line and this does nothing.
LONG_TERM_AS_CASH = (pathlib.Path(__file__).resolve().parent.parent / "data"
                     / "long_term_investments_as_cash.csv")


def long_term_as_cash(ticker: str, balance_date: str | None, path=None) -> dict | None:
    """The curated statement that a filer's long-term investments are debt securities,
    read on or before ``balance_date``, or None."""
    source = pathlib.Path(path) if path else LONG_TERM_AS_CASH
    if not balance_date or not source.exists():
        return None
    with source.open(newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.lstrip().startswith("#"))
        found = [row for row in rows
                 if (row.get("ticker") or "").strip().upper() == ticker.upper()
                 and (row.get("as_of") or "").strip()
                 and row["as_of"].strip() <= balance_date]
    return max(found, key=lambda row: row["as_of"]) if found else None


def _fy(conn, cid, metric):
    """The latest full fiscal year of a flow line, or None."""
    return conn.execute(
        """
        SELECT value, unit, fiscal_year FROM financials
         WHERE company_id = ? AND metric = ? AND period_type = 'FY'
         ORDER BY fiscal_year DESC LIMIT 1
        """, (cid, metric)).fetchone()


def _instant(conn, cid, metric):
    """The latest balance sheet value of a stock line, or None."""
    return conn.execute(
        """
        SELECT value, unit, period_end FROM financials
         WHERE company_id = ? AND metric = ? AND period_type = 'instant'
         ORDER BY period_end DESC LIMIT 1
        """, (cid, metric)).fetchone()


def _instant_at(conn, cid, metric, period_end, within_days=0):
    """A stock line on one balance sheet date, or the latest within ``within_days``
    before it. One date for every line, because a balance sheet is a single day:
    adding this quarter's cash to a two-year-old investments line, or netting it
    against a debt figure from 2011, is not a balance sheet."""
    row = conn.execute(
        """SELECT value, unit, period_end FROM financials
            WHERE company_id = ? AND metric = ? AND period_type = 'instant'
              AND period_end = ?""", (cid, metric, period_end)).fetchone()
    if row or not within_days:
        return row
    return conn.execute(
        """SELECT value, unit, period_end FROM financials
            WHERE company_id = ? AND metric = ? AND period_type = 'instant'
              AND period_end < ? AND period_end >= date(?, ?)
            ORDER BY period_end DESC LIMIT 1""",
        (cid, metric, period_end, period_end, f"-{int(within_days)} days")).fetchone()


# How far back a debt line may sit from the cash it is netted against. A year covers
# an annual filer whose latest quarter tags cash and not borrowings.
DEBT_WITHIN_DAYS = 400

# Past a quarter the line is still netted, and said to be old (audit BS-1, 2026-12-27):
# borrowings move inside a quarter, and nothing in a debt line says it has not. Ionis
# repaid $432.5mm of notes in April 2026, and its 2025-12-31 line, the newest its tags
# gave, stood against its 2026-09-30 cash. A quarter and a few days, so a filer one
# report behind is not named, and a 52-week filer's quarter is not either.
DEBT_STALE_DAYS = 100


def _days_between(earlier: str | None, later: str | None) -> int:
    """Whole days from one ISO date to another, nought where either does not parse."""
    import datetime as dt
    try:
        return (dt.date.fromisoformat(str(later)[:10])
                - dt.date.fromisoformat(str(earlier)[:10])).days
    except (TypeError, ValueError):
        return 0


# The other lines a balance sheet shows outside current assets that the book reads. What is
# left of total assets after current assets and these is the most a non-current securities
# line can be.
_NONCURRENT_LINES = ("PropertyPlantAndEquipmentNet", "Goodwill", "IntangibleAssets")


def _fits_outside_current_assets(conn, cid, balance_date: str, value: float) -> bool:
    """Whether a long-term securities figure can be a line of its own on the balance sheet.

    The long-term marketable securities line is read from tags, and a filer may tag the
    securities it holds beyond a year in a note while its balance sheet shows every
    security as a current asset. Ionis does: its notes tag $560.9mm of available-for-sale
    debt securities as non-current at 2026-09-30, and its balance sheet has no such line:
    total assets $2,912.6mm less current assets $2,361.5mm leaves $551.1mm, of which
    $162.1mm is plant. The $560.9mm is inside the $1,587.6mm of short-term investments,
    and adding it counted it twice (audit BS-4, 2026-12-27).

    So a figure larger than everything the filer holds outside current assets, less its
    plant, goodwill and intangibles, is not a line beside the current ones. A test of what
    cannot be, not of what is: it never refuses a line the balance sheet does carry, and
    where the totals are not on file it refuses nothing.
    """
    assets = _instant_at(conn, cid, "Assets", balance_date)
    current = _instant_at(conn, cid, "TotalCurrentAssets", balance_date)
    if assets is None or current is None:
        return True
    room = assets["value"] - current["value"]
    for metric in _NONCURRENT_LINES:
        row = _instant_at(conn, cid, metric, balance_date)
        room -= (row["value"] or 0.0) if row else 0.0
    return value <= room * 1.0005


def _ratio(numerator, denominator):
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def build_cashflow(db_path=None, ticker: str = "") -> dict | None:
    """Cash generation and leverage for one company. None when the ticker is unknown."""
    conn = db.get_connection(db_path)
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker.upper(),)).fetchone()
        if company is None:
            return None
        cid = company["id"]
        inside_current = 0.0

        revenue = _fy(conn, cid, "Revenues")
        net_income = _fy(conn, cid, "NetIncomeLoss")
        cfo = _fy(conn, cid, "CashFlowOperating")
        capex = _fy(conn, cid, "CapitalExpenditure")
        operating = _fy(conn, cid, "OperatingIncomeLoss")
        dna = _fy(conn, cid, "DepreciationAndAmortisation")
        depreciation = _fy(conn, cid, "Depreciation")
        amortisation = _fy(conn, cid, "AmortisationOfIntangibles")
        acquisitions = _fy(conn, cid, "AcquisitionsNet")
        iprd = _fy(conn, cid, "AcquiredIprd")
        intangibles = _fy(conn, cid, "AcquiredIntangibles")
        cost_of_revenue = _fy(conn, cid, "CostOfRevenue")
        rd = _fy(conn, cid, "ResearchAndDevelopmentExpense")
        sga = _fy(conn, cid, "SellingGeneralAndAdministrative")
        # The balance sheet is dated by its cash line, and every other stock line is
        # read on that date. Incyte's latest debt row was a 2018 mis-tag of 19bn and
        # Vertex's was 105mm from 2011; both were netted against this year's cash.
        anchor = _instant(conn, cid, "CashAndEquivalents")
        balance_date = anchor["period_end"] if anchor else None
        if balance_date:
            debt = _instant_at(conn, cid, "TotalDebt", balance_date, DEBT_WITHIN_DAYS)
            cash_rows = {name: _instant_at(conn, cid, name, balance_date)
                         for name in _CASH_LINES}
            if (cash_rows.get("MarketableSecuritiesNoncurrent") is None
                    and long_term_as_cash(ticker, balance_date)):
                cash_rows["LongTermInvestments"] = _instant_at(
                    conn, cid, "LongTermInvestments", balance_date)
            held_long = cash_rows.get("MarketableSecuritiesNoncurrent")
            if (held_long is not None and held_long["value"]
                    and not _fits_outside_current_assets(conn, cid, balance_date,
                                                         held_long["value"])):
                inside_current = held_long["value"]
                cash_rows["MarketableSecuritiesNoncurrent"] = None
        else:
            debt, cash_rows = None, {name: None for name in _CASH_LINES}
        rates = fx.latest_usd_rates(db_path)
    finally:
        conn.close()

    currency = (revenue or cfo or {}) and (revenue["unit"] if revenue else cfo["unit"])

    def val(row):
        return row["value"] if row else None

    # Capital expenditure is filed as a positive outflow by some and a negative by
    # others, so its sign is taken from the magnitude rather than trusted.
    capex_value = abs(val(capex)) if val(capex) is not None else None
    cfo_value = val(cfo)
    fcf = (cfo_value - capex_value
           if cfo_value is not None and capex_value is not None else None)

    cash_value = None
    cash_lines_used = []
    for name, row in cash_rows.items():
        if val(row) is not None:
            cash_value = (cash_value or 0) + val(row)
            cash_lines_used.append(name)
    # No debt line on or near the balance sheet date leaves net debt empty rather
    # than guessed, which is the rule every ratio here follows; the basis names the
    # missing line so the blank can be read.
    debt_value, debt_as_of = val(debt), (debt["period_end"] if debt else None)
    debt_age = _days_between(debt_as_of, balance_date) if debt_value is not None else 0
    debt_basis = ((f"filed, at {debt_as_of}: {debt_age} days before the balance sheet"
                   if debt_age > DEBT_STALE_DAYS else "filed")
                  if debt_value is not None
                  else "no debt line filed within a year of the balance sheet"
                  if cash_value is not None else None)
    stated = (stated_no_borrowings(ticker, balance_date)
              if debt_value is None and cash_value is not None else None)
    if stated:
        debt_value, debt_as_of, debt_age = 0.0, balance_date, 0
        debt_basis = (f"no borrowings, as the filer states for {balance_date} "
                      f"({stated.get('accession')})")
    net_debt = (debt_value - cash_value
                if debt_value is not None and cash_value is not None else None)

    # Operating income is not tagged by every filer: Lilly reports its way down to income
    # before tax without it, which left the leverage multiple blank while every line it
    # is made of was on file. Where it is missing, it is the subtraction the income
    # statement already shows, and marked as arithmetic rather than a filed figure. It
    # is not attempted unless all three deductions are present, so a partial statement
    # cannot produce an operating income that quietly omits a cost.
    operating_value, operating_basis = val(operating), "reported"
    if operating_value is None:
        parts = [val(revenue), val(cost_of_revenue), val(rd), val(sga)]
        if all(p is not None for p in parts):
            operating_value = parts[0] - abs(parts[1]) - abs(parts[2]) - abs(parts[3])
            operating_basis = "derived from revenue less cost of sales, R&D and SG&A"
        else:
            operating_basis = None

    # Depreciation and amortisation, combined where the filer tags one figure and summed
    # from the pair where it does not. Never depreciation alone: AbbVie's is 0.8bn
    # against 7.4bn of amortisation, so the pair is not optional.
    dna_value, dna_basis = val(dna), "reported"
    if dna_value is None:
        if val(depreciation) is not None and val(amortisation) is not None:
            dna_value = abs(val(depreciation)) + abs(val(amortisation))
            dna_basis = "depreciation and amortisation summed"
        else:
            dna_basis = None

    ebitda = (operating_value + abs(dna_value)
              if operating_value is not None and dna_value is not None else None)

    # What the company spent buying growth, however the deal was structured: whole
    # businesses, in-process programmes and intangible assets, summed. Reporting only
    # business combinations understated Lilly tenfold, since it buys assets not companies.
    def _abs(value):
        return abs(value) if value is not None else None

    parts = [_abs(val(acquisitions)), _abs(val(iprd)), _abs(val(intangibles))]
    acquisitions_total = sum(p for p in parts if p is not None) if any(
        p is not None for p in parts) else None
    asset_parts = [_abs(val(iprd)), _abs(val(intangibles))]
    assets_bought = sum(p for p in asset_parts if p is not None) if any(
        p is not None for p in asset_parts) else None

    def usd(value):
        if value is None or not currency:
            return None
        return value if currency == "USD" else fx.to_usd(value, currency, rates)

    return {
        "ticker": ticker.upper(),
        "fiscal_year": revenue["fiscal_year"] if revenue else None,
        "currency": currency,
        # The absolutes, filed and in dollars, so one company reads against another.
        "fcf": fcf,
        "fcf_usd": usd(fcf),
        "net_debt": net_debt,
        "net_debt_usd": usd(net_debt),
        "ebitda": ebitda,
        "ebitda_usd": usd(ebitda),
        # The ratios, which are currency-internal and need no conversion.
        "fcf_margin": _ratio(fcf, val(revenue)),
        # Cash conversion above one means profit is arriving as cash; below it, earnings
        # are running ahead of the money. Undefined on a loss, where the ratio inverts.
        "cash_conversion": (_ratio(fcf, val(net_income))
                            if (val(net_income) or 0) > 0 else None),
        "net_debt_ebitda": _ratio(net_debt, ebitda),
        # What each figure was built from, so a blank names its missing line.
        "inputs": {
            "revenue": val(revenue), "net_income": val(net_income),
            "cash_flow_operating": cfo_value, "capital_expenditure": capex_value,
            "operating_income": operating_value,
            "operating_income_basis": operating_basis,
            "depreciation_amortisation": dna_value,
            "depreciation_amortisation_basis": dna_basis,
            "acquisitions": acquisitions_total,
            "acquisitions_businesses": _abs(val(acquisitions)),
            "acquisitions_assets": assets_bought,
            "total_debt": debt_value, "cash": cash_value,
            "cash_lines": cash_lines_used,
            # Long-term securities tagged in a note and held inside a current line of
            # the balance sheet, so left out of cash here rather than counted twice
            # (_fits_outside_current_assets). Nought where there are none.
            "long_term_securities_in_current_assets": inside_current,
            "balance_sheet_as_of": balance_date,
            "debt_as_of": debt_as_of,
            "debt_basis": debt_basis,
            # Days the debt line is older than the balance sheet: nought where it is the
            # balance sheet's own or there is none. Never null, so a page that lists the
            # missing inputs does not list it.
            "debt_age_days": debt_age,
        },
    }
