"""The other-costs charge, rebuilt on matching years and on what the business earned, not on what it
collected.

Each company's ``other_costs_pct`` is what is left when the cash it made is taken from the margin its
filed cost lines leave. The seeds solved it on free cash flow after tax, and it was wrong in these ways:

- **Tax above the seeded rate** stayed in it, and the guided rate then charged that tax again. Here the
  cash is struck before tax.
- **Older years' cost lines.** The products carry the latest year's cost ratios and the cash was a
  window's. Pfizer's 2023 lines hold $6.2bn of COVID write-offs that its 2025 lines do not, and the gap
  was charged on every product for ever. The window's cash is now set against the window's own lines
  (audit W4-01, applied to Lilly alone until then).
- **Working capital.** The seeds took out receivables, stock and trade payables and left the rest: bills
  and rebates owed flattered Sanofi by EUR 3.2bn, and Pfizer's COVID balances running off weighed on it.
  One rule now holds for every company: the cash is operating cash before every change in assets and
  liabilities the statement shows, plus the year's current tax, since the change in tax owed is one of
  them. A cost counts in the year it is incurred, whenever it is paid.
- **Interest received,** which credited the business with the return on cash the balance sheet already
  counts (Regeneron: $1.9bn over three years), and dividends from a stake since sold (Pfizer's ViiV).
- **Licence purchases.** Sanofi's filed capital spending is plant and intangibles in one line. Buying
  products is capital allocation, neither charged nor credited (data/acquired_launches.csv).
- **Named non-cash and deal items** inside the filed lines: Pfizer's COVID write-offs and its Paxlovid
  revenue reversal, Merck's Daiichi Sankyo charge.
- **A partner's profit share** on named products, which those products carry
  (data/partner_profit_share.csv).
- **Income valued as a line of its own.** Sanofi books Alnylam's royalty on Amvuttra as other operating
  income, so it stood against its costs and lowered the charge on every product. The royalty has its own
  line (data/company_lines/sny.csv), and what it paid in the window comes out here, once.
- **Lease repayments,** which IFRS books under financing and no debt line in the book holds.

Stock pay is taken out of the cash, so it stays a cost, once. The floor is charge_floor.py's.

**The years.** Three years smooth one-off costs and two are nearer to now. The charge is the middle of
the reading over the last three filed years and the one over the last two, for every company alike: 2023
counts for a sixth and 2024 and 2025 for five twelfths each. That is a judgement. It matters for Pfizer,
whose 2023 was a COVID year, and moves no other company's charge by more than 0.4 points against three years.

``measure`` works a company's charge out from its filed lines and ``data/cash_charge_inputs.csv``. The
answers are in ``data/cash_charge.csv``, which the engine reads (cost_structure.charge_for):
``python cash_charge.py`` rewrites that file from the book. A company whose rebuilt charge is the one on
file, at its floor or at nil, has no row. Bristol Myers has none because its seeds leave Pfizer's share of
Eliquis out of cost of sales, so its filed lines do not rebuild its book. Johnson & Johnson has none
because its 2023 cash flow statement still holds Kenvue, whose sales its revenue leaves out.
"""

from __future__ import annotations

import csv
import pathlib

import charge_floor as CF
import interest_addback as IA
import one_off_cash as OC
import replacement_capex as RC

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
INPUTS = DATA_DIR / "cash_charge_inputs.csv"
REGISTER = DATA_DIR / "cash_charge.csv"
COLUMNS = ("ticker", "first", "last", "three_years", "two_years", "floor", "charge", "replaces", "note")
LAST = 2025                       # the last fiscal year every filer has reported whole
SPANS = ((LAST - 2, LAST), (LAST - 1, LAST))
# AbbVie's seeds were struck on 2025 alone, the first year clear of Humira's fall, and stay on it.
OWN_SPANS = {"ABBV": ((LAST, LAST),)}
# Seeds struck on the twelve months to September 2026 rather than on the last filed year, so the
# whole step from the window's margin to the book's is a difference of years (audit W4-01).
SEEDS_LATER_THAN_FILED = {"LLY"}
# Filers whose seeds carry no cost of sales, which sits in the charge (Regeneron).
NO_COST_OF_SALES = {"REGN"}
# Filers that book deal payments inside research, where the book's own research figure holds them too.
# Only a charge named in the inputs (deal_charge) leaves both sides.
DEALS_IN_RESEARCH = {"MRK"}
# A charge the seeds hold beside the company's own: Lilly's lines were left on the one its
# products stopped carrying on 2026-12-23.
ALSO_REPLACES = {"LLY": (0.16865,)}


def inputs(path=None) -> dict:
    """{ticker: {item: {fiscal_year: millions}}} from data/cash_charge_inputs.csv."""
    out: dict = {}
    with (pathlib.Path(path) if path else INPUTS).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.lstrip().startswith("#")):
            out.setdefault(row["ticker"].strip().upper(), {}).setdefault(
                row["item"].strip(), {})[int(row["fiscal_year"])] = float(row["amount"])
    return out


def reading(conn, ticker: str, span: tuple, got: dict) -> dict:
    """The charge as one span of years gives it, before the floor, or ``reason``."""
    first, last = span
    years = range(first, last + 1)
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()["id"]

    def series(metric):
        return {y: r["value"] / 1e6
                for y, r in IA.fy_series(conn, cid, metric, first, last).items()}

    def item(name):
        return {y: v for y, v in (got.get(name) or {}).items() if first <= y <= last}

    filed = IA.fy_series(conn, cid, "Revenues", first, last)
    extra, unit = CF.other_revenues(ticker), CF.extra_unit(ticker)
    revenue = {y: r["value"] / 1e6 + extra.get(y, 0.0) / 1e6 * CF._scale(r["unit"], unit)
               - item("noncash_revenue").get(y, 0.0) for y, r in filed.items()}
    reported = sum(r["value"] for r in filed.values()) / 1e6
    operating = item("operating_cash_continuing") or series("CashFlowOperating")
    plant = {y: abs(v) for y, v in series("CapitalExpenditure").items()}
    stock = item("stock_pay") or {y: abs(v) for y, v in series("ShareBasedCompensation").items()}
    sales_cost = ({y: 0.0 for y in years} if ticker in NO_COST_OF_SALES
                  else series("CostOfRevenue"))
    selling, research = series("SellingGeneralAndAdministrative"), {
        **series("ResearchAndDevelopmentExpense"), **series("ResearchLessExpensedIprd")}
    for name, held in (("revenue", revenue), ("operating cash", operating),
                       ("capital spending", plant), ("stock pay", stock),
                       ("working capital", item("working_capital")),
                       ("current tax", item("current_tax")), ("cost of sales", sales_cost),
                       ("selling and administration", selling), ("research", research)):
        if set(held) != set(years):
            return {"solved": None, "reason": f"{name} missing for a year"}
    out_of_lines = {y: item("cost_line_items").get(y, 0.0) + item("deal_charge").get(y, 0.0)
                    for y in years}
    margins = {y: 1.0 - (sales_cost[y] + selling[y] + research[y] - out_of_lines[y]) / revenue[y]
               for y in years}
    one_off = OC.measure(conn, ticker, window=span)
    deals = 0.0 if ticker in DEALS_IN_RESEARCH else (one_off.get("deals") or 0.0)
    # Plain shares of revenue. A ``cut`` is grossed up for tax, and this cash is before it.
    restated = sum((module.measure(conn, ticker, window=span).get("share") or 0.0) * reported
                   for module in (IA, RC))

    def total(name):
        return sum(item(name).values())
    cash = (sum(operating.values()) - total("working_capital") + total("current_tax")
            - sum(plant.values()) + total("licences_in_capex") - total("interest_received")
            - total("dividends_received") + deals + (one_off.get("settlements") or 0.0)
            + total("deal_charge") + total("partner_profit") - total("lease_repayments")
            - total("own_line_income")
            + restated - sum(stock.values()))
    whole = sum(revenue.values())
    window = sum(margins[y] * revenue[y] for y in years) / whole
    book = CF.measure(conn, ticker)["book"]
    gained = (book if ticker in SEEDS_LATER_THAN_FILED else margins[last]) - window
    return {"solved": book - gained - cash / whole, "book": book, "years": gained,
            "cash": cash / whole, "margins": margins, "reason": None}


def middle(solved: list, floor: float) -> float:
    """The charge from its readings: their middle, stopped at the floor."""
    return max(floor, sum(solved) / len(solved))


def measure(conn, ticker: str, given: dict | None = None) -> dict:
    """The rebuilt charge for one company, or ``reason`` where it cannot be worked out."""
    ticker = ticker.upper()
    got = (inputs() if given is None else given).get(ticker)
    base = CF.measure(conn, ticker)
    if not got or base.get("book") is None:
        return {"ticker": ticker, "charge": None, "reason": "no inputs or no rebuild on file"}
    spans = OWN_SPANS.get(ticker, SPANS)
    found = [reading(conn, ticker, span, got) for span in spans]
    for one in found:
        if one["solved"] is None:
            return {"ticker": ticker, "charge": None, "reason": one["reason"]}
    floor, solved = base.get("floor") or 0.0, [one["solved"] for one in found]
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()["id"]
    return {"ticker": ticker, "first": spans[0][0], "last": spans[0][1], "readings": found,
            "solved": sum(solved) / len(solved), "three_years": solved[0], "two_years": solved[-1],
            "floor": floor, "charge": middle(solved, floor),
            "on_file": CF._modal(conn, cid, "other_costs_pct"), "reason": None}


def rows(conn) -> list[dict]:
    """The register: each company whose charge moves."""
    given, out = inputs(), []
    for ticker in sorted(given):
        m = measure(conn, ticker, given)
        if m["charge"] is None or m["on_file"] is None or abs(m["charge"] - m["on_file"]) < 5e-4:
            continue
        held = (m["on_file"],) + ALSO_REPLACES.get(ticker, ())
        out.append({"ticker": ticker, "first": m["first"], "last": m["last"],
                    "three_years": f"{m['three_years']:.4f}", "two_years": f"{m['two_years']:.4f}",
                    "floor": f"{m['floor']:.4f}", "charge": f"{m['charge']:.4f}",
                    "replaces": ";".join(f"{v:.4f}" for v in held),
                    "note": ("stops at the floor, from " + f"{m['solved']:.4f}"
                             if m["charge"] > m["solved"] else "")})
    return out


def write(conn, path=None) -> int:
    target = pathlib.Path(path) if path else REGISTER
    found = rows(conn)
    head = [line for line in target.read_text(encoding="utf-8").splitlines()
            if line.startswith("#")] if target.exists() else []
    with target.open("w", newline="", encoding="utf-8") as handle:
        handle.write("".join(line + "\n" for line in head))
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(found)
    return len(found)


if __name__ == "__main__":
    import db
    connection = db.get_connection()
    print(write(connection), "rows written to", REGISTER.name)
    connection.close()
