"""What the Financials tab draws that no other read gives: each product's sales by period, the
year so far against guidance, the filing behind each period, and where the company stands in
its group.

Every figure is a stored one or a ratio of two stored ones. Nothing here is written, and
nothing here is read by a valuation.
"""

from __future__ import annotations

import datetime as dt

import cashflow
import consensus
import db
import engines
import financials_view
import runway

# The reports that carry a period's statements, and how long after its end each is filed.
REPORTS = {"10-Q": 60, "10-K": 110, "10-K/A": 110, "20-F": 150}
RUN_YEARS = 5
COMMERCIAL = ("growth", "gm", "rd", "sga", "nm", "fcf", "lev")
CLINICAL = ("run", "burn", "cash", "rd_usd", "ga")


def _day(iso: str) -> dt.date:
    return dt.date.fromisoformat(str(iso)[:10])


def _year_before(iso: str) -> str:
    return f"{int(iso[:4]) - 1}{iso[4:]}"


def _quarter(iso: str) -> str:
    """"Q3 26". Product quarters are stored under a calendar quarter's last day."""
    return f"Q{(int(iso[5:7]) - 1) // 3 + 1} {iso[2:4]}"


def products(conn, company_id: int) -> dict:
    """Each product's newest quarter and newest full year, the same period a year before
    where it is on file, and the run between. ``{"Q": ..., "A": ...}``, either missing where
    the company has none."""
    rows = [dict(r) for r in conn.execute(
        """
        SELECT a.id, COALESCE(a.brand_name, a.generic_name) AS name, r.fiscal_year, r.period,
               r.period_end, r.value, r.unit, r.source, r.note
          FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
         WHERE a.owner_company_id = ? AND r.value IS NOT NULL
        """, (company_id,))]

    def pack(chosen: list, at: str, columns: list, before, label) -> dict:
        held: dict = {}
        for row in chosen:
            held.setdefault(row["id"], {})[row[at]] = row
        newest, out = columns[-1], []
        for by in held.values():
            now = by.get(newest)
            if now is None:
                continue
            was = by.get(before)
            # Two currencies are never compared.
            was = was if was and was["unit"] == now["unit"] else None
            out.append({"name": now["name"], "value": now["value"], "unit": now["unit"],
                        "was": was["value"] if was else None,
                        "run": [(by.get(c) or {}).get("value") for c in columns],
                        "source": now["source"], "note": (now["note"] or "")[:180]})
        out.sort(key=lambda r: -r["value"])
        return {"label": label(newest), "prev": label(before), "columns": [label(c) for c in columns],
                "rows": out}

    made: dict = {}
    quarters = [r for r in rows if str(r["period"]).startswith("Q") and r["period_end"]]
    if quarters:
        ends = sorted({r["period_end"] for r in quarters})
        before = _year_before(ends[-1])
        made["Q"] = {**pack(quarters, "period_end", [e for e in ends if e >= before], before,
                            _quarter), "end": ends[-1]}
    years = [r for r in rows if r["period"] == "FY" and r["fiscal_year"]]
    if years:
        held = sorted({int(r["fiscal_year"]) for r in years})
        columns = list(range(max(held[0], held[-1] - RUN_YEARS + 1), held[-1] + 1))
        made["A"] = {**pack(years, "fiscal_year", columns, held[-1] - 1,
                            lambda y: f"FY{int(y) % 100:02d}"), "end": None}
    return made


def year_so_far(conn, company_id: int) -> dict | None:
    """Revenue for the year to date as filed, the same months a year before, and the last full
    year. ``None`` with no full year on file; ``now`` is missing where nothing later is."""
    held = [dict(r) for r in conn.execute(
        """
        SELECT period_end AS end, period_type AS kind, fiscal_period AS months,
               fiscal_year AS year, value, unit
          FROM financials
         WHERE company_id = ? AND metric = 'Revenues' AND value IS NOT NULL
        """, (company_id,))]
    full = sorted((r for r in held if r["kind"] == "FY"), key=lambda r: r["end"])
    if not full:
        return None
    last = full[-1]
    later = [r for r in held if r["end"] > last["end"]
             and (r["kind"] == "YTD" or (r["kind"] == "Q" and r["months"] == "3M"))]
    if not later:
        return {"full": last}
    end = max(r["end"] for r in later)
    at_end = [r for r in later if r["end"] == end]
    now = next((r for r in at_end if r["kind"] == "YTD"), at_end[0])
    # A quarter standing alone is a year to date only in the first quarter.
    if now["kind"] == "Q" and (_day(end) - _day(last["end"])).days > 100:
        return {"full": last}
    ago = next((r for r in held if r["months"] == now["months"] and r["kind"] == now["kind"]
                and abs((_day(end) - _day(r["end"])).days - 365) <= 8), None)
    quarters = {r["end"]: r["value"] for r in held
                if r["kind"] == "Q" and last["end"] < r["end"] <= end}
    return {"full": last, "now": now, "ago": ago,
            "quarters": [quarters[e] for e in sorted(quarters)]}


def reports(conn, company_id: int, ends: set) -> dict:
    """The filing each period came from: the first 10-Q, 10-K or 20-F after its last day."""
    filed = [dict(r) for r in conn.execute(
        f"""
        SELECT form_type AS form, filed_date AS filed, url FROM filings
         WHERE company_id = ? AND form_type IN ({",".join("?" * len(REPORTS))})
           AND url IS NOT NULL AND filed_date IS NOT NULL
         ORDER BY filed_date
        """, (company_id, *REPORTS))]
    out = {}
    for end in ends:
        for row in filed:
            if 0 < (_day(row["filed"]) - _day(end)).days <= REPORTS[row["form"]]:
                out[end] = row
                break
    return out


def guided(conn, company_id: int) -> list:
    """Every reading of the company's own guidance on file, oldest first."""
    return [dict(r) for r in conn.execute(
        """
        SELECT metric, period, value, low, high, as_of FROM consensus_estimates
         WHERE company_id = ? AND source = 'guidance' ORDER BY as_of
        """, (company_id,))]


def expected_eps(conn, company_id: int) -> list:
    """Analysts' EPS for each full year, newest reading, from the source the Forecast tab's
    street column takes. Read here rather than from ``/street``, which works the company's
    whole forecast out to answer."""
    held: dict = {}
    for row in consensus.latest(conn, company_id):
        if row["metric"] == "EPS" and row["value"] is not None:
            held.setdefault(row["period"], {})[row["source"] or "manual"] = row
    out = []
    for period in sorted(held):
        row = next((held[period][s] for s in ("fmp", "nasdaq", "manual") if s in held[period]), None)
        if row:
            out.append({"period": period, "value": row["value"], "as_of": row["as_of"],
                        "note": row["note"]})
    return out


def _full_year(ticker: str, db_path=None) -> tuple:
    """The last full year's lines and the revenue of the year before."""
    built = financials_view.build_statements(db_path, ticker, basis=financials_view.ANNUAL,
                                             limit=2) or {}
    if built.get("basis") != financials_view.ANNUAL:
        return {}, None
    block = (built.get("statements") or {}).get("income") or {}
    lines = {ln["key"]: [c["value"] for c in ln["cells"]] for ln in block.get("lines") or []}
    at = lambda key, i=0: (lines.get(key) or [])[i] if len(lines.get(key) or []) > i else None
    now = {name: at(key) for name, key in (
        ("revenue", "Revenues"), ("cogs", "CostOfRevenue"), ("net", "NetIncomeLoss"),
        ("rd", "ResearchAndDevelopmentExpense"), ("sga", "SellingGeneralAndAdministrative"))}
    now["currency"] = built.get("currency")
    ends = [p.get("period_end") for p in block.get("periods") or []]
    apart = (_day(ends[0]) - _day(ends[1])).days if len(ends) > 1 else 0
    return now, at("Revenues", 1) if 350 <= apart <= 380 else None


def measures(ticker: str, clinical: bool, db_path=None) -> dict:
    """What a company is set beside its group on. A measure with an input missing is left out."""
    year, before = _full_year(ticker, db_path)
    revenue = year.get("revenue")
    out: dict = {}
    if clinical:
        run = runway.for_company(db_path, ticker) or {}
        burn, rd, sga = run.get("burn_annual"), year.get("rd"), year.get("sga")
        # The amounts are set side by side, so only a dollar filer's are.
        dollars = (lambda v: v) if year.get("currency") in (None, "USD") else (lambda v: None)
        out = {"run": run.get("runway_months"),
               "burn": dollars(-burn if burn is not None and burn < 0 else None),
               "cash": dollars(run.get("available")), "rd_usd": dollars(run.get("rd_annual")),
               "ga": sga / (sga + rd) if sga and rd else None}
    elif revenue and revenue > 0:
        cash = cashflow.build_cashflow(db_path, ticker) or {}
        share = lambda v: v / revenue if v is not None else None
        cogs = year.get("cogs")
        out = {"growth": revenue / before - 1 if before and before > 0 else None,
               "gm": 1 - cogs / revenue if cogs is not None else None,
               "rd": share(year.get("rd")), "sga": share(year.get("sga")),
               "nm": share(year.get("net")), "fcf": cash.get("fcf_margin"),
               "lev": (cash.get("net_debt_ebitda") if (cash.get("ebitda") or 0) > 0 else None)}
    return {k: round(v, 5) for k, v in out.items() if v is not None}


def group(conn, company: dict, db_path=None) -> dict:
    """The company's measures beside every company on its engine at its stage, highest first."""
    home = engines.home(db_path)
    mine = home.get(company["ticker"])
    clinical = runway.stage(conn, company["id"]) == runway.CLINICAL
    members = [r["ticker"] for r in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker")
               if home.get(r["ticker"]) == mine
               and (runway.stage(conn, r["id"]) == runway.CLINICAL) == clinical]
    held = {t: measures(t, clinical, db_path) for t in members}
    return {"engine": mine, "clinical": clinical, "count": len(members), "measures": {
        k: sorted(([t, m[k]] for t, m in held.items() if k in m), key=lambda x: -x[1])
        for k in (CLINICAL if clinical else COMMERCIAL)}}


def build(db_path=None, ticker: str = "") -> dict | None:
    conn = db.get_connection(db_path)
    try:
        row = conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
        if row is None:
            return None
        company = dict(row)
        ends = {r["period_end"] for r in conn.execute(
            "SELECT DISTINCT period_end FROM financials WHERE company_id = ? AND period_end IS NOT NULL",
            (company["id"],))}
        return {"ticker": company["ticker"], "name": company["name"],
                "products": products(conn, company["id"]),
                "year": year_so_far(conn, company["id"]),
                "reports": reports(conn, company["id"], ends),
                "guidance": guided(conn, company["id"]),
                "expected_eps": expected_eps(conn, company["id"]),
                "group": group(conn, company, db_path)}
    finally:
        conn.close()
