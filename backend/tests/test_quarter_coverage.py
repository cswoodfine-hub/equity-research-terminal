"""Quarter coverage (audit FR-1 of the accuracy plan, 2026-12-27): Johnson & Johnson's sales
schedule read, every results release of the last five quarters read, Roche's quarters
taken from its own workbook, and a check that names a company whose newest product
quarter is older than the results it has filed."""

from pathlib import Path

import openpyxl
import pytest

import asset_revenue as A
import db
import revenue_earnings as RE
import revenue_workbook as W
import roche

FIXTURES = Path(__file__).parent / "fixtures"
JNJ = (FIXTURES / "jnj_8k_q3_segment_sales.txt").read_text()
BRANDS = ["Darzalex", "Darzalex Faspro", "Tremfya", "Rybrevant / Lazcluze",
          "Simponi Simponi Aria", "IMBRUVICA", "Erleada", "Stelara", "Spravato",
          "Carvykti", "Tecvayli", "Talvey"]


# --- Johnson & Johnson's schedule ----------------------------------------------------------

def test_a_quarter_label_over_its_change_column_heads_the_table():
    """"THIRD QUARTER / % Change / 2026 2025 Reported Operational (1)": with the change
    column's title between the label and the years, no J&J sales page had a heading."""
    heads = [(period, end) for period, end, _year, _body in RE.tables(RE._clean(JNJ))]
    assert heads.count(("Q3", "2026-09-30")) == 2 and ("9M", "2026-09-30") in heads
    nine = RE._STACKED_SPAN.search("NINE MONTHS\n% Change\n2026 2025 Reported Operational (1)")
    assert RE._stacked_span_head(nine) == ("9M", "2026-09-30", 2026)
    # a label with nothing between it and its years is the old pattern's, read once
    assert not RE._STACKED_QUARTER.search("THIRD QUARTER\n2026 2025 Percent")


def test_each_product_is_its_worldwide_leg_where_the_legs_add_up():
    got = {brand: read["value"] / 1e6 for brand, read in RE.parse(JNJ, BRANDS).items()
           if read["period"] == "Q3"}
    assert got["Darzalex"] == 4239.0 and got["Tremfya"] == 2396.0
    assert got["Carvykti"] == 710.0 and got["Spravato"] == 624.0
    # printed in capitals and with slashes, matched to the book's own names
    assert got["Rybrevant / Lazcluze"] == 320.0 and got["Simponi Simponi Aria"] == 568.0
    # IMBRUVICA's legs print 145 and 420 against 563: two more than rounding allows
    assert "IMBRUVICA" not in got
    # a subcutaneous form J&J reports inside its franchise has no line of its own
    assert "Darzalex Faspro" not in got


def test_the_nine_months_are_read_as_a_year_to_date_and_never_as_a_quarter():
    nine = {brand: read["value"] / 1e6 for brand, read in RE.parse(JNJ, BRANDS).items()
            if read["period"] == RE.NINE_MONTHS}
    assert nine["IMBRUVICA"] == 1822.0


def test_a_franchise_line_is_not_a_product():
    quarter = next(body for period, _end, _year, body in RE.tables(RE._clean(JNJ))
                   if period == "Q3" and "DARZALEX" in body)
    blocks = RE.read_segment_blocks(quarter)
    assert blocks["ONCOLOGY"] == 7602.0 and blocks["DARZALEX"] == 4239.0
    assert "ONCOLOGY" not in RE.read_table(RE._clean(JNJ), ["Oncology drug"], None, "Q3")


def test_a_block_that_does_not_reconcile_or_stops_short_is_dropped():
    text = "PRODUCT\nUS 100 90\nIntl 50 40\nWW 160 130\nOTHER\nUS 10 9\nIntl 5 4\n"
    assert RE.read_segment_blocks(text) == {}
    assert RE.read_segment_blocks("PRODUCT\nUS 100\nIntl 50\nWW 150\n") == {"PRODUCT": 150.0}


# --- the results releases a run reads -------------------------------------------------------

def test_a_results_release_outside_the_newest_eight_exhibits_is_read(tmp_path):
    """Three July press releases pushed J&J's second-quarter release out of the eight
    newest exhibits the reader took, so its quarters were never stored."""
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'J&J')")
    for i, brand in enumerate(BRANDS, start=1):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                     " VALUES (?, 1, ?, ?)", (i, brand, brand.lower()))
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title)"
                 " VALUES (1, '8-K', '2026-10-13', 'r', 'Results of operations')")
    conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                 " section, char_count, text) VALUES (1, 'r', '8-K', '2026-10-13',"
                 " 'exhibit_2', ?, ?)", (len(JNJ), JNJ))
    for day in range(10):                      # ten newer press releases, no results
        acc = f"p{day}"
        conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession,"
                     " title) VALUES (1, '8-K', ?, ?, 'Other events')",
                     (f"2026-12-{day + 10:02d}", acc))
        conn.execute("INSERT INTO filing_sections (company_id, accession, form_type,"
                     " filed_date, section, char_count, text) VALUES (1, ?, '8-K', ?,"
                     " 'exhibit', 20, 'Media contact: none')", (acc, f"2026-12-{day + 10:02d}"))
    conn.commit()
    conn.close()
    got = RE.extract(path)
    conn = db.get_connection(path)
    rows = {r[0]: r[1] / 1e6 for r in conn.execute(
        "SELECT a.brand_name, r.value FROM asset_revenue r JOIN assets a ON a.id = r.asset_id"
        " WHERE r.period = 'Q3' AND r.fiscal_year = 2026")}
    conn.close()
    assert rows["Darzalex"] == 4239.0 and rows["Tremfya"] == 2396.0
    assert got["written"] >= 10
    # and a second run writes nothing more
    assert RE.extract(path)["written"] == 0


# --- Roche's workbook -----------------------------------------------------------------------

def _roche_rows():
    book = openpyxl.load_workbook(FIXTURES / "roche_group_financial_data.xlsx",
                                  read_only=True, data_only=True)
    return [list(row) for row in roche.cells(book[roche.PRODUCT_SHEET])]


def test_roche_quarters_are_taken_where_the_year_to_date_proves_them():
    records, notes = W.roche_quarters(_roche_rows())
    got = {(r["product"], r["fiscal_year"], r["period"]): r for r in records}
    assert not notes and len({r["product"] for r in records}) == 26
    assert got[("Ocrevus", 2026, "Q2")]["value"] == 1778e6
    assert got[("Ocrevus", 2026, "Q2")]["period_end"] == "2026-06-30"
    assert got[("Ocrevus", 2025, "Q4")]["value"] == 1820e6        # the year less nine months
    # the third quarter of 2026 is not in the fixture's sheet, and is not made up
    assert ("Ocrevus", 2026, "Q3") not in got
    assert all(r["unit"] == "CHF" and r["region"] is None for r in records)


def test_a_roche_quarter_the_year_to_date_contradicts_is_refused():
    rows = _roche_rows()
    title = next(i for i, row in enumerate(rows) if "Quarterly" in str(row[1]))
    ocrevus = next(i for i in range(title, len(rows)) if rows[i][0] == "Ocrevus")
    rows[ocrevus][2] += 50                                        # Q2 2025, now wrong
    records, notes = W.roche_quarters(rows)
    got = {(r["product"], r["fiscal_year"], r["period"]) for r in records}
    assert ("Ocrevus", 2025, "Q1") in got and ("Ocrevus", 2025, "Q2") not in got
    assert ("Ocrevus", 2025, "Q3") not in got                    # nothing after it either
    assert notes and "Ocrevus Q2 2025" in notes[0]


# --- the check ------------------------------------------------------------------------------

def _filer(tmp_path, quarters, filed=("10-Q", "2026-10-29", "10-Q")):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "c.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'XYZ', 'X')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (1, 1, 'A'),"
                 " (2, 1, 'B')")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title)"
                 " VALUES (1, ?, ?, 'acc', ?)", filed)
    for asset, year, period, end in quarters:
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end,"
                     " value, unit) VALUES (?, ?, ?, ?, 1e8, 'USD')", (asset, year, period, end))
    conn.commit()
    return conn


def test_a_report_covers_the_last_quarter_ended_before_it():
    assert A.reported_quarter("2026-10-29") == "2026-09-30"
    assert A.reported_quarter("2026-01-05") == "2025-09-30"      # a preliminary note
    assert A.reported_quarter("2026-02-04") == "2025-12-31"


def test_a_company_behind_its_filed_quarter_is_named(tmp_path):
    conn = _filer(tmp_path, [(1, 2025, "FY", None), (2, 2026, "Q2", "2026-06-30")])
    rows = A.quarters_behind(conn, "2026-12-27")
    assert rows == [{"ticker": "XYZ", "newest": "2026-06-30", "due": "2026-09-30",
                     "report": "10-Q acc, filed 2026-10-29", "selling": 2, "behind": 2,
                     "company_behind": True}]
    assert "1 companies have no product" in A.quarters_behind_line(rows)


def test_a_company_with_one_product_behind_is_counted_not_named(tmp_path):
    conn = _filer(tmp_path, [(1, 2026, "Q3", "2026-09-30"), (2, 2026, "Q2", "2026-06-30")])
    rows = A.quarters_behind(conn, "2026-12-27")
    assert rows[0]["company_behind"] is False and rows[0]["behind"] == 1


def test_nothing_is_due_inside_the_grace_or_from_a_report_that_is_not_one(tmp_path):
    conn = _filer(tmp_path, [(1, 2026, "Q2", "2026-06-30")])
    assert A.quarters_behind(conn, "2026-11-05") == []           # filed 7 days before
    conn = _filer(tmp_path / "x", [(1, 2026, "Q2", "2026-06-30")],
                  ("6-K", "2026-11-25", "GSK ANNOUNCES POSITIVE PHASE III EXDENSUR RESULTS"))
    assert A.quarters_behind(conn, "2026-12-27") == []
    conn = _filer(tmp_path / "y", [(1, 2026, "Q2", "2026-06-30")],
                  ("6-K", "2026-10-28", "3RD QUARTER RESULTS"))
    assert A.quarters_behind(conn, "2026-12-27")[0]["due"] == "2026-09-30"
