"""The other-costs charge on matching years and on the business's own cash (cash_charge.py), the
register the engine reads, and a partner's share of one product's profit."""
import csv
import pathlib

import pytest

import cash_charge
import cost_structure as CS

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"


def _rows(name):
    with (DATA / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def test_a_window_like_the_book_leaves_only_what_cash_does_not_explain():
    got = cash_charge.solve(book=0.30, margins={2024: 0.30, 2025: 0.30},
                            revenue={2024: 100.0, 2025: 100.0}, cash=50.0, floor=0.0,
                            filed_last=0.30)
    assert got["years"] == pytest.approx(0.0)
    assert got["charge"] == pytest.approx(0.05)


def test_a_margin_gained_since_the_window_is_not_a_cost():
    """The products carry 2025's lines. Cash earned on 2024's worse ones does not make the
    difference a charge."""
    got = cash_charge.solve(book=0.40, margins={2024: 0.20, 2025: 0.40},
                            revenue={2024: 100.0, 2025: 100.0}, cash=60.0, floor=0.0,
                            filed_last=0.40)
    assert got["years"] == pytest.approx(0.10)
    assert got["charge"] == pytest.approx(0.0)


def test_a_margin_lost_since_the_window_does_not_hide_a_cost():
    got = cash_charge.solve(book=0.20, margins={2024: 0.40, 2025: 0.20},
                            revenue={2024: 100.0, 2025: 100.0}, cash=50.0, floor=0.0,
                            filed_last=0.20)
    assert got["years"] == pytest.approx(-0.10)
    assert got["charge"] == pytest.approx(0.05)


def test_the_charge_stops_at_the_floor():
    got = cash_charge.solve(book=0.30, margins={2025: 0.30}, revenue={2025: 100.0}, cash=45.0,
                            floor=-0.05, filed_last=0.30)
    assert (got["solved"], got["charge"]) == (pytest.approx(-0.15), -0.05)


def test_every_row_adds_up():
    rows = _rows("cash_charge.csv")
    assert rows
    for row in rows:
        solved = (float(row["book_margin"]) - float(row["years"]) - float(row["cash_margin"]))
        assert float(row["charge"]) == pytest.approx(max(float(row["floor"]), solved), abs=2e-4), \
            row["ticker"]


def test_every_row_has_its_tax_and_its_filing():
    rows = _rows("cash_charge_inputs.csv")
    assert all(row["accession"] and row["unit"] and row["note"] for row in rows)
    taxed = {}
    for row in rows:
        if row["item"] == "tax_paid":
            taxed.setdefault(row["ticker"], set()).add(int(row["fiscal_year"]))
    for row in _rows("cash_charge.csv"):
        assert taxed[row["ticker"]] == set(range(int(row["first"]), int(row["last"]) + 1))


def test_the_rebuilt_charge_replaces_only_the_seed_it_was_worked_out_against():
    row = CS.cash_charges()["PFE"]
    charge, why = CS.charge_for("PFE", row["replaces"][0])
    assert charge == row["charge"] and why
    assert CS.charge_for("PFE", 0.05) == (0.05, None)
    assert CS.charge_for("PFE", None) == (None, None)
    assert CS.charge_for("KRYS", 0.05) == (0.05, None)


def test_a_partner_share_moves_cost_and_adds_none():
    """BioNTech's share leaves every Pfizer product's cost of sales and lands on Comirnaty."""
    [row] = CS.partner_profits()["PFE"]
    revenue, sales = float(row["company_revenue"]), float(row["product_sales"])
    left = (0.2567 - CS.own_cost_of_sales("PFE", 0.2567)) * revenue
    assert left == pytest.approx(row["royalty"] * sales)
    assert row["royalty"] < 0.5          # an equal share of gross profit is under half of sales
    assert CS.own_cost_of_sales("MRK", 0.25) == 0.25
    assert CS.own_cost_of_sales("PFE", None) is None


def test_a_share_booked_elsewhere_leaves_cost_of_sales_alone():
    """Sanofi books Regeneron's share in other operating expenses, so it comes out of the
    other-costs charge, and the inputs of that charge carry it for every year."""
    regeneron, astrazeneca = CS.partner_profits()["SNY"]
    assert CS.own_cost_of_sales("SNY", 0.2793) == 0.2793
    assert regeneron["products"] == ["dupixent", "kevzara"] and 0.25 < regeneron["royalty"] < 0.5
    assert astrazeneca["products"] == ["beyfortus"] and 0.1 < astrazeneca["royalty"] < 0.25
    out = cash_charge.inputs()["SNY"]["partner_profit"]
    assert set(out) == {2023, 2024, 2025}
    # Both partners' 2025 figures are out of the charge: Regeneron's net of what it paid back
    # towards development, and the EUR 336mm for the others.
    assert out[2025] == 5065 + float(astrazeneca["amount"])


@pytest.mark.parametrize("ticker,brand,seed", [("PFE", "Comirnaty", 0.1266),
                                               ("SNY", "Dupixent", 0.1388),
                                               ("SNY", "Beyfortus", 0.1388)])
def test_the_share_reaches_the_product_that_owes_it_and_no_other(monkeypatch, ticker, brand, seed):
    """Matched on the brand: the cost layer's ``name`` is the generic one, and matching on it
    left Comirnaty without the cost while every other product lost it."""
    monkeypatch.setattr(CS, "company", lambda *a, **k: {
        "stack": "own", "sbc_share": 0.01, "mature": True, "admin_only": False, "revenue": 1.0,
        "selling_own": 0.2})
    scalars = {"cogs_pct": 0.26, "sga_pct": 0.22, "other_costs_pct": seed, "tax_rate": 0.2}

    def costed(name):
        return CS.for_asset(None, 1, ticker, dict(scalars), modality=None, name="a generic name",
                            brand=name, is_marketed=True, anchor_year=2025)
    owed, other = costed(brand), costed("Another")
    [share] = [r for r in CS.partner_profits()[ticker] if brand.lower() in r["products"]]
    assert owed["royalty_pct"] == pytest.approx(share["royalty"])
    assert "royalty_pct" not in other
    assert owed["other_costs_pct"] == other["other_costs_pct"] == CS.cash_charges()[ticker]["charge"]


def test_the_cash_is_before_tax_so_nothing_added_to_it_is_grossed_up(monkeypatch):
    """The capital-spending and working-capital restatements carry a ``cut`` grossed up for tax, made
    for a charge solved after tax. Taken here it understated Sanofi's and Lilly's charges."""
    filed = {"Revenues": 1000.0, "CashFlowOperating": 200.0, "CapitalExpenditure": 50.0,
             "ShareBasedCompensation": 10.0, "CostOfRevenue": 300.0,
             "SellingGeneralAndAdministrative": 200.0, "ResearchAndDevelopmentExpense": 200.0}

    class Book:
        def execute(self, *_):
            return self

        def fetchone(self):
            return {"id": 1}
    monkeypatch.setitem(cash_charge.IA.WINDOWS, "TST", (2025, 2025))
    monkeypatch.setattr(cash_charge.IA, "fy_series", lambda c, i, m, a, b: (
        {2025: {"value": filed[m] * 1e6, "unit": "USD"}} if m in filed else {}))
    monkeypatch.setattr(cash_charge.CF, "measure", lambda *a: {"book": 0.30, "floor": 0.0})
    monkeypatch.setattr(cash_charge.CF, "_modal", lambda *a: 0.10)
    monkeypatch.setattr(cash_charge.OC, "measure", lambda *a: {"deals": 5.0, "settlements": 1.0})
    monkeypatch.setattr(cash_charge.IA, "measure", lambda *a: {"share": 0.01})
    for module in (cash_charge.RC, cash_charge.WC):
        monkeypatch.setattr(module, "measure", lambda *a: {"share": 0.02, "cut": 0.025})
    got = cash_charge.measure(Book(), "TST", {"TST": {"tax_paid": {2025: 30.0},
                                                      "interest_received": {2025: 4.0}}})
    # 200 - 50 + 30 - 4 + 6 + (1% + 2% + 2%) of 1000 - 10
    assert got["cash"] == pytest.approx(0.222)
    assert got["charge"] == pytest.approx(0.078)
    # Income valued as a line of its own is not the products' cash.
    apart = cash_charge.measure(Book(), "TST", {"TST": {"tax_paid": {2025: 30.0},
                                                        "interest_received": {2025: 4.0},
                                                        "own_line_income": {2025: 12.0}}})
    assert apart["cash"] == pytest.approx(0.210)
    assert apart["charge"] == pytest.approx(0.090)


def test_income_taken_out_of_the_charge_is_valued_as_a_line():
    """The two sides of one figure: Alnylam's royalty leaves Sanofi's charge only because a
    company line carries it."""
    taken = {t for t, items in cash_charge.inputs().items() if items.get("own_line_income")}
    assert taken == {"SNY"}
    assert set(cash_charge.inputs()["SNY"]["own_line_income"]) == {2023, 2024, 2025}
    with (DATA / "company_lines" / "sny.csv").open(newline="", encoding="utf-8") as handle:
        lines = {r["line"] for r in csv.DictReader(l for l in handle if not l.startswith("#"))}
    assert "Amvuttra royalty" in lines
