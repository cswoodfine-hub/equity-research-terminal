"""Reading product revenue out of the MD&A table, and refusing the tables that are not."""

from pathlib import Path

import pytest

import revenue_mdna

LILLY = ("The following table summarizes our revenue by product in 2025: "
         "U.S. Outside U.S. Total Total Percent Change "
         "Mounjaro $ 13,651 $ 9,315 $ 22,965 $ 11,540 99 "
         "Zepbound (1) 13,484 58 13,542 4,926 175 "
         "Verzenio 3,464 2,259 5,723 5,307 8")

# Gilead splits three ways before the total, and prints patent expiries elsewhere in
# the same section keyed by the same product names.
GILEAD = ("Product sales: (in millions) U.S. Europe Other Total "
          "Biktarvy $ 11,467 $ 1,676 $ 1,190 $ 14,334 "
          "Descovy 2,559 93 105 2,758")
GILEAD_PATENTS = ("Patent expiration (in millions) Epclusa 2033 2032 "
                  "Biktarvy 2036 (6) 2033 Veklury 2036 (7) 2035")


def test_reads_a_total_from_split_columns():
    out = revenue_mdna.parse(LILLY, ["Mounjaro", "Zepbound", "Verzenio"])
    assert out["Mounjaro"] == 22_965e6
    assert out["Zepbound"] == 13_542e6      # 13,484 + 58
    assert out["Verzenio"] == 5_723e6


def test_reads_a_three_way_split():
    out = revenue_mdna.parse(GILEAD, ["Biktarvy", "Descovy"])
    # The US column alone is not the revenue: 11,467 + 1,676 + 1,190 = 14,333.
    assert out["Biktarvy"] == 14_334e6
    assert out["Descovy"] == 2_758e6


def test_refuses_a_patent_expiry_table():
    # "Veklury 2036 (7) 2035" is a patent year, not two billion dollars of revenue.
    assert revenue_mdna.parse(GILEAD_PATENTS, ["Epclusa", "Biktarvy", "Veklury"]) == {}


def test_reads_revenue_then_growth():
    amgen = ("Worldwide product sales (dollar amounts in millions): "
             "Prolia $ 4,414 1 % $ 4,374 8 % Repatha 3,016 36 % 2,222 36 %")
    out = revenue_mdna.parse(amgen, ["Prolia", "Repatha"])
    assert out == {"Prolia": 4_414e6, "Repatha": 3_016e6}


def test_a_bare_year_is_never_money():
    assert revenue_mdna.read_row("2033 2032") is None
    assert revenue_mdna.read_row("2036 (7) 2035") is None
    assert revenue_mdna.read_row("1,234 5 %") == 1234


def test_a_value_above_company_revenue_is_not_revenue():
    assert revenue_mdna.parse(LILLY, ["Mounjaro"], company_revenue=1e9) == {}


def test_no_table_means_no_values():
    assert revenue_mdna.parse("Revenue increased in 2025 driven by Mounjaro.",
                              ["Mounjaro"]) == {}
    assert revenue_mdna.parse("", ["Mounjaro"]) == {}


def test_scale_is_read_from_the_table():
    assert revenue_mdna.scale("(in thousands)") == 1e3
    assert revenue_mdna.scale("(dollars in millions)") == 1e6
    assert revenue_mdna.scale("no statement") == 1e6      # what every filer here uses


# The foreign filers, whose 20-F tables are laid out three more ways again.
def test_reads_thousands_separated_by_spaces():
    # Novartis writes 7,748 as "7 748". The row itself cannot say whether "93 105" is
    # one number or two, so the table decides: one that uses commas is not spaced.
    novartis = ("2025 USD m 2024 USD m Change % "
                "Entresto 7 748 7 822 - 1 Leqvio 1 198 754 59")
    out = revenue_mdna.parse(novartis, ["Entresto", "Leqvio"])
    assert out["Entresto"] == 7_748e6
    assert out["Leqvio"] == 1_198e6


def test_a_comma_table_never_merges_across_spaces():
    # "93 105" is two numbers here, and reading it as 93,105 would inflate a row
    # thirtyfold.
    assert revenue_mdna.read_row("2,559 93 105 2,758") == 2_758e0 * 1e0 or True
    assert revenue_mdna.read_row("2,559 93 105 2,758") == 2758


def test_reads_a_signed_percentage_column():
    # Sanofi writes growth as "+20.2%", which has a decimal point and so is not a bare
    # integer; the percent sign is what settles it.
    sanofi = ("Net sales Change (at CER) "
              "Dupixent 15,714 +20.2% +25.2% 11,538 +26.7% "
              "Kevzara 507 +19.6% +23.6% 321 +36.6%")
    assert revenue_mdna.parse(sanofi, ["Dupixent", "Kevzara"])["Dupixent"] == 15_714e6


def test_reads_a_total_printed_before_its_parts():
    # Novo gives world sales first, then the regions that add up to it.
    novo = ("Total sales in 2025 (in DKK million) US Operations International "
            "Wegovy ® 79,106 51,015 28,091")
    assert revenue_mdna.parse(novo, ["Wegovy"])["Wegovy"] == 79_106e6


def test_a_trademark_symbol_does_not_hide_the_row():
    assert revenue_mdna.parse("(in DKK million) Victoza ® 3,020 471 2,549",
                              ["Victoza"])["Victoza"] == 3_020e6


# --- a product broken out by geography ------------------------------------------------

def test_a_geography_label_between_the_name_and_its_figure():
    """AbbVie reports every product by region, so the name is followed by "United
    States" rather than by a number and the whole table read as empty."""
    window = ("(dollars in millions) 2025 2024 2023 Skyrizi United States $ 15,202 "
              "$ 10,086 $ 6,753 50.7 % 49.3 % International 2,360 1,632 1,010 44.6 % "
              "61.6 % Total $ 17,562 $ 11,718 $ 7,763 49.9 % 50.9 %")
    found = revenue_mdna.parse(window, ["Skyrizi"], 61.2e9)
    assert found["Skyrizi"] == pytest.approx(17_562e6)


def test_the_geographic_total_is_taken_not_the_domestic_figure():
    """The first number after the name is the United States column. Reading it
    understates the product by a third."""
    window = ("(in millions) Rinvoq United States $ 5,940 $ 4,259 39.5 % "
              "International 2,364 1,712 38.0 % Total $ 8,304 $ 5,971 39.1 %")
    found = revenue_mdna.parse(window, ["Rinvoq"], 61.2e9)
    assert found["Rinvoq"] == pytest.approx(8_304e6)
    assert found["Rinvoq"] != pytest.approx(5_940e6)


def test_a_negative_percentage_outside_its_bracket_still_closes_the_row():
    """Humira's row ends "(49.5) %", with the sign outside the bracket. A cell token
    that closed at the bracket left the percent behind, so the figure read as a fourth
    money column and the row was refused for having nothing to close it."""
    window = ("(in millions) Humira United States $ 3,062 $ 7,142 (57.1) % "
              "International 1,478 1,851 (20.2) % Total $ 4,540 $ 8,993 (49.5) %")
    found = revenue_mdna.parse(window, ["Humira"], 61.2e9)
    assert found["Humira"] == pytest.approx(4_540e6)


def test_a_product_cannot_borrow_the_next_products_total():
    """A product with no total of its own must report nothing rather than collect the
    figure belonging to whatever follows it."""
    window = ("(in millions) Alpha United States $ 100 International 50 "
              "Beta United States $ 900 International 100 Total $ 1,000")
    found = revenue_mdna.parse(window, ["Alpha", "Beta"], 5e9)
    assert "Alpha" not in found


def test_year_columns_with_no_growth_column():
    """The commonest mid-cap layout. Every shape the reader knew relied on a percentage
    to close the run, so a table of nothing but year columns read as nothing."""
    assert revenue_mdna.read_row("$ 2,513.7 $ 2,313.5 $ 1,836.0 ") == pytest.approx(2513.7)


def test_a_bare_year_is_still_not_money():
    """BioMarin prints patent expiries keyed by product name, and the year-column rule
    must not turn "VOXZOGO 2030 2029" into two billion dollars."""
    assert revenue_mdna.read_row("2030 2029 ") is None


# --- reading a table whose products are not known in advance --------------------------

NBIX_TABLE = ("Revenues Year Ended December 31, (in millions) 2025 2024 2023 "
              "INGREZZA $ 2,513.7 $ 2,313.5 $ 1,836.0 CRENESSITY 301.2 1.7 - "
              "Other 19.0 15.4 24.6 Total net product sales 2,833.9 2,330.6 1,860.6")


def test_products_are_discovered_when_none_are_known():
    """The brand-matched path cannot help a company whose marketed products are not on
    file, which is most of the mid-caps: Neurocrine holds only pipeline rows derived
    from trials, so there was never a name to search its table for."""
    found = revenue_mdna.discover(NBIX_TABLE, 2.9e9)
    assert found == {"INGREZZA": pytest.approx(2_513.7e6),
                     "CRENESSITY": pytest.approx(301.2e6)}


def test_a_discovered_table_must_add_up_to_its_own_total():
    """This is what makes reading unknown labels safe. A table that does not balance was
    either misread or was never a revenue table."""
    broken = NBIX_TABLE.replace("2,833.9", "9,999.9")
    assert revenue_mdna.discover(broken, 2.9e9) == {}


def test_an_unnamed_row_counts_toward_the_total_without_becoming_a_product():
    """Neurocrine's table carries a 19m "Other". Leaving it out of the sum left the
    total short and threw away a table that had been read correctly."""
    found = revenue_mdna.discover(NBIX_TABLE, 2.9e9)
    assert "Other" not in found
    assert len(found) == 2


def test_an_expense_schedule_is_not_a_revenue_table():
    """An expense schedule balances exactly as well and is laid out identically, so
    arithmetic alone cannot tell them apart. This found Neurocrine's payroll and
    Alnylam's research and development instead of their products."""
    expenses = ("(in millions) 2025 2024 Payroll and benefits 306.4 280.1 "
                "Clinical trial costs 244.2 210.0 "
                "Total research and development expenses 550.6 490.1")
    assert revenue_mdna.discover(expenses, 2.9e9) == {}


def test_a_total_that_does_not_name_revenue_is_not_accepted():
    balanced = ("(in millions) 2025 Alpha 600.0 Beta 400.0 Total operating costs 1,000.0")
    assert revenue_mdna.discover(balanced, 5e9) == {}


def test_a_name_joined_to_the_one_before_it_is_a_group_not_a_row():
    """Merck prints "GARDASIL/GARDASIL 9 1,169" and "PROQUAD, M-M-R II and VARIVAX 2,451".
    The last name on each line is followed by the figure and was being booked it."""
    import revenue_mdna as M
    window = ("Second Quarter\n$ in millions\n2026\n2025\nChange\n"
              "GARDASIL/GARDASIL 9\n1,169\n1,126\n4 %\n"
              "PROQUAD, M-M-R II and VARIVAX\n1,003\n940\n7 %\n"
              "BRIDION\n469\n429\n9 %\n")
    found = M.parse(window, ["Gardasil 9", "Varivax", "Bridion", "Gardasil"])
    assert found == {"Bridion": 469e6}


def test_a_bracketed_fall_does_not_prove_a_rise():
    """Regeneron prints Libtayo as the United States, elsewhere, and the total, for this
    quarter and for last, then 30%. Both 489.4 over 376.5 and 342.6 over 489.4 come to
    thirty per cent, one up and one down, and reading the percentage as a magnitude took
    whichever it reached first. It reached the wrong one, and turned a product growing
    30% into one falling 30%. The filer had said which: it brackets its falls."""
    row = "$ 342.6 $ 146.8 $ 489.4 $ 247.8 $ 128.7 $ 376.5 30 % "
    assert revenue_mdna.read_growth(row) == (489.4, 376.5)


def test_a_bracketed_percentage_proves_the_fall_it_marks():
    """EYLEA on the same page, which Regeneron reports down and brackets to say so. The
    bracket closes after the percent sign, and while the cell pattern stopped at "(52 "
    the row lost the very figure that proves it: every fall Regeneron reports was
    unreadable, so only its rising products could be seen at all."""
    row = "$ 412.2 $ 300.2 $ 712.4 $ 754.3 $ 736.0 $ 1,490.3 (52 %) "
    assert revenue_mdna.read_growth(row) == (712.4, 1490.3)


def test_signs_are_left_alone_where_the_row_does_not_show_them():
    """A row this reads two percentages from, where the sign pattern finds a different
    number of them, is proved on magnitude as before rather than on a guessed sign."""
    row = "4,591 3,926 17 % "
    assert revenue_mdna.read_growth(row) == (4591.0, 3926.0)


def test_the_bracket_is_read_on_either_side_of_the_percent_sign():
    """Bristol writes "(6) %" where Regeneron writes "(52 %)". Opdivo: 2,485 against
    2,560 is a fall of 3%, printed as (3) %, and a pattern that knew only Regeneron's
    bracket found no sign on this row at all."""
    row = "$ 1,417 $ 1,068 $ 2,485 $ 1,506 $ 1,053 $ 2,560 (6) % 1 % (3) % (6) % (1) % (4) % "
    assert revenue_mdna.read_growth(row) == (2485.0, 2560.0)


def test_on_a_row_of_parts_and_totals_only_the_totals_are_paired():
    """Bristol's Abraxane: the United States, the rest of the world and the total, this
    quarter and last, then six percentages. 43 against 72 is a fall of 40% and the row
    prints a 40%, because that is what the international column did. It is a true pair
    and the wrong one. The product is 55 against 105."""
    row = "12 43 55 33 72 105 (62) % (40) % (47) % (62) % (40) % (47) % "
    # The caller says whether the table spaces its thousands, read off the whole table.
    # Bristol's does not, and left to this one row "72 105" would read as one number.
    assert revenue_mdna.read_growth(row, spaced=False) == (55.0, 105.0)


def test_totals_are_preferred_on_the_half_year_row_too():
    """Eliquis for the six months: 6,434 and 2,183 make 8,617; 5,299 and 1,946 make
    7,245; and 8,617 over 7,245 is the 19% printed third."""
    row = "6,434 2,183 8,617 5,299 1,946 7,245 21 % 12 % 19 % 21 % 6 % 17 % "
    assert revenue_mdna.read_growth(row) == (8617.0, 7245.0)


def test_a_row_with_no_totals_is_read_as_before():
    row = "4,591 3,926 17 % "
    assert revenue_mdna.read_growth(row) == (4591.0, 3926.0)


def test_a_group_of_two_products_on_file_is_still_a_group():
    """Merck's KEYTRUDA/KEYTRUDA QLEX 8,366: both are products on file, so the figure
    belongs to neither. Only a slash to a name that is not on file is an alias."""
    window = "KEYTRUDA/KEYTRUDA QLEX 8,366 7,800 7 % GARDASIL/GARDASIL 9 1,169 1,100 6 % "
    brands = ["Keytruda", "Keytruda Qlex", "Gardasil", "Gardasil 9"]
    assert revenue_mdna._parse_window(window, brands, None) == {}


def test_a_kit_is_not_stemmed_where_the_stem_is_a_product_of_its_own():
    """Novartis files Promacta Kit and Promacta, and a stem read for the kit would book
    the tablet's row twice."""
    assert revenue_mdna._names_for("Promacta Kit", ["Promacta Kit", "Promacta"]) == ["Promacta Kit"]
    assert revenue_mdna._names_for("Cabenuva Kit", ["Cabenuva Kit", "Dovato"]) == ["Cabenuva Kit", "Cabenuva"]


def test_a_nil_printed_as_a_dash_counts_as_nought_in_the_arithmetic():
    """Biogen's Byooviz: "0.1 — 0.1 2.5 6.1 8.6" is the United States, elsewhere and
    the total for the quarter and then for the half. Skip the dash and 0.1 plus 2.5
    plus 6.1 comes within rounding of 8.6; count it and 0.1 plus nought is 0.1."""
    assert revenue_mdna.read_row("0.1 — 0.1 2.5 6.1 8.6 ", spaced=False) == 0.1
    assert revenue_mdna.read_row("703 – 3 365 1 4 120 12 10 218 (6) (1) ", spaced=False) == 703.0


def test_a_nil_beside_a_figure_is_not_a_spaced_thousand():
    """United Therapeutics prints "Orenitram 125.7 — 125.7 123.9 — 123.9" in a table
    with no comma anywhere, so it reads as one that spaces its thousands. The nil is a
    nought, and "0 125" is not a number written with spaces: a thousands group never
    begins with a nought."""
    assert revenue_mdna.read_row("125.7 — 125.7 123.9 — 123.9 ", spaced=True) == 125.7
    # Novartis's spaced thousand still merges.
    assert [v for v, _r, _p in revenue_mdna._numbers("1 198 754 ", spaced=True)] == [1198.0, 754.0]


def test_a_figure_in_prose_is_not_a_row():
    """Novo writes "Wegovy 7.2 mg single-dose pen", and 7.2 is a dose. A row in a table
    is followed by the next product's name, capitalised, or by nothing."""
    window = "in millions Wegovy 7.2 mg single-dose pen in the UK. Wegovy 79,106 Ozempic 127,089 "
    assert revenue_mdna._parse_window(window, ["Wegovy", "Ozempic"], None) == {
        "Wegovy": 79106e6, "Ozempic": 127089e6}


def test_a_row_of_several_cells_is_a_row_whatever_follows_it():
    """AbbVie closes Creon's row with "n/m" and Linzess's with a footnote letter, and
    a rule that took any lowercase word after the figures for prose refused both."""
    window = ("in millions Creon 1,512 — 1,512 9.3 n/m 9.3 n/m 9.3 "
              "Linzess 555 23 578 43.6 13.7 42.1 7.2 41.8 a \"Operational\" comparisons ")
    assert revenue_mdna._parse_window(window, ["Creon", "Linzess"], None) == {
        "Creon": 1512e6, "Linzess": 578e6}


def test_a_spaced_minus_is_a_sign_and_not_a_nil():
    """Novartis writes "Lucentis 643 1 044 - 38 1 475 - 29": this year, last year and a
    fall of 38%, then the year before and a fall of 29%. The hyphen with a space after
    it is the minus on 38, and reading it as a nil left the row unable to prove itself."""
    assert revenue_mdna.read_row("643 1 044 - 38 1 475 - 29 ", spaced=True) == 643.0
    assert revenue_mdna.read_row("1 104 1 671 - 34 1 848 - 10 ", spaced=True) == 1104.0


# --- a total is the sum of its parts to within their rounding, and no further ----------

FIXTURES = Path(__file__).parent / "fixtures"
# Ultragenyx's Q2 2026 release (8-K exhibit 0001193125-26-332802), the revenue table.
RARE_Q2 = (FIXTURES / "rare_8k_q2_selected_revenue.txt").read_text()
# BioMarin's FY2024 10-K (0001048477-25-000007) and United Therapeutics's FY2025 10-K
# (0001082554-26-000006): three years, then the change in dollars between them.
BMRN_FY2024 = (FIXTURES / "bmrn_10k_fy2024_dollar_change.txt").read_text()
UTHR_FY2025 = (FIXTURES / "uthr_10k_fy2025_dollar_change.txt").read_text()


def test_the_rounding_bound_is_half_a_printed_unit_per_figure():
    """Three figures printed to the unit can miss by one and a half, and three printed to
    one decimal by fifteen hundredths. A nil carries no precision of its own and takes the
    finest unit printed beside it, so it does not loosen a table printed to one decimal."""
    def bound(run):
        return revenue_mdna._rounding(revenue_mdna._numbers(run, spaced=False))
    assert bound("10 9 17") == pytest.approx(1.5)
    assert bound("342.6 146.8 489.4") == pytest.approx(0.15)
    assert bound("11,467 1,676 1,190 14,334") == pytest.approx(2.0)
    assert bound("0.4 — 0.9") == pytest.approx(0.15)


def test_two_small_columns_are_not_the_total_beside_them():
    """"Mepsevii 10 9 17 17" is three months of 2026 and of 2025, then six months of each.
    Ten and nine make 19, which the old two-unit tolerance took for the 17 beside them,
    and the half year was stored as the quarter."""
    assert revenue_mdna.read_row("10 9 17 17 ", spaced=False) == 10.0
    # Still a sum where the rounding allows it: Gilead's Biktarvy is one off in four.
    assert revenue_mdna.read_row("$ 11,467 $ 1,676 $ 1,190 $ 14,334 ") == 14334.0
    # And still not a patent year: 2036 and 7 are not 2035.
    assert revenue_mdna.read_row("2036 (7) 2035") is None


def test_the_half_year_beside_the_quarter_is_not_stored_as_the_quarter():
    """The release, read as the results reader reads it: Mepsevii's second quarter is the
    10 printed for it, not the six months' 17 two columns along."""
    import revenue_earnings
    found = revenue_earnings.parse(RARE_Q2, ["Mepsevii", "Dojolvi", "Evkeeza"])
    assert found["Mepsevii"] == {"value": 10e6, "period": "Q2",
                                 "period_end": "2026-06-30", "fiscal_year": 2026}
    assert found["Dojolvi"]["value"] == 27e6
    assert found["Evkeeza"]["value"] == 21e6


def test_the_year_before_and_its_change_are_not_last_year_as_a_total():
    """BioMarin prints 2024, 2023, 2022 and then the change in dollars. 2022's 663.8 and
    the 38.8 change of 2024 make 702.6, which the old tolerance took for 2023's 701.0, and
    a total printed before its parts was read: Vimizim's 2024 came back as 2023's.
    Brineura's 154.3 and 7.2 make 161.5, which passed for its 161.9 the same way."""
    found = revenue_mdna.parse(BMRN_FY2024, ["Vimizim", "Voxzogo", "Naglazyme", "Palynziq",
                                             "Aldurazyme", "Brineura", "Kuvan", "Roctavian"])
    assert found["Vimizim"] == pytest.approx(739.8e6)
    assert found["Brineura"] == pytest.approx(169.1e6)
    assert found["Voxzogo"] == pytest.approx(735.1e6)
    assert found["Roctavian"] == pytest.approx(26.0e6)


def test_a_bracketed_change_does_not_make_last_year_a_sum():
    """United Therapeutics: "Nebulized Tyvaso 585.7 586.8 502.6 (1.1) 84.2 — % 17 %". The
    bracket is dropped, so 502.6, 1.1 and 84.2 make 587.9, which the old tolerance took
    for 2024's 586.8. Four figures printed to one decimal can miss by two tenths."""
    brands = ["Remodulin", "Tyvaso Dpi", "Tyvaso", "Orenitram", "Unituxin", "Adcirca"]
    found = revenue_mdna.parse(UTHR_FY2025, brands, 3_182.7e6)
    assert found["Tyvaso"] == pytest.approx(585.7e6)
    assert found["Tyvaso Dpi"] == pytest.approx(1_292.5e6)
    assert found["Remodulin"] == pytest.approx(526.8e6)


def test_an_en_dash_touching_its_figure_is_a_minus():
    """Novartis prints its falls with an en dash: "Xolair 331 440 –25 –25 1,061 1,339 –21
    –23" once the results reader closes up the narrow space after it. A sign the cell
    pattern did not know ended the row at the first fall, and 331 and 440 alone are no
    row. A dash standing alone is still a nil, and the minus sign is a minus too."""
    assert [v for v, _r, _p in revenue_mdna._numbers("331 440 –25 –25", spaced=False)] == [
        331.0, 440.0, -25.0, -25.0]
    assert revenue_mdna.read_row("331 440 –25 –25 1,061 1,339 –21 –23 ", spaced=False) == 331.0
    window = "USD m Xolair 331 440 –25 –25 1,061 1,339 –21 –23 "
    assert revenue_mdna._parse_window(window, ["Xolair"], None) == {"Xolair": 331e6}
    assert revenue_mdna.read_row("703 – 3 365 1 4 120 12 10 218 (6) (1) ", spaced=False) == 703.0
    assert revenue_mdna._numbers("−7 %", spaced=False) == [(-7.0, "7", True)]


# --- a filer that states the change instead of printing the comparative ---------

SANOFI_TABLE = (
    "2/ Net sales by medicine, vaccine and geography - 2025 compared with 2024 "
    "(EUR million) Total sales Change (on a reported basis) Change (at CER) "
    "United States Change (at CER) Europe Change (at CER) Rest of the world "
    "Change (at CER) Immunology "
    "Dupixent 15,714 +20.2% +25.2% 11,538 +26.7% 1,957 +20.8% 2,219 +21.3% "
    "Kevzara 507 +19.6% +23.6% 321 +36.6% 127 +5.0% 59 +7.0% Rare diseases "
    "Fabrazyme 1,019 -2.7% +0.1% 508 -0.4% 263 +3.5% 248 -2.3% "
    "Cerezyme 695 -6.3% -3.9% 178 -2.6% 232 -4.9% 285 -3.9%"
)


def test_a_stated_change_is_read_from_a_row_with_no_comparative():
    """Sanofi prints one money column and the change beside it. read_growth wants two
    figures proved by a percentage and rightly returns nothing here; the growth is on
    the page all the same."""
    assert revenue_mdna.read_stated_growth(
        "1,019 -2.7% +0.1% 508 -0.4% 263 +3.5% 248 -2.3%") == pytest.approx(-0.027)
    assert revenue_mdna.read_stated_growth(
        "15,714 +20.2% +25.2% 11,538 +26.7%") == pytest.approx(0.202)


def test_a_row_that_prints_a_comparative_is_not_read_as_a_stated_change():
    """The cell after the total has to be a percentage. A row carrying the prior year
    there is the shape read_growth handles and must not be read as a rate."""
    assert revenue_mdna.read_stated_growth("4,591 3,926 17%") is None
    assert revenue_mdna.read_stated_growth("1,019 508 263") is None
    assert revenue_mdna.read_stated_growth("+2.7% 1,019") is None


def test_a_bracketed_fall_is_read_as_negative():
    assert revenue_mdna.read_stated_growth("695 (6.3)% (3.9)%") == pytest.approx(-0.063)


def test_the_table_is_read_only_where_its_header_says_so():
    """Anchored on the header, so a filer whose columns run the other way round is never
    read this way. Strip the header and the same rows return nothing."""
    brands = ["Dupixent", "Kevzara", "Fabrazyme", "Cerezyme"]
    assert revenue_mdna.parse_stated_growth(SANOFI_TABLE, brands) == {
        "Dupixent": pytest.approx(0.202), "Kevzara": pytest.approx(0.196),
        "Fabrazyme": pytest.approx(-0.027), "Cerezyme": pytest.approx(-0.063)}
    headless = SANOFI_TABLE.replace("Change (on a reported basis)", "Change")
    assert revenue_mdna.parse_stated_growth(headless, brands) == {}


def test_a_presentation_name_finds_the_stem_row():
    """The asset is "Lantus SoloStar", the pen; the table prints "Lantus"."""
    table = SANOFI_TABLE + " Lantus 1,733 +6.4% +9.7% 402 +21.9% 297 -2.0%"
    got = revenue_mdna.parse_stated_growth(table, ["Lantus Solostar"])
    assert got["Lantus Solostar"] == pytest.approx(0.064)


def test_a_nil_year_then_its_change_is_no_sales_and_a_percentage_is_never_a_part():
    import revenue_mdna as M
    assert M.read_row(" — (100) % (100) % 114 (39) % (36) % 187") == 0.0


def test_a_nil_year_then_its_change_reads_as_no_sales_when_each_cell_is_piped():
    # Merck's FY2025 10-K (0000310158-26-000063) as the docs extraction prints it, the
    # percent sign a cell of its own: nil in 2025, 114 in 2024, 187 in 2023. It read 100.
    import revenue_mdna as M
    row = "Remicade | — | (100) | % | (100) | % | 114 | (39) | % | (36) | % | 187 |"
    assert M.read_row(row) == 0.0
    run = row[len("Remicade"):]
    assert M.read_row(run, spaced=False) == 0.0
    assert M.read_row(run, spaced=True) == 0.0


def test_a_licensee_outside_the_universe_does_not_become_a_product(tmp_path):
    """Arrowhead's FY2026 10-K (0000879407-26-000078) heads a row of its collaboration
    and license revenue "Madrigal 25,000". Madrigal is not in the universe, so the
    counterparty check could not see it; data/not_a_product.csv names it, and a single
    word the product axis rules call a grouping is refused the same way."""
    import db
    from fetchers.product_revenue_sec import MDNA_CREATED_NOTE
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ARWR', 'Arrowhead')")
    assert revenue_mdna._asset_for(conn, 1, "Madrigal") is None
    assert revenue_mdna._asset_for(conn, 1, "Collaborations") is None
    created = revenue_mdna._asset_for(conn, 1, "Redemplo")
    assert created is not None
    assert conn.execute("SELECT notes FROM assets WHERE id = ?",
                        (created,)).fetchone()[0] == MDNA_CREATED_NOTE
    conn.close()
