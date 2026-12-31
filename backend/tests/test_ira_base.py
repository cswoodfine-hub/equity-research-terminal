"""The Medicare negotiated price in the base case (roadmap R8 of the 2026-12-18 audit).

Each cycle's net cut as CMS's fact sheets state it, the year each price applies, the
Medicare share read from the book, the selections that take no cut and why, and the
what-if reading the same base as the headline. The engine's side is test_price_step.py.
No network."""

from __future__ import annotations

import pathlib

import pytest

import breakpoints as B
import db
import exchange_basis
import ira
from fetchers.negotiated_prices_cms import NegotiatedPricesCmsFetcher
from test_breakpoints import _company

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "cms_negotiated_prices.csv"


# --- the cycles: what CMS says each one saves, and the year each price applies ---------

def test_each_cycle_carries_cms_net_cut_counting_the_manufacturer_discount():
    got = ira.cohorts()
    assert sorted(got) == [2026, 2027, 2028]
    # 2026: CMS states only its headline, 22% of net spending in aggregate.
    assert got[2026]["net_cut"] == pytest.approx(0.22)
    assert not got[2026]["counts_discount"]
    assert got[2026]["net_to_gross"] == pytest.approx((6 / 0.22) / 56.2)
    # 2027: 36% with the coverage gap discount counted, not the 44% headline.
    assert got[2027]["net_cut"] == pytest.approx(0.36) and got[2027]["counts_discount"]
    assert got[2027]["net_to_gross"] == pytest.approx((8.5 / 0.36) / 42.5)
    # 2028: 33% with the manufacturer discount counted, not 45%, on Part D and Part B.
    assert got[2028]["net_cut"] == pytest.approx(0.33)
    assert got[2028]["net_to_gross"] == pytest.approx((5.5 / 0.33) / 25.6)
    # The headline over gross, which the old bear case took, is kept for the record.
    assert got[2027]["savings_share"] == pytest.approx(12 / 42.5)


def test_the_register_names_the_2028_drugs_that_take_no_price():
    got = ira.no_price()
    assert set(got) == {("BOTOX; BOTOX COSMETIC", 2028), ("XELJANZ; XELJANZ XR", 2028),
                        ("XOLAIR", 2028)}
    assert "court order" in got[("BOTOX; BOTOX COSMETIC", 2028)]


def _book(tmp_path):
    """The CMS fixture loaded, and three companies: Bristol Myers with Eliquis (2026) and
    a US split, Pfizer with its alliance line on Eliquis, Novo in kroner with Ozempic
    (2027), Calquence with no split, and Biktarvy, selected for 2028 with no price yet."""
    path = str(tmp_path / "ira.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO companies (id, ticker, name, reporting_currency)"
                     " VALUES (?, ?, ?, ?)",
                     [(1, "BMY", "Bristol", "USD"), (2, "PFE", "Pfizer", "USD"),
                      (3, "NVO", "Novo", "DKK")])
    conn.executemany("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                     " VALUES (?, ?, ?, 1)",
                     [(1, 1, "Eliquis"), (2, 2, "Eliquis"), (3, 3, "Ozempic"),
                      (4, 1, "Calquence"), (5, 1, "Biktarvy"), (6, 1, "Xarelto")])
    # Medicare's spending sits on Bristol's record only, as the CMS reader binds a brand.
    conn.executemany("INSERT INTO drug_demand (asset_id, part, brand_name, year,"
                     " total_spending, total_claims) VALUES (?, ?, ?, ?, ?, 1000)",
                     [(1, "D", "Eliquis", 2023, 1.5e9), (1, "D", "Eliquis", 2024, 2.0e9),
                      (3, "D", "Ozempic", 2024, 1.0e9), (4, "D", "Calquence", 2024, 5e8),
                      (5, "D", "Biktarvy", 2024, 4e8), (5, "B", "Biktarvy", 2024, 1e8)])
    # FY2024 worldwide and the US/INTL split for each line that has one.
    for asset, world, us, unit in ((1, 4000e6, 3000e6, "USD"), (2, 2000e6, 1000e6, "USD"),
                                   (3, 50000e6, 40000e6, "DKK"), (5, 2000e6, 1500e6, "USD")):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                     " VALUES (?, 2024, 'FY', ?, ?)", (asset, world, unit))
        conn.executemany("INSERT INTO asset_revenue_regions (asset_id, fiscal_year, member,"
                         " region, value, unit) VALUES (?, 2024, ?, ?, ?, ?)",
                         [(asset, "United States", "US", us, unit),
                          (asset, "International", "INTL", world - us, unit)])
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                 " VALUES (4, 2024, 'FY', 2000e6, 'USD')")
    conn.execute("INSERT INTO fx_rates (as_of, base, quote, rate)"
                 " VALUES ('2026-12-23', 'DKK', 'USD', 0.15)")
    conn.commit()
    conn.close()
    fetcher = NegotiatedPricesCmsFetcher(path)
    fetcher.upsert(fetcher.normalise(FIXTURE.read_text()))
    return path


def test_a_selected_drug_takes_its_cycles_cut_on_its_medicare_share(tmp_path):
    conn = db.get_connection(_book(tmp_path))
    try:
        r26, r27 = ira.cohorts()[2026]["net_to_gross"], ira.cohorts()[2027]["net_to_gross"]
        # Eliquis, 2026: $2.0bn of Part D gross at the cycle's net-to-gross, against the
        # $3.0bn US line of the same year, at the cycle's 22% net cut.
        got = ira.price_step(conn, 1)
        share = 2.0 * r26 / 3.0
        assert (got["ipay"], got["from_year"], got["medicare_year"]) == (2026, 2026, 2024)
        assert got["medicare_share"] == pytest.approx(share)
        assert got["net_cut"] == pytest.approx(0.22)
        assert got["factor"] == pytest.approx(0.22 * share)
        assert not got["share_default"] and "2024 US line" in got["share_basis"]
        # Ozempic, 2027, in kroner: the US line is put back in the dollars it was sold for
        # before the share, at 2024's average rate and not at today's 0.15 (exchange_basis).
        got = ira.price_step(conn, 3)
        then = exchange_basis.average(conn, "DKK", exchange_basis.year_months(2024))
        assert then == pytest.approx(0.1451, abs=5e-4)
        share = 1.0 * r27 / (40000e6 * then / 1e9)
        assert got["from_year"] == 2027
        assert got["medicare_share"] == pytest.approx(share)
        assert got["factor"] == pytest.approx(0.36 * share)
    finally:
        conn.close()


def test_part_b_counts_from_the_2028_cycle_and_a_price_not_yet_published_still_cuts(
        tmp_path):
    conn = db.get_connection(_book(tmp_path))
    try:
        got = ira.price_step(conn, 5)
        # Selected for 2028 with no price in the book's file: the cycle's net figure is
        # published, so the selection is cut from 2028, on Part D and Part B gross.
        assert got["from_year"] == 2028 and got["factor"] > 0
        assert got["medicare_gross_usd"] == pytest.approx(5e8)
        assert got["medicare_share"] == pytest.approx(
            0.5 * ira.cohorts()[2028]["net_to_gross"] / 1.5)
    finally:
        conn.close()


def test_a_partner_line_takes_the_brands_cut_measured_on_the_line_that_books_the_sales(
        tmp_path):
    conn = db.get_connection(_book(tmp_path))
    try:
        # Pfizer's Eliquis holds no Medicare spending of its own and books less of the US
        # sales: it takes the brand's share, against Bristol's larger line.
        assert ira.price_step(conn, 2)["factor"] == pytest.approx(
            ira.price_step(conn, 1)["factor"])
    finally:
        conn.close()


def test_a_share_the_figures_cannot_support_is_the_whole_line(tmp_path):
    conn = db.get_connection(_book(tmp_path))
    try:
        conn.execute("UPDATE drug_demand SET total_spending = 9e9 WHERE asset_id = 1"
                     " AND year = 2024")
        conn.commit()
        got = ira.price_step(conn, 1)
        assert got["medicare_share"] == 1.0 and got["share_default"]
        assert got["factor"] == pytest.approx(0.22)
        assert "conservative default" in got["share_basis"]
    finally:
        conn.close()


def test_a_selection_that_takes_no_cut_says_why(tmp_path, monkeypatch):
    conn = db.get_connection(_book(tmp_path))
    try:
        # Calquence has no US share on file, so the US price has no line to land on.
        got = ira.price_step(conn, 4)
        assert got["factor"] == 0.0 and "no US share" in got["reason"]
        # Xarelto's only price ended when CMS deselected it.
        got = ira.price_step(conn, 6)
        assert got["factor"] == 0.0 and "deselected" in got["reason"]
        # A drug CMS's own fact sheet says takes no price.
        register = tmp_path / "no_price.csv"
        register.write_text("drug,ipay,reason\nBIKTARVY,2028,a test says so\n")
        monkeypatch.setattr(ira, "NO_PRICE", register)
        got = ira.price_step(conn, 5)
        assert got["factor"] == 0.0 and "a test says so" in got["reason"]
        # An asset CMS never selected has no step at all.
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) "
                     "VALUES (9, 1, 'Opdivo')")
        assert ira.price_step(conn, 9) is None
    finally:
        conn.close()


# --- the what-if reads the same base as the headline ----------------------------------

def _medicare_book(tmp_path, selected: bool):
    """The breakpoints company with Repatha's Medicare spending and its US split on file,
    and, where ``selected``, a CMS row selecting it for 2027."""
    path = _company(tmp_path, close=100.0)
    conn = db.get_connection(path)
    if selected:
        conn.execute("INSERT INTO negotiated_prices (drug, ipay, ndc9, mfp_30des,"
                     " effective_from, source) VALUES ('REPATHA', 2027, '1', 300.0,"
                     " '2027-01-01', 'test')")
    conn.execute("INSERT INTO drug_demand (asset_id, part, brand_name, year,"
                 " total_spending, total_claims) VALUES (1, 'D', 'Repatha', 2024, 1e9, 1)")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                 " VALUES (1, 2024, 'FY', 2500e6, 'USD')")
    conn.executemany("INSERT INTO asset_revenue_regions (asset_id, fiscal_year, member,"
                     " region, value, unit) VALUES (1, 2024, ?, ?, ?, 'USD')",
                     [("United States", "US", 1500e6), ("International", "INTL", 1000e6)])
    conn.commit()
    conn.close()
    return path


def test_a_what_if_with_nothing_changed_lands_on_the_headline_with_the_price_in_it(
        tmp_path):
    import forecast_view as V

    plain = V.company_verdict(_medicare_book(tmp_path / "a", selected=False), "AMGN")
    path = _medicare_book(tmp_path / "b", selected=True)
    priced = V.company_verdict(path, "AMGN")
    assert priced["sotp"]["equity_per_share"] < plain["sotp"]["equity_per_share"]
    book = B.Book(path, "AMGN")
    assert book.ok
    assert book.inputs_by_asset[1]["price_step"]["factor"] > 0
    identity = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert identity == pytest.approx(priced["sotp"]["equity_per_share"], abs=1e-9)
