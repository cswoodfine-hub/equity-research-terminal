"""A company whose filings say no programme is left is worth its balance sheet, and only
one the register names: a nil enterprise value is otherwise a pipeline not yet modelled."""

import pytest

import breakpoints as B
import call_log
import db
import fair_value
import no_programme_left as NP

HEADER = ("ticker,state,stated_on,accession,quote,value_on,liq_as_of,liq_cash_musd,"
          "liq_liabilities_musd,liq_costs_low_musd,liq_costs_high_musd,liq_source,note\n")


def _register(tmp_path, *rows):
    path = tmp_path / "no_programme_left.csv"
    path.write_text("# a comment line\n" + HEADER + "".join(r + "\n" for r in rows),
                    encoding="utf-8")
    return path


def _shell(tmp_path, cash_musd=100.0, shares=50e6, close=1.0):
    """A company with no asset at all: cash, a stated nil of debt, a share count, a price."""
    path = str(tmp_path / "np.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'SHEL', 'Shell Bio')")
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, "
                 "period_end, value, unit) VALUES (1, 'WeightedAverageDilutedShares', 'FY', "
                 "2025, '2025-12-31', ?, 'USD')", (shares,))
    for metric, value in (("CashAndEquivalents", cash_musd * 1e6), ("TotalDebt", 0.0)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, "
                     "period_end, value, unit) VALUES (1, ?, 'instant', 2025, '2025-12-31', "
                     "?, 'USD')", (metric, value))
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source) "
                 "VALUES (1, '2026-01-05', ?, '1d', 't')", (close,))
    conn.commit()
    conn.close()
    return path


def test_the_newest_row_for_a_ticker_is_the_one_used_and_a_bad_choice_is_skipped(tmp_path):
    path = _register(
        tmp_path,
        'SHEL,wound down,2026-01-01,0001,"q",net_cash,2025-12-31,10,4,,,s,n',
        'SHEL,wound down,2026-01-01,0002,"q",liquidation,2026-03-31,9,4,1,2,s,n',
        'OTHR,wound down,2026-01-01,0003,"q",guess,2026-03-31,9,4,,,s,n')
    rows = NP.load(path)
    assert set(rows) == {"SHEL"}
    assert rows["SHEL"]["accession"] == "0002"
    assert rows["SHEL"]["costs_low"] == 1.0 and rows["SHEL"]["costs_high"] == 2.0


def test_liquidation_is_cash_less_liabilities_less_the_cost_range_floored_at_nil():
    row = {"cash": 94.8, "liabilities": 46.393, "costs_low": 15.0, "costs_high": 19.0,
           "liq_as_of": "2026-09-30"}
    got = NP.liquidation(row, 107.535856e6)
    assert got["low"] == pytest.approx((94.8 - 46.393 - 19.0) / 107.535856)
    assert got["high"] == pytest.approx((94.8 - 46.393 - 15.0) / 107.535856)
    assert got["mid"] == pytest.approx((got["low"] + got["high"]) / 2)
    # No cost stated: nothing deducted, and low equals high.
    same = NP.liquidation({**row, "costs_low": None, "costs_high": None}, 100e6)
    assert same["low"] == same["high"] == pytest.approx((94.8 - 46.393) / 100)
    # Liabilities above cash: nil, never a negative value a share, and it says so.
    under = NP.liquidation({**row, "cash": 25.951, "liabilities": 31.387,
                            "costs_low": None, "costs_high": None}, 265e6)
    assert under["low"] == under["mid"] == 0.0 and under["floored"]
    # Nothing to compute from.
    assert NP.liquidation({**row, "liabilities": None}, 1e6) is None
    assert NP.liquidation(row, None) is None


def test_an_unlisted_company_with_no_enterprise_value_is_still_refused(tmp_path, monkeypatch):
    path = _shell(tmp_path)
    monkeypatch.setattr(NP, "DATA", _register(tmp_path))
    got = fair_value.company(path, "SHEL", peers=[])
    assert got["ok"] is False
    assert "enterprise value" in got["reason"]


def test_a_listed_company_is_worth_its_net_cash_with_no_rating(tmp_path, monkeypatch):
    path = _shell(tmp_path, cash_musd=100.0, shares=50e6, close=1.0)
    monkeypatch.setattr(NP, "DATA", _register(
        tmp_path, 'SHEL,all programmes stopped,2026-01-02,0009,"q",net_cash,,,,,,,'))
    book = B.Book(path, "SHEL")
    assert book.ok and book.carry == 1.0 and book.no_programme["accession"] == "0009"
    got = fair_value.company(path, "SHEL", peers=[])
    assert got["ok"] is True
    assert got["equity_per_share"] == pytest.approx(2.0)
    assert [l["key"] for l in got["lenses"]] == ["net_cash_only"]
    assert got["rating"]["rating"] is None
    assert got["no_programme"]["value_on"] == "net_cash"


def test_a_liquidation_row_values_the_company_on_its_stated_figures(tmp_path, monkeypatch):
    path = _shell(tmp_path, cash_musd=100.0, shares=50e6, close=1.0)
    monkeypatch.setattr(NP, "DATA", _register(
        tmp_path,
        'SHEL,chapter 11,2026-01-02,0009,"q",liquidation,2026-03-31,90,40,5,15,s,n'))
    got = fair_value.company(path, "SHEL", peers=[])
    assert got["ok"] is True
    assert got["equity_per_share"] == pytest.approx((90 - 40 - 10) / 50)
    liquid = next(l for l in got["lenses"] if l["key"] == "liquidation")
    assert liquid["low"] == pytest.approx((90 - 40 - 15) / 50)
    assert liquid["high"] == pytest.approx((90 - 40 - 5) / 50)
    # The net cash lens is still shown beside it.
    assert next(l for l in got["lenses"] if l["key"] == "net_cash_only")["mid"] == \
        pytest.approx(2.0)


def test_none_names_the_company_and_states_no_value(tmp_path, monkeypatch):
    path = _shell(tmp_path)
    monkeypatch.setattr(NP, "DATA", _register(
        tmp_path,
        'SHEL,shell,2026-01-02,0009,"q",none,2025-12-31,26,31,,,s,liabilities exceed cash'))
    got = fair_value.company(path, "SHEL", peers=[])
    assert got["ok"] is False and got["equity_per_share"] is None
    assert "no value is stated: liabilities exceed cash" in got["reason"]
    assert {l["key"] for l in got["lenses"]} == {"net_cash_only", "liquidation"}


def test_the_call_log_records_a_listed_company_with_no_asset(tmp_path, monkeypatch):
    path = _shell(tmp_path)
    conn = db.get_connection(path)
    try:
        monkeypatch.setattr(NP, "DATA", _register(tmp_path))
        assert "SHEL" not in call_log.modelled_tickers(conn)
        monkeypatch.setattr(NP, "DATA", _register(
            tmp_path, 'SHEL,wound down,2026-01-02,0009,"q",net_cash,,,,,,,',
            'GONE,wound down,2026-01-02,0010,"q",net_cash,,,,,,,'))
        # Listed and in the book: recorded. Listed and not in the book: not.
        assert call_log.modelled_tickers(conn) == ["SHEL"]
    finally:
        conn.close()


def test_the_register_on_file_parses_and_cites_every_row():
    rows = NP.load()
    assert {"CRBU", "SGMOQ", "ADAPY"} <= set(rows)
    for row in rows.values():
        assert row["accession"] and row["quote"] and row["state"]
        if row["value_on"] == "liquidation":
            assert row["cash"] is not None and row["liabilities"] is not None
            assert row["liq_source"] and row["liq_as_of"]
