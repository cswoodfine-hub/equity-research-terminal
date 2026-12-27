"""The balance sheet is one date: every stock line is read on the cash line's date."""

import db
import cashflow


def _company(tmp_path, rows):
    path = str(tmp_path / "cf.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'INCY', 'Incyte')")
    for metric, ptype, fy, end, value in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type,"
                     " fiscal_year, period_end, value, unit) VALUES (1, ?, ?, ?, ?, ?, 'USD')",
                     (metric, ptype, fy, end, value))
    conn.commit(); conn.close()
    return path


def test_a_stale_debt_row_is_not_netted_against_this_years_cash(tmp_path, monkeypatch):
    """Incyte's latest TotalDebt row was a 2018 figure of 19bn. On a 2026 balance
    sheet with no debt line, net debt is left empty rather than guessed, the rule
    every ratio here follows, and the basis names the missing line."""
    path = _company(tmp_path, [
        ("Revenues", "FY", 2025, "2025-12-31", 1000e6),
        ("CashAndEquivalents", "instant", 2026, "2026-03-31", 3461e6),
        ("ShortTermInvestments", "instant", 2024, "2024-09-30", 467e6),
        ("TotalDebt", "instant", 2018, "2018-12-31", 19094e6)])
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    got = cashflow.build_cashflow(path, "INCY")
    assert got["net_debt"] is None
    assert got["inputs"]["balance_sheet_as_of"] == "2026-03-31"
    assert got["inputs"]["cash"] == 3461e6
    assert got["inputs"]["cash_lines"] == ["CashAndEquivalents"]   # the 2024 line is not this sheet
    assert got["inputs"]["total_debt"] is None
    assert got["inputs"]["debt_basis"].startswith("no debt line filed")


def test_debt_within_a_year_of_the_cash_date_still_counts(tmp_path):
    path = _company(tmp_path, [
        ("Revenues", "FY", 2025, "2025-12-31", 1000e6),
        ("CashAndEquivalents", "instant", 2026, "2026-06-30", 500e6),
        ("ShortTermInvestments", "instant", 2026, "2026-06-30", 100e6),
        ("TotalDebt", "instant", 2025, "2025-12-31", 900e6)])
    got = cashflow.build_cashflow(path, "INCY")
    assert got["net_debt"] == 300e6
    assert got["inputs"]["debt_as_of"] == "2025-12-31"
    # Counted, and said to be old: six months is more than a quarter (audit BS-1).
    assert got["inputs"]["debt_age_days"] == 181
    assert got["inputs"]["debt_basis"] == (
        "filed, at 2025-12-31: 181 days before the balance sheet")


def test_a_debt_line_a_quarter_old_or_newer_is_plainly_filed(tmp_path):
    """One report behind is ordinary: a filer whose newest quarter's borrowings a person
    has not read yet, or a 52-week filer whose quarter is 91 days."""
    rows = [("Revenues", "FY", 2025, "2025-12-31", 1000e6),
            ("CashAndEquivalents", "instant", 2026, "2026-09-30", 500e6)]
    quarter_old = cashflow.build_cashflow(_company(tmp_path, rows + [
        ("TotalDebt", "instant", 2026, "2026-06-30", 900e6)]), "INCY")
    assert quarter_old["inputs"]["debt_basis"] == "filed"
    assert quarter_old["inputs"]["debt_age_days"] == 92
    (tmp_path / "same").mkdir()
    same_day = cashflow.build_cashflow(_company(tmp_path / "same", rows + [
        ("TotalDebt", "instant", 2026, "2026-09-30", 900e6)]), "INCY")
    assert same_day["inputs"]["debt_basis"] == "filed"
    assert same_day["inputs"]["debt_age_days"] == 0


def test_long_term_marketable_securities_count_as_cash(tmp_path, monkeypatch):
    """Vertex describes $13.6bn of cash and marketable securities, $5.8bn of it long-term;
    counting only the short-term part left $5.8bn off the balance sheet."""
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    path = _company(tmp_path, [
        ("Revenues", "FY", 2025, "2025-12-31", 12001.3e6),
        ("CashAndEquivalents", "instant", 2026, "2026-06-30", 6143.5e6),
        ("ShortTermInvestments", "instant", 2026, "2026-06-30", 1708.9e6),
        ("MarketableSecuritiesNoncurrent", "instant", 2026, "2026-06-30", 5789.1e6),
        ("LongTermInvestments", "instant", 2026, "2026-06-30", 999e6),
        ("TotalDebt", "instant", 2026, "2026-06-30", 0.0)])
    got = cashflow.build_cashflow(path, "INCY")
    assert got["inputs"]["cash"] == 13641.5e6
    assert got["inputs"]["cash_lines"] == ["CashAndEquivalents", "ShortTermInvestments", "MarketableSecuritiesNoncurrent"]


def test_debt_is_nil_only_on_the_date_a_filer_states_no_borrowings(tmp_path, monkeypatch):
    stated = tmp_path / "no_borrowings.csv"
    stated.write_text("# c\nticker,as_of,accession,quote,note\n"
                      "INCY,2026-06-30,0000879169-26-000056,\"As of June 30, 2026, we had no outstanding borrowings\",\n")
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", stated)
    path = _company(tmp_path, [
        ("Revenues", "FY", 2025, "2025-12-31", 1000e6),
        ("CashAndEquivalents", "instant", 2026, "2026-06-30", 3500e6)])
    got = cashflow.build_cashflow(path, "INCY")
    assert got["net_debt"] == -3500e6 and got["inputs"]["total_debt"] == 0.0
    assert "0000879169-26-000056" in got["inputs"]["debt_basis"]
    assert got["inputs"]["debt_age_days"] == 0
    stated.write_text("ticker,as_of,accession,quote,note\nINCY,2026-03-31,a,q,\n")
    assert cashflow.build_cashflow(path, "INCY")["net_debt"] is None


def test_long_term_investments_count_as_cash_only_where_a_filing_says_they_are_bonds(
        tmp_path, monkeypatch):
    """Krystal tags its bonds held beyond a year as long-term investments, the tag that
    carries Lilly's equity stakes. A register row quoting the note reads them as cash from
    the balance sheet it was read on; a filer with no row, or a sheet before the row, does
    not."""
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    register = tmp_path / "lti.csv"
    register.write_text("# bonds\nticker,as_of,accession,caption,quote,note\n"
                        "INCY,2026-06-30,0001,Long-term investments,\"corporate bonds\",\n")
    monkeypatch.setattr(cashflow, "LONG_TERM_AS_CASH", register)
    rows = [("Revenues", "FY", 2025, "2025-12-31", 300e6),
            ("CashAndEquivalents", "instant", 2026, "2026-09-30", 462.8e6),
            ("ShortTermInvestments", "instant", 2026, "2026-09-30", 449.0e6),
            ("LongTermInvestments", "instant", 2026, "2026-09-30", 282.3e6)]
    got = cashflow.build_cashflow(_company(tmp_path, rows), "INCY")
    assert got["inputs"]["cash"] == 462.8e6 + 449.0e6 + 282.3e6
    assert got["inputs"]["cash_lines"][-1] == "LongTermInvestments"
    register.write_text("ticker,as_of,accession,caption,quote,note\n"
                        "INCY,2026-12-31,0001,Long-term investments,\"bonds\",\n")
    got = cashflow.build_cashflow(str(tmp_path / "cf.db"), "INCY")
    assert "LongTermInvestments" not in got["inputs"]["cash_lines"]


def test_a_tagged_long_term_marketable_line_wins_over_the_register(tmp_path, monkeypatch):
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    register = tmp_path / "lti.csv"
    register.write_text("ticker,as_of,accession,caption,quote,note\n"
                        "INCY,2026-06-30,0001,Long-term investments,bonds,\n")
    monkeypatch.setattr(cashflow, "LONG_TERM_AS_CASH", register)
    got = cashflow.build_cashflow(_company(tmp_path, [
        ("Revenues", "FY", 2025, "2025-12-31", 300e6),
        ("CashAndEquivalents", "instant", 2026, "2026-09-30", 100e6),
        ("MarketableSecuritiesNoncurrent", "instant", 2026, "2026-09-30", 50e6),
        ("LongTermInvestments", "instant", 2026, "2026-09-30", 50e6)]), "INCY")
    assert got["inputs"]["cash"] == 150e6


def test_long_term_securities_that_cannot_fit_outside_current_assets_are_not_added(tmp_path, monkeypatch):
    """Ionis's notes tag $560.9mm of its debt securities as non-current at 2026-09-30, and
    its balance sheet (10-Q 0000874015-26-000271) shows them inside short-term investments:
    total assets $2,912.6mm less current assets $2,361.5mm leaves $551.1mm, $162.1mm of it
    plant. Added to the $1,587.6mm of short-term investments they were counted twice."""
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    rows = [("Revenues", "FY", 2025, "2025-12-31", 900e6),
            ("CashAndEquivalents", "instant", 2026, "2026-09-30", 296.303e6),
            ("ShortTermInvestments", "instant", 2026, "2026-09-30", 1587.604e6),
            ("MarketableSecuritiesNoncurrent", "instant", 2026, "2026-09-30", 560.9e6),
            ("Assets", "instant", 2026, "2026-09-30", 2912.590e6),
            ("TotalCurrentAssets", "instant", 2026, "2026-09-30", 2361.501e6),
            ("PropertyPlantAndEquipmentNet", "instant", 2026, "2026-09-30", 162.059e6),
            ("TotalDebt", "instant", 2026, "2026-09-30", 1324.263e6)]
    got = cashflow.build_cashflow(_company(tmp_path, rows), "INCY")
    assert got["inputs"]["cash"] == 296.303e6 + 1587.604e6
    assert got["inputs"]["cash_lines"] == ["CashAndEquivalents", "ShortTermInvestments"]
    assert got["inputs"]["long_term_securities_in_current_assets"] == 560.9e6


def test_long_term_securities_on_the_balance_sheet_still_count(tmp_path, monkeypatch):
    """Altimmune's $214.8mm of long-term investments at 2026-09-30 is a line of its own:
    $219.9mm of its assets sit outside current assets. And where the totals are not on
    file nothing is refused."""
    monkeypatch.setattr(cashflow, "NO_BORROWINGS", tmp_path / "none.csv")
    rows = [("Revenues", "FY", 2025, "2025-12-31", 1e6),
            ("CashAndEquivalents", "instant", 2026, "2026-09-30", 60e6),
            ("ShortTermInvestments", "instant", 2026, "2026-09-30", 200e6),
            ("MarketableSecuritiesNoncurrent", "instant", 2026, "2026-09-30", 214.8e6),
            ("TotalDebt", "instant", 2026, "2026-09-30", 35e6)]
    (tmp_path / "bare").mkdir()
    bare = cashflow.build_cashflow(_company(tmp_path / "bare", rows), "INCY")
    assert bare["inputs"]["cash"] == 474.8e6
    assert bare["inputs"]["long_term_securities_in_current_assets"] == 0.0
    fitted = cashflow.build_cashflow(_company(tmp_path, rows + [
        ("Assets", "instant", 2026, "2026-09-30", 496.0e6),
        ("TotalCurrentAssets", "instant", 2026, "2026-09-30", 276.1e6),
        ("PropertyPlantAndEquipmentNet", "instant", 2026, "2026-09-30", 0.1e6)]), "INCY")
    assert fitted["inputs"]["cash"] == 474.8e6
    assert "MarketableSecuritiesNoncurrent" in fitted["inputs"]["cash_lines"]
