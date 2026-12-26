"""The research budget's R&D run-rate without the acquired in-process R&D expensed after the
anchor year (2026-12-26).

cost_structure.company reads R&D as the trailing twelve months, and netted acquired IPR&D
from the anchor year only. Merck's Cidara and Terns charges ($13,811mm in the first half of
2026) sat in its run-rate, $30,757mm to 2026-09-30 against $15,789mm for 2025, and its
research budget charged them as research for every year it holds the run-rate. The twelve
months are now built from the net series wherever its year-to-date spans reach them."""

import json

import pytest

import companyfacts
import cost_structure
import db

FIXTURE = db.BACKEND_DIR / "tests" / "fixtures" / "companyfacts_mrk_iprd_2026.json"


def _book(tmp_path, payload, ticker="MRK"):
    """A book holding one company's rows as the EDGAR fetcher would store them."""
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


def _merck():
    return json.loads(FIXTURE.read_text())


def test_merck_trailing_twelve_months_net_the_charges_it_tags(tmp_path):
    """2025's $15,789mm less the first half of 2025 ($7,669mm, tagged nil) plus the first
    half of 2026 net of its $13,811mm: $16,642mm, where the filed twelve months read
    $30,453mm. The filed figure stays beside it."""
    conn = _book(tmp_path, _merck())
    co = cost_structure.company(conn, 1, "MRK", 2025)
    assert co["rd"] == pytest.approx(15_789 - 7_669 + (22_333 - 13_811))
    assert co["rd_trailing"] == pytest.approx(15_789 - 7_669 + 22_333)
    assert co["rd_basis"] == ("R&D net of expensed acquired IPR&D, twelve months to "
                              "2026-06-30, $13,811mm below the filed line's")


def test_a_filer_tagging_nothing_in_its_spans_keeps_the_filed_twelve_months(tmp_path):
    """No in-process amount tagged for any span (as Incyte and United Therapeutics file):
    no net span is stored, and the run-rate is the filed twelve months as before."""
    payload = _merck()
    us = payload["facts"]["us-gaap"]
    tag = "ResearchAndDevelopmentAssetAcquiredOtherThanThroughBusinessCombinationWrittenOff"
    us[tag]["units"]["USD"] = [e for e in us[tag]["units"]["USD"] if e["fp"] == "FY"]
    conn = _book(tmp_path, payload)
    assert not conn.execute("SELECT 1 FROM financials WHERE metric = 'ResearchLessExpensedIprd'"
                            " AND period_type = 'YTD'").fetchall()
    co = cost_structure.company(conn, 1, "MRK", 2025)
    assert co["rd"] == pytest.approx(15_789 - 7_669 + 22_333)
    assert co["rd_basis"] == "R&D, twelve months to 2026-06-30"


def test_a_missing_prior_span_falls_back_rather_than_mixing_twelve_months(tmp_path):
    """The net series without the first half of 2025 would fall back to 2025 as a whole,
    another twelve months than the filed line reads: the run-rate is read as before."""
    conn = _book(tmp_path, _merck())
    conn.execute("DELETE FROM financials WHERE metric = 'ResearchLessExpensedIprd'"
                 " AND period_end = '2025-06-30'")
    conn.commit()
    co = cost_structure.company(conn, 1, "MRK", 2025)
    assert co["rd"] == pytest.approx(15_789 - 7_669 + 22_333)
    assert co["rd_basis"] == "R&D, twelve months to 2026-06-30"


def test_an_anchor_year_with_in_process_rd_still_nets_it_without_spans(tmp_path):
    """Merck's 2024 carried $3,456mm. Valued at a 2024 anchor with the book's latest spans
    gone, the run-rate is 2024 less it, as before; with the spans, the net twelve months."""
    conn = _book(tmp_path, _merck())
    conn.execute("DELETE FROM financials WHERE period_end > '2024-12-31'")
    conn.execute("DELETE FROM financials WHERE metric = 'ResearchLessExpensedIprd'"
                 " AND period_type = 'YTD'")
    conn.commit()
    co = cost_structure.company(conn, 1, "MRK", 2024)
    assert co["rd"] == pytest.approx(17_938 - 3_456)
    assert co["rd_basis"] == "FY2024 R&D less $3,456mm of expensed acquired IPR&D"


def test_a_net_figure_above_the_filed_one_is_refused(tmp_path):
    """With 2024's in-process tag gone from the 10-K, the nine months of 2024 are netted by
    their $2,756mm and the year they sit in is not: twelve months to 2025-09-30 built that
    way read $19,243mm against $16,487mm filed, a deal added back. The filed line is read
    instead."""
    payload = _merck()
    us = payload["facts"]["us-gaap"]
    tag = "ResearchAndDevelopmentAssetAcquiredOtherThanThroughBusinessCombinationWrittenOff"
    us[tag]["units"]["USD"] = [e for e in us[tag]["units"]["USD"]
                               if not (e["fp"] == "FY" and e["end"] == "2024-12-31")]
    conn = _book(tmp_path, payload)
    conn.execute("DELETE FROM financials WHERE period_end > '2025-09-30'")
    conn.commit()
    net = cost_structure.trailing(conn, 1, "ResearchLessExpensedIprd")
    assert net["value"] == pytest.approx(17_938 - (13_354 - 2_756) + 11_903)
    co = cost_structure.company(conn, 1, "MRK", 2025)
    assert co["rd"] == pytest.approx(17_938 - 13_354 + 11_903)
    assert co["rd_basis"] == "R&D, twelve months to 2025-09-30"
