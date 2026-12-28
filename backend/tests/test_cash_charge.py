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
