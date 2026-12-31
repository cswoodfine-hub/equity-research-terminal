"""A growth rate struck on the first forecast year's own filed periods is that year over
the year before it, so the year it implies is last year's filed revenue grown once by it
(audit FC-4 of the accuracy plan, 2026-12-27).

On 2026-11-29 half the marketed book's growth rows were re-struck on the nine months of
2026. On 2026-12-10 the quarterly re-base re-dated 41 bases to the four quarters to
September 2026 and left their rates alone, and the engine grew the new base by the rate
for the quarter of a year left: Mounjaro's 2026 read 42,265mm against the 40,051mm its
own rate was struck as."""

import pytest

import assumptions as A
import forecast as F

NINE = ("Pfizer's the exhibit's revenues by product tables: 'PFIZER INC. - REVENUES "
        "THIRD-QUARTER 2026 and 2025 - (UNAUDITED)' and 'PFIZER INC. - REVENUES NINE MONTHS "
        "2026 and 2025 - (UNAUDITED)' (pages 19 and 20), the row 'Eliquis (b)' "
        "(0000078003-26-000125, filed 2026-11-03), the 'Eliquis' row: $7,114mm in the nine "
        "months of 2026 against $5,941mm in the nine months of 2025 (third quarter $2,523mm "
        "against $2,015mm)")
IMPLIED = ("the 2026 the filed quarters imply against the FY2025 reported 22,966mm: the nine "
           "months of 2026 as reported, 29,328mm, and the fourth quarter at the third "
           "quarter's pace, 10,723mm, 40,051mm. Lilly's third-quarter 2026 results (8-K "
           "exhibit 0000059478-26-000104, filed 2026-10-29)")


# --- what the growth row says it was struck on -------------------------------------------

@pytest.mark.parametrize("source, end", [
    (NINE, "2026-09-30"),
    (IMPLIED, "2026-09-30"),
    ("the 2026 the filed quarters imply against the FY2025 reported 459mm: the first nine "
     "months of 2026 as reported, 374mm (Q1 119mm, Q2 150mm, Q3 105mm)", "2026-09-30"),
    ("9M 2026 against 9M 2025 at actual exchange rates, $5,602mm, -12% (AstraZeneca 9M and "
     "Q3 2026 results, 6-K 0001654954-26-009256 (filed 2026-10-30))", "2026-09-30"),
    ("Dupixent's growth as Sanofi reports it: EUR 15,011mm in the nine months of 2026 "
     "(Sanofi's Q3 2026 6-K, 0001121404-26-000009) against EUR 11,468mm in the nine months "
     "of 2025 (Sanofi's Q3 2025 6-K)", "2026-09-30"),
    ("sheet 'P Sales Global CHF': Evrysdi CHF 1,470mm in the nine months to September 2026 "
     "against 1,293mm a year earlier, 1,470 / 1,293 - 1", "2026-09-30"),
    ("the nine months to 2026-09-30 against the same nine months a year before: Insmed 10-Q "
     "for the quarter to 2026-09-30", "2026-09-30"),
    ("'COMETRIQ 1,770 3,052 -42 % 6,351 7,587 -16 %' (thousands; three months and nine "
     "months ended September 30, 2026 and 2025). The nine months: 6,351 against 7,587",
     "2026-09-30"),
    ("Incyte's 10-Q for the quarter to 2026-09-30 (0000879169-26-000066, filed 2026-10-29), "
     "Note 3: 'JAKAFI net sales' $2,400,915 in the nine months of 2026 against $2,264,271",
     "2026-09-30"),
    ("the PMO group's first half of 2026 against the first half of 2025: $459.114mm against "
     "$467.810mm, -1.86% (10-Q 0001193125-26-335003)", "2026-06-30"),
    ("the latest filed quarter over the same quarter a year earlier: product net sales of "
     "$1,516mm in Q2 2026 against $949mm in Q2 2025 (H1 2026 report, 6-K "
     "0001697862-26-000033)", "2026-06-30"),
])
def test_a_rate_struck_on_the_years_own_periods_says_which(source, end):
    assert A.growth_period_end(source, 2026) == end


@pytest.mark.parametrize("source", [
    # last year against the one before it: no period of the forecast year
    "the same product axis a year earlier: $1,450mm in FY2025 against $1,400mm in FY2024, "
    "both in USD",
    "GSK's full-year 2025 results (6-K 0001654954-26-000892, filed 2026-02-04), sales table "
    "by product: £3,558m for the year, which the filing states as +6% at actual exchange "
    "rates against 2024",
    # solved, held or judged: not a measure, whatever it quotes
    "solved, not observed: the rate that carries the 154.4mm run rate to the 300mm peak. "
    "The observed rate, +95% in the third quarter of 2026 against the third quarter of 2025",
    "held at the 2026 run rate: no filing publishes a peak, and its stated growth is +600% "
    "at CER in Q2 2026 against Q2 2025",
    "JUDGEMENT on the measure; the figures are filed. $35.1mm in the fourth quarter of 2025 "
    "to $51.5mm in the third quarter of 2026 against the third quarter of 2025",
    "derived from Vertex's FY2026 guidance of $13.1-13.2bn: the other products are carried "
    "to the full year on their own H1 2026 actuals against H1 2025",
    # a period of the year named with nothing set against it: a report's title, a level
    "Novo Nordisk H1 2026 financial report (6-K 0000353278-26-000023, filed 2026-08-04): "
    "Ozempic adjusted sales of 59,200mm in H1 2026 and 31,375mm in Q2, all in DKK. Novo "
    "guides 2026 adjusted sales growth of 0% to -6% at CER",
    "the FY2025 rate, as restated in the Q3 2026 results release",
    "", None,
])
def test_any_other_rate_says_nothing(source):
    assert A.growth_period_end(source, 2026) is None


def test_the_period_has_to_be_in_the_first_forecast_year():
    """A line that opens in 2027 on a 2026 run rate names 2026's periods and is not a
    measure of 2027."""
    assert A.growth_period_end(NINE, 2027) is None
    assert A.growth_period_end(NINE, None) is None


# --- the first forecast year ---------------------------------------------------------------

def _line(base=36737.0, growth=0.743926, base_end="2026-09-30", through="2026-09-30",
          prior=22966.0, **over):
    scalars = {"therapy_mode": "marketed", "base_revenue": base,
               "revenue_growth_pct": growth, "terminal_growth_pct": 0.0,
               "growth_fade_years": 5, "forecast_start_year": 2026, "forecast_years": 10,
               "wacc": 0.08, "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1,
               "tax_rate": 0.15}
    scalars.update(over)
    actuals = ([{"fiscal_year": 2025, "period": "FY", "value": prior}]
               if prior is not None else [])
    return {"scalars": scalars, "indications": [], "is_marketed": True, "loe": None,
            "actuals": actuals, "base_period_end": base_end, "growth_period_end": through}


def test_a_redated_line_opens_on_the_year_its_own_rate_implies():
    """Mounjaro: 22,966mm in 2025, +74.39% struck as 40,051mm over it, and a base the
    re-base moved to the 36,737mm of the four quarters to September 2026."""
    built = F.build(_line())
    assert built["revenue"][0] == pytest.approx(40051.0, rel=1e-4)
    # the later years fade from there as they always did
    assert built["revenue"][1] == pytest.approx(built["revenue"][0] * (1 + 0.743926 * 0.8))
    assert built["growth_own_year"] == {"through": "2026-09-30", "prior": 22966.0,
                                        "applied": True}
    assert any("struck on 2026's own filed periods" in n and "counted twice" in n
               for n in built["notes"])
    # and it is what the same rate gives on the year it was struck against
    on_the_year = F.build(_line(base=22966.0, base_end="2025-12-31"))
    assert built["revenue"] == pytest.approx(on_the_year["revenue"])
    assert on_the_year["growth_own_year"]["applied"] is False


def test_a_rate_from_another_year_still_grows_the_base_from_where_it_stands():
    """United Therapeutics' Remodulin: a base to September 2026 under FY2025 over FY2024.
    The rate says nothing of 2026, so the base is grown the quarter of a year left."""
    step = F.first_growth_step("2026-09-30", 2026)
    built = F.build(_line(base=503.0, growth=-0.021, through=None, prior=527.0))
    assert built["revenue"][0] == pytest.approx(503.0 * (1 - 0.021) ** step)
    assert built["growth_own_year"] is None


def test_a_rate_struck_before_the_base_ends_grows_the_base():
    """A rate on the first half under a base that runs to September: the base holds a
    quarter the rate never saw, so the base is the newer reading."""
    step = F.first_growth_step("2026-09-30", 2026)
    built = F.build(_line(through="2026-06-30"))
    assert built["revenue"][0] == pytest.approx(36737.0 * 1.743926 ** step)
    assert built["growth_own_year"]["applied"] is False


def test_with_no_year_on_file_to_grow_the_base_is_grown():
    step = F.first_growth_step("2026-09-30", 2026)
    built = F.build(_line(prior=None))
    assert built["revenue"][0] == pytest.approx(36737.0 * 1.743926 ** step)
    assert built["growth_own_year"] == {"through": "2026-09-30", "prior": None,
                                        "applied": False}


def test_a_line_on_its_full_year_is_untouched():
    plain = F.build(_line(base=22966.0, base_end="2025-12-31", through=None))
    stated = F.build(_line(base=22966.0, base_end="2025-12-31"))
    assert stated["revenue"] == pytest.approx(plain["revenue"])
    assert stated["rnpv"] == pytest.approx(plain["rnpv"])


def test_the_ceiling_rule_reads_the_same_path():
    """The ceiling rule's unbound peak is the path the line is grown on, so a re-dated
    line is not held, or let through, on the path that counted growth twice."""
    built = F.build(_line())
    unbound = F.grown_revenue(22966.0, 0.743926, 10, fade_to=0.0, fade_years=5)
    assert built["ceiling_rule"]["implied_peak"] == pytest.approx(max(unbound))


def test_the_period_reaches_the_engine_from_the_rows_own_words(tmp_path):
    from test_forecast import _sotp_db
    import db
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    try:
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end,"
                     " value, unit, source) VALUES (1, 2025, 'FY', '2025-12-31', 8e8, 'USD',"
                     " 't')")
        A.save(conn, 1, [
            {"key": "base_revenue", "value": 1000.0,
             "source": "trailing four quarters as filed, Q4 2025 to Q3 2026"},
            {"key": "revenue_growth_pct", "value": 0.2,
             "source": "$790mm in the nine months of 2026 against $658mm in the nine months "
                       "of 2025"}])
        inputs = A.load(conn, 1)
    finally:
        conn.close()
    assert inputs["base_period_end"] == "2026-09-30"
    assert inputs["growth_period_end"] == "2026-09-30"
    built = F.build(inputs)
    first = dict(zip(built["years"], built["revenue"]))[2026]
    assert first == pytest.approx(800.0 * 1.2)
    assert built["growth_own_year"]["applied"] is True


# --- the book ------------------------------------------------------------------------------

def test_every_redated_line_in_the_book_opens_on_its_own_rates_year(book):
    """The plan's test: a re-dated line's first forecast year equals the year its growth
    rate implies within 1%, and Mounjaro gives 40,051mm."""
    rows = book.execute(
        """SELECT b.asset_id, c.ticker, COALESCE(a.brand_name, a.generic_name) AS name
             FROM assumptions b JOIN assets a ON a.id = b.asset_id
             JOIN companies c ON c.id = a.owner_company_id
            WHERE b.key = 'base_revenue' AND b.scenario = 'base' AND b.indication_id IS NULL
              AND b.year IS NULL AND b.source LIKE 'trailing four quarters as filed%'"""
    ).fetchall()
    if not rows:
        pytest.skip("no base in this book was re-dated to a trailing year")
    checked, seen = 0, {}
    for row in rows:
        inputs = A.load(book, row["asset_id"])
        if inputs.get("sales_path"):
            continue            # its sales are entered year by year, not grown from a base
        if (inputs["scalars"] or {}).get("therapy_mode") != "marketed":
            continue            # Opdivo: re-dated, then made a franchise share of nivolumab
        own = F.growth_own_year(inputs, (inputs["scalars"] or {}).get("forecast_start_year"))
        if not own or not own["prior"] or own["through"] < str(inputs["base_period_end"]):
            continue
        built = F.build(inputs)
        approved = next(part["revenue"][0] for part in built["components"]
                        if part["part"] == "base")
        implied = own["prior"] * (1.0 + inputs["scalars"]["revenue_growth_pct"])
        ceiling = inputs["scalars"].get("revenue_ceiling_musd")
        if ceiling is not None and implied > ceiling:
            continue
        assert approved == pytest.approx(implied, rel=0.01), (row["ticker"], row["name"])
        checked += 1
        seen[(row["ticker"], row["name"])] = approved
    assert checked, "no re-dated line carries a rate struck on its own year"
    if ("LLY", "Mounjaro") in seen:
        assert seen[("LLY", "Mounjaro")] == pytest.approx(40051.0, rel=1e-3)
