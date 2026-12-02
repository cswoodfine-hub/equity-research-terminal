"""An rNPV in the accounts' currency, read against a price quoted in dollars.

Sanofi keeps its books in euro and its depositary share trades in New York at half an
ordinary share. Dividing the euro rNPV by ordinary shares got both of those wrong at
once and put 61 next to a price of 44, a number that looked like an answer and was not
comparable to anything. Two conversions stand between an rNPV and the price, and the
per-share divisor carries both.
"""

import db
import forecast_view

MM = 1e6


def _company(tmp_path, ticker, currency, *, shares, per_adr=None, rate=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = str(tmp_path / f"{ticker}.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, ?, ?, ?)", (ticker, ticker, currency))
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2025-12-31', 'FY',"
        " 'WeightedAverageDilutedShares', ?, 'shares', 2025, 'FY')", (shares,))
    # A fresh database already carries the shipped ratios and rates, so the test states
    # its own rather than adding to them.
    conn.execute("DELETE FROM adr_ratios WHERE ticker = ?", (ticker,))
    conn.execute("DELETE FROM fx_rates WHERE base = ?", (currency,))
    if per_adr is not None:
        conn.execute("INSERT INTO adr_ratios (ticker, ordinary_per_adr) VALUES (?, ?)",
                     (ticker, per_adr))
    if rate is not None:
        conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of)"
                     " VALUES (?, 'USD', ?, '2026-09-01')", (currency, rate))
    conn.commit()
    return conn


def test_a_dollar_filer_divides_by_its_own_shares(tmp_path):
    conn = _company(tmp_path / "usd", "VRTX", "USD", shares=258e6)
    assert forecast_view._diluted_shares(conn, 1) == 258e6


def test_a_euro_rnpv_is_read_against_the_dollar_price(tmp_path):
    """Sanofi: 1,219mm ordinary shares, two to the ADS, euro worth 1.159 dollars. An
    rNPV of 74,881mm euro is 35.59 dollars a share, not 61.41 euro of nothing."""
    conn = _company(tmp_path / "eur", "SNY", "EUR",
                    shares=1_219_427_096, per_adr=0.5, rate=1.159)
    divisor = forecast_view._diluted_shares(conn, 1)
    assert round(74_881 * MM / divisor, 2) == 35.59


def test_the_depositary_ratio_runs_both_ways(tmp_path):
    """GSK's ADS is two ordinary shares and AstraZeneca's is half of one, so the same
    mistake overstates one company and understates the other."""
    gsk = forecast_view._diluted_shares(
        _company(tmp_path / "gbp", "GSK", "GBP",
                 shares=4_315_445_026, per_adr=2.0, rate=1.0), 1)
    azn = forecast_view._diluted_shares(
        _company(tmp_path / "azn", "AZN", "USD",
                 shares=1_564_678_899, per_adr=0.5), 1)
    assert round(gsk) == 2_157_722_513
    assert round(azn) == 3_129_357_798


def test_a_rate_that_is_not_on_file_gives_no_per_share_figure(tmp_path):
    """An rNPV in kroner divided by shares is not a figure in dollars, and printing it
    beside a dollar price would be worse than printing nothing."""
    conn = _company(tmp_path / "dkk", "NVO", "DKK", shares=4_447_850_630, per_adr=1.0)
    assert forecast_view._diluted_shares(conn, 1) is None


def test_a_weighted_average_tagged_in_thousands_loses_to_the_cover_page_count(tmp_path):
    """A weighted average and a cover-page count are the same company's shares and never
    differ by more than an issuance. Iovance tags 450,189 against 452,971,432 outstanding,
    and dividing by the smaller put its cash at $833 a share against a $9.56 close."""
    path = str(tmp_path / "scale.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'IOVA', 'Iovance', 'USD')")
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2025-12-31', 'FY',"
        " 'WeightedAverageDilutedShares', 450189, 'shares', 2025, 'FY')")
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2026-07-29', 'instant',"
        " 'SharesOutstanding', 452971432, 'shares', 2026, 'Q3')")
    conn.commit()
    metric, row, scaled = forecast_view.share_count_pick(conn, 1)
    assert metric == "SharesOutstanding" and scaled
    assert row["value"] == 452971432


def test_the_weighted_average_still_wins_where_both_are_share_counts(tmp_path):
    """The guard is for a scale mismatch, not a preference: an issuance moves the two
    apart by a fraction and the weighted average remains the better divisor."""
    path = str(tmp_path / "normal.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'AAAA', 'Normal', 'USD')")
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2025-12-31', 'FY',"
        " 'WeightedAverageDilutedShares', 100e6, 'shares', 2025, 'FY')")
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2026-06-30', 'instant',"
        " 'SharesOutstanding', 130e6, 'shares', 2026, 'Q2')")
    conn.commit()
    metric, _, scaled = forecast_view.share_count_pick(conn, 1)
    assert metric == "WeightedAverageDilutedShares" and not scaled


# --- the count is as current as the balance sheet it divides ---------------------------
# The divisor was the last full year's weighted average while net cash was the newest
# balance sheet, so a company that raised money in between had the cash counted and the
# new shares not (measured 2026-12-01: 24 of 60 companies more than 10% out).

def _counts(tmp_path, rows, ticker="AAAA", currency="USD"):
    """A company with the given (metric, period_type, period_end, value) rows on file."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = str(tmp_path / "counts.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, ?, ?, ?)", (ticker, ticker, currency))
    for metric, kind, end, value in rows:
        conn.execute(
            "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
            " unit, fiscal_year) VALUES (1, ?, ?, ?, ?, 'shares', ?)",
            (end, kind, metric, value, int(end[:4])))
    conn.commit()
    return conn


WEIGHTED, COVER = "WeightedAverageDilutedShares", "SharesOutstanding"


def test_a_later_quarter_is_the_count_not_the_year_before_it(tmp_path):
    """Altimmune: 88.1mm weighted over 2025, 205.3mm over the third quarter of 2026 after
    its April 2026 offering. The 30 September cash is divided by the shares that bought
    it."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 88_100_000),
        (WEIGHTED, "Q", "2026-06-30", 185_400_000),
        (WEIGHTED, "Q", "2026-09-30", 205_270_000),
        (COVER, "instant", "2026-11-06", 194_590_000)])
    metric, row, scaled = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["period_type"], row["period_end"], scaled) == (
        WEIGHTED, "Q", "2026-09-30", False)
    assert forecast_view._diluted_shares(conn, 1) == 205_270_000
    assert forecast_view._share_count_row(conn, 1)["period_end"] == "2026-09-30"


def test_the_year_is_the_count_once_it_ends_after_the_last_quarter(tmp_path):
    """Arrowhead's year ends on 30 September. Its 10-K carries the year's count and no
    fourth quarter's, so the year is the newest period and the June quarter is not."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2026-09-30", 141_630_000),
        (WEIGHTED, "Q", "2026-06-30", 143_380_000)])
    metric, row, _ = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["period_type"], row["value"]) == (WEIGHTED, "FY", 141_630_000)


def test_a_quarter_and_a_year_ending_on_one_day_give_the_quarter(tmp_path):
    """A filer that tags its fourth quarter: three months is fresher than twelve."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 100e6),
        (WEIGHTED, "Q", "2025-12-31", 112e6)])
    _, row, _ = forecast_view.share_count_pick(conn, 1)
    assert (row["period_type"], row["value"]) == ("Q", 112e6)


def test_a_cumulative_average_is_never_the_count(tmp_path):
    """Nine months to September is staler than the quarter that ends it, and where the
    quarter is missing it is still not read: the year stands."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 100e6),
        (WEIGHTED, "YTD", "2026-09-30", 140e6)])
    _, row, _ = forecast_view.share_count_pick(conn, 1)
    assert (row["period_type"], row["value"]) == ("FY", 100e6)


def test_buybacks_bring_the_count_down(tmp_path):
    """Exelixis: 281.9mm over 2025, 255.8mm over the quarter to 2 October 2026. A
    profitable company's quarter still carries its option dilution, which the cover
    count (244.0mm) does not."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2026-01-02", 281_860_000),
        (WEIGHTED, "Q", "2026-10-02", 255_750_000),
        (COVER, "instant", "2026-10-19", 244_010_000)])
    assert forecast_view._diluted_shares(conn, 1) == 255_750_000


def test_pre_funded_warrants_stay_in_the_count(tmp_path):
    """Solid Biosciences: the quarter's weighted count, 151.0mm, counts the 40.1mm
    pre-funded warrants its 10-Q says are outstanding for earnings per share. The cover
    counts 111.6mm shares and no warrant, and is newer, and is not taken."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 87_500_000),
        (WEIGHTED, "Q", "2026-09-30", 151_030_000),
        (COVER, "instant", "2026-10-30", 111_610_000)])
    metric, row, scaled = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["value"], scaled) == (WEIGHTED, 151_030_000, False)


def test_a_stale_or_one_class_cover_count_is_not_read(tmp_path):
    """Regeneron's cover tag is dated 2012 and counts one class of two. The weighted
    count is struck on both classes, and the quarter's replaces the year's."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 108_600_000),
        (WEIGHTED, "Q", "2026-09-30", 105_600_000),
        (COVER, "instant", "2012-07-13", 93_955_000)])
    metric, row, _ = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["value"]) == (WEIGHTED, 105_600_000)


def test_the_scale_check_is_made_on_the_count_that_was_picked(tmp_path):
    """Iovance tagged its June 2026 quarter in thousands, 450,189, and its September one
    in full, 455,919,000. The check is against the newest period: a quarter in the wrong
    scale loses to the cover, and the next quarter in the right one is taken."""
    rows = [(WEIGHTED, "FY", "2025-12-31", 357_345),
            (WEIGHTED, "Q", "2026-06-30", 450_189),
            (COVER, "instant", "2026-07-29", 452_971_432)]
    conn = _counts(tmp_path / "june", rows)
    metric, row, scaled = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["value"], scaled) == (COVER, 452_971_432, True)
    conn = _counts(tmp_path / "september", rows + [
        (WEIGHTED, "Q", "2026-09-30", 455_919_000)])
    metric, row, scaled = forecast_view.share_count_pick(conn, 1)
    assert (metric, row["value"], scaled) == (WEIGHTED, 455_919_000, False)


def test_a_filer_with_no_quarterly_count_keeps_what_it_had(tmp_path):
    """A 20-F filer tags no quarter. GSK stays on its cover count, in ordinary shares,
    two to the ADS; Roche stays on its year."""
    gsk = _counts(tmp_path / "gsk", [(COVER, "instant", "2025-12-31", 4_315_445_026)],
                  ticker="GSK", currency="GBP")
    gsk.execute("DELETE FROM fx_rates WHERE base = 'GBP'")
    gsk.execute("INSERT INTO fx_rates (base, quote, rate, as_of)"
                " VALUES ('GBP', 'USD', 1.0, '2026-09-01')")
    gsk.execute("INSERT OR REPLACE INTO adr_ratios (ticker, ordinary_per_adr)"
                " VALUES ('GSK', 2.0)")
    gsk.commit()
    assert forecast_view.share_count_pick(gsk, 1)[0] == COVER
    assert round(forecast_view._diluted_shares(gsk, 1)) == 2_157_722_513
    rog = _counts(tmp_path / "rog", [(WEIGHTED, "FY", "2025-12-31", 802_990_000)])
    assert forecast_view.share_count_pick(rog, 1)[1]["period_type"] == "FY"


def test_the_quarter_goes_through_the_depositary_ratio_and_the_rate(tmp_path):
    """The count changes and nothing after it does: a quarter's ordinary shares are
    turned into the unit the price is quoted in exactly as a year's are."""
    conn = _counts(tmp_path, [
        (WEIGHTED, "FY", "2025-12-31", 1_000e6),
        (WEIGHTED, "Q", "2026-09-30", 1_200e6)], ticker="SNY", currency="EUR")
    conn.execute("DELETE FROM fx_rates WHERE base = 'EUR'")
    conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of)"
                 " VALUES ('EUR', 'USD', 1.25, '2026-09-01')")
    conn.execute("INSERT OR REPLACE INTO adr_ratios (ticker, ordinary_per_adr)"
                 " VALUES ('SNY', 0.5)")
    conn.commit()
    assert forecast_view._diluted_shares(conn, 1) == 1_200e6 / 0.5 / 1.25


def test_cash_raised_after_a_quarters_count_is_not_added_to_it(tmp_path):
    """The count's date is what decides whether a raise's cash joins the balance sheet
    (financings.inside_share_count). A count for the quarter to 30 September holds no
    share sold in October, so October's proceeds are not added; the cover count that
    held them was dated 30 October and they were."""
    import financings
    conn = _counts(tmp_path, [
        (WEIGHTED, "Q", "2026-09-30", 186_784_096),
        (COVER, "instant", "2026-10-30", 215_720_392)])
    conn.execute(
        "INSERT INTO financings (company_id, closed_month, amount_usd, kind,"
        " balance_sheet_date) VALUES (1, '2026-10', 50e6, 'public offering',"
        " '2026-09-30')")
    conn.commit()
    count = forecast_view._share_count_row(conn, 1)
    assert count["period_end"] == "2026-09-30"
    inside = financings.inside_share_count(conn, 1, "2026-09-30", count["period_end"])
    assert inside == {"total": None, "rows": []}
    cover = financings.inside_share_count(conn, 1, "2026-09-30", "2026-10-30")
    assert cover["total"] == 50e6
