"""The bridge's inputs against the filed face (bridge_check.py, audit SC-6)."""

import zipfile

import pytest

import bridge_check
import db


def _archive(directory):
    def table(header, rows):
        return "\n".join("\t".join(r) for r in [header] + rows) + "\n"
    adsh = "0001-26-000001"
    sub = table(["adsh", "cik", "name", "form", "period", "fy", "fp", "filed"],
                [[adsh, "111", "FILER", "10-Q", "20260630", "2026", "Q2", "20260730"]])
    pre = table(["adsh", "report", "line", "stmt", "inpth", "rfile", "tag", "version",
                 "plabel", "negating"],
                [[adsh, "2", str(i), "BS", "0", "H", tag, "us-gaap/2025", label, "0"]
                 for i, (tag, label) in enumerate([
                     ("CashAndCashEquivalentsAtCarryingValue", "Cash and cash equivalents"),
                     ("OtherShortTermInvestments", "Short-term investments"),
                     ("AvailableForSaleSecuritiesDebtSecuritiesCurrent", "of which debt"),
                     ("LongTermDebtCurrent", "Current portion of long-term debt"),
                     ("LongTermDebtNoncurrent", "Long-term debt")], start=1)])
    num = table(["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg",
                 "value", "footnote"],
                [[adsh, tag, "us-gaap/2025", "20260630", "0", "USD", "", "", f"{v:.4f}", ""]
                 for tag, v in [("CashAndCashEquivalentsAtCarryingValue", 1000e6),
                                ("OtherShortTermInvestments", 500e6),
                                ("AvailableForSaleSecuritiesDebtSecuritiesCurrent", 300e6),
                                ("LongTermDebtCurrent", 100e6),
                                ("LongTermDebtNoncurrent", 900e6)]])
    with zipfile.ZipFile(directory / "fsds_2026q3.zip", "w") as archive:
        archive.writestr("sub.txt", sub)
        archive.writestr("pre.txt", pre)
        archive.writestr("num.txt", num)
    return directory


def _book(tmp_path, rows):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, cik) VALUES (1, 'AAA', 'A', '111')")
    for metric, value, source in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_end, period_type,"
                     " value, unit, fiscal_year, source) VALUES (1, ?, '2026-06-30', 'instant',"
                     " ?, 'USD', 2026, ?)", (metric, value, source))
    conn.commit()
    conn.close()
    return path


def test_the_books_debt_and_cash_are_set_against_the_filed_face(tmp_path):
    """Pfizer's pattern: the book read the debt securities inside the face's short-term
    investments line for the whole line, and its debt line without the current portion."""
    path = _book(tmp_path, [("CashAndEquivalents", 1000e6, "edgar_companyfacts"),
                            ("ShortTermInvestments", 300e6, "edgar_companyfacts"),
                            ("TotalDebt", 900e6, "edgar_companyfacts")])
    (tmp_path / "x").mkdir()
    got = bridge_check.run(path, _archive(tmp_path / "x"), equity={"AAA": 10_000.0})
    (row,) = got["rows"]
    assert (row["face_date"], row["form"]) == ("2026-06-30", "10-Q")
    assert row["cash_filed"] == pytest.approx(1500.0) and row["debt_filed"] == pytest.approx(1000.0)
    # 200 of cash too little and 100 of debt too little: equity 100 too low
    assert row["equity_effect_usd_mm"] == pytest.approx(-200.0 + 100.0)
    assert got["metric"] == pytest.approx(100.0 / 10_000.0)


def test_a_row_read_off_the_filing_counts_as_filed(tmp_path):
    path = _book(tmp_path, [("CashAndEquivalents", 1000e6, "edgar_companyfacts"),
                            ("ShortTermInvestments", 500e6, "edgar_companyfacts"),
                            ("TotalDebt", 950e6, "filing")])
    (tmp_path / "x").mkdir()
    got = bridge_check.run(path, _archive(tmp_path / "x"), equity={"AAA": 10_000.0})
    assert got["rows"][0]["equity_effect_usd_mm"] == pytest.approx(0.0)
    assert got["metric"] == 0.0 and got["worst"] == []
