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


FILED = {"Revenues": 1000.0, "CashFlowOperating": 200.0, "CapitalExpenditure": 50.0,
         "ShareBasedCompensation": 10.0, "CostOfRevenue": 300.0,
         "SellingGeneralAndAdministrative": 200.0, "ResearchAndDevelopmentExpense": 200.0}
GIVEN = {"working_capital": {y: 0.0 for y in (2023, 2024, 2025)},
         "current_tax": {y: 30.0 for y in (2023, 2024, 2025)}}


class Book:
    def execute(self, *_):
        return self

    def fetchone(self):
        return {"id": 1}


@pytest.fixture
def filed(monkeypatch):
    """A filer with the same figures every year; ``change`` sets one line of one year."""
    lines = {m: {y: v for y in (2023, 2024, 2025)} for m, v in FILED.items()}
    monkeypatch.setattr(cash_charge.IA, "fy_series", lambda c, i, m, a, b: {
        y: {"value": v * 1e6, "unit": "USD"} for y, v in lines.get(m, {}).items() if a <= y <= b})
    monkeypatch.setattr(cash_charge.CF, "measure", lambda *a: {"book": 0.30, "floor": 0.0})
    monkeypatch.setattr(cash_charge.CF, "_modal", lambda *a: 0.10)
    monkeypatch.setattr(cash_charge.OC, "measure", lambda *a, **k: {})
    for module in (cash_charge.IA, cash_charge.RC):
        monkeypatch.setattr(module, "measure", lambda *a, **k: {})
    return lines


def _charge(given=None, ticker="TST"):
    return cash_charge.measure(Book(), ticker, {ticker: {**GIVEN, **(given or {})}})


def test_the_charge_is_what_the_lines_leave_less_the_cash_of_the_business(filed):
    got = _charge()                      # 30% less (200 + 30 of tax - 50 of plant - 10 of stock pay)
    assert (got["three_years"], got["two_years"]) == (pytest.approx(0.13), pytest.approx(0.13))
    assert got["charge"] == pytest.approx(0.13)


def test_when_a_bill_is_paid_does_not_matter(filed):
    """A cost owed and not paid lifts operating cash and its working-capital line alike, and a
    line paid down does the opposite."""
    before = _charge()["charge"]
    filed["CashFlowOperating"].update({2024: 260.0, 2025: 150.0})
    after = _charge({"working_capital": {2023: 0.0, 2024: 60.0, 2025: -50.0}})["charge"]
    assert after == pytest.approx(before)


def test_a_bad_year_that_is_over_is_not_a_cost_for_ever(filed):
    """2023's lines were worse and its cash was worse with them: no charge comes of it."""
    before = _charge()["charge"]
    filed["CostOfRevenue"][2023] = 400.0
    filed["CashFlowOperating"][2023] = 100.0
    assert _charge()["charge"] == pytest.approx(before)


def test_the_middle_of_three_years_and_two(filed):
    filed["CashFlowOperating"][2023] = 80.0          # 12 points short in one year of three
    got = _charge()
    assert got["three_years"] == pytest.approx(0.17)
    assert got["two_years"] == pytest.approx(0.13)
    assert got["charge"] == pytest.approx(0.15)


def test_the_charge_stops_at_the_floor():
    assert cash_charge.middle([-0.15, -0.05], -0.07) == -0.07
    assert cash_charge.middle([0.04, 0.02], -0.07) == pytest.approx(0.03)


def test_nothing_added_to_cash_before_tax_is_grossed_up(filed, monkeypatch):
    """The plant restatement carries a ``cut`` grossed up for tax, made for a charge solved after
    tax. Taken here it understated Sanofi's and Lilly's charges."""
    monkeypatch.setattr(cash_charge.IA, "measure", lambda *a, **k: {"share": 0.01})
    monkeypatch.setattr(cash_charge.RC, "measure", lambda *a, **k: {"share": 0.02, "cut": 0.025})
    assert _charge()["charge"] == pytest.approx(0.13 - 0.03)


def test_a_deal_charge_leaves_the_lines_and_the_cash_alike(filed, monkeypatch):
    """Merck expenses deal payments in research. The named one leaves both sides; a payment the
    lines still hold is not added back to the cash alone."""
    monkeypatch.setitem(filed["ResearchAndDevelopmentExpense"], 2023, 300.0)
    monkeypatch.setitem(filed["CashFlowOperating"], 2023, 100.0)
    monkeypatch.setattr(cash_charge.OC, "measure", lambda *a, **k: {"deals": 500.0})
    assert _charge({"deal_charge": {2023: 100.0}}, "MRK")["charge"] == pytest.approx(0.13)


def test_income_valued_as_a_line_of_its_own_is_not_the_products_cash(filed):
    before = _charge()["charge"]
    assert _charge({"own_line_income": {2023: 12.0, 2024: 12.0, 2025: 12.0}})["charge"] \
        == pytest.approx(before + 0.012)


def test_a_missing_year_gives_no_charge(filed):
    got = _charge({"working_capital": {2024: 0.0, 2025: 0.0}})
    assert got["charge"] is None and "working capital" in got["reason"]


def test_every_row_adds_up():
    rows = _rows("cash_charge.csv")
    assert rows
    for row in rows:
        middle = (float(row["three_years"]) + float(row["two_years"])) / 2
        assert float(row["charge"]) == pytest.approx(max(float(row["floor"]), middle), abs=2e-4), \
            row["ticker"]


def test_every_company_is_worked_out_on_the_same_items():
    rows = _rows("cash_charge_inputs.csv")
    assert all(row["accession"] and row["unit"] and row["note"] for row in rows)
    held = {}
    for row in rows:
        held.setdefault(row["ticker"], {}).setdefault(row["item"], set()).add(int(row["fiscal_year"]))
    for ticker, items in held.items():
        for item in ("working_capital", "current_tax"):
            assert items.get(item) == {2023, 2024, 2025}, (ticker, item)
    assert {row["ticker"] for row in _rows("cash_charge.csv")} <= set(held)


def test_the_rebuilt_charge_replaces_only_the_seed_it_was_worked_out_against():
    row = CS.cash_charges()["PFE"]
    charge, why = CS.charge_for("PFE", row["replaces"][0])
    assert charge == row["charge"] and why
    assert CS.charge_for("PFE", 0.05) == (0.05, None)
    assert CS.charge_for("PFE", None) == (None, None)
    assert CS.charge_for("KRYS", 0.05) == (0.05, None)


@pytest.mark.parametrize("ticker", ["PFE", "AZN", "BIIB", "SNY"])
def test_moving_cost_between_products_adds_none(ticker):
    """A company's cost of sales, product by product, is what it was: none on the sales partners
    book, a partner's profit share on its own product, a product's own rate where a filing shows
    it, the rest over what is left."""
    rows = [r for r in _rows("partner_booked_sales.csv") if r["ticker"] == ticker]
    revenue, rate = float(rows[0]["company_revenue"]), float(rows[0]["company_rate"])
    held = [(r["products"].split(";")[0], float(r["product_sales"]), float(r["cost_rate"]))
            for r in rows]
    left = revenue - sum(sales for _, sales, _ in held)
    before = rate * revenue
    held.append(("Everything else", left, (before - sum(s * c for _, s, c in held)) / left))
    after = sum(CS.own_cost_of_sales(ticker, c, name) * sales for name, sales, c in held)
    after += sum(float(r["amount"]) for r in _rows("partner_profit_share.csv")
                 if r["ticker"] == ticker and r["booked_in"] == "cost_of_sales")
    assert after == pytest.approx(before, rel=1e-6)


def test_launches_are_costed_as_the_company_s_own():
    import forecast_view as V
    part = lambda revenue, cogs, booked: {                                        # noqa: E731
        "pos": 1.0, "pnl_share": [{"revenue": revenue, "cogs": cogs}],
        "cost_rates": {"partner_booked": booked}}
    own = V._cost_ratios([part(100.0, 25.0, None)])["cogs"]
    assert V._cost_ratios([part(100.0, 25.0, None), part(50.0, 0.0, 1.0)])["cogs"] == own
    assert V._cost_ratios([part(100.0, 25.0, None), part(50.0, 5.0, 0.6)])["cogs"] == own
    # A product with a rate of its own leaves them where they were: the rest of the company carries
    # what it does not, and the next launch is neither.
    moved = lambda revenue, cogs, usual: {**part(revenue, cogs, None),            # noqa: E731
                                          "cost_rates": {"cogs_usual": usual}}
    assert V._cost_ratios([moved(100.0, 35.0, 0.25), moved(50.0, 5.0, 0.25)])["cogs"] == own


def test_a_partner_s_sales_carry_no_cost_and_the_rest_carry_it_all():
    assert CS.own_cost_of_sales("BIIB", 0.24, "Ocrevus royalty") == pytest.approx(0.0, abs=1e-9)
    assert CS.own_cost_of_sales("BIIB", 0.24, "Spinraza") > 0.24
    enhertu, tagrisso = (CS.own_cost_of_sales("AZN", 0.18, n) for n in ("Enhertu", "Tagrisso"))
    assert 0 < enhertu < 0.18 < tagrisso < 0.20
    assert CS.partner_booked_share("AZN", "Datroway") == CS.partner_booked_share("AZN", "Enhertu") > 0.6
    assert CS.own_cost_of_sales("MRK", 0.25, "Lynparza") == 0.25       # seeded at nil already
    assert CS.own_cost_of_sales("PFE", None) is None


def test_a_product_with_its_own_cost_carries_it_and_the_others_on_sale_the_rest():
    """Dupixent paid the group's 28% of sales and then Regeneron's 38%. What it does not cost is
    on the other products Sanofi sold that year, and on nothing else."""
    assert CS.own_cost_of_sales("SNY", 0.2793, "Dupixent") == 0.1123
    assert CS.own_cost_of_sales("SNY", 0.3062, "Kevzara") == 0.1123
    assert CS.own_cost_of_sales("SNY", 0.3062, "Beyfortus") == 0.157
    assert CS.own_cost_of_sales("SNY", 0.4475, "Aldurazyme") == 0.4475
    assert CS.own_cost_of_sales("SNY", 0.2793, "Vaccines other") == pytest.approx(0.3835, abs=1e-4)
    assert CS.usual_cost_of_sales("SNY", 0.2793, "Vaccines other") == 0.2793
    for ticker in ("PFE", "AZN", "BIIB", "MRK"):      # no product there has a rate of its own
        for name in ("Another", "Enhertu", "Eliquis"):
            assert CS.own_cost_of_sales(ticker, 0.25, name) \
                == CS.usual_cost_of_sales(ticker, 0.25, name)


def test_dupixent_s_own_cost_is_what_the_two_companies_accounts_leave():
    """An estimate, worked from both annual reports for 2025, since no filing prints it."""
    sales = 15714 + 507                                         # EUR mm, Dupixent and Kevzara
    profit_share, reimbursed = 5455 / sales, 699 / sales        # Sanofi's 20-F, Note D.26
    in_the_us = 13558.4 / 18381.3                               # Regeneron's 10-K, USD mm
    held = {r["products"]: r for r in _rows("partner_booked_sales.csv") if r["ticker"] == "SNY"}

    def cost(share_elsewhere, selling=0.1539):      # what every Sanofi product carries to sell it
        profit = profit_share / (0.5 * in_the_us + share_elsewhere * (1 - in_the_us))
        return 1 - profit - reimbursed - selling
    # Regeneron's share outside the US slides from 35% to 45% with sales. They are far past its top.
    assert cost(0.45) == pytest.approx(float(held["Dupixent"]["own_rate"]), abs=1e-3)
    assert held["Kevzara"]["own_rate"] == held["Dupixent"]["own_rate"]
    assert cost(0.40) == pytest.approx(0.093, abs=1e-3)
    assert sum(float(held[n]["amount"]) for n in ("Dupixent", "Kevzara")) == sales
    [regeneron] = [r for r in _rows("partner_profit_share.csv") if r["partner"] == "Regeneron"
                   and r["ticker"] == "SNY"]
    assert float(regeneron["amount"]) == 5455 + 699 and float(regeneron["product_sales"]) == sales


@pytest.mark.parametrize("brand,mode,cogs", [("Tzield", "marketed", 0.3835),
                                              ("Tzield", "chronic", 0.2793),
                                              ("Brinsupri", "marketed", 0.2793)])
def test_what_was_not_in_the_filed_cost_takes_none_of_the_move(monkeypatch, brand, mode, cogs):
    """A drug still built from patients, with no sales reported, and one whose maker Sanofi has
    agreed to buy made up none of the cost of goods Sanofi filed for 2025."""
    monkeypatch.setattr(CS, "company", lambda *a, **k: {
        "stack": "own", "sbc_share": 0.01, "mature": True, "admin_only": False, "revenue": 1.0,
        "selling_own": 0.2})
    out = CS.for_asset(None, 1, "SNY", {"cogs_pct": 0.2793, "sga_pct": 0.22, "tax_rate": 0.2,
                                        "other_costs_pct": 0.1388, "therapy_mode": mode},
                       modality=None, name="generic", brand=brand, is_marketed=True,
                       anchor_year=2025)
    assert out["cogs_pct"] == pytest.approx(cogs, abs=1e-4)
    assert out.get("cogs_usual") == (0.2793 if cogs != 0.2793 else None)


def test_partner_booked_rows_hold_together():
    for row in _rows("partner_booked_sales.csv"):
        assert 0 < float(row["amount"]) <= float(row["product_sales"]) < float(row["company_revenue"])
        assert row["accession"] and row["source"]
        assert row["own_rate"] == "" or 0 < float(row["own_rate"]) < 1
    for got in CS.partner_booked().values():
        assert 1.0 <= got["lift"] < 1.5 and 1.0 <= got["rest"] < 1.5
        assert got["lift"] > 1.0 or got["rest"] > 1.0
        assert not set(got["free"]) & set(got["own"])


def test_a_share_booked_elsewhere_leaves_cost_of_sales_alone():
    """Sanofi books Regeneron's share in other operating expenses, so it comes out of the
    other-costs charge, and the inputs of that charge carry it for every year."""
    regeneron, astrazeneca = CS.partner_profits()["SNY"]
    assert CS.usual_cost_of_sales("SNY", 0.2793) == 0.2793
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


def test_income_taken_out_of_the_charge_is_valued_as_a_line():
    """The two sides of one figure: Alnylam's royalty leaves Sanofi's charge only because a
    company line carries it."""
    taken = {t for t, items in cash_charge.inputs().items() if items.get("own_line_income")}
    assert taken == {"SNY"}
    assert set(cash_charge.inputs()["SNY"]["own_line_income"]) == {2023, 2024, 2025}
    with (DATA / "company_lines" / "sny.csv").open(newline="", encoding="utf-8") as handle:
        lines = {r["line"] for r in csv.DictReader(l for l in handle if not l.startswith("#"))}
    assert "Amvuttra royalty" in lines
