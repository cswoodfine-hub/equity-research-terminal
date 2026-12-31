"""One exchange rate from start to finish (backend/exchange_basis.py; the Sanofi audit of
2026-12-28).

A European filer turns its dollar sales into its own currency at the year's average rate,
and the value was turned back into dollars at the day's. The rule tested here: a figure
sold in one currency and reported in another is read at the rates the value is read in
dollars at, growth has the rates between its two periods taken out, and a price typed from
dollars goes back through the rate it was typed at.
"""

import csv
import pathlib
import re
import statistics

import pytest

import assumptions as A
import capture_anchor
import company_lines
import db
import exchange_basis as X
import fair_value
import forecast as F
import market_signals
import other_claims as OC

DATA = pathlib.Path(A.__file__).resolve().parent.parent / "data"
DAY = "2026-12-24"
# USD per unit, the ECB's rates of 2026-12-24 as the book stores them.
TODAY = {"EUR": 1.0695, "GBP": 1.2775, "DKK": 0.14308, "CHF": 1.15634, "JPY": 0.0061746,
         "CNY": 0.14972}
FULL_2025, NINE_2026, NINE_2025 = X.year_months(2025), X._part("9M", 2026), X._part("9M", 2025)


# Dupixent's 2025 as Sanofi splits it, EUR millions of 15,714.
DUPIXENT = {"US": 11833.0, "EU": 2107.0, "ROW": 1774.0}


def _conn(tmp_path, rates=TODAY, currency="EUR", ticker="SNY"):
    path = str(tmp_path / "x.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, ?, 'A filer', ?)", (ticker, currency))
    conn.executemany("INSERT INTO fx_rates (as_of, base, quote, rate) VALUES (?, ?, 'USD', ?)",
                     [(DAY, base, rate) for base, rate in rates.items()])
    conn.commit()
    return conn


def _product(conn, asset_id, name, base, split, *, source="FY2025 net sales as filed",
             growth=0.0, growth_source="held flat: a judgement", rows=()):
    """A marketed product with a base, a split of its 2025 sales by region, and a growth
    rate, each row with the words it was stored with."""
    unit = conn.execute("SELECT reporting_currency FROM companies WHERE id = 1").fetchone()[0]
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (?, 1, ?, 1)", (asset_id, name))
    for region, value in split.items():
        conn.execute("INSERT INTO asset_revenue_regions (asset_id, fiscal_year, member, region,"
                     " value, unit) VALUES (?, 2025, ?, ?, ?, ?)",
                     (asset_id, region, region, value * 1e6, unit))
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                 " VALUES (?, 2025, 'FY', ?, ?)", (asset_id, base * 1e6, unit))
    A.save(conn, asset_id, [
        {"key": key, "value": value, "text_value": text, "source": words}
        for key, value, text, words in [
            ("therapy_mode", None, "marketed", "approved and selling"),
            ("base_revenue", base, None, source),
            ("revenue_growth_pct", growth, None, growth_source),
            ("terminal_growth_pct", 0.0, None, "convention: faded to flat"),
            ("forecast_start_year", 2026, None, "the year after the last full year"),
            ("forecast_years", 10, None, "convention"), ("wacc", 0.08, None, "judgement"),
            ("pos", 1.0, None, "approved and selling"), ("cogs_pct", 0.3, None, "filed"),
            ("sga_pct", 0.2, None, "filed"), ("tax_rate", 0.15, None, "filed")]
        + [(key, value, None, words) for key, value, words in rows]])
    conn.commit()


# --- the averages ------------------------------------------------------------------------

def test_every_month_is_on_file_once_and_the_years_agree_with_the_annual_average():
    """The mean of a year's twelve months is the Federal Reserve's own annual figure."""
    rows = X._read(X.AVERAGES)
    assert all(r["source"].startswith("https://") for r in rows)
    keys = [(r["currency"], r["year"], r["month"]) for r in rows]
    assert len(keys) == len(set(keys))
    monthly: dict = {}
    for r in rows:
        if r["month"]:
            monthly.setdefault(r["currency"], []).append((int(r["year"]), int(r["month"])))
    assert set(monthly) == set(TODAY)
    for currency, months in monthly.items():
        months.sort()
        whole = [(y, m) for y in range(months[0][0], months[-1][0] + 1) for m in range(1, 13)
                 if months[0] <= (y, m) <= months[-1]]
        assert months == whole, currency
        assert months[-1] >= (2026, 11), currency


def test_an_average_is_of_the_rate_as_it_is_quoted(tmp_path):
    """The Federal Reserve prints dollars to the euro and kroner to the dollar, and averages
    each as printed. The 2025 figures are its G.5A release's: 1.1306 and 6.6056."""
    conn = _conn(tmp_path)
    assert X.average(conn, "EUR", FULL_2025) == pytest.approx(1.1306, rel=1e-3)
    assert X.average(conn, "USD", FULL_2025) == 1.0
    months = [float(r["rate"]) for r in X._read(X.AVERAGES)
              if (r["currency"], r["year"]) == ("DKK", "2025") and r["month"]]
    assert X.average(conn, "DKK", FULL_2025) == pytest.approx(12 / sum(months))
    # Nothing on file for a month is nothing for the period, never a shorter average.
    assert X.average(conn, "EUR", [(2027, 1)]) is None
    conn.close()


def test_a_month_past_the_file_is_averaged_from_the_books_own_days_once_it_is_over(tmp_path):
    conn = _conn(tmp_path, rates={})
    last = max((int(r["year"]), int(r["month"])) for r in X._read(X.AVERAGES)
               if r["currency"] == "EUR" and r["month"])
    y, m = (last[0], last[1] + 1) if last[1] < 12 else (last[0] + 1, 1)
    conn.executemany("INSERT INTO fx_rates (as_of, base, quote, rate)"
                     " VALUES (?, 'EUR', 'USD', ?)",
                     [(f"{y}-{m:02d}-{day:02d}", 1.0 + day / 1000) for day in range(1, 22)])
    conn.commit()
    assert X.average(conn, "EUR", [(y, m)]) is None          # the month is still running
    after = (y, m + 1) if m < 12 else (y + 1, 1)
    conn.execute("INSERT INTO fx_rates (as_of, base, quote, rate)"
                 " VALUES (?, 'EUR', 'USD', 1.5)", (f"{after[0]}-{after[1]:02d}-02",))
    conn.commit()
    assert X.average(conn, "EUR", [(y, m)]) == pytest.approx(1.011)
    conn.close()


# --- what a sale is worth ----------------------------------------------------------------

def test_a_dollar_sale_comes_back_as_the_dollars_it_was(tmp_path):
    """EUR 11,833mm of 2025 Dupixent sales in the United States were $13.4bn. Turned back at
    1.0695 the euros as filed are $12.7bn; at today's rates they are the $13.4bn sold."""
    conn = _conn(tmp_path)
    of = X.factor(conn, "USD", "EUR", FULL_2025)
    sold = 11833 * X.average(conn, "EUR", FULL_2025)
    assert 11833 * of * TODAY["EUR"] == pytest.approx(sold)
    assert 11833 * TODAY["EUR"] == pytest.approx(sold * 0.9465, rel=1e-3)
    # A sale in the filer's own currency is the figure it filed, and so is one in a
    # currency nobody named.
    assert X.factor(conn, "EUR", "EUR", FULL_2025) == 1.0
    assert X.multiplier(conn, {"USD": 0.75}, "EUR", FULL_2025) == pytest.approx(
        1 + 0.75 * (of - 1))
    conn.close()


def test_the_dollars_do_not_move_with_the_reporting_currency(tmp_path):
    """The audit's own test of the fault: a euro 5% dearer used to make a product sold only
    in the United States worth 5% more dollars."""
    def dollars(rate):
        conn = _conn(tmp_path / f"{rate}", rates={**TODAY, "EUR": rate})
        _product(conn, 1, "All American", 1000.0, {"US": 1000.0, "EU": 0.0})
        value = F.build(A.load(conn, 1))["npv"] * rate
        conn.close()
        return value
    (tmp_path / "1.0695").mkdir(), (tmp_path / "1.123").mkdir()
    assert dollars(1.0695) == pytest.approx(dollars(1.123), rel=1e-9)


def test_a_product_stands_at_todays_rates_and_says_so(tmp_path):
    conn = _conn(tmp_path)
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT,
             growth=0.309, growth_source=(
                 "Dupixent's growth as Sanofi reports it: EUR 15,011mm in the nine months of "
                 "2026 against EUR 11,468mm in the nine months of 2025"))
    inputs = A.load(conn, 1)
    scalars, moved = inputs["scalars"], {m["key"]: m for m in inputs["exchange"]["moved"]}
    of = X.factor(conn, "USD", "EUR", FULL_2025)
    whole = 1 + 11833 / 15714 * (of - 1)
    assert scalars["base_revenue"] == pytest.approx(15714 * whole)
    assert moved["base_revenue"]["filed"] == 15714.0
    # Growth: the euro bought 1.119 dollars in the first nine months of 2025 and 1.162 in
    # 2026's, so the euro figure understates how fast the drug grew. Sanofi prints +34.5%
    # at constant exchange rates.
    assert moved["revenue_growth_pct"]["filed"] == 0.309
    assert scalars["revenue_growth_pct"] == pytest.approx(0.345, abs=0.003)
    # The dollars weigh what they weigh today, and the share as filed is kept beside it.
    eu = next(r for r in inputs["regions"] if r["region"] == "EU")
    assert eu["share_reported"] == pytest.approx(2107 / 15714)
    assert eu["share"] == pytest.approx(2107 / 15714 / whole)
    # The filed year is still what a page shows.
    year = next(a for a in inputs["actuals"] if a["period"] == "FY")
    assert year["reported"] == 15714.0 and year["value"] == pytest.approx(15714 * whole)
    notes = " ".join(F.build(inputs)["notes"])
    assert "the 15,714mm reported for 2025 is" in notes
    assert "growth of +30.9% as reported is +34.7% with exchange rates held still" in notes
    conn.close()


def test_a_dollar_filers_european_sales_are_read_at_todays_euro(tmp_path):
    """AstraZeneca booked its 2025 European sales at 1.13 dollars a euro. They are worth 1.07
    today, and its American sales are what they were."""
    conn = _conn(tmp_path, currency="USD", ticker="AZN")
    _product(conn, 1, "Tagrisso", 1000.0, {"US": 600.0, "EU": 400.0, "ROW": 0.0})
    _product(conn, 2, "One lump", 1000.0, {"US": 600.0, "INTL": 400.0})
    then = X.average(conn, "EUR", FULL_2025)
    assert A.load(conn, 1)["scalars"]["base_revenue"] == pytest.approx(
        600 + 400 * TODAY["EUR"] / then)
    # A filer of dollars that reports one international lump has no currency on file for it.
    assert A.load(conn, 2)["scalars"]["base_revenue"] == 1000.0
    assert A.load(conn, 2)["exchange"] is None
    conn.close()


def test_the_years_a_growth_fades_over_follow_the_band_it_ends_up_in(tmp_path):
    """The years are measured on drugs growing as fast (data/growth_analogues.csv). A drug
    that grew 8% in euros and 11% with the rates held still fades over the years measured
    for 10% to 25%, or its climb would be the slow drugs' length at the fast drugs' pace."""
    conn = _conn(tmp_path)
    measured = "measured from 36 drugs that grew 0% to 10% a year: the median took 10 years"
    grew = "FY2025 against FY2024 as reported"
    all_us = {"US": 100.0, "EU": 0.0}
    for asset_id, growth, years, words in [
            (1, 0.08, 10, measured),
            (2, 0.02, 10, measured),                       # stays inside its band
            (3, 0.08, 7, "convention: seven years"),       # not a measured fade
            (4, -0.12, 10, measured)]:                     # not growing: nothing measured
        _product(conn, asset_id, f"Drug {asset_id}", 100.0, all_us, growth=growth,
                 growth_source=grew, rows=[("growth_fade_years", years, words)])
    got = {i: A.load(conn, i) for i in (1, 2, 3, 4)}
    assert got[1]["scalars"]["revenue_growth_pct"] > 0.10
    assert [got[i]["scalars"]["growth_fade_years"] for i in (1, 2, 3, 4)] == [5, 10, 7, 10]
    notes = " ".join(F.build(got[1])["notes"])
    assert "growth fades over 5 years where it was 10" in notes
    # An earlier figure set back: the ten it held reads as the five, another as itself.
    assert X.as_loaded(got[1], None, "growth_fade_years", 10.0) == 5
    assert X.as_loaded(got[1], None, "growth_fade_years", 3.0) == 3.0
    conn.close()


def test_nothing_moves_where_no_rate_is_stored(tmp_path):
    conn = _conn(tmp_path, rates={})
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT,
             growth=0.309, growth_source="FY2025 against FY2024 as reported")
    inputs = A.load(conn, 1)
    assert inputs["exchange"] is None
    assert inputs["scalars"]["base_revenue"] == 15714.0
    assert inputs["scalars"]["revenue_growth_pct"] == 0.309
    conn.close()


def test_a_price_typed_from_dollars_goes_back_through_the_rate_it_was_typed_at(tmp_path):
    """EUR 100,000 typed from $117,380 at 1.1738 is EUR 109,752 when a euro buys 1.0695: the
    price in the United States did not fall because the dollar rose."""
    conn = _conn(tmp_path)
    _product(conn, 1, "A new drug", 100.0, {"US": 100.0, "EU": 0.0}, rows=[
        ("net_price_per_patient", 100000.0, "$117,380 a year at 1.1738 USD per EUR (ECB)"),
        ("cogs_per_patient", 5000.0, "5% of the net price, no rate stated"),
        ("revenue_ceiling_musd", 500.0, "$586.9mm / 1.1738 = EUR 500mm")])
    scalars = A.load(conn, 1)["scalars"]
    assert scalars["net_price_per_patient"] * TODAY["EUR"] == pytest.approx(117380)
    assert scalars["revenue_ceiling_musd"] * TODAY["EUR"] == pytest.approx(586.9)
    assert scalars["cogs_per_patient"] == 5000.0
    conn.close()


def test_a_rate_solved_to_a_ceiling_is_solved_again(tmp_path):
    """The base came from sales, the ceiling from a peak in dollars typed at another day's
    rate. The rate that joined the two as typed no longer joins them, so it is worked out
    again and the path still arrives at the ceiling."""
    conn = _conn(tmp_path)
    base, ceiling = 100.0, 800.0
    fade = 5
    lo, hi = 0.0, 5.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = ((mid, hi) if F.grown_revenue(base, mid, fade, fade_to=0.0,
                                               fade_years=fade)[-1] < ceiling else (lo, mid))
    _product(conn, 1, "A launch", base, {"US": 100.0, "EU": 0.0}, growth=lo,
             growth_source="solved, not observed: the rate that carries the base to the peak",
             rows=[("revenue_ceiling_musd", ceiling, "$939mm at 1.1738 USD per EUR"),
                   ("growth_fade_years", fade, "x")])
    s = A.load(conn, 1)["scalars"]
    assert s["revenue_growth_pct"] != pytest.approx(lo, abs=1e-6)
    reach = F.grown_revenue(s["base_revenue"], s["revenue_growth_pct"], fade, fade_to=0.0,
                            fade_years=fade)[-1]
    assert reach == pytest.approx(s["revenue_ceiling_musd"], rel=1e-6)
    conn.close()


def test_an_earlier_figure_set_back_is_put_where_the_loader_would_put_it(tmp_path):
    """The effect of an edit is measured by putting the old value back (news_value). The
    ledger holds it as it was typed, so it goes through the same restatement."""
    conn = _conn(tmp_path)
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT,
             growth=0.309, growth_source="FY2025 against FY2024 as reported")
    inputs = A.load(conn, 1)
    for key, stored in (("base_revenue", 15714.0), ("revenue_growth_pct", 0.309)):
        assert X.as_loaded(inputs, None, key, stored) == pytest.approx(inputs["scalars"][key])
    assert X.as_loaded(inputs, None, "pos", 0.5) == 0.5
    conn.close()


# --- the period and the rate, from the words -----------------------------------------------

@pytest.mark.parametrize("words, months", [
    ("trailing four quarters as filed, Q4 2025 to Q3 2026",
     X._part("Q4", 2025) + X._part("9M", 2026)),
    ("9M 2026 of EUR 209mm plus a fourth quarter at Q3's 61mm", NINE_2026 + X._part("Q3", 2026)),
    ("Bayer's first half of 2026 as reported, 2,410mm, and the second half at the second "
     "quarter's pace", X._part("H1", 2026) + X._part("Q2", 2026) * 2),
    ("FY2025 net sales", FULL_2025),
])
def test_the_months_a_base_covers(words, months):
    assert X.base_months(words, 2026) == months


@pytest.mark.parametrize("words, kind, now, before", [
    ("EUR 15,011mm in the nine months of 2026 against EUR 11,468mm in the nine months of 2025",
     "measured", NINE_2026, NINE_2025),
    ("FY2025 of 3,558m against FY2024 of 3,356m, as reported", "measured", FULL_2025,
     X.year_months(2024)),
    ("Bayer prints Nubeqa's growth currency and portfolio adjusted, as printed", "constant",
     None, None),
    ("Ozempic, -3% at constant exchange rates, as printed", "constant", None, None),
    ("solved, not observed: the rate that carries the base to the peak", "stated", None, None),
    ("Insmed's $433mm in FY2025 against $364mm in FY2024", "dollars", None, None),
])
def test_what_a_growth_rate_was_struck_on(words, kind, now, before):
    got = X.growth_basis(words, 2026, "EUR")
    assert got["kind"] == kind
    if now:
        assert (got["now"], got["before"]) == (now, before)


FOREIGN = {"SNY": "EUR", "GSK": "GBP", "NVO": "DKK", "ROG": "CHF", "BAYN": "EUR", "BNTX": "EUR"}


def _seed_rows(ticker, key):
    """Every row a file under data/assumptions/ gives a filer's products for one key."""
    for path in sorted((DATA / "assumptions").glob(f"{ticker.lower()}_*.csv")):
        for row in csv.DictReader(path.open(newline="", encoding="utf-8")):
            if row.get("key") == key and (row.get("value") or "").strip():
                yield path.name, row


@pytest.mark.parametrize("ticker, reported", sorted(FOREIGN.items())
                         + [("AZN", "USD"), ("GILD", "USD")])
def test_every_growth_row_of_a_filer_that_sells_abroad_can_be_read(ticker, reported):
    """A rate whose words cannot be read is left as filed in silence, so none may be: write
    what the rate was struck on in the form its neighbours do."""
    unread = [name for name, row in _seed_rows(ticker, "revenue_growth_pct")
              if X.growth_basis(row["source"], 2026, reported)["kind"] == "unread"]
    assert unread == []


@pytest.mark.parametrize("ticker, currency", sorted(FOREIGN.items()))
def test_a_figure_typed_from_dollars_says_the_rate(ticker, currency):
    """Without the rate the figure stays at the rate of the day it was typed for ever."""
    silent = []
    for key in X.MONEY_KEYS:
        for name, row in _seed_rows(ticker, key):
            words = f"{row.get('source') or ''} {row.get('note') or ''}"
            if not re.search(r"\$\s?\d|\bUSD\b", words):
                continue
            if X.stated_rate(row.get("source"), row.get("note"), currency, TODAY[currency]):
                continue
            if X.stated_year(row.get("source"), row.get("note")):
                continue
            silent.append((name, key))
    assert silent == []


# --- the company's own lines and figures ---------------------------------------------------

def _register(tmp_path, monkeypatch, *rows):
    path = tmp_path / "mix.csv"
    path.write_text("ticker,name,period,united_states,europe,japan,china,total,basis,source\n"
                    + "".join(row + "\n" for row in rows))
    monkeypatch.setattr(X, "MIX", path)


def _line(conn, line, base, *, source="FY2025 as filed", extra=()):
    for key, value, words in [("base_revenue", base, source), ("forecast_start_year", 2026, "x"),
                              ("revenue_growth_pct", 0.0, "held flat: a judgement"),
                              ("terminal_growth_pct", 0.0, "convention"),
                              ("wacc", 0.08, "judgement"), ("cogs_pct", 0.5, "filed"),
                              *extra]:
        conn.execute("INSERT INTO company_lines (company_id, line, scenario, key, value, source)"
                     " VALUES (1, ?, 'base', ?, ?, ?)", (line, key, value, words))
    conn.commit()


def test_a_line_stands_at_todays_rates_and_is_reported_as_filed(tmp_path, monkeypatch):
    _register(tmp_path, monkeypatch, "SNY,Older brands,FY 2025,250,500,,,1000,filed,the 20-F")
    conn = _conn(tmp_path)
    _line(conn, "Older brands", 1000.0)
    entry = company_lines.load(conn, 1)[0]
    of = 1 + 0.25 * (X.factor(conn, "USD", "EUR", FULL_2025) - 1)
    assert entry["scalars"]["base_revenue"] == pytest.approx(1000 * of)
    assert entry["base_revenue_reported"] == 1000.0
    # The revenue table draws the line beside the filed products, so it is the filed figure.
    assert [r["base_revenue"] for r in company_lines.reported(conn, 1)] == [1000.0]
    assert "at the exchange rates of 2026-12-24" in " ".join(
        company_lines.build(entry)["result"]["notes"])
    conn.close()


def test_a_medicines_line_takes_the_companys_general_split_and_nothing_else_does(
        tmp_path, monkeypatch):
    _register(tmp_path, monkeypatch, "SNY,*,FY 2025,400,400,,,1000,estimate,the rest of pharma")
    conn = _conn(tmp_path)
    _line(conn, "Small brands", 100.0)
    _line(conn, "Crop science", 100.0, extra=[("buys_launches", 0, "not a medicine")])
    held = {e["line"]: e["exchange"] for e in company_lines.load(conn, 1)}
    assert held["Small brands"]["mix"] == {"USD": 0.4, "EUR": 0.4}
    assert held["Crop science"] is None
    conn.close()


def test_the_companys_costs_are_read_where_its_sales_are(tmp_path, monkeypatch):
    """A cost and the sales it stands against at two exchange rates would change the margin
    of a business that had not changed."""
    _register(tmp_path, monkeypatch, "SNY,*,FY 2025,400,400,,,1000,filed,the 20-F")
    conn = _conn(tmp_path)
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT)
    _line(conn, "Older brands", 10000.0)
    # Dollars at a stated rate are another filer's revenue, so they weigh in no mix.
    _line(conn, "Bought last month", 500.0, source="$586.9mm at 1.1738 USD per EUR")
    mix = X.company_mix(conn, 1)
    assert mix["USD"] == pytest.approx((11833 + 4000) / 25714)
    filed = {"revenue": 43626.0, "revenue_basis": "FY2025", "cogs": 13049.0,
             "cogs_basis": "FY2025", "rd_trailing": 7800.0,
             "rd_trailing_basis": "twelve months to 2026-09-30", "ga": 0.2}
    got = X.company_figures(conn, filed, mix, "EUR")
    assert got["cogs"] / got["revenue"] == pytest.approx(13049 / 43626)
    assert got["revenue"] == pytest.approx(43626 * X.company_multiplier(conn, 1, FULL_2025))
    twelve = X._part("Q4", 2025) + NINE_2026
    assert sorted(X.basis_months("twelve months to 2026-09-30")) == twelve
    assert got["rd_trailing"] == pytest.approx(7800 * X.multiplier(conn, mix, "EUR", twelve))
    assert got["ga"] == 0.2 and filed["revenue"] == 43626.0
    # And nothing at all for a filer of dollars that splits out no currency.
    assert X.company_figures(conn, filed, None, "USD") is filed
    conn.close()


def test_a_line_named_for_a_product_is_counted_once_in_the_mix(tmp_path, monkeypatch):
    _register(tmp_path, monkeypatch, "SNY,Dupixent,FY 2025,0,1000,,,1000,filed,x")
    conn = _conn(tmp_path)
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT)
    _line(conn, "Dupixent", 15714.0)
    assert X.company_mix(conn, 1)["USD"] == pytest.approx(11833 / 15714)
    conn.close()


# --- the rate a line settles at --------------------------------------------------------------

NEAR = "the same brands a year earlier (FY2024 20-F): 1,050, so -4.8% in reported EUR"
FITTED = ("the 20-F, product axis: 1,100mm in 2023, 1,050mm in 2024 and 1,000mm in 2025. The "
          "log-linear fit to the three years, which on three years is the compound rate from "
          "the first to the last: -4.65% a year")


def _settling(tmp_path, monkeypatch, near, settles):
    """One line at 1,000mm, loaded, with its near-term and long-run rates and their words."""
    _register(tmp_path, monkeypatch, "SNY,Older brands,FY 2025,250,500,,,1000,filed,the 20-F")
    conn = _conn(tmp_path)
    _line(conn, "Older brands", 1000.0)
    for key, (value, words) in (("revenue_growth_pct", near), ("terminal_growth_pct", settles)):
        conn.execute("UPDATE company_lines SET value = ?, source = ? WHERE key = ?",
                     (value, words, key))
    conn.commit()
    return conn, company_lines.load(conn, 1)[0]


def test_a_long_run_rate_fitted_to_reported_years_has_the_rates_taken_out(tmp_path,
                                                                          monkeypatch):
    """A line that runs off at the compound rate of three reported years ran off at the
    dollar's fall across them as well, for ever."""
    conn, entry = _settling(tmp_path, monkeypatch, (0.0, "held flat: a judgement"),
                            (-0.0465, FITTED))
    mix = entry["exchange"]["mix"]
    of = (X.multiplier(conn, mix, "EUR", FULL_2025)
          / X.multiplier(conn, mix, "EUR", X.year_months(2023))) ** 0.5
    assert of > 1.0                              # the dollar fell from 1.08 to 1.13 to the euro
    assert entry["scalars"]["terminal_growth_pct"] == pytest.approx((1 - 0.0465) * of - 1)
    assert "the long-run rate of -4.7% a year as reported is" in " ".join(
        company_lines.build(entry)["result"]["notes"])
    # An earlier figure set back goes through the same restatement.
    assert X.as_loaded(entry, None, "terminal_growth_pct", -0.0465) == pytest.approx(
        entry["scalars"]["terminal_growth_pct"])
    conn.close()


def test_a_near_term_rate_carried_on_for_ever_goes_where_the_near_term_rate_goes(
        tmp_path, monkeypatch):
    conn, entry = _settling(tmp_path, monkeypatch, (-0.048, NEAR),
                            (-0.048, "the same rate carried through"))
    now = entry["scalars"]
    assert now["revenue_growth_pct"] > -0.048
    assert now["terminal_growth_pct"] == pytest.approx(now["revenue_growth_pct"])
    conn.close()


@pytest.mark.parametrize("near, settles", [
    ((-0.048, NEAR), (0.0217, "expected inflation, so the business holds its real size")),
    ((-0.048, NEAR), (-0.013, "data/held_lines.csv: fell 1.3% a year, revenue-weighted")),
    # The same figure twice, and neither is sales over sales.
    ((-0.02, "held at -2%: a judgement"), (-0.02, "held at -2%: a judgement")),
])
def test_a_long_run_rate_that_holds_no_exchange_rate_is_left_alone(tmp_path, monkeypatch,
                                                                   near, settles):
    conn, entry = _settling(tmp_path, monkeypatch, near, settles)
    assert entry["scalars"]["terminal_growth_pct"] == settles[0]
    assert X.as_loaded(entry, None, "terminal_growth_pct", settles[0]) == settles[0]
    conn.close()


@pytest.mark.parametrize("ticker", sorted(FOREIGN))
def test_every_long_run_rate_struck_on_reported_sales_can_be_read(ticker):
    """A line's long-run rate that came from sales in the filer's own currency, and whose
    words cannot be read, keeps the exchange rates in it for ever."""
    path = DATA / "company_lines" / f"{ticker.lower()}.csv"
    if not path.exists():
        pytest.skip(f"{ticker} has no lines of its own")
    with path.open(newline="", encoding="utf-8") as f:
        rows = {(r["line"], r["key"]): r for r in csv.DictReader(
            line for line in f if line.strip() and not line.startswith("#"))
            if r["scenario"] == "base"}
    unread = []
    for (line, key), row in rows.items():
        if key != "terminal_growth_pct" or not float(row["value"] or 0):
            continue
        carried = float(row["value"]) == float(rows[line, "revenue_growth_pct"]["value"])
        elsewhere = re.search(r"\bexpected inflation\b|held_lines\.csv"
                              r"|projections, in dollars", row["source"])
        if not (X.fitted_years(row["source"], 2026) or carried or elsewhere):
            unread.append(line)
    assert unread == []


# --- what still moves with the reporting currency -------------------------------------------

def test_what_is_sold_elsewhere_stands_still(tmp_path):
    conn = _conn(tmp_path)
    _product(conn, 1, "Dupixent", 15714.0, DUPIXENT)
    of = X.factor(conn, "USD", "EUR", FULL_2025)
    share = 11833 * of / (11833 * of + 15714 - 11833)
    assert X.sold_elsewhere(conn, 1) == pytest.approx(share)
    conn.close()
    # The krone is pegged to the euro, so a krone filer's European sales move with it.
    (tmp_path / "dk").mkdir()
    conn = _conn(tmp_path / "dk", currency="DKK", ticker="NVO")
    _product(conn, 1, "Ozempic", 1000.0, {"US": 600.0, "EU": 400.0, "ROW": 0.0})
    of = {c: X.factor(conn, c, "DKK", FULL_2025) for c in ("USD", "EUR")}
    assert X.sold_elsewhere(conn, 1) == pytest.approx(
        600 * of["USD"] / (600 * of["USD"] + 400 * of["EUR"]))
    conn.close()


def test_the_translation_lens_moves_only_what_moves():
    class Book:
        equity = 60.0
        sotp = {"fx": {"currency": "EUR", "rate": 1.0695, "as_of": DAY, "elsewhere": 0.5},
                "enterprise_today_per_share": 70.0}
    lens = fair_value.translation_range(Book())
    # 5% of the value less the half of the business sold in other currencies: 60 - 35.
    assert lens["high"] - 60.0 == pytest.approx(0.05 * 25.0)
    assert 60.0 - lens["low"] == pytest.approx(0.05 * 25.0)
    assert "50% of its sales are made in other currencies" in lens["basis"]
    assert "owes" not in lens["basis"]
    # A debt in dollars stands still with them, so more of what is left moves.
    Book.sotp = {**Book.sotp, "owed_elsewhere_per_share": 5.0}
    lens = fair_value.translation_range(Book())
    assert lens["high"] - 60.0 == pytest.approx(0.05 * 30.0)
    assert "so is what it owes in them" in lens["basis"]


def test_the_currency_paragraph_says_what_does_not_move():
    fired = {"base": "EUR", "anchor_value": 1.10, "anchor_as_of": "2026-08-20",
             "value": 1.0695, "as_of": DAY, "move_pct": -2.7727}
    said = market_signals.fx_sentence(fired, "SNY", 0.53)
    assert "moves by less: 53% of its sales are made in other currencies" in said
    assert "one for one" not in said and "unchanged" not in said


def test_a_guide_at_closing_rates_is_read_at_that_month(tmp_path):
    """Bayer guides its 2026 revenue at the closing rates of 30 June 2026; another filer at
    the year's average."""
    conn = _conn(tmp_path, ticker="BAYN")
    _product(conn, 1, "Nubeqa", 1000.0, {"US": 600.0, "EU": 400.0, "ROW": 0.0})
    of, months = fair_value.guide_rates(
        conn, 1, 2026, {"note": "at closing rates on June 30, 2026"})
    assert months == [(2026, 6)]
    assert of == pytest.approx(X.company_multiplier(conn, 1, [(2026, 6)]))
    _, months = fair_value.guide_rates(conn, 1, 2025, {"note": None})
    assert months == FULL_2025
    conn.close()


def test_the_anchor_reads_the_same_in_kroner_as_in_dollars(tmp_path):
    """CagriSema's price was turned into kroner at 0.1526 dollars. Read back at 0.1431 it
    measured 3.63% where every dollar row measured 3.39%."""
    conn = _conn(tmp_path, currency="DKK", ticker="NVO")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES (7, 1, 'x')")
    conn.execute("INSERT INTO assumptions (asset_id, scenario, key, value, source) VALUES"
                 " (7, 'base', 'net_price_per_patient', 0.02176,"
                 "  '$3,321 a year at 0.1526 USD per DKK')")
    conn.commit()
    assert capture_anchor.price_rate(conn, 7) == 0.1526
    assert capture_anchor.usd_per_unit(conn, 7) == TODAY["DKK"]
    conn.execute("UPDATE assumptions SET source = 'kroner as filed' WHERE asset_id = 7")
    conn.commit()
    assert capture_anchor.price_rate(conn, 7) == TODAY["DKK"]
    conn.close()


# --- the book itself -------------------------------------------------------------------------

def _printed(ticker, source):
    """The growth at constant exchange rates the row's own quote of the release prints, in
    points: Sanofi's tables give it before the euro figure, GSK's and AstraZeneca's after
    the one in the filer's own currency."""
    figure = re.search(r"([\d,.]+)mm in the nine months of 2026", source)
    if not figure or ': "' not in source:
        return None
    figure = re.escape(f"{int(float(figure.group(1).replace(',', ''))):,}")
    quote = source.split(': "')[-1]
    if ticker == "SNY":
        got = re.search(figure + r"\s+([+-]?[\d.,]+) %\s+[+-]?[\d.,]+ %", quote)
        return float(got.group(1)) if got else None
    got = re.search(figure + r"\s+\(?[\d>–-]+\)?\s+(\(?[\d>–-]+\)?)", quote)
    if not got or ">" in got.group(1):
        return None
    word = got.group(1)
    return 0.0 if word in ("–", "-") else (-float(word.strip("()")) if word[0] == "("
                                           else float(word))


@pytest.mark.parametrize("ticker, at_least, median", [("SNY", 15, 0.6), ("GSK", 15, 0.6),
                                                      ("AZN", 12, 1.5)])
def test_growth_with_the_rates_taken_out_is_what_the_company_prints(book, ticker, at_least,
                                                                   median):
    """Sanofi, GSK and AstraZeneca print each product's growth twice, as reported and at
    constant exchange rates. The first is what the book stores; what the loader makes of it
    is held to the second, which nothing here reads. AstraZeneca's is looser: its emerging
    markets have no currency on file. Roche and Bayer sell more in such currencies still,
    so their rows carry the rate each prints."""
    owner = book.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
    if owner is None:
        pytest.skip(f"the book on this machine holds no {ticker}")
    gaps = {}
    for asset_id, name, source in book.execute(
            """SELECT a.id, COALESCE(a.brand_name, a.generic_name), s.source
                 FROM assumptions s JOIN assets a ON a.id = s.asset_id
                WHERE a.owner_company_id = ? AND s.scenario = 'base' AND s.year IS NULL
                  AND s.indication_id IS NULL AND s.key = 'revenue_growth_pct'
                  AND s.source LIKE '%filed nine-month growth%'""", (owner[0],)).fetchall():
        printed = _printed(ticker, source)
        moved = [m for m in (A.load(book, asset_id)["exchange"] or {}).get("moved") or []
                 if m["key"] == "revenue_growth_pct"]
        if printed is not None and moved:
            gaps[name] = 100 * moved[0]["at_today"] - printed
    if len(gaps) < at_least:
        pytest.skip(f"only {len(gaps)} {ticker} products with a printed rate on this book")
    assert statistics.median(abs(g) for g in gaps.values()) < median, gaps
    assert max(abs(g) for g in gaps.values()) < 5.0, gaps


def test_every_growth_rate_the_book_holds_for_these_filers_can_be_read(book):
    """The files' rows and the lines', and the ones a quarterly re-base wrote."""
    unread = []
    for ticker, reported in [*FOREIGN.items(), ("AZN", "USD"), ("GILD", "USD")]:
        for name, source, start in book.execute(
                """SELECT COALESCE(a.brand_name, a.generic_name), s.source, y.value
                     FROM assumptions s JOIN assets a ON a.id = s.asset_id
                     JOIN companies c ON c.id = a.owner_company_id
                     LEFT JOIN assumptions y ON y.asset_id = s.asset_id
                      AND y.scenario = 'base' AND y.key = 'forecast_start_year'
                      AND y.indication_id IS NULL
                    WHERE c.ticker = ? AND s.scenario = 'base' AND s.year IS NULL
                      AND s.indication_id IS NULL AND s.key = 'revenue_growth_pct'
                    UNION ALL
                   SELECT l.line, l.source, 2026 FROM company_lines l
                     JOIN companies c ON c.id = l.company_id
                    WHERE c.ticker = ? AND l.scenario = 'base'
                      AND l.key = 'revenue_growth_pct'""", (ticker, ticker)):
            if X.growth_basis(source, start or 2026, reported)["kind"] == "unread":
                unread.append((ticker, name))
    assert unread == []


# --- what is owed ------------------------------------------------------------------------

# The ECB's euro of the two balance sheets the registers hold.
YEAR_END, HALF_YEAR = 1.1750, 1.1394


def _owing(tmp_path, monkeypatch, *rows, claims=(), currency="EUR", ticker="SNY", rates=TODAY):
    """A filer with these rows in the register of what is owed and these claims on file."""
    register = tmp_path / "owed.csv"
    register.write_text("ticker,item,currency,amount,unit,share,as_of,source,note\n"
                        + "".join(r + "\n" for r in rows))
    monkeypatch.setattr(X, "OWED", register)
    conn = _conn(tmp_path, rates=rates, currency=currency, ticker=ticker)
    conn.executemany(
        "INSERT INTO other_claims (company_id, item, label, value, sign, as_of, basis, source,"
        " note) VALUES (1, ?, ?, ?, ?, ?, 'filed, curated', 'a filing', ?)",
        [(item, item, value, sign, day, note) for item, value, sign, day, note in claims])
    conn.commit()
    return conn


def test_every_closing_rate_is_on_file_once_and_sits_with_its_month():
    """The ECB's rate of the day against the Federal Reserve's average of the month it
    closed: two sources, never more than 3% apart."""
    rows = X._read(X.CLOSES)
    keys = [(r["date"], r["currency"]) for r in rows]
    assert rows and len(keys) == len(set(keys))
    assert all(r["source"].startswith("https://www.ecb.europa.eu/") for r in rows)
    table = X._table()
    held = {(r["date"], r["currency"]): float(r["per_euro"]) for r in rows}
    checked = 0
    for (date, currency), per_euro in held.items():
        year, month = int(date[:4]), int(date[5:7])
        euro = table[("EUR", year, month)][1]
        if currency == "USD":
            assert per_euro == pytest.approx(euro, rel=0.03)
            checked += 1
        elif (currency, year, month) in table:
            direct, rate = table[(currency, year, month)]
            assert held[(date, "USD")] / per_euro == pytest.approx(
                rate if direct else 1.0 / rate, rel=0.03), (date, currency)
            checked += 1
    assert checked >= 8


def test_a_day_is_read_at_its_own_rate(tmp_path):
    """The book's own rates first, the last one before a weekend, and the ECB's register for
    a day before the book kept any. A day neither holds has none."""
    conn = _conn(tmp_path)
    conn.executemany("INSERT INTO fx_rates (as_of, base, quote, rate) VALUES (?, 'EUR', 'USD', ?)",
                     [("2026-09-30", 1.1355), ("2026-10-30", 1.12)])
    conn.commit()
    assert X.close(conn, "EUR", "2026-09-30") == 1.1355
    assert X.close(conn, "EUR", "20260930") == 1.1355
    assert X.close(conn, "EUR", "2026-11-01") == 1.12                # a Sunday
    assert X.close(conn, "EUR", "2026-11-20") is None                # three weeks on
    assert X.close(conn, "EUR", "2025-12-31") == YEAR_END
    assert X.close(conn, "CHF", "2025-12-31") == pytest.approx(YEAR_END / 0.9314)
    assert X.close(conn, "GBP", "2026-06-30") == pytest.approx(HALF_YEAR / 0.86178)
    assert X.close(conn, "USD", "2026-06-30") == 1.0
    assert X.close(conn, "EUR", "2025-11-30") is None
    assert X.close(conn, "EUR", 2025) is None and X.close(conn, "EUR", None) is None
    conn.close()


def test_a_dollar_debt_is_the_dollars_it_was(tmp_path, monkeypatch):
    """EUR 7,262mm of Sanofi's debt was USD 8,533mm on the day it was filed, and still is."""
    conn = _owing(tmp_path, monkeypatch, "SNY,net_debt,USD,7262,EUR,,2025-12-31,a 20-F,")
    got = OC.for_company(conn, "SNY", "2025-12-31")
    line, = got["lines"]
    assert line["item"] == "net_debt_exchange" and line["sign"] == -1
    assert (7262 + line["value"]) * TODAY["EUR"] == pytest.approx(7262 * YEAR_END)
    assert got["total"] == pytest.approx(-line["value"]) and got["reason"] is None
    assert got["owed_elsewhere"] * TODAY["EUR"] == pytest.approx(7262 * YEAR_END)
    assert "USD 8,533mm owed" in line["note"] and "a 20-F" == line["source"]
    # On a later balance sheet the same dollars are owed, and only the move since it counts.
    later, = OC.for_company(conn, "SNY", "2026-06-30")["lines"]
    dollars = 7262 * YEAR_END
    assert later["value"] == pytest.approx(dollars / TODAY["EUR"] - dollars / HALF_YEAR)
    assert later["value"] < line["value"]
    # With no balance sheet to read it from there is nothing to say.
    assert OC.for_company(conn, "SNY")["lines"] == []
    assert OC.for_company(conn, "SNY", 2025)["lines"] == []
    conn.close()


def test_money_held_abroad_and_a_debt_that_got_smaller_run_the_other_way(tmp_path, monkeypatch):
    conn = _owing(tmp_path, monkeypatch, "SNY,net_debt,USD,-1000,EUR,,2025-12-31,a 20-F,")
    got = OC.for_company(conn, "SNY", "2025-12-31")
    assert got["total"] == pytest.approx(1000 * (YEAR_END / TODAY["EUR"] - 1))
    assert "held" in got["lines"][0]["note"] and got["owed_elsewhere"] < 0
    conn.close()
    # AstraZeneca reports in dollars and owes EUR 800mm: fewer dollars than it did.
    (tmp_path / "azn").mkdir()
    conn = _owing(tmp_path / "azn", monkeypatch, "AZN,net_debt,EUR,800,EUR,,2025-12-31,a page,",
                  currency="USD", ticker="AZN")
    got = OC.for_company(conn, "AZN", "2025-12-31")
    assert got["total"] == pytest.approx(800 * (YEAR_END - TODAY["EUR"]))
    conn.close()


def test_a_claim_owed_in_dollars_is_restated_and_the_table_keeps_what_was_filed(
        tmp_path, monkeypatch):
    conn = _owing(
        tmp_path, monkeypatch,
        "SNY,royalty_payable,USD,,,1,2025-12-31,a 20-F,", "SNY,pension,USD,,,0.25,2025-12-31,x,",
        claims=[("royalty_payable", 1707.0, -1, "2025-12-31", "to Sobi"),
                ("pension", 400.0, -1, "20251231", ""),
                ("stakes", 500.0, 1, "2025-12-31", "")])
    got = {r["item"]: r for r in OC.for_company(conn, "SNY", "2025-12-31")["lines"]}
    more = YEAR_END / TODAY["EUR"]
    assert got["royalty_payable"]["value"] == pytest.approx(1707 * more)
    assert got["royalty_payable"]["filed"] == 1707.0
    assert got["royalty_payable"]["note"].startswith("to Sobi; owed in USD: 1,707mm as filed")
    assert got["pension"]["value"] == pytest.approx(400 * (0.75 + 0.25 * more))
    assert got["stakes"]["value"] == 500.0 and "filed" not in got["stakes"]
    whole = OC.for_company(conn, "SNY", "2025-12-31")
    assert whole["owed_elsewhere"] == pytest.approx((1707 + 100) * more)
    assert whole["total"] == pytest.approx(500 - (1707 + 100) * more - 300)
    assert [r[0] for r in conn.execute("SELECT value FROM other_claims ORDER BY value")] == [
        400.0, 500.0, 1707.0]
    conn.close()


def test_what_is_owed_stays_as_filed_where_a_rate_or_a_row_is_missing(tmp_path, monkeypatch):
    claims = [("royalty_payable", 1707.0, -1, "2025-12-31", "")]
    rows = ("SNY,net_debt,USD,7262,EUR,,2025-12-31,x,", "SNY,royalty_payable,USD,,,1,2025-12-31,x,")
    conn = _owing(tmp_path, monkeypatch, *rows, claims=claims, rates={})
    got = OC.for_company(conn, "SNY", "2025-12-31")
    assert got["total"] == -1707.0 and got["owed_elsewhere"] == 0.0
    conn.close()
    (tmp_path / "other").mkdir()
    conn = _owing(tmp_path / "other", monkeypatch, *rows, claims=claims, ticker="NVS")
    got = OC.for_company(conn, "NVS", "2025-12-31")
    assert got["total"] == -1707.0 and got["owed_elsewhere"] == 0.0
    conn.close()
    # A balance sheet of a day neither the book nor the register has a rate for: nothing is
    # moved, and the line says so.
    (tmp_path / "march").mkdir()
    conn = _owing(tmp_path / "march", monkeypatch, *rows)
    line, = OC.for_company(conn, "SNY", "2026-03-31")["lines"]
    assert line["value"] == 0.0
    assert "no exchange rate on file for USD on 2026-03-31" in line["note"]
    conn.close()


def test_the_register_of_what_is_owed_can_be_read():
    """Every row is in a currency the filer does not report in, carries its source, and is
    either an amount of net debt or a share of a claim the other register holds."""
    curated = {t: {r["item"]: r for r in rows} for t, rows in OC.curated().items()}
    reported = {r["ticker"]: r["reporting_currency"] for r in csv.DictReader(
        (DATA / "companies_seed.csv").open(newline="", encoding="utf-8"))}
    rows = X._read(X.OWED)
    keys = [(r["ticker"], r["item"], r["currency"]) for r in rows]
    assert rows and len(keys) == len(set(keys))
    dated = {(r["date"], r["currency"]) for r in X._read(X.CLOSES)}
    for r in rows:
        assert r["source"] and r["currency"] != reported[r["ticker"]], r
        assert (r["as_of"], "USD") in dated, r
        if r["item"] == "net_debt":
            assert float(r["amount"]) and r["unit"] in (r["currency"], reported[r["ticker"]])
            assert r["currency"] == "USD" or (r["as_of"], r["currency"]) in dated or (
                r["currency"] == "EUR"), r
        else:
            assert 0 < float(r["share"]) <= 1, r
            assert curated[r["ticker"]][r["item"]]["as_of"] == r["as_of"], r


@pytest.mark.parametrize("ticker, own, other, whole", [
    ("SNY", 4586, -476, 11022),                       # note D.17, EUR millions
    ("ROG", 5589 - 4947, 583 - 809, 16160)])          # the currency profile, CHF millions
def test_a_net_debt_by_currency_adds_up_to_the_net_debt(ticker, own, other, whole):
    """With what is in the reporting currency and in currencies the filing does not name,
    neither of them in the register, the rows come to the table's own total."""
    rows = [r for r in X._read(X.OWED) if (r["ticker"], r["item"]) == (ticker, "net_debt")]
    assert len({r["unit"] for r in rows}) == 1
    assert sum(float(r["amount"]) for r in rows) + own + other == whole


def test_every_filer_with_a_debt_restated_has_its_sales_restated(book):
    """The two run against each other, so neither is moved alone."""
    for ticker in {r["ticker"] for r in X._read(X.OWED)}:
        owner = book.execute("SELECT id, reporting_currency FROM companies WHERE ticker = ?",
                             (ticker,)).fetchone()
        mix = X.company_mix(book, owner[0])
        assert mix and set(mix) - {owner[1]}, ticker
