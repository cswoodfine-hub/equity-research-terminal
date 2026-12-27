"""Cash raised and shares issued after the balance sheet and share count (issued_after.py).

What can go wrong: the cash counted without the shares or the shares without the cash,
either half counted twice once a later filing holds it, a raise taken both from the
register and from the filing text, or a row nobody can check against a filing being read.
"""

import csv
import pathlib

import db
import forecast_view
import issued_after as I

HEAD = "ticker,security,closed,proceeds_usd,common_shares,in_count_from,source,quote,note\n"


def _register(tmp_path, *lines):
    path = tmp_path / "issued.csv"
    path.write_text("# a comment line\n" + HEAD + "".join(l + "\n" for l in lines))
    return path


PREFERRED = 'AAA,convertible preferred,2026-10-05,2000000000,108955369,,acc,"closed on October 5",'
COMMON = 'AAA,common stock,2026-07-10,405000000,21045000,2026-07-10,acc,"closed July 10",'


def test_the_proceeds_lapse_when_a_balance_sheet_dated_after_the_closing_arrives(tmp_path):
    path = _register(tmp_path, PREFERRED)
    assert I.cash("AAA", "2026-09-30", path)["total"] == 2_000_000_000
    assert I.cash("aaa", "2026-09-30", path)["total"] == 2_000_000_000
    assert I.cash("AAA", "2026-12-31", path)["total"] is None       # the cash is in it now
    assert I.cash("AAA", "2026-10-05", path)["total"] is None       # dated on the closing
    assert I.cash("AAA", None, path) == {"total": None, "rows": []}
    assert I.cash("BBB", "2026-09-30", path)["total"] is None


def test_an_unconverted_security_stays_in_the_divisor_until_its_conversion_is_entered(tmp_path):
    path = _register(tmp_path, PREFERRED)
    for end in ("2026-09-30", "2026-12-31", "2027-12-31", None):
        assert I.shares("AAA", end, path)["total"] == 108_955_369, end
    done = _register(tmp_path, PREFERRED.replace(",,acc,", ",2027-03-15,acc,"))
    assert I.shares("AAA", "2026-12-31", done)["total"] == 108_955_369
    assert I.shares("AAA", "2027-03-31", done)["total"] is None     # the count holds them


def test_common_stock_leaves_the_divisor_once_a_count_ends_after_it_closed(tmp_path):
    path = _register(tmp_path, COMMON)
    assert I.shares("AAA", "2026-06-30", path)["total"] == 21_045_000
    assert I.shares("AAA", "2026-09-30", path)["total"] is None
    assert I.month_closed("AAA", path) == {"2026-07"}


def test_a_row_that_cannot_be_checked_against_a_filing_is_not_read(tmp_path):
    path = _register(tmp_path,
                     'AAA,no quote,2026-10-05,1000,1000,,acc,,',
                     'AAA,no day,2026-10,1000,1000,,acc,"q",',
                     ',no ticker,2026-10-05,1000,1000,,acc,"q",')
    assert I.rows(path) == []
    assert I.rows(tmp_path / "absent.csv") == []


def test_the_divisor_adds_the_shares_the_filed_count_does_not_hold(tmp_path, monkeypatch):
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'AAA', 'A', 'USD')")
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2026-09-30', 'Q',"
        " 'WeightedAverageDilutedShares', 798197278, 'shares', 2026, 'Q3')")
    conn.commit()
    monkeypatch.setattr(I, "DATA", tmp_path / "none.csv")
    assert forecast_view._diluted_shares(conn, 1) == 798_197_278
    monkeypatch.setattr(I, "DATA", _register(tmp_path, PREFERRED))
    assert forecast_view._diluted_shares(conn, 1) == 798_197_278 + 108_955_369
    conn.close()


def test_every_row_on_file_quotes_its_filing_and_is_a_whole_issue():
    """The shipped register: each row dated to a day, with proceeds, shares, a source and
    the filing's own words."""
    with I.DATA.open(newline="", encoding="utf-8") as handle:
        raw = list(csv.DictReader(l for l in handle if not l.lstrip().startswith("#")))
    read = I.rows()
    assert len(read) == len(raw) >= 1
    for r in read:
        assert r["proceeds_usd"] and r["common_shares"] and r["source"] and r["quote"], r
        assert r["closed"] < "2100" and len(r["closed"]) == 10
    summit = [r for r in read if r["ticker"] == "SMMT"][0]
    assert summit["common_shares"] == 108_955_369 and summit["proceeds_usd"] == 2e9
    assert round(summit["proceeds_usd"] / summit["common_shares"], 4) == 18.3561
    assert not pathlib.Path(I.DATA).read_text(encoding="utf-8").count("—")


def test_the_register_counts_penny_warrants_as_shares_and_dates_what_a_filer_counts():
    """Two rows of the register itself (audit BS-7, BS-8). Vor's 2025 Warrants, $0.002 a
    share with no expiry, are outside its weighted count and are shares in all but name:
    counted as converted, its 2025 proceeds long in the balance sheet, where they were a
    claim at the market's price.
    Vaxcyte counts its pre-funded warrants in its weighted average from issue, so its row
    ends at the closing like its common stock."""
    vor = [r for r in I.for_company("VOR") if "2025 Warrants" in r["security"]]
    assert len(vor) == 1 and vor[0]["common_shares"] == 31_172_260
    assert vor[0]["in_count_from"] == "" and vor[0]["closed"] == "2025-06-27"
    assert I.shares("VOR", "2026-09-30")["total"] == 31_172_260
    assert I.cash("VOR", "2026-09-30")["total"] is None        # raised in 2025: in the sheet
    assert I.shares("PCVX", "2026-09-30")["total"] == 8_984_375  # both rows, before the closing
    assert I.shares("PCVX", "2026-12-31")["total"] is None       # and neither after it
