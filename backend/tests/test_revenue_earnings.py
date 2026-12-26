"""Product revenue read from an 8-K earnings exhibit, and the period it belongs to.

The fixture is Biogen's Q2 2026 exhibit, cut to the two product tables. It is the case
the module exists for and the case that breaks a naive reader: the six month table and
the three month table state the same products, and the six month heading appears first.
"""

from pathlib import Path

import pytest

import asset_identity
import revenue_earnings as RE

FIXTURE = Path(__file__).parent / "fixtures" / "biib_8k_product_revenue.txt"
BIIB = FIXTURE.read_text()

BRANDS = ["Tecfidera", "Vumerity", "Avonex", "Plegridy", "Tysabri", "Spinraza",
          "Skyclarys", "Qalsody", "Syfovre", "Empaveli", "Byooviz", "Zurzuvae"]

# The Q2 2026 total column, as printed.
QUARTER = {"Tecfidera": 90.9, "Vumerity": 196.5, "Avonex": 170.0, "Plegridy": 55.1,
           "Tysabri": 450.8, "Spinraza": 401.9, "Skyclarys": 167.9, "Qalsody": 31.9,
           "Syfovre": 97.4, "Empaveli": 30.4, "Byooviz": 0.1, "Zurzuvae": 70.8}


def test_reads_every_product_in_the_quarter():
    found = RE.parse(BIIB, BRANDS)
    assert set(found) == set(QUARTER)
    for brand, millions in QUARTER.items():
        assert found[brand]["value"] == pytest.approx(millions * 1e6), brand


def test_the_quarter_wins_over_the_half_year():
    """The trap this module is built around.

    Biogen prints six months before three months, so a reader that takes the first
    heading in the document files 775.9m of half-year Spinraza as one quarter. Every
    product must come back as Q2.
    """
    found = RE.parse(BIIB, BRANDS)
    assert {d["period"] for d in found.values()} == {"Q2"}
    assert found["Spinraza"]["value"] == pytest.approx(401.9e6)


def test_the_half_year_is_still_read_correctly_where_it_is_asked_for():
    """The quarter winning is a choice about what to store, not a failure to read the
    half year. Read on its own the six month table gives the six month figure, and
    401.9 plus the 374.0 of the March quarter is exactly it."""
    import revenue_mdna

    bodies = [body for period, _, _, body in RE.tables(BIIB) if period == "H1"]
    assert bodies, "the six month table should be found"
    halves = [got["Spinraza"] for body in bodies
              if "Spinraza" in (got := revenue_mdna.parse(body, BRANDS))]
    assert halves == [pytest.approx(775.9e6)]


def test_a_product_absent_from_one_table_is_absent_rather_than_wrong():
    """Byooviz has a June quarter figure and no half year row. The missing row must
    stay missing: carrying the quarter into the half year would invent a figure."""
    import revenue_mdna

    # Merged rather than keyed on the last table of each period: Biogen prints a second
    # three month table, the total revenue one, and it states no products at all.
    per_period = {}
    for period, _, _, body in RE.tables(BIIB):
        per_period.setdefault(period, {}).update(revenue_mdna.parse(body, BRANDS))
    assert "Byooviz" in per_period["Q2"]
    assert "Byooviz" not in per_period["H1"]


def test_period_end_and_fiscal_year_come_from_the_heading():
    found = RE.parse(BIIB, BRANDS)
    assert found["Empaveli"]["period_end"] == "2026-06-30"
    assert found["Empaveli"]["fiscal_year"] == 2026


def test_a_product_acquired_mid_year_is_read():
    """Empaveli and Syfovre joined Biogen in May 2026, so they are in no FY2025 data set
    and in no 10-K until 2027. The exhibit is the only source, which is the point."""
    found = RE.parse(BIIB, BRANDS)
    assert found["Empaveli"]["value"] == pytest.approx(30.4e6)
    assert found["Syfovre"]["value"] == pytest.approx(97.4e6)


def test_text_with_no_period_heading_yields_nothing():
    """Never guess. A table with no readable heading is skipped, not dated by the
    filing date or by whatever heading happened to appear earlier."""
    assert RE.tables("SPINRAZA $ 204.3 $ 197.6 $ 401.9") == []
    assert RE.parse("SPINRAZA $ 204.3 $ 197.6 $ 401.9", BRANDS) == {}


def test_read_heading_takes_the_last_one():
    """Biogen's document order. The heading that governs a table is the one directly
    above it, so the later of two is the answer, never the first."""
    text = "For the Six Months Ended June 30, 2026 For the Three Months Ended June 30, 2026"
    assert RE.read_heading(text) == ("Q2", "2026-06-30", 2026)


@pytest.mark.parametrize("months, end_month, expected", [
    (12, 12, "FY"),
    (3, 3, "Q1"),
    (3, 6, "Q2"),
    (3, 9, "Q3"),
    (3, 12, "Q4"),
    (6, 6, "H1"),
    (9, 9, None),        # year to date is neither a quarter nor a year
    (6, 12, None),       # a second half is not a period any caller here asks for
])
def test_span_to_period(months, end_month, expected):
    assert RE.span_to_period(months, end_month) == expected


def test_quarter_label_heading():
    assert RE.read_heading("Second Quarter 2026") == ("Q2", "2026-06-30", 2026)
    assert RE.read_heading("Q4 2025") == ("Q4", "2025-12-31", 2025)


# AbbVie's Q3 2026 release (8-K exhibit 0001551152-26-000033), the quarter's product table
# and the head of the nine months' beneath it.
ABBV_Q3 = (Path(__file__).parent / "fixtures" / "abbv_8k_q3_quarter_ended.txt").read_text()


def test_a_quarter_ended_on_a_day_is_a_quarter_heading():
    """AbbVie heads its quarter "Quarter Ended September 30, 2026" and its year to date
    "Nine Months Ended September 30, 2026". The first was no heading, so every row of the
    quarter's table went unread; the second still heads nothing and fences."""
    assert RE.read_heading("Quarter Ended September 30, 2026") == ("Q3", "2026-09-30", 2026)
    found = RE.parse(ABBV_Q3, ["Skyrizi", "Rinvoq", "Humira", "Creon", "Linzess"])
    assert found["Skyrizi"] == {"value": 5_776e6, "period": "Q3",
                                "period_end": "2026-09-30", "fiscal_year": 2026}
    assert found["Rinvoq"]["value"] == 2_706e6
    assert found["Humira"]["value"] == 683e6
    assert found["Creon"]["value"] == 361e6        # "Creon 361 — 361 (2.2) n/m ..."
    assert found["Linzess"]["value"] == 339e6


def test_extract_writes_quarters_and_is_idempotent(tmp_path):
    import db

    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'Biogen')")
    for i, brand in enumerate(BRANDS, start=1):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                     " VALUES (?, 1, ?, ?)", (i, brand, brand.lower()))
    conn.execute(
        "INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
        "                             section, char_count, text)"
        " VALUES (1, 'acc', '8-K', '2026-07-29', 'exhibit', ?, ?)", (len(BIIB), BIIB))
    conn.commit()
    conn.close()

    # Twelve products in the quarter and eleven in the half year: Byooviz was sold in
    # 2025, so it carries a June quarter figure of 0.1m and no half year row at all.
    first = RE.extract(path)
    assert first["written"] == len(QUARTER) + 11

    conn = db.get_connection(path)
    row = conn.execute(
        "SELECT ar.value, ar.period, ar.period_end, ar.fiscal_year, ar.source"
        "  FROM asset_revenue ar JOIN assets a ON a.id = ar.asset_id"
        " WHERE a.brand_name = 'Empaveli' AND ar.period = 'Q2'").fetchone()
    assert row["value"] == pytest.approx(30.4e6)
    assert row["period_end"] == "2026-06-30"
    assert row["fiscal_year"] == 2026
    assert row["source"] == RE.SOURCE
    conn.close()

    assert RE.extract(path)["written"] == 0          # running again writes nothing


def test_extract_leaves_an_existing_figure_alone(tmp_path):
    """The data sets and a hand entered correction both outrank this."""
    import db

    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'Biogen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                 " VALUES (1, 1, 'Spinraza', 'nusinersen')")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit,"
                 "                           source, is_curated)"
                 " VALUES (1, 2026, 'Q2', 1.0, 'USD', 'hand', 1)")
    conn.execute(
        "INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
        "                             section, char_count, text)"
        " VALUES (1, 'acc', '8-K', '2026-07-29', 'exhibit', ?, ?)", (len(BIIB), BIIB))
    conn.commit()
    conn.close()

    RE.extract(path)
    conn = db.get_connection(path)
    kept = conn.execute("SELECT value, source FROM asset_revenue WHERE asset_id = 1"
                        "  AND period = 'Q2'").fetchone()
    assert kept["value"] == 1.0 and kept["source"] == "hand"
    conn.close()


# --- Table shapes revenue_mdna does not read --------------------------------

GILD = (Path(__file__).parent / "fixtures" / "gild_8k_geography_blocks.txt").read_text()
PFE = (Path(__file__).parent / "fixtures" / "pfe_8k_worldwide_rows.txt").read_text()

GILD_BRANDS = ["Biktarvy", "Descovy", "Genvoya", "Odefsey", "Yeztugo"]
PFE_BRANDS = ["Eliquis", "Ibrance", "Padcev", "Nurtec ODT/Vydura", "Comirnaty", "Paxlovid",
              "Abrysvo"]


def test_geography_block_takes_the_worldwide_total_not_the_us_column():
    """Gilead's brand line carries only the United States figure and the worldwide total
    is a bare line under the regions. Reading the row left to right gives 2,573 for
    Biktarvy, which is the US number and a quarter light."""
    found = RE.read_geography_blocks(GILD)
    assert found["Biktarvy"] == pytest.approx(3361)      # not 2573
    assert found["Descovy"] == pytest.approx(807)        # not 761
    assert found["Yeztugo"] == pytest.approx(166)


def test_geography_block_drops_a_row_that_does_not_reconcile():
    """The gate that makes reading an unlabelled column safe: the regions have to add up
    to the total the filer prints, or the row is not this shape and is not stored."""
    broken = ("Biktarvy U.S. $ 2,573 $ 2,474\n"
              "Europe 437 375\n"
              "Rest of World 352 301\n"
              "9,999 3,150\n")
    assert RE.read_geography_blocks(broken) == {}


def test_worldwide_row_reads_the_first_column():
    """Pfizer leads with worldwide, and puts the name on its own line where a footnote
    marker follows it, so Eliquis's figures are on the line below its name."""
    found = RE.read_worldwide_rows(PFE)
    assert found["Eliquis"] == pytest.approx(2166)
    assert found["Ibrance"] == pytest.approx(1008)
    assert found["Padcev"] == pytest.approx(591)


def test_worldwide_row_drops_a_row_that_does_not_reconcile():
    """United States plus international must equal worldwide."""
    broken = "Eliquis (b)\n9,999 1,923 13% 8% 1,435 1,299 10% 731 624 17% 4%\n"
    assert RE.read_worldwide_rows(broken) == {}


# Regeneron's Q3 2026 release (8-K exhibit 0000872589-26-000032), Table 5's three months.
REGN_Q3 = (Path(__file__).parent / "fixtures" / "regn_8k_q3_us_row_total.txt").read_text()


def test_a_row_of_regions_and_their_total_is_not_a_worldwide_row():
    """Regeneron prints the United States, the rest of the world and the total, this
    quarter and last: "Lynozyfic $ 18.6 $ 0.4 $ 19.0 $ 0.8 $ — $ 0.8". Read as Pfizer's
    shape, 19.0 and 0.8 made the 18.6 in front within one and a half, and the United
    States column passed for the product. Three figures printed to one decimal are good
    to 0.15, and 19.8 is not 18.6."""
    assert "Lynozyfic" not in RE.read_worldwide_rows(REGN_Q3)
    # The table is still read, by the reader its shape belongs to, and the total taken.
    found = RE.read_table(REGN_Q3, ["Lynozyfic", "Libtayo", "Praluent"])
    assert found["Lynozyfic"] == pytest.approx(19.0e6)
    assert found["Libtayo"] == pytest.approx(550.0e6)


def test_read_table_only_returns_names_it_was_given():
    """A subtotal row is shaped exactly like a product row. "Total HIV" reconciles as
    cleanly as Biktarvy does, so the brand list is the only thing separating them."""
    found = RE.read_table(GILD, GILD_BRANDS)
    assert set(found) <= set(GILD_BRANDS)
    assert "Total HIV" not in found
    assert found["Biktarvy"] == pytest.approx(3361e6)


def test_pfizer_period_comes_from_its_own_heading():
    """FIRST-QUARTER 2026, hyphenated, which the sentence form never matched."""
    assert RE.read_heading("FIRST-QUARTER 2026 and 2025 - (UNAUDITED)") == (
        "Q1", "2026-03-31", 2026)


def test_a_period_named_in_prose_is_not_a_heading():
    """Pfizer's exhibit carries a 418 character footnote explaining that its
    international subsidiaries close a month early. It names a period and is not a
    column header, and the table it was governing belonged to someone else."""
    footnote = (
        "(1) The financial statements present the three months ended March 29, 2026 and "
        "March 30, 2025, while Pfizer's first quarter for subsidiaries operating outside "
        "the U.S. reflects the three months ended on February 22, 2026 and February 23, "
        "2025, and certain amounts may not add due to rounding of the underlying values.")
    assert RE.tables(footnote) == []


def test_prose_that_says_ended_on_is_never_a_heading():
    assert RE.tables("the three months ended on March 29, 2026") == []


def test_a_line_item_is_not_a_product():
    for name in ("Launches", "License", "Grant", "Royalty", "Total product sales",
                 "Product And Service Other", "Other HIV"):
        assert not asset_identity.looks_like_a_product(name), name
    for name in ("Eliquis", "Biktarvy", "Padcev", "Livdelzi", "Nurtec ODT/Vydura"):
        assert asset_identity.looks_like_a_product(name), name


# --- Two headings on one line -----------------------------------------------
#
# Vertex prints one product table under both periods side by side. Biogen's case is two
# tables stacked, which the reader handles by taking the nearest heading above. Stacked
# is not this: here the periods run left to right along with the columns, and the figures
# the readers return are the leftmost ones.

VRTX = (Path(__file__).parent / "fixtures" / "vrtx_8k_side_by_side_periods.txt").read_text()

VRTX_BRANDS = ["TRIKAFTA/KAFTRIO", "ALYFTREK", "CASGEVY", "JOURNAVX"]


def test_side_by_side_headings_collapse_to_the_leftmost():
    """The line reads "Three Months Ended June 30, Six Months Ended June 30,". Only the
    second states a year on the line, the first taking it from the shared row beneath, so
    the second was the only heading read and it governed the whole table."""
    assert [(period, end) for period, end, _, _ in RE.tables(VRTX)] == [("Q2", "2026-06-30")]


def test_the_quarter_column_is_not_filed_as_the_half_year():
    """Casgevy's June quarter is 76.4 and its first half is 119.3, two columns to the
    right. Binding the row to the nearest heading above stored 76.4 as six months."""
    found = RE.parse(VRTX, VRTX_BRANDS)
    assert found["CASGEVY"]["value"] == pytest.approx(76.4e6)
    assert found["CASGEVY"]["period"] == "Q2"
    assert found["JOURNAVX"]["value"] == pytest.approx(49.6e6)
    assert found["JOURNAVX"]["period"] == "Q2"


def test_the_half_year_column_is_left_alone_rather_than_guessed():
    """No reader here reaches past the first pair of columns, so the six month figures
    are not extracted at all. Absent beats attributed to the wrong period."""
    values = {brand: row["value"] for brand, row in RE.parse(VRTX, VRTX_BRANDS).items()}
    assert 119.3e6 not in values.values()
    assert 78.6e6 not in values.values()


def test_a_heading_with_no_year_of_its_own_takes_its_neighbours():
    """The first heading on the line ends at "June 30," with the year a row below. Read
    alone it is not a period at all, which is why it was being dropped."""
    line = "Three Months Ended June 30, Six Months Ended June 30,\n2026 2025 2026 2025\n"
    assert [head[:3] for head in RE.tables(line)] == [("Q2", "2026-06-30", 2026)]


# --- Merck: a stacked header, a grouped row, and a grid that must not be read ---------
#
# Merck's exhibit prints its column header one token to a line, "Second Quarter / $ in
# millions / 2026 / 2025", and its full-year table under "Year Ended / $ in millions /
# Dec. 31, 2025". Neither was a heading the reader knew, so the product tables had none
# and were claimed from thousands of characters up the page. Then Table 3, the
# franchise grid, prints every quarter of two years on one row, and read_row proved
# 7,205 + 7,956 = 15,161 and 7,205 + 7,956 + 8,142 + 8,337 = 31,641 as totals: a half
# year stored as Q2 and a full year as Q4, on the product that is half of Merck.

MRK_Q2 = (Path(__file__).parent / "fixtures" / "mrk_8k_stacked_header.txt").read_text()
MRK_Q4 = (Path(__file__).parent / "fixtures" / "mrk_8k_year_ended.txt").read_text()


def test_a_bare_ordinal_over_a_scale_line_is_a_quarter_heading():
    heads = [(p, e, y) for p, e, y, _ in RE.tables(MRK_Q2)]
    assert ("Q2", "2026-06-30", 2026) in heads


def test_year_ended_over_a_scale_line_is_a_full_year_heading():
    heads = [(p, e, y) for p, e, y, _ in RE.tables(MRK_Q4)]
    assert ("Q4", "2025-12-31", 2025) in heads
    assert ("FY", "2025-12-31", 2025) in heads          # "Year Ended / $ in millions / Dec. 31, 2025"


def test_the_quarter_heading_does_not_reach_into_the_full_year_table():
    bodies = {p: body for p, _, _, body in RE.tables(MRK_Q4)}
    assert "31,680" not in bodies["Q4"]
    assert "31,680" in bodies["FY"]


def test_the_grid_is_fenced_and_never_read_as_a_quarter():
    """Table 3's Keytruda row sums three ways. None of those sums may come back."""
    found = RE.parse(MRK_Q2, ["Keytruda", "Keytruda Qlex", "Bridion"])
    values = {round(v["value"] / 1e6) for v in found.values()}
    assert not values & {15161, 15810, 31641, 7906, 7904}
    for _, _, _, body in RE.tables(MRK_Q2):
        assert "15,161" not in body                     # the grid is inside no heading's reach


def test_a_group_member_is_not_booked_the_group():
    """"KEYTRUDA/ KEYTRUDA QLEX 8,366": the first name was never read, the second was."""
    found = RE.parse(MRK_Q2, ["Keytruda", "Keytruda Qlex", "Gardasil", "Gardasil 9"])
    assert "Keytruda Qlex" not in found
    assert "Gardasil 9" not in found
    assert "Keytruda" not in found and "Gardasil" not in found


def test_a_product_on_its_own_line_is_read_from_the_stacked_table():
    """"WINREVAIR 588 336 75 % 75 %": a row of bare figures under a thousand, which the
    money test refused outright until a percentage closing the row made them readable."""
    found = RE.parse(MRK_Q2, ["Winrevair", "Keytruda", "Gardasil 9"])
    assert found["Winrevair"]["value"] == pytest.approx(588e6)
    assert found["Winrevair"]["period"] == "Q2"
    assert found["Winrevair"]["fiscal_year"] == 2026


def test_a_month_can_be_abbreviated():
    heads = [(p, e) for p, e, _, _ in RE.tables("Year Ended\n$ in millions\nDec. 31, 2025\n")]
    assert heads == [("FY", "2025-12-31")]
    heads = [(p, e) for p, e, _, _ in RE.tables("Three Months Ended Sept. 30, 2025\n")]
    assert heads == [("Q3", "2025-09-30")]


def test_a_long_year_ended_line_is_still_a_fence_not_a_heading():
    """Bristol Myers' 190-character column header names "Year Ended" three times and is
    too long to be a heading. Reading "year ended" as a span must not promote it."""
    line = ("($ amounts in millions) Year Ended December 31, 2025 % Change from Year Ended "
            "December 31, 2024 % Change from Year Ended December 31, 2024 Ex-F/X**\n"
            "Eliquis 10,239 4,205 14,443 6 % 14 % 8 %\n")
    assert RE.tables(line) == []
    assert RE._unread_headings(line, set()) == [0]


# --- BioMarin: the same header, wrapped ----------------------------------------------
#
# One header over six columns and two headings across three lines:
#
#     Three Months Ended
#     June 30, Six Months Ended
#     June 30,
#     2026 2025 % Change 2026 2025 % Change
#
# Keyed on a shared line, the three month heading was invisible and the six month one
# took the table, so VOXZOGO's June quarter of $253mm was filed as a half year against
# the $472mm printed three columns along.

BMRN = (Path(__file__).parent / "fixtures" / "bmrn_8k_wrapped_header.txt").read_text()

BMRN_BRANDS = ["Voxzogo", "Vimizim", "Naglazyme", "Palynziq", "Brineura"]


def test_a_wrapped_header_still_collapses_to_its_leftmost_heading():
    assert [(p, e, y) for p, e, y, _ in RE.tables(BMRN)] == [("Q2", "2026-06-30", 2026)]


def test_the_quarter_column_is_read_not_the_half_year_three_along():
    found = RE.parse(BMRN, BMRN_BRANDS)
    assert found["Voxzogo"]["value"] == pytest.approx(253e6)
    assert found["Voxzogo"]["period"] == "Q2"
    assert found["Vimizim"]["value"] == pytest.approx(194e6)
    values = {round(v["value"] / 1e6) for v in found.values()}
    assert not values & {472, 405, 265}          # none of the six month columns


def test_the_dropped_half_of_a_header_does_not_fence_its_own_table():
    """The six month heading sits on a line of its own once the header wraps. Fencing
    there cut the table off from the heading just chosen for it, and nothing was read."""
    assert RE.parse(BMRN, BMRN_BRANDS)


# --- Pfizer: a year-to-date table under a quarterly heading ---------------------------
#
# Pfizer heads its cumulative table "SIX MONTHS 2026 and 2025 - (UNAUDITED)", which says
# neither "ended" nor a month, so it was no heading at all and the "SECOND-QUARTER 2026
# and 2025" heading above it took the table. Every Pfizer quarter after the first was
# therefore the year to date: Eliquis was stored at 1,923, 3,926, 5,941 and 7,961 for the
# four quarters of 2025, the last of which is its reported year.

def test_a_span_headed_with_years_alone_is_a_heading():
    assert [(p, e, y) for p, e, y, _ in RE.tables(
        "SIX MONTHS 2026 and 2025 - (UNAUDITED)\nEliquis 4,591 3,926 17%\n")] == [
        ("H1", "2026-06-30", 2026)]
    assert [(p, e, y) for p, e, y, _ in RE.tables(
        "THREE MONTHS 2026 and 2025\nEliquis 2,425 2,003\n")] == [("Q1", "2026-03-31", 2026)]


def test_nine_months_is_not_a_period_and_fences_instead():
    """Nine months is neither a quarter nor a year, so it heads nothing. Without the
    fence the quarterly heading above reached down and took the cumulative column."""
    # A table's worth of rows between the two headings, because that is what separates
    # them in the filing. Two headings closer together than that are one header over one
    # table's columns, which is the Vertex and BioMarin case and is collapsed instead.
    quarter = "\n".join(f"Product{n} {n * 11},{n:03d} {n * 10},{n:03d}" for n in range(1, 9))
    text = ("THIRD-QUARTER 2025 and 2024 - (UNAUDITED)\n" + quarter + "\nEliquis 2,015 1,900\n"
            "NINE MONTHS 2025 and 2024 - (UNAUDITED)\n" + quarter + "\nEliquis 5,941 5,600\n")
    heads = RE.tables(text)
    assert [(p, e) for p, e, _, _ in heads] == [("Q3", "2025-09-30")]
    assert "5,941" not in heads[0][3]


def test_the_prose_that_names_a_span_is_not_a_heading():
    """"Results for the second quarter and first six months of 2026 and 2025 are
    summarized below" is short enough to pass for a header line and sits above the
    quarterly table. The pattern is anchored to the start of a line for that reason."""
    line = ("Results for the second quarter and first six months of 2026 and 2025 (7) are "
            "summarized below.\n")
    assert not [h for h in RE.tables(line) if h[0] == "H1"]


# --- GSK: a British filer, headings with the day first, sterling, nil cells as dashes ---

GSK = (Path(__file__).parent / "fixtures" / "gsk_6k_day_first_headings.txt").read_text()
GSK_BRANDS = ["Dovato", "Cabenuva Kit", "Shingrix", "Trelegy Ellipta", "Breo Ellipta",
              "Ojjaara", "Ventolin", "Menveo", "Flovent", "Nucala", "Tivicay", "Juluca",
              "Infanrix", "Pediarix", "Advair Hfa", "Advair Diskus 500/50"]


def _by_period(text, brands):
    out = {}
    for period, period_end, year, body in RE.tables(text):
        for brand, value in RE.read_table(body, brands).items():
            out.setdefault(period, {})[brand] = value
    return out


def test_a_heading_with_the_day_first_is_a_heading():
    """"year ended 31 December 2025" is the year and "three months ended 31 December
    2025" is the fourth quarter, however the filer orders the date."""
    heads = {(period, period_end, year) for period, period_end, year, _ in RE.tables(GSK)}
    assert ("FY", "2025-12-31", 2025) in heads
    assert ("Q4", "2025-12-31", 2025) in heads


def test_the_full_year_table_reads_under_the_full_year_heading():
    found = _by_period(GSK, GSK_BRANDS)
    assert found["FY"]["Dovato"] == pytest.approx(2678e6)
    assert found["FY"]["Shingrix"] == pytest.approx(3558e6)
    assert found["FY"]["Trelegy Ellipta"] == pytest.approx(2986e6)
    assert found["Q4"]["Dovato"] == pytest.approx(758e6)


def test_a_nil_printed_as_a_dash_does_not_end_the_row():
    """Ventolin 703 – 3 365: the dash is nil growth, and a pattern that stopped at it
    left a single bare 703, which is refused on its own."""
    assert _by_period(GSK, GSK_BRANDS)["FY"]["Ventolin"] == pytest.approx(703e6)


# Novartis's Q3 2026 release (6-K exhibit_2 0001114448-26-000014), the appendix's quarter
# table, narrow spaces as filed.
NVS_Q3 = (Path(__file__).parent / "fixtures" / "nvs_6k_q3_en_dash_falls.txt").read_text()


def test_a_fall_printed_with_an_en_dash_does_not_end_the_row():
    """Novartis prints a fall as an en dash and a narrow space, "Xolair 2 331 440 –25 –25"
    once the space is closed up. "–25" was no minus a reader knew, the row's cells ended
    at it, and 331 and 440 alone are no row: Xolair's and Promacta's quarters went
    unread. A dash standing alone is still a nil (Ventolin above)."""
    found = RE.parse(NVS_Q3, ["Xolair", "Promacta", "Entresto", "Kesimpta"])
    assert found["Xolair"] == {"value": 331e6, "period": "Q3",
                               "period_end": "2026-09-30", "fiscal_year": 2026}
    assert found["Promacta"]["value"] == 142e6     # "Promacta/Revolade 4 142 362 –61 –61"
    assert found["Entresto"]["value"] == 1_165e6
    assert found["Kesimpta"]["value"] == 1_484e6


def test_two_growth_rates_do_not_add_up_to_a_total():
    """Menveo 402 4 6 303 2 5 8: 2 and 5 make 7, and 8 was returned as the total."""
    assert _by_period(GSK, GSK_BRANDS)["FY"]["Menveo"] == pytest.approx(402e6)


def test_a_second_name_for_the_same_product_is_not_a_group():
    """Relvar/Breo Ellipta and Ojjaara/Omjjara are one product each under two names,
    and Relvar and Omjjara are not products on file. Infanrix, Pediarix are two
    products on file, so that figure belongs to neither."""
    found = _by_period(GSK, GSK_BRANDS)["FY"]
    assert found["Breo Ellipta"] == pytest.approx(1017e6)
    assert found["Ojjaara"] == pytest.approx(554e6)
    assert found["Flovent"] == pytest.approx(421e6)
    assert "Infanrix" not in found and "Pediarix" not in found


def test_the_presentation_word_fda_appends_is_not_required_of_the_filer():
    """The approval says Cabenuva Kit and the table says Cabenuva."""
    assert _by_period(GSK, GSK_BRANDS)["FY"]["Cabenuva Kit"] == pytest.approx(1402e6)


def test_two_products_sharing_a_stem_are_not_read_from_one_row():
    """Seretide/Advair is one row, and Advair Hfa and Advair Diskus are two products on
    file; neither can claim it."""
    found = _by_period(GSK, GSK_BRANDS)["FY"]
    assert "Advair Hfa" not in found and "Advair Diskus 500/50" not in found


def test_a_quarter_label_after_a_half_year_label_does_not_head_the_rows():
    """AstraZeneca heads its product table "H1 2026 ... Q2 2026", and every row leads
    with the half year. Under a Q2 heading Strensiq's 1,053 for the half was filed as
    the quarter. The heading is dropped and the rows go unread."""
    text = ("Table 3: Product Revenue (PR) by medicine\n\u200b\nH1 2026\n\u200b\n% Change\n"
            "\u200b\nQ2 2026\n\u200b\n% Change\n$m\n% Total\nActual\nCER\n$m\n% Total\n"
            "Actual\nCER\nStrensiq\n1,053\n\u200b\n3\n\u200b\n41\n\u200b\n40\n\u200b\n536\n"
            "\u200b\n3\n\u200b\n36\n\u200b\n36\nKoselugo\n347\n1\n26\n21\n177\n1\n29\n27\n")
    assert RE.tables(text) == []
    # Nor does a heading further up the page reach down and claim the rows instead.
    above = "Outlook for Q3 2026 is unchanged.\n" + text
    assert all("Strensiq" not in body for _p, _e, _y, body in RE.tables(above))


def test_a_quarter_label_after_a_nine_month_label_does_not_head_the_rows():
    """AstraZeneca's third-quarter table: "9M 2026 ... Q3 2026", and Tezspire's 1,123
    for nine months was filed as the quarter (429 is the quarter, four places along)."""
    text = ("Table 3: Product Revenue (PR) by medicine\n9M 2026\n% Change\nQ3 2026\n%\n"
            "Change\n$m\n% Total\nActual\nCER\n$m\n% Total\nActual\nCER\n"
            "Tezspire\n1,123\n2\n46\n44\n429\n3\n50\n51\n")
    assert RE.tables(text) == []


def test_a_bare_year_before_a_quarter_label_is_the_same_grid():
    """GSK's narrative table is headed "2025 / Q4 2025" and Nucala's row reads 2,008
    for the year and then 567 for the quarter."""
    text = ("2025\nQ4 2025\n£m\nAER\nCER\n£m\nAER\nCER\nNucala\n2,008\n13%\n15%\n567\n17%\n19%\n")
    assert RE.tables(text) == []


def test_the_quarter_first_and_the_year_to_date_after_it_still_heads():
    """The other order is fine: GSK's "Q2 2026 / Year to date" leads with the quarter."""
    text = ("Q2 2026\nYear to date\nKey Drivers\n£m\nAER%\nCER%\n£m\nAER%\nCER%\n"
            "Nucala\n610\n22\n23\n1,094\n16\n18\n")
    found = _by_period(text, ["Nucala"])
    assert found == {"Q2": {"Nucala": pytest.approx(610e6)}}


def test_narrow_space_thousands_are_one_number():
    """Novartis prints "Pluvicto 674 564 20 20 1 967": 1,967 is nine months, 674 the quarter."""
    assert RE._THIN_THOUSANDS.sub(",", "Pluvicto 674 564 20 20 1 967 1 389 42 41") == \
        "Pluvicto 674 564 20 20 1,967 1,389 42 41"
