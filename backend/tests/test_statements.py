"""Period classification and the statement line map, against saved EDGAR fixtures.

No network. The fixtures are trimmed copies of real company facts, rebuilt by
tools/refresh_fixtures.py.
"""

import json
from pathlib import Path

import companyfacts
import statements
from fetchers.financials_edgar import (
    parse_statements,
    pick_kind_series,
    total_debt_series,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _facts(name):
    return json.loads((FIXTURES / name).read_text())


def _entry(start, end, form="10-Q"):
    return {"start": start, "end": end, "form": form, "val": 1, "filed": "2026-05-01"}


# --- period classification ----------------------------------------------
def test_a_year_ending_in_the_first_week_of_january_is_the_year_before():
    """A 52/53-week year drifts across 31 December. Exelixis's fiscal 2025 ended on 2
    January 2026 and Johnson & Johnson's fiscal 2022 on 1 January 2023."""
    assert statements.fiscal_year_of("2026-01-02") == 2025
    assert statements.fiscal_year_of("2023-01-01") == 2022
    assert statements.fiscal_year_of("2016-01-03") == 2015
    assert statements.fiscal_year_of("20260102") == 2025       # the data sets' form
    # Anything else is its own year: a December end, a June year, and a late January
    # end, which is no drifting December year.
    assert statements.fiscal_year_of("2023-12-31") == 2023
    assert statements.fiscal_year_of("2025-12-28") == 2025
    assert statements.fiscal_year_of("2025-06-30") == 2025
    assert statements.fiscal_year_of("2026-01-31") == 2026


def test_classify_full_year_allows_a_52_week_filer():
    # JNJ's fiscal 2025 is 364 days and ends on a Sunday, not on 31 December.
    assert statements.classify_period(
        _entry("2024-12-30", "2025-12-28", "10-K")) == ("2025-12-28", statements.FY)


def test_classify_separates_a_quarter_from_a_cumulative_span():
    assert statements.classify_period(_entry("2026-01-01", "2026-03-31")) == (
        "2026-03-31", statements.Q)
    assert statements.classify_period(_entry("2025-01-01", "2025-06-30")) == (
        "2025-06-30", statements.YTD)
    assert statements.classify_period(_entry("2025-01-01", "2025-09-30")) == (
        "2025-09-30", statements.YTD)


def test_classify_instant_has_no_start():
    assert statements.classify_period({"end": "2026-03-31", "form": "10-Q", "val": 1}) == (
        "2026-03-31", statements.INSTANT)


def test_classify_drops_a_span_that_fits_no_bucket():
    # A two month stub period is not a quarter and must not be presented as one.
    assert statements.classify_period(_entry("2026-01-01", "2026-02-28")) is None


def test_classify_ignores_forms_we_do_not_read():
    assert statements.classify_period(_entry("2026-01-01", "2026-03-31", "S-1")) is None


def test_duration_label_names_the_months_covered():
    assert statements.duration_label(_entry("2025-01-01", "2025-09-30")) == "9M"
    assert statements.duration_label(_entry("2025-01-01", "2025-03-31")) == "3M"
    assert statements.duration_label({"end": "2025-03-31"}) is None


# --- the line map against real payloads ----------------------------------
def test_lly_quarters_reach_the_latest_10q():
    parsed = parse_statements(_facts("companyfacts_lly.json"))
    revenue = parsed["lines"]["Revenues"]["periods"]
    assert revenue[("2026-03-31", statements.Q)]["val"] == 19_799_000_000


def test_gross_profit_is_absent_for_a_filer_that_never_tags_it():
    """Lilly does not tag GrossProfit. The line must be missing, not zero.

    The API derives it from revenue less cost of sales and flags it; what must never
    happen is a stored value the company did not publish.
    """
    parsed = parse_statements(_facts("companyfacts_lly.json"))
    assert "GrossProfit" not in parsed["lines"]

    jnj = parse_statements(_facts("companyfacts_jnj.json"))
    assert jnj["lines"]["GrossProfit"]["periods"], "JNJ does tag it"


def test_capex_resolves_through_a_different_concept_per_filer():
    # Lilly tags PaymentsToAcquireOtherPropertyPlantAndEquipment, JNJ the plain one.
    for name in ("lly", "jnj"):
        parsed = parse_statements(_facts(f"companyfacts_{name}.json"))
        assert parsed["lines"]["CapitalExpenditure"]["periods"], name


def test_nvo_is_annual_only():
    """A 20-F filer tags no interim periods, which is a state the UI has to show."""
    parsed = parse_statements(_facts("companyfacts_nvo.json"))
    kinds = {kind for line in parsed["lines"].values() for _, kind in line["periods"]}
    assert statements.FY in kinds
    assert statements.Q not in kinds and statements.YTD not in kinds


def test_eps_keeps_its_own_unit_not_the_reporting_currency():
    parsed = parse_statements(_facts("companyfacts_nvo.json"))
    assert parsed["currency"] == "DKK"
    assert parsed["lines"]["EarningsPerShareDiluted"]["unit"] == "DKK/shares"


# --- the debt ladder ------------------------------------------------------
def test_total_debt_reconciles_the_split_ladder_to_the_combined_tag():
    """Regression: total debt stepped 1.6bn every fourth quarter.

    Lilly tags the combined amount at year ends only and the split at every quarter.
    Resolving each date independently picked whichever was present, so the series read
    as a debt raise each December and a paydown each March. Adding DebtCurrent to the
    ladder makes the split reconcile exactly, and the agreement check keeps the two
    bases from being mixed when they do not.
    """
    facts = _facts("companyfacts_lly.json")["facts"]
    series = total_debt_series(facts)
    assert series["2025-12-31"]["val"] == 42_503_000_000   # what the combined tag says
    _, combined = pick_kind_series(
        facts, [("us-gaap", "DebtLongtermAndShorttermCombinedAmount")],
        statements.INSTANT)
    assert combined[("2025-12-31", statements.INSTANT)]["val"] == 42_503_000_000

    # And the quarters either side are on the same basis, so the series is continuous.
    for end in ("2025-09-30", "2026-03-31"):
        assert series[end]["concept"].startswith("LongTermDebtNoncurrent")


def test_total_debt_skips_a_date_where_the_current_portion_is_untagged():
    """Adding zero for a missing current portion would read as a paydown."""
    facts = {"us-gaap": {
        "LongTermDebtNoncurrent": {"units": {"USD": [
            {"end": "2025-12-31", "val": 40e9, "form": "10-K", "filed": "2026-02-01"},
            {"end": "2026-03-31", "val": 39e9, "form": "10-Q", "filed": "2026-05-01"},
        ]}},
        "DebtCurrent": {"units": {"USD": [
            {"end": "2025-12-31", "val": 2e9, "form": "10-K", "filed": "2026-02-01"},
        ]}},
    }}
    series = total_debt_series(facts)
    assert series["2025-12-31"]["val"] == 42e9
    assert "2026-03-31" not in series


def test_a_convertible_note_is_debt_when_it_is_the_only_borrowing_tagged():
    """Alnylam tags its converts and no other borrowing, which read as no debt at all:
    $1.01bn was missing from a book that showed its $3.6bn of cash, and the sum of the
    parts stopped at the enterprise value for want of the other half."""
    facts = {"us-gaap": {
        "ConvertibleDebtNoncurrent": {"units": {"USD": [
            {"end": "2026-09-30", "val": 651087000, "form": "10-Q", "filed": "2026-10-30"},
        ]}},
        "ConvertibleDebtCurrent": {"units": {"USD": [
            {"end": "2026-09-30", "val": 361529000, "form": "10-Q", "filed": "2026-10-30"},
        ]}},
    }}
    series = total_debt_series(facts)
    assert series["2026-09-30"]["val"] == 1012616000


def test_a_convertible_note_is_debt_under_the_notes_payable_name_too():
    """Viking tags its 2.00% notes due 2032 ConvertibleLongTermNotesPayable and nothing
    else (10-Q 0001193125-26-436432). Read under ConvertibleDebtNoncurrent alone, the
    $250.7mm was no debt line, and the company was refused a value for want of one."""
    facts = {"us-gaap": {
        "ConvertibleLongTermNotesPayable": {"units": {"USD": [
            {"end": "2025-12-31", "val": 0, "form": "10-Q", "filed": "2026-10-29"},
            {"end": "2026-09-30", "val": 250656000, "form": "10-Q", "filed": "2026-10-29"},
        ]}},
    }}
    series = total_debt_series(facts)
    assert series["2026-09-30"]["val"] == 250656000
    assert series["2026-09-30"]["concept"].startswith("ConvertibleLongTermNotesPayable")
    assert series["2025-12-31"]["val"] == 0


def test_notes_payable_converts_beside_a_drawn_line_resolve_to_nothing():
    """Moderna tags $2,958mm of converts and a $591mm long-term line at 2026-09-30, and
    stopped tagging LongTermDebtNoncurrent after June. The note alone is not its debt
    and neither is June's $591mm, so the series is empty and the filing is read."""
    facts = {"us-gaap": {
        "LongTermDebtNoncurrent": {"units": {"USD": [
            {"end": "2026-06-30", "val": 591000000, "form": "10-Q", "filed": "2026-07-31"},
        ]}},
        "ConvertibleLongTermNotesPayable": {"units": {"USD": [
            {"end": "2026-09-30", "val": 2958000000, "form": "10-Q", "filed": "2026-11-06"},
        ]}},
        "LongTermLineOfCredit": {"units": {"USD": [
            {"end": "2026-09-30", "val": 591000000, "form": "10-Q", "filed": "2026-11-06"},
        ]}},
    }}
    assert total_debt_series(facts) == {}


def test_a_long_term_tag_from_a_repaid_instrument_does_not_block_current_converts():
    """Alnylam carries a 2022 long-term tag for an instrument that no longer exists and
    tags its converts now. The two never share a balance sheet, so the converts stand on
    the dates they are tagged rather than being refused for the older line's sake."""
    facts = {"us-gaap": {
        "LongTermDebt": {"units": {"USD": [
            {"end": "2022-06-30", "val": 677_723_000, "form": "10-Q", "filed": "2022-08-01"},
        ]}},
        "ConvertibleDebtNoncurrent": {"units": {"USD": [
            {"end": "2026-09-30", "val": 651_087_000, "form": "10-Q", "filed": "2026-10-30"},
        ]}},
        "ConvertibleDebtCurrent": {"units": {"USD": [
            {"end": "2026-09-30", "val": 361_529_000, "form": "10-Q", "filed": "2026-10-30"},
        ]}},
    }}
    series = total_debt_series(facts)
    assert series["2026-09-30"]["val"] == 1_012_616_000


def test_converts_beside_a_drawn_facility_resolve_to_nothing_rather_than_the_larger_half():
    """Arrowhead tags $682.7mm of converts and a $181.4mm drawn line at 2026-06-30. No
    basis here sums across instruments, so reporting the note alone would read as net
    cash it does not have; the honest answer is that the debt is unresolved."""
    facts = {"us-gaap": {
        "ConvertibleDebtNoncurrent": {"units": {"USD": [
            {"end": "2026-06-30", "val": 682707000, "form": "10-Q", "filed": "2026-08-01"},
        ]}},
        "LineOfCredit": {"units": {"USD": [
            {"end": "2026-06-30", "val": 181400000, "form": "10-Q", "filed": "2026-08-01"},
        ]}},
    }}
    assert total_debt_series(facts) == {}


def test_a_drawn_facility_does_not_disturb_a_filer_with_a_long_term_debt_line():
    """Most of the book tags a facility somewhere as a disclosure. Reading that more
    widely than the convertible basis emptied the debt line for Lilly, Pfizer and forty
    others."""
    facts = {"us-gaap": {
        "LongTermDebtNoncurrent": {"units": {"USD": [
            {"end": "2026-06-30", "val": 40e9, "form": "10-Q", "filed": "2026-08-01"},
        ]}},
        "LineOfCredit": {"units": {"USD": [
            {"end": "2026-06-30", "val": 1e9, "form": "10-Q", "filed": "2026-08-01"},
        ]}},
    }}
    assert total_debt_series(facts)["2026-06-30"]["val"] == 40e9


def test_every_line_key_is_unique_and_maps_back():
    keys = [line.key for line in statements.LINES]
    assert len(keys) == len(set(keys))
    assert all(statements.LINES_BY_KEY[key].key == key for key in keys)


def test_reference_lines_are_stored_but_never_drawn():
    """They answer a question about the statements rather than appearing on one, so the
    fetcher walks them and the three statement views do not."""
    drawn = {line.key for statement in statements.STATEMENTS
             for line in statements.lines_for(statement)}
    assert "ResearchExcludingAcquiredIprd" in statements.LINES_BY_KEY
    assert "ResearchExcludingAcquiredIprd" not in drawn


def test_derived_lines_reference_lines_that_exist():
    for line in statements.LINES:
        if not line.derived:
            continue
        left, op, right = line.derived
        assert op == "-"
        assert left in statements.LINES_BY_KEY and right in statements.LINES_BY_KEY


def test_capital_spending_survives_a_filer_changing_the_concept_it_tags_it_under():
    """Lantheus moved off PaymentsToAcquireProductiveAssets after 2023 and Incyte after
    2022, so both carried revenue to 2025 and capex to 2023 and 2022, and no free cash
    margin could be struck for either. The later concepts are candidates now, and sit
    after the standard ones so a filer whose usual line is current keeps it."""
    names = [name for _taxonomy, name in
             statements.LINES_BY_KEY["CapitalExpenditure"].candidates]
    assert "PaymentsForCapitalImprovements" in names
    assert "PaymentsToAcquireOtherProductiveAssets" in names
    # Order is the rule: the standard line is tried first, and capital improvements
    # before other productive assets, because Lantheus tags both and its other-assets
    # line reads nil in 2025 where its improvements line reads $36.1mm.
    assert names.index("PaymentsToAcquirePropertyPlantAndEquipment") < \
           names.index("PaymentsForCapitalImprovements") < \
           names.index("PaymentsToAcquireOtherProductiveAssets")


def test_debt_survives_a_filer_moving_to_the_lease_mixed_concept():
    """Lantheus stopped tagging LongTermDebtNoncurrent after 2022 and kept filing its
    debt under the lease-mixed concept. Its line read $558.1mm at 2022-12-31 against
    $571.7mm of converts outstanding at 2026-09-30, 45 months stale, so the sum stopped
    at enterprise value whatever else was modelled.

    The concept covers finance leases as well as borrowings, so it is an upper bound on
    debt rather than debt, and it is the last basis the ladder tries.
    """
    import companyfacts
    names = [name for _taxonomy, name in companyfacts.LEASE_MIXED_CANDIDATES]
    assert names[0].endswith("IncludingCurrentMaturities")

    def instant(value, end):
        return {"units": {"USD": [{"end": end, "val": value, "form": "10-Q"}]}}

    # A filer the other bases leave stale reaches it.
    facts = {"us-gaap": {
        "LongTermDebtNoncurrent": instant(558_100_000, "2022-12-31"),
        "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities":
            instant(571_700_000, "2026-09-30")}}
    series = companyfacts.total_debt_series(facts)
    assert series["2026-09-30"]["val"] == 571_700_000

    # A filer whose standard line is current never does: the basis reaching the latest
    # date wins, and an upper bound must not displace a figure that is debt exactly.
    facts["us-gaap"]["LongTermDebtNoncurrent"] = instant(600_000_000, "2026-09-30")
    series = companyfacts.total_debt_series(facts)
    assert series["2026-09-30"]["val"] == 600_000_000


def test_debt_securities_held_to_maturity_count_as_runway():
    """uniQure moved its runway into held-to-maturity debt securities in Q3 2026 and
    tagged nothing else (10-Q 0001104659-26-122367): $570.0m current and $100.0m
    non-current, which the cash lines must read rather than leave cash at $98m."""
    import companyfacts

    def fact(tag, val):
        return {tag: {"units": {"USD": [{"val": val, "end": "2026-09-30", "form": "10-Q",
                                         "fy": 2026, "fp": "Q3", "filed": "2026-11-05"}]}}}
    facts = {"us-gaap": {
        **fact("DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossCurrent", 570.0e6),
        **fact("DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLossNoncurrent", 100.0e6)}}
    current = statements.LINES_BY_KEY["ShortTermInvestments"].candidates
    noncurrent = statements.LINES_BY_KEY["MarketableSecuritiesNoncurrent"].candidates
    assert companyfacts.select_instant(facts, current, "2026-09-30")[0] == 570.0e6
    assert companyfacts.select_instant(facts, noncurrent, "2026-09-30")[0] == 100.0e6


# --- dividends paid, under IFRS ---------------------------------------------------------
def _year(end, value, form="20-F"):
    return {"start": f"{end[:4]}-01-01", "end": end, "val": value, "form": form,
            "filed": f"{int(end[:4]) + 1}-02-15"}


def _dividends_paid(concepts):
    facts = {"facts": {"ifrs-full": {name: {"units": {"USD": entries}}
                                     for name, entries in concepts.items()}}}
    periods = parse_statements(facts)["lines"].get("DividendsPaid", {}).get("periods", {})
    return {end: (entry["val"], entry["concept"]) for (end, kind), entry in periods.items()
            if kind == statements.FY}


def test_dividends_paid_to_the_parents_holders_are_read():
    """Novartis and Sanofi tag dividends paid as paid to the equity holders of the parent
    and tag nothing under the concept the line began with, so neither had a dividend on
    file: $7,818mm and EUR 4,772mm of 2025 stayed in values struck on their year-end
    balance sheets a year later (audit BS-2)."""
    parent = "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities"
    got = _dividends_paid({parent: [_year("2024-12-31", 7_624e6), _year("2025-12-31", 7_818e6)],
                           "DividendsPaid": [_year("2025-12-31", 7_818e6)]})
    assert got["2025-12-31"] == (7_818e6, parent)
    assert got["2024-12-31"] == (7_624e6, parent)


def test_a_dividend_tag_a_filer_left_years_ago_does_not_stand_for_today():
    """GSK tagged the financing concept until 2017 (and signed it as an outflow), and tags
    the parent's holders now: GBP 2,564mm in 2025. The newest year is read from the tag
    that reaches it."""
    parent = "DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities"
    got = _dividends_paid({
        "DividendsPaidClassifiedAsFinancingActivities": [_year("2017-12-31", -3_906e6)],
        parent: [_year("2024-12-31", 2_444e6), _year("2025-12-31", 2_564e6)],
        "DividendsPaid": [_year("2024-12-31", 2_444e6), _year("2025-12-31", 2_564e6)]})
    assert got["2025-12-31"] == (2_564e6, parent)
    assert "2017-12-31" not in got           # the two tags disagree on no year: not merged


def test_the_financing_concept_still_wins_where_a_filer_tags_it():
    """AstraZeneca and Novo tag the concept the line began with, and read as before."""
    got = _dividends_paid({
        "DividendsPaidClassifiedAsFinancingActivities": [_year("2025-12-31", 4_971e6)],
        "DividendsPaid": [_year("2025-12-31", 4_846e6)]})
    assert got["2025-12-31"] == (4_971e6, "DividendsPaidClassifiedAsFinancingActivities")


def test_the_plain_dividends_tag_is_read_where_it_is_all_a_filer_tags():
    got = _dividends_paid({"DividendsPaid": [_year("2025-12-31", 51_763e6)]})
    assert got["2025-12-31"] == (51_763e6, "DividendsPaid")


# --- short-term investments -----------------------------------------------------------------
def _instants(taxonomy, concepts, end="2026-09-27"):
    return {"facts": {taxonomy: {name: {"units": {"USD": [
        {"end": end, "val": value, "form": "10-Q", "filed": "2026-11-03"}]}}
        for name, value in concepts.items()}}}


def _instant_line(payload, key, end="2026-09-27"):
    entry = parse_statements(payload)["lines"][key]["periods"][(end, statements.INSTANT)]
    return entry["val"], entry["concept"]


def test_the_face_total_of_short_term_investments_wins_over_a_part_of_it():
    """Pfizer's face line is "Short-term investments", tagged OtherShortTermInvestments,
    $12,448mm at 2026-09-27. Its notes tag the available-for-sale debt securities inside
    it, $9,118mm, and the held-to-maturity ones, and the part listed first took the line:
    $3.3bn of its cash was missing (audit BS-4)."""
    payload = _instants("us-gaap", {
        "OtherShortTermInvestments": 12_448e6,
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent": 9_118e6,
        "HeldToMaturitySecuritiesCurrent": 1_680e6})
    assert _instant_line(payload, "ShortTermInvestments") == (
        12_448e6, "OtherShortTermInvestments")
    # A filer that tags only the kind of security is read from it, as before.
    alone = _instants("us-gaap", {"AvailableForSaleSecuritiesDebtSecuritiesCurrent": 449e6})
    assert _instant_line(alone, "ShortTermInvestments")[0] == 449e6


def test_marketable_securities_tagged_without_accrued_interest_are_read():
    """Incyte tags its marketable securities under the concept that leaves accrued interest
    out, $578.7mm at 2026-09-30, and no candidate read it: its cash stood at $3,275.9mm
    against the $3.9bn of cash and marketable securities its 10-Q states."""
    payload = _instants("us-gaap", {
        "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent": 578.7e6},
        end="2026-09-30")
    assert _instant_line(payload, "ShortTermInvestments", "2026-09-30") == (
        578.7e6, "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent")


# --- SG&A from its two halves --------------------------------------------------------------
def _years(taxonomy, concepts):
    def entry(value):
        return {"start": "2025-01-01", "end": "2025-12-31", "val": value, "form": "10-K",
                "filed": "2026-02-15"}
    return {"facts": {taxonomy: {name: {"units": {"EUR": [entry(value)]}}
                                 for name, value in concepts.items()}}}


def _sga(payload):
    entry = parse_statements(payload)["lines"]["SellingGeneralAndAdministrative"][
        "periods"][("2025-12-31", statements.FY)]
    return entry["val"], entry["concept"]


def test_sga_is_the_sum_of_its_halves_where_no_combined_line_is_tagged():
    """BioNTech files EUR 110.0mm of sales and marketing and EUR 514.4mm of general and
    administrative cost for 2025 and no combined line, under two IFRS concepts the SG&A
    line did not read: no SG&A on file, so nil G&A in its value and a business that read
    as at scale (audit CR-6). Lantheus's SG&A read its general and administrative cost
    without the $178.7mm of sales and marketing beside it."""
    assert _sga(_years("ifrs-full", {"SalesAndMarketingExpense": 110.0e6,
                                     "GeneralAndAdministrativeExpense": 514.4e6})) == (
        624.4e6, "SalesAndMarketingExpense + GeneralAndAdministrativeExpense")
    assert _sga(_years("us-gaap", {"SellingAndMarketingExpense": 178.7e6,
                                   "GeneralAndAdministrativeExpense": 275.1e6}))[0] == 453.8e6


def test_a_combined_sga_line_and_a_filer_with_no_selling_line_read_as_before():
    # The combined figure is the filer's own total: its parts, tagged in a note, add nothing.
    assert _sga(_years("us-gaap", {"SellingGeneralAndAdministrativeExpense": 1_376.2e6,
                                   "SellingAndMarketingExpense": 900e6,
                                   "GeneralAndAdministrativeExpense": 476.2e6})) == (
        1_376.2e6, "SellingGeneralAndAdministrativeExpense")
    # A company with nothing on sale has general and administrative cost alone.
    assert _sga(_years("us-gaap", {"GeneralAndAdministrativeExpense": 65.0e6})) == (
        65.0e6, "GeneralAndAdministrativeExpense")
    # And both halves are on file as lines of their own, the filer's own split.
    lines = parse_statements(_years("ifrs-full", {
        "SalesAndMarketingExpense": 110.0e6, "GeneralAndAdministrativeExpense": 514.4e6}))["lines"]
    assert lines["GeneralAndAdministrativeExpense"]["periods"][
        ("2025-12-31", statements.FY)]["val"] == 514.4e6
    assert lines["SellingAndMarketingExpense"]["periods"][
        ("2025-12-31", statements.FY)]["val"] == 110.0e6


def test_a_filer_that_moved_its_net_income_to_the_profit_loss_tag_still_has_one():
    def fact(start, end, value):
        return {"start": start, "end": end, "val": value, "form": "10-K", "filed": end,
                "accn": end, "fy": int(end[:4]), "fp": "FY"}
    facts = {"us-gaap": {
        "NetIncomeLoss": {"units": {"USD": [fact("2019-01-01", "2019-12-31", -5.0)]}},
        "ProfitLoss": {"units": {"USD": [fact("2019-01-01", "2019-12-31", -5.0),
                                         fact("2025-01-01", "2025-12-31", -9.0)]}}}}
    _unit, series = companyfacts.pick_annual_series(
        facts, statements.LINES_BY_KEY["NetIncomeLoss"].candidates)
    assert series[max(series)]["val"] == -9.0
