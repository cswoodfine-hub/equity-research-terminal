"""Interim reports the SEC's company-facts API stopped carrying, read from its data sets
(fsds_interim.py), and the bridge's reading of a half year's balance sheet.

What can go wrong: an amount in a second currency taken for the line, a period the API
already carries written over, an old 6-K written beside a filer the API still serves, a
figure a person read overwritten silently by a different one, and a half year's dividends
taken off twice. The income statement's half-year spans are written, so a half-year filer's
trailing twelve months run to its June report as a 10-Q filer's run to its quarter.
"""

import zipfile

import pytest

import db
import forecast_view
import fsds_interim as FI
import statements

TABLES = {
    "sub": ["adsh", "cik", "name", "form", "period", "fy", "fp", "filed"],
    "num": ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value",
            "footnote"],
}
SIX_K, TWENTY_F = "0001-26-000012", "0001-26-000004"


def _archive(directory, num_rows, sub_rows=None):
    def table(header, rows):
        return "\n".join("\t".join(r) for r in [header] + rows) + "\n"
    sub_rows = sub_rows or [
        [SIX_K, "222", "FILER AG", "6-K", "20260630", "2026", "Q2", "20260721"],
        [TWENTY_F, "222", "FILER AG", "20-F", "20251231", "2025", "FY", "20260204"],
        ["0009-26-000001", "999", "OTHER", "6-K", "20260630", "2026", "Q2", "20260721"]]
    path = directory / "fsds_2026q3.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("sub.txt", table(TABLES["sub"], sub_rows))
        archive.writestr("num.txt", table(TABLES["num"], num_rows))
        archive.writestr("pre.txt", "adsh\treport\tline\n")
    return directory


def _num(adsh, tag, ddate, qtrs, value, uom="USD", segments="", version="ifrs/2025"):
    return [adsh, tag, version, ddate, str(qtrs), uom, segments, "", f"{value:.4f}", ""]


NUM = [
    # the half year's balance sheet: borrowings in two lines, cash in two currencies
    _num(SIX_K, "CashAndCashEquivalents", "20260630", 0, 7616e6),
    _num(SIX_K, "CashAndCashEquivalents", "20260630", 0, 188e6, uom="EUR"),
    _num(SIX_K, "CashAndCashEquivalents", "20260630", 0, 214e6, segments="Currency=EUR;"),
    _num(SIX_K, "Assets", "20260630", 0, 122033e6),
    _num(SIX_K, "LongtermBorrowings", "20260630", 0, 14646e6),
    _num(SIX_K, "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", "20260630", 0,
         7026e6),
    # the half year's flows: dividends and the diluted count, and an income line
    _num(SIX_K, "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities",
         "20260630", 2, 9068e6),
    _num(SIX_K, "AdjustedWeightedAverageShares", "20260630", 2, 1915e6, uom="shares"),
    _num(SIX_K, "Revenue", "20260630", 2, 27521e6),
    # the comparative column, a period the API already carries
    _num(SIX_K, "CashAndCashEquivalents", "20251231", 0, 11435e6),
    # the annual report beside it
    _num(TWENTY_F, "CashAndCashEquivalents", "20251231", 0, 11435e6),
    _num(TWENTY_F, "Assets", "20251231", 0, 110949e6),
    _num(TWENTY_F, "AdjustedWeightedAverageShares", "20251231", 4, 1955e6, uom="shares"),
    # another filer, not asked for
    _num("0009-26-000001", "CashAndCashEquivalents", "20260630", 0, 1e6),
]


def test_the_data_sets_are_read_into_the_shape_the_api_gives(tmp_path):
    found = FI.facts_by_cik(["0000000222"], _archive(tmp_path, NUM))
    assert list(found) == ["222"]                    # the other filer was not asked for
    filer = found["222"]
    assert filer["interim"] == [{"adsh": SIX_K, "period": "2026-06-30",
                                 "filed": "2026-07-21"}]
    cash = filer["facts"]["ifrs-full"]["CashAndCashEquivalents"]["units"]
    # A fact with a dimension is left out, and so is an amount in a second currency:
    # argenx tags its cash as $3,584mm and as EUR 188mm, and the parser kept the euros.
    assert set(cash) == {"USD"}
    six_k = [e for e in cash["USD"] if e["accn"] == SIX_K and e["end"] == "2026-06-30"]
    assert six_k == [{"end": "2026-06-30", "val": 7616e6, "form": "6-K",
                      "filed": "2026-07-21", "accn": SIX_K}]
    # A span is given its first day from its length in quarters.
    dividends = filer["facts"]["ifrs-full"][
        "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities"]["units"]["USD"]
    assert dividends[0]["start"] == "2026-01-01" and dividends[0]["end"] == "2026-06-30"


def test_the_gaps_balance_sheet_bridge_flows_and_income_lines_are_written(tmp_path):
    found = FI.facts_by_cik(["222"], _archive(tmp_path, NUM))["222"]
    rows = {(r["metric"], r["period_end"], r["period_type"]): r
            for r in FI.rows_for(found, after="2025-12-31")}
    assert rows[("CashAndEquivalents", "2026-06-30", "instant")]["value"] == 7616e6
    assert rows[("TotalDebt", "2026-06-30", "instant")]["value"] == 21672e6
    assert rows[("DividendsPaid", "2026-06-30", "YTD")]["value"] == 9068e6
    assert rows[("DividendsPaid", "2026-06-30", "YTD")]["fiscal_period"] == "6M"
    assert rows[("WeightedAverageDilutedShares", "2026-06-30", "YTD")]["value"] == 1915e6
    assert all(r["accession"] == SIX_K for r in rows.values())
    # The half year's revenue, a six-month span: the trailing twelve months and the
    # year-one check read it beside the API's first half of 2025.
    revenue = rows[("Revenues", "2026-06-30", "YTD")]
    assert (revenue["value"], revenue["fiscal_period"]) == (27521e6, "6M")
    # Nothing dated on or before the API's newest sheet is written.
    assert not any(end <= "2025-12-31" for _, end, _ in rows)


def _book(tmp_path):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, cik) VALUES (1, 'NVS', 'Filer', '222')")
    conn.execute("INSERT INTO companies (id, ticker, name, cik) VALUES (2, 'OLD', 'Old', '333')")
    for cid, end in ((1, "2025-12-31"), (2, "2026-09-30")):
        conn.execute("INSERT INTO financials (company_id, metric, period_end, period_type,"
                     " value, unit, fiscal_year, source) VALUES (?, 'CashAndEquivalents', ?,"
                     " 'instant', 1.0, 'USD', 2025, 'edgar_companyfacts')", (cid, end))
    # a row a person read off the half year's report, at a different figure
    conn.execute("INSERT INTO financials (company_id, metric, period_end, period_type, value,"
                 " unit, fiscal_year, source) VALUES (1, 'TotalDebt', '2026-06-30', 'instant',"
                 " 20000e6, 'USD', 2026, 'filing')")
    conn.commit()
    return conn


def test_the_gap_is_filled_and_a_hand_row_that_differs_is_named(tmp_path):
    rows = NUM + [_num("0003-23-000001", "CashAndCashEquivalents", "20230331", 0, 5e6)]
    subs = [[SIX_K, "222", "FILER AG", "6-K", "20260630", "2026", "Q2", "20260721"],
            [TWENTY_F, "222", "FILER AG", "20-F", "20251231", "2025", "FY", "20260204"],
            # a filer the API still serves, with a 6-K from before it moved to 10-Q
            ["0003-23-000001", "333", "OLD INC", "6-K", "20230331", "2023", "Q1", "20230504"]]
    conn = _book(tmp_path)
    got = FI.store(conn, _archive(tmp_path, rows, subs))
    assert got["filers"] == ["NVS"]                  # nothing after OLD's newest API sheet
    stored = {r["metric"]: r for r in conn.execute(
        "SELECT metric, value, source, accession FROM financials WHERE company_id = 1"
        " AND period_end = '2026-06-30'")}
    assert stored["CashAndEquivalents"]["value"] == 7616e6
    assert stored["CashAndEquivalents"]["source"] == "sec_fsds"
    assert stored["CashAndEquivalents"]["accession"] == SIX_K
    # the filer's own tagged figure stands over a hand row, and the difference is named
    assert stored["TotalDebt"]["value"] == 21672e6
    (diff,) = got["differs"]
    assert (diff["ticker"], diff["metric"], diff["was"], diff["filed"]) == (
        "NVS", "TotalDebt", 20000e6, 21672e6)
    # the API's own rows are never written over
    assert conn.execute("SELECT value FROM financials WHERE company_id = 1 AND period_end ="
                        " '2025-12-31'").fetchone()["value"] == 1.0
    assert conn.execute("SELECT COUNT(*) FROM financials WHERE company_id = 2").fetchone()[0] == 1
    conn.close()


def test_ifrs_diluted_counts_are_read_under_the_element_that_exists():
    """IAS 33's diluted count is AdjustedWeightedAverageShares. The name the line read
    before is in no release of the taxonomy, so every IFRS filer fell to its cover count:
    argenx's 61.88mm in issue against 66.03mm diluted, GSK's 4,315mm in issue, treasury
    shares included, against 4,117mm (audit BS-5)."""
    names = [n for _, n in statements.LINES_BY_KEY["WeightedAverageDilutedShares"].candidates]
    assert names == ["WeightedAverageNumberOfDilutedSharesOutstanding",
                     "AdjustedWeightedAverageShares"]


# --- the divisor and the dividends on a half year's balance sheet ----------------------------
def _company(tmp_path, rows, currency="USD"):
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency) VALUES"
                 " (1, 'AAA', 'A', ?)", (currency,))
    for metric, ptype, end, value, months in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, period_end,"
                     " value, unit, fiscal_year, fiscal_period) VALUES (1, ?, ?, ?, ?, 'USD',"
                     " ?, ?)", (metric, ptype, end, value, int(end[:4]), months))
    conn.commit()
    return conn


def test_a_half_years_count_is_read_where_no_quarter_ends_on_its_day(tmp_path):
    conn = _company(tmp_path, [
        ("WeightedAverageDilutedShares", "FY", "2025-12-31", 66.03e6, "12M"),
        ("WeightedAverageDilutedShares", "YTD", "2026-06-30", 64.41e6, "6M")])
    metric, row, _ = forecast_view.share_count_pick(conn, 1)
    assert (row["period_type"], row["value"]) == ("YTD", 64.41e6)
    # where a quarter ends on the same day, the quarter is read, as before
    conn.execute("INSERT INTO financials (company_id, metric, period_type, period_end, value,"
                 " unit, fiscal_year, fiscal_period) VALUES (1, 'WeightedAverageDilutedShares',"
                 " 'Q', '2026-06-30', 64.9e6, 'shares', 2026, '3M')")
    assert forecast_view.share_count_pick(conn, 1)[1]["period_type"] == "Q"
    conn.close()


@pytest.mark.parametrize("paid_by_june, expected", [
    (9068.0, 0.0),             # Novartis: the year's dividend paid in March, nothing to come
    (3288.0, 4971.0 - 3288.0),  # AstraZeneca: two-thirds in March, the rest in September
])
def test_a_half_years_balance_sheet_takes_off_only_the_dividends_still_to_come(
        tmp_path, paid_by_june, expected):
    yearly = 4971.0 if paid_by_june < 4971.0 else 7818.0
    conn = _company(tmp_path, [("DividendsPaid", "YTD", "2026-06-30", paid_by_june * 1e6, "6M")])
    got = forecast_view._dividends_after(conn, 1, yearly, "2026-06-30", "2026-12-24")
    assert got == pytest.approx(expected)
    conn.close()


def test_the_time_rule_stands_without_a_half_years_dividends_and_past_the_year_end(tmp_path):
    conn = _company(tmp_path, [("DividendsPaid", "YTD", "2026-09-30", 8000e6, "9M")])
    years = forecast_view._years_between("2026-09-30", "2026-12-24")
    # a quarterly payer's nine months: the time rule, as before
    assert forecast_view._dividends_after(conn, 1, 10000.0, "2026-09-30", "2026-12-24") == \
        pytest.approx(10000.0 * years)
    # a year-end balance sheet: a year of dividends to a close a year on
    assert forecast_view._dividends_after(conn, 1, 7818.0, "2025-12-31", "2026-12-24") == \
        pytest.approx(7818.0 * forecast_view._years_between("2025-12-31", "2026-12-24"))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, period_end, value,"
                 " unit, fiscal_year, fiscal_period) VALUES (1, 'DividendsPaid', 'YTD',"
                 " '2026-06-30', 9068e6, 'USD', 2026, '6M')")
    # a close in the next year: nothing more this year, then the full rate from January
    assert forecast_view._dividends_after(conn, 1, 7818.0, "2026-06-30", "2027-03-31") == \
        pytest.approx(7818.0 * forecast_view._years_between("2026-12-31", "2027-03-31"))
    assert forecast_view._dividends_after(conn, 1, None, "2026-06-30", "2026-12-24") == 0.0
    conn.close()
