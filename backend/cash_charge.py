"""The other-costs charge, rebuilt on one set of years and on cash that is only the business's.

Each company's ``other_costs_pct`` is what is left when the cash it made is taken from the
margin its filed cost lines leave. Solved as the seeds solved it, it was
wrong in these ways:

- **Tax paid above the seeded rate.** Free cash flow was grossed up at the seeded rate, so tax
  paid beyond it stayed in the charge. Pfizer paid $11.4bn over 2023 to 2025 where the gross-up
  allowed $5.9bn. Taxing the products at the guided rate on top charged that tax twice. Here the
  tax is added back as paid, whatever rate it came to.
- **Older years' cost lines.** The products carry the latest year's cost ratios and the cash is
  a window's. Pfizer's 2023 lines hold $6.2bn of COVID write-offs that its 2025 lines do not, and
  the gap was charged on every product for ever. The window's cash is now set against the
  window's own lines (audit W4-01, applied to Lilly alone until now).
- **Interest received,** which credited the business with the return on cash the balance sheet
  already counts (Regeneron: $1.9bn over the three years).
- **Licence purchases.** Sanofi's filed capital spending is plant and intangibles in one line, so
  its charge held EUR 4.5bn of licence payments no other company's does. Buying products is
  capital allocation, neither charged nor credited (data/acquired_launches.csv).
- **Named non-cash and deal items** inside the filed lines: Pfizer's COVID write-offs and its
  Paxlovid revenue reversal, Merck's Daiichi Sankyo charge.
- **A partner's profit share** on named products, which those products now carry
  (data/partner_profit_share.csv): Sanofi paid Regeneron EUR 12.2bn over the three years.
- **Income valued as a line of its own.** Sanofi books Alnylam's royalty on Amvuttra as other
  operating income, so EUR 763mm of it over the three years stood against its costs and lowered
  the charge on every product. The royalty has its own line (data/company_lines/sny.csv), and
  what it paid in the window comes out here, once.
- **The rest of working capital.** The seeds took out receivables, stock and payables. Where a filer
  prints accrued liabilities apart from payables, the cash they lent the window stayed in: EUR 3.2bn at
  Sanofi, rebates owed and not yet paid among it. Found by an independent valuation of Sanofi.
- **Lease repayments,** which IFRS books under financing and no debt line in the book holds.

Stock pay is taken out of the cash, so it stays a cost, once. The floor is charge_floor.py's.

``measure`` works a company's charge out from its filed lines and ``data/cash_charge_inputs.csv``.
The answers are in ``data/cash_charge.csv``, which the engine reads (cost_structure.charge_for):
``python cash_charge.py`` rewrites that file from the book. A company whose rebuilt charge is the
one on file, at its floor or at nil, has no row. Bristol Myers has none because its seeds leave
Pfizer's share of Eliquis out of cost of sales, so its filed lines do not rebuild its book.
Johnson & Johnson has none because its 2023 cash flow statement still holds Kenvue, whose sales
its revenue leaves out.
"""

from __future__ import annotations

import csv
import pathlib

import charge_floor as CF
import interest_addback as IA
import one_off_cash as OC
import replacement_capex as RC
import working_capital as WC

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
INPUTS = DATA_DIR / "cash_charge_inputs.csv"
REGISTER = DATA_DIR / "cash_charge.csv"
COLUMNS = ("ticker", "first", "last", "book_margin", "years", "cash_margin", "floor", "charge",
           "replaces", "note")
# Seeds struck on the twelve months to September 2026 rather than on the last filed year, so the
# whole step from the window's margin to the book's is a difference of years (audit W4-01).
SEEDS_LATER_THAN_FILED = {"LLY"}
# Filers whose seeds carry no cost of sales, which sits in the charge (Regeneron).
NO_COST_OF_SALES = {"REGN"}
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


def solve(*, book: float, margins: dict, revenue: dict, cash: float, floor: float,
          filed_last: float | None = None) -> dict:
    """The charge from its parts, pure. ``margins`` and ``revenue`` are by year; ``cash`` is the
    pre-tax cash of the business over the window; ``filed_last`` is the margin the book's own
    ratios stand beside (the last filed year's), or None where they are later than any filed
    year. ``years`` is how much of the book's margin is a gain on the window."""
    total = sum(revenue.values())
    window = sum(margins[y] * revenue[y] for y in margins) / total
    years = (book if filed_last is None else filed_last) - window
    solved = book - years - cash / total
    return {"book": book, "years": years, "cash": cash / total, "solved": solved, "floor": floor,
            "charge": max(floor, solved)}


def measure(conn, ticker: str, given: dict | None = None) -> dict:
    """The rebuilt charge for one company, or ``reason`` where it cannot be worked out."""
    ticker = ticker.upper()
    got = (inputs() if given is None else given).get(ticker)
    window = IA.WINDOWS.get(ticker)
    base = CF.measure(conn, ticker)
    if not got or not window or base.get("book") is None:
        return {"ticker": ticker, "charge": None, "reason": "no inputs or no rebuild on file"}
    first, last = window
    years = range(first, last + 1)
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()["id"]

    def series(metric):
        return {y: r["value"] / 1e6
                for y, r in IA.fy_series(conn, cid, metric, first, last).items()}

    def item(name):
        return got.get(name) or {}

    filed = IA.fy_series(conn, cid, "Revenues", first, last)
    extra, unit = CF.other_revenues(ticker), CF.extra_unit(ticker)
    revenue = {y: r["value"] / 1e6 + extra.get(y, 0.0) / 1e6 * CF._scale(r["unit"], unit)
               - item("noncash_revenue").get(y, 0.0) for y, r in filed.items()}
    reported = sum(r["value"] for r in filed.values()) / 1e6
    operating = item("operating_cash_continuing") or series("CashFlowOperating")
    plant = {y: abs(v) for y, v in series("CapitalExpenditure").items()}
    stock = item("stock_pay") or {y: abs(v) for y, v in series("ShareBasedCompensation").items()}
    tax = item("tax_paid")
    for name, held in (("revenue", revenue), ("operating cash", operating),
                       ("capital spending", plant), ("tax paid", tax)):
        if set(held) != set(years):
            return {"ticker": ticker, "charge": None, "reason": f"{name} missing for a year"}
    selling, research = series("SellingGeneralAndAdministrative"), {
        **series("ResearchAndDevelopmentExpense"), **series("ResearchLessExpensedIprd")}
    sales_cost = ({y: 0.0 for y in years} if ticker in NO_COST_OF_SALES
                  else series("CostOfRevenue"))
    if any(set(held) != set(years) for held in (selling, research, sales_cost)):
        return {"ticker": ticker, "charge": None, "reason": "a cost line missing for a year"}
    margins = {y: 1.0 - (sales_cost[y] + selling[y] + research[y]
                         - item("cost_line_items").get(y, 0.0)) / revenue[y] for y in years}
    one_off = OC.measure(conn, ticker)
    # Each as a plain share of revenue. Their ``cut`` is grossed up for tax, for a charge solved on
    # cash after tax; this cash is already before it.
    restated = sum((module.measure(conn, ticker).get("share") or 0.0) * reported
                   for module in (IA, RC, WC))
    cash = (sum(operating.values()) - sum(plant.values()) + sum(item("licences_in_capex").values())
            + sum(tax.values()) - sum(item("interest_received").values())
            + sum(item("partner_profit").values())
            - sum(item("other_current_items").values())
            - sum(item("lease_repayments").values())
            - sum(item("own_line_income").values())
            + (one_off.get("deals") or 0.0) + (one_off.get("settlements") or 0.0)
            + restated - sum(stock.values()))
    out = solve(book=base["book"], margins=margins, revenue=revenue, cash=cash,
                floor=base.get("floor") or 0.0,
                filed_last=None if ticker in SEEDS_LATER_THAN_FILED else margins[last])
    return {**out, "ticker": ticker, "first": first, "last": last, "margins": margins,
            "tax_paid": sum(tax.values()), "on_file": CF._modal(conn, cid, "other_costs_pct"),
            "reason": None}


def rows(conn) -> list[dict]:
    """The register: each company whose charge moves."""
    given, out = inputs(), []
    for ticker in sorted(given):
        m = measure(conn, ticker, given)
        if m["charge"] is None or m["on_file"] is None or abs(m["charge"] - m["on_file"]) < 5e-4:
            continue
        held = (m["on_file"],) + ALSO_REPLACES.get(ticker, ())
        out.append({"ticker": ticker, "first": m["first"], "last": m["last"],
                    "book_margin": f"{m['book']:.4f}", "years": f"{m['years']:.4f}",
                    "cash_margin": f"{m['cash']:.4f}", "floor": f"{m['floor']:.4f}",
                    "charge": f"{m['charge']:.4f}",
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
