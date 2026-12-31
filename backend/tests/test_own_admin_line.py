"""A filer's own general and administrative line where it tags the two halves of SG&A apart
(decision D2, brought forward for BioNTech and Lantheus by the owner on 2026-12-27).

The company bridge charged every filer 40.7% of its SG&A as general and administrative cost,
the share measured on the filers that report it apart. BioNTech and Lantheus are two of
those filers: BioNTech's general and administrative line is 82% of its SG&A for 2025 and
Lantheus's 49% over the twelve months to September 2026. Where the SG&A on file is the sum of
the two halves, the company now carries its own line and its products the selling rest."""

import pytest

import companyfacts
import cost_structure
import db
import forecast_view as V


def _entry(value, end="2025-12-31", start="2025-01-01"):
    return {"start": start, "end": end, "val": value, "form": "10-K", "filed": "2026-02-15",
            "fy": 2025, "fp": "FY"}


def _book(tmp_path, taxonomy, unit, concepts, ticker="BNTX"):
    """A book holding one company's 2025 rows as the EDGAR fetcher would store them."""
    payload = {"facts": {taxonomy: {name: {"units": {unit: [_entry(value)]}}
                                    for name, value in concepts.items()}}}
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, ?, ?)", (ticker, ticker))
    for r in companyfacts.financial_rows(companyfacts.parse_statements(payload)):
        conn.execute(
            "INSERT INTO financials (company_id, period_end, period_type, metric, value, unit,"
            " fiscal_year, fiscal_period, source) VALUES (1, ?, ?, ?, ?, ?, ?, ?,"
            " 'edgar_companyfacts')",
            (r["period_end"], r["period_type"], r["metric"], r["value"], r["unit"],
             r["fiscal_year"], r["fiscal_period"]))
    conn.commit()
    cost_structure.clear_cache()
    return conn


def test_a_filer_whose_sga_is_its_two_halves_carries_its_own_administration_line(tmp_path):
    """BioNTech, 2025: EUR 110.0mm of sales and marketing and EUR 514.4mm of general and
    administrative cost, and no combined line. The company carries the 514.4mm; the test
    that the business is at scale still reads the whole 624.4mm."""
    conn = _book(tmp_path, "ifrs-full", "EUR", {
        "Revenue": 2_870.0e6, "SalesAndMarketingExpense": 110.0e6,
        "GeneralAndAdministrativeExpense": 514.4e6, "ResearchAndDevelopmentExpense": 2_150.0e6,
        "CostOfSales": 520.0e6})
    co = cost_structure.company(conn, 1, "BNTX", 2025)
    assert co["sga"] == pytest.approx(624.4)
    assert co["admin_only"] is True
    assert co["admin"] == pytest.approx(514.4)
    assert co["admin_basis"] == "the filer's own general and administrative line, FY2025"
    assert co["selling_own"] == pytest.approx(110.0 / 2_870.0)
    assert co["mature"] is False            # 520 + 2,150 + 624.4 > 2,870


def test_a_combined_line_holding_more_than_its_halves_keeps_the_pooled_share(tmp_path):
    """Axsome, 2025: SG&A $570.6mm against $440.4mm of selling and $63.3mm of general and
    administrative cost. What the other $66.9mm is, it does not file, so the pooled share
    stays."""
    conn = _book(tmp_path, "us-gaap", "USD", {
        "Revenues": 600.0e6, "SellingGeneralAndAdministrativeExpense": 570.6e6,
        "SellingAndMarketingExpense": 440.4e6, "GeneralAndAdministrativeExpense": 63.3e6},
        ticker="AXSM")
    co = cost_structure.company(conn, 1, "AXSM", 2025)
    assert co["sga"] == pytest.approx(570.6)
    assert co["admin_only"] is False and co["admin"] is None
    assert co["selling_own"] == pytest.approx(
        (1.0 - cost_structure.value("ga_share", 0.3)) * 570.6 / 600.0)


def test_a_filer_with_general_and_administrative_cost_alone_reads_as_before(tmp_path):
    """Nothing on sale: no selling line, so no halves; its SG&A is its administration and
    the bridge charges all of it, as before."""
    conn = _book(tmp_path, "us-gaap", "USD", {"GeneralAndAdministrativeExpense": 65.0e6},
                 ticker="XYZ")
    co = cost_structure.company(conn, 1, "XYZ", 2025)
    assert co["sga"] == pytest.approx(65.0)
    assert co["admin_only"] is False and co["admin"] is None


def _context(company):
    return {"anchor": "2025-12-31", "base_year": 2025, "company": company,
            "coverage": 1.0, "growth": {"value": 0.2, "wc": 0.2}, "opening": 0.0,
            "long_run": 0.02, "long_run_basis": "test",
            "pool": {"rate": 0.3, "n": 16, "filers": []}, "own": None,
            "bounds": {"horizon_years": {"value": 60},
                       "lag_years": {"value": 8, "source": "DiMasi"}},
            "loe_default": {"years_from_launch": 12},
            "erosion": {"year1_pct": 0.25, "decay_pct": 0.2},
            "nol": {"value": 0.0, "as_of": None}, "net_cash": 500.0,
            "sheet_date": "2025-12-31", "ke": 0.1, "close_date": "2026-06-30",
            "ga_share": 0.407, "hold_years": 5, "blend_years": 5,
            "rd_intensity_median": 0.2, "nol_limit": 0.8}


def _on_sale():
    years = list(range(2026, 2041))
    rows = [{"revenue": 1_000.0, "cogs": 100.0, "royalty": 0.0, "sga": 150.0, "rd": 0.0,
             "other": 0.0, "ebit": 750.0, "tax": 187.5, "fcff": 562.5} for _ in years]
    return {"asset_id": 1, "is_marketed": True, "pos": 1.0, "wacc": 0.1, "dcf_years": years,
            "pnl_share": rows, "rnpv_share": 1_000.0, "base_revenue": 1_000.0,
            "development": None, "cost_rates": {"tax_rate": 0.25, "selling_pct": 0.15},
            "buys_launches": True}


def test_the_company_bridge_charges_the_filers_own_line():
    """The general and administrative base is the filer's own line where it files one, and
    40.7% of the whole SG&A where it does not."""
    filed = {"sga": 624.4, "rd": 2_150.0, "revenue": 1_000.0, "mature": False,
             "sga_basis": "FY2025", "rd_basis": "FY2025"}
    own = V.company_bridge(None, [_on_sale()], _context(
        {**filed, "admin_only": True, "admin": 514.4}))
    pooled = V.company_bridge(None, [_on_sale()], _context(
        {**filed, "admin_only": False, "admin": None}))
    assert own["g_and_a"]["base"] == pytest.approx(514.4)
    assert own["g_and_a"]["basis"].startswith("the filer's own administration line")
    assert pooled["g_and_a"]["base"] == pytest.approx(0.407 * 624.4)
    # Novo's route is unchanged: an administration-alone SG&A with no half of its own.
    novo = V.company_bridge(None, [_on_sale()], _context(
        {**filed, "sga": 300.0, "admin_only": True}))
    assert novo["g_and_a"]["base"] == pytest.approx(300.0)
