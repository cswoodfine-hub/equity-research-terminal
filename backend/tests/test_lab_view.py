"""The Strategy lab's markup (lab_view.py): pure builders on the API's dicts.

What can go wrong: a figure the API did not send drawn as a nought, a rule that has not
passed reading as an edge, a test shown without the count of tests behind it, or words
that slide into telling the reader to trade.
"""

import ast
import html
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
BUILDERS = FRONTEND / "lab_view.py"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import lab_view as LV  # noqa: E402

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")
ADVICE = ("buy", "sell", "target price", "recommend", "overweight", "underweight")


def _visible(markup: str) -> str:
    markup = re.sub(r'\stitle="[^"]*"', " ", markup)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _clean(text: str) -> None:
    low = text.lower()
    assert "—" not in text
    assert not [b for b in BANNED if b in low], text[:200]
    assert not [a for a in ADVICE if re.search(rf"\b{a}\b", low)], text[:200]


SPEC = {"block": "filing_item", "params": {"item": "2.02"}, "side": "underperform",
        "horizon": 63, "filters": {}}
TEST = {
    "spec": SPEC, "hash": "abc", "words": "After an 8-K ...", "registered": None,
    "basis": "searched", "t_needed": 3.0, "benchmark": "XBI",
    "warning": "Not on the register, so this counts as searched.",
    "result": {"verdict": "does not pass: t by month 1.03 is under 3", "measured": 896,
               "median_against_xbi": -0.06, "on_side_of_xbi": 0.61,
               "placebo_on_side_of_xbi": 0.59, "passes_backtest": False,
               "median_spread": 0.012, "costs": "one full spread a round trip",
               "over_placebo_net": {"n": 896, "companies": 65, "months": 50, "mean": 0.009,
                                    "median": 0.05, "t_by_month": 1.03,
                                    "t_by_company": None},
               "halves": [{"first": "2021-03-16", "last": "2024-11-13", "mean": 0.0145,
                           "t_by_month": 1.16}],
               "dropped": {"too_thin_to_trade": 62}},
    "path": [{"day": 5, "n": 896, "median": 0.007, "q25": -0.04, "q75": 0.05,
              "placebo": 0.007},
             {"day": 63, "n": 896, "median": 0.06, "q25": -0.1, "q75": 0.2,
              "placebo": 0.055}],
    "by_liquidity_floor": [{"floor": 0.0, "measured": 958, "t_by_month": 0.28},
                           {"floor": 1e6, "measured": 896, "t_by_month": 1.03}],
    "other_horizons": {"1 week": {"measured": 954, "median_against_xbi": -0.007}},
    "found": 1080, "left_out": {"inside_gap": 63}, "notes": ["Read from 8-K items."],
    "tries": {"this_rule": 2, "lab": 9, "rules": 4},
}


def test_the_builders_touch_no_streamlit_network_or_clock():
    tree = ast.parse(BUILDERS.read_text(), feature_version=(3, 9))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert not imported & {"streamlit", "urllib", "requests", "os", "time", "random",
                           "datetime"}
    source = BUILDERS.read_text()
    assert "today()" not in source and ".now(" not in source


def test_a_result_leads_with_its_verdict_and_says_how_many_tests_stand_behind_it():
    text = _visible(LV.result_html(TEST))
    assert text.startswith("Does not pass does not pass: t by month 1.03")
    assert "tested 2 times; the lab has run 9 tests on 4 rules" in text
    assert "Not on the register" in text
    assert "896" in text and "65 companies, 50 months" in text
    assert "−6.0%" in text and "61%" in text and "placebo 59%" in text
    assert "needs 3" in text
    assert "1,080 events" in text and "63 inside the gap" in text
    assert "62 too thin to trade" in text and "Read from 8-K items." in text


def test_a_figure_the_api_did_not_send_says_so_rather_than_reading_as_nought():
    text = _visible(LV.result_html(TEST))
    assert "t by company cannot be computed" in text
    assert LV.pct(None) == LV.NO_DATA and LV.tstat(None) == "cannot be computed"
    assert _visible(LV.floors_html({"by_liquidity_floor": [{"floor": 0.0}]})).count(
        LV.NO_DATA) == 1


def test_only_a_rule_that_passed_says_it_passes():
    passed = dict(TEST, result=dict(TEST["result"], passes_backtest=True,
                                    verdict="passes the backtest on the book's own names"))
    assert "Passes the backtest" in _visible(LV.result_html(passed))
    assert "Passes the backtest" not in _visible(LV.result_html(TEST))
    for status in ("registered", "dropped", "forward only"):
        assert "passed" not in _visible(LV.status_chip(status))
    assert _visible(LV.status_chip("passed")) == "passed"
    assert _visible(LV.status_chip("nonsense")) == "registered"


def test_the_figure_is_drawn_from_the_path_and_names_its_side():
    svg = LV.path_figure(TEST)
    assert svg.startswith("<svg") and "placebo" in svg and "lag XBI" in svg
    assert LV.path_figure(dict(TEST, path=[])) == ""


def test_a_ticker_opens_hunt_with_the_company_drawn_and_a_strange_one_is_refused():
    assert LV.hunt_href("DYN") == "?engine=strategy&t=hunt&pick=DYN"
    assert LV.hunt_href('"><script>') == "?engine=strategy&t=hunt&pick="
    assert "no company" in _visible(LV.ticker_link(None))


def test_the_firing_list_carries_each_rules_status_and_claim():
    payload = {"rows": [
        {"day": "2026-11-20", "ticker": "DYN", "company": "Dyne", "rule": "lab_x",
         "words": "After a one-day move", "status": "registered", "side": "outperform",
         "horizon_days": 21, "kind": "rule"},
        {"day": "2026-11-19", "ticker": "QURE", "company": "uniQure", "rule": "gate_ahead",
         "words": "After a priced gate", "status": "forward only", "side": None,
         "horizon_days": None, "kind": "forward_only"}],
        "unbuilt": [{"name": "takeover_fit", "rule": "r", "status": "registered"}]}
    text = _visible(LV.firing_html(payload))
    assert "2026-11-20 DYN registered" in text
    assert "claims the share will beat XBI over 21 trading days" in text
    assert "forward only" in text and "shown where it fires, not measured" in text
    assert "takeover_fit" in _visible(LV.unbuilt_line(payload))
    assert LV.firing_html({"rows": []}) == ""


def test_gate_odds_rows_say_the_regime_and_an_implied_odds_outside_range_says_so():
    payload = {"rows": [
        {"ticker": "NAMS", "asset_name": "obicetrapib", "expected_date": "2027-01",
         "p_book": 0.6, "p_mkt": 1.84, "regime": "payoff above success", "share": 0.3},
        {"ticker": "DYN", "asset_name": "DYNE-251", "expected_date": "2026-12",
         "p_book": 0.55, "p_mkt": 0.7, "regime": "odds", "share": 0.4}]}
    text = _visible(LV.gate_odds_html(payload))
    assert text.index("DYN") < text.index("NAMS")          # soonest first
    assert "the price pays for 70%" in text
    assert "the price sits outside both outcomes" in text
    assert "implies no odds" not in text
    assert "a payoff gap the readout cannot settle" in text
    assert "odds gap: the readout settles it" in text


def test_a_draft_says_before_a_test_what_testing_first_costs():
    standard = {"t_written_first": 2.0, "t_searched": 3.0}
    fresh = _visible(LV.draft_status({"kind": "rule", "tests": 0}, standard))
    assert "Write it down first and it needs t of 2" in fresh and "needs 3" in fresh
    tested = _visible(LV.draft_status({"kind": "rule", "tests": 2}, standard))
    assert "Tested 2 times and not written down" in tested and "searched" in tested
    on = _visible(LV.draft_status({"kind": "rule", "tests": 1, "registered": {
        "name": "lab_x", "basis": "written_first", "status": "registered"}}, standard))
    assert "On the register as lab_x, written first, registered" in on
    assert LV.draft_status({"kind": "read"}, standard) == ""


def test_a_read_goes_to_the_thesis_log_with_every_field_it_needs():
    body = LV.thesis_body({"ticker": "dyn", "side": "underperform", "horizon_days": "90",
                           "claim": "c", "rests_on": "r", "wrong_if": "w"})
    assert body == {"ticker": "DYN", "side": "underperform", "horizon_days": 90,
                    "claim": "c", "rests_on": "r", "wrong_if": "w"}


def test_the_register_and_the_thesis_log_read_back_and_an_empty_log_says_what_to_do():
    payload = {"dropped": 4, "signals": [
        {"name": "results_release", "rule": "An 8-K under 2.02", "side": "underperform",
         "horizon_days": 63, "basis": "written_first", "written": "2026-11-23",
         "status": "dropped", "verdict": "does not pass",
         "result": {"measured": 896, "median_against_xbi": -0.06,
                    "over_placebo_net": {"t_by_month": 1.03, "t_by_company": 0.76}}},
        {"name": "takeover_fit", "rule": "Four of six", "side": "outperform",
         "horizon_days": 252, "basis": "written_first", "written": "2026-11-24",
         "status": "registered", "verdict": "registered; no event source is built"}]}
    text = _visible(LV.register_html(payload))
    assert "results_release dropped" in text and "t 1.03 by month and 0.76 by company" in text
    assert "takeover_fit registered" in text and "not measured" in text
    line = _visible(LV.register_line(payload, {"tests": 9, "rules": 4}))
    assert "2 rules on the register, 4 dropped, 0 passed" in line
    assert "9 tests on 4 distinct rules" in line
    assert "No read is on the record yet" in _visible(LV.theses_html({"theses": []}))
    log = {"summary": {"theses": 1, "open": 1}, "theses": [
        {"as_of": "2026-11-24", "ticker": "DYN", "status": "open", "claim": "c",
         "side": "underperform", "due": "2027-02-22", "excess": -0.02}]}
    assert "−2.0% against XBI so far" in _visible(LV.theses_html(log))


def test_every_word_the_builders_print_keeps_the_house_style():
    tree = ast.parse(BUILDERS.read_text(), feature_version=(3, 9))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "\n" in node.value and node.value.strip().startswith(("The ", "A ")):
                continue
            _clean(node.value)
    for markup in (LV.result_html(TEST), LV.floors_html(TEST), LV.horizons_html(TEST)):
        _clean(_visible(markup))


# --- the gate cockpit ----------------------------------------------------------------------
GATE = {"ticker": "DYN", "asset_id": 2070, "asset_name": "DYNE-251", "expected_date": "2027-01",
        "price": 16.41, "fair_value": 14.03, "rest": 10.54, "span": 4.0, "p_book": 0.87,
        "p_mkt": 1.46, "regime": "payoff above success", "share": 0.29}


def test_outside_the_legs_a_gate_row_says_what_payoff_the_price_needs():
    text = _visible(LV.gate_odds_html({"rows": [GATE]}))
    assert "the price needs the asset worth" in text and "x the book's value if it passes" in text
    assert "open in the cockpit" in text
    low = dict(GATE, price=12.0, p_mkt=-0.3, regime="payoff below failure")
    assert "a share under the book's value if it fails" in _visible(LV.gate_odds_html({"rows": [low]}))
    inside = dict(GATE, p_mkt=0.7, regime="odds")
    assert "the price pays for 70%" in _visible(LV.gate_odds_html({"rows": [inside]}))


def test_a_gate_link_opens_the_cockpit_and_a_strange_one_is_refused():
    assert LV.gate_href("DYN", 2070) == "?engine=strategy&t=gates&g=DYN-2070"
    assert LV.gate_href('"><x', "1; drop") == "?engine=strategy&t=gates&g=-"
    assert "gates" in LV.TABS and LV.TAB_LABELS["gates"] == "Gate cockpit"


COCKPIT = {"gate": GATE, "as_of": "2026-11-24", "breakeven": 1.46, "p_book": 0.87,
           "regime": "payoff above success",
           "needs": {"kind": "above success", "multiple": 1.46, "gap": 1.84},
           "legs": {"price": 16.41, "rest": 10.54, "failure": 0.0, "now": 3.49,
                    "success": 4.0, "fair_value": 14.03},
           "breakeven_set": 1.46,
           "tornado": [{"key": "price", "label": "Net price", "kind": "multiple",
                        "low_step": 0.8, "high_step": 1.2, "low": 1.82, "high": 1.21,
                        "why": None},
                       {"key": "launch", "label": "Launch year", "kind": "years",
                        "low_step": 1, "high_step": -1, "low": None, "high": None,
                        "why": "the product is already on sale"}]}


def test_the_cockpit_leads_with_the_breakeven_and_says_the_regime_in_words():
    text = _visible(LV.cockpit_head_html(COCKPIT))
    assert text.startswith("Breakeven odds 146%")
    assert "over 100%, no odds reach it" in text and "The book holds 87%" in text
    assert "needs the asset worth 1.5x the book's value if it passes" in text
    assert "the question is the payoff, not the odds" in text
    odds = dict(COCKPIT, breakeven=0.78, p_book=0.53, regime="odds", needs={"kind": "odds"})
    text = _visible(LV.cockpit_head_html(odds))
    assert "+25 points" in text and "the readout settles it" in text
    low = dict(COCKPIT, breakeven=-0.2, regime="payoff below failure",
               needs={"kind": "below failure", "gap": -1.5})
    assert "1.50 a share under the book's value even if the gate fails" in _visible(
        LV.cockpit_head_html(low))


def test_the_tornado_draws_only_levers_the_model_reads_and_names_the_rest():
    svg = LV.tornado_figure(COCKPIT)
    assert svg.startswith("<svg") and "Net price x0.8 / x1.2" in svg and "Launch" not in svg
    assert "Launch year: the product is already on sale" in _visible(LV.tornado_note(COCKPIT))
    assert LV.tornado_figure(dict(COCKPIT, breakeven_set=None)) == ""
    legs = LV.legs_figure(COCKPIT)
    assert "price 16.41" in legs and "passes 14.54" in legs and "fails 10.54" in legs
    for markup in (LV.cockpit_head_html(COCKPIT), LV.tornado_note(COCKPIT)):
        _clean(_visible(markup))


def test_the_market_list_says_what_the_options_price_and_what_the_book_holds():
    market = {"rows": [
        {"ticker": "AAA", "title": "Wonderdrug Phase 3 topline", "expected_date": "2026-12-15",
         "as_of": "2026-12-01", "expiry": "2026-12-18", "implied_move": 0.6, "asset_id": 3,
         "event_move": 0.55, "book_up": 0.025, "book_down": -0.025, "ratio": 22.0,
         "state": "priced"},
        {"ticker": "BBB", "title": "Otherdrug Phase 3", "expected_date": "2026-12-16",
         "as_of": "2026-12-01", "expiry": "2026-12-18", "implied_move": 0.3, "asset_id": None,
         "event_move": 0.0, "book_up": None, "book_down": None, "ratio": None,
         "state": "not_valued"}]}
    out = LV.market_html(market)
    assert "options price 55.0% for the event itself, 60.0% by 2026-12-18 in all" in out
    assert "our value would change by +2.5% of the price on success" in out and "22.0 times its larger leg for the event" in out
    assert "no more than the share's ordinary moves" in out.replace("&#x27;", "'")
    assert "g=AAA-3" in out
    assert "the book has no value for the company" in out
    assert LV.market_html({"rows": []}) == "" and LV.market_html(None) == ""


def test_the_calibration_line_counts_what_was_priced_and_says_nothing_with_no_events():
    cal = {"log_start": "2026-10-09", "summary": {
        "states": {"priced": {"events": 8}, "no_gate": {"events": 25},
                   "not_valued": {"events": 6}, "before_log": {"events": 192}},
        "priced": {"events": 6, "median_abs_book_move": 0.0014,
                   "median_abs_reaction": 0.0265, "verdicts": {"size": 4, "within": 1}}}}
    out = LV.calibration_line(cal)
    assert "Of 39 signed readouts" in out and "for 8." in out
    assert "0.14%" in out and "2.6%" in out and "and 4 moved further" in out
    assert LV.calibration_line({"summary": {"states": {}}}) == ""


def test_a_priced_move_says_when_it_was_quoted_as_well_as_read():
    market = {"rows": [{"ticker": "BMY", "title": "KarXT Phase 3", "state": "no_gate",
                        "expected_date": "2026-12-09", "expiry": "2026-12-11",
                        "implied_move": 0.07, "as_of": "2026-12-01",
                        "quoted_at": "2026-11-27T13:00:00"}]}
    text = _visible(LV.market_html(market))
    assert "options price 7.0% by 2026-12-11; the event alone cannot be read" in text
    assert "quoted 2026-11-27, read 2026-12-01" in text
    assert LV.quoted_words({"as_of": "2026-12-01"}) == "read 2026-12-01"


def test_each_signed_readout_keeps_the_three_measures_apart():
    cal = {"rows": [
        {"ticker": "SMMT", "drug": "ivonescimab", "phase": 3, "outcome": "positive",
         "event_date": "2026-11-30", "reaction": 0.915, "state": "priced",
         "book_move": 0.029, "call_date": "2026-11-27", "implied_move": 0.31,
         "implied_as_of": "2026-11-27"},
        {"ticker": "AAA", "drug": "wonderdrug", "phase": "Phase 3", "outcome": "negative",
         "event_date": "2026-11-12", "reaction": None, "state": "not_valued",
         "implied_move": None}]}
    text = _visible(LV.calibration_html(cal))
    assert "ivonescimab Phase 3 met its endpoint: the share moved +91.5%" in text
    assert "our value was to change by +2.90% of the price (recorded 2026-11-27)" in text.replace("&#x27;", "\'")
    assert "options had priced ±31.0% (read 2026-11-27)" in text
    assert "the reaction is not measured yet" in text
    assert "the book had no value for the company" in text
    assert "no priced move was on file before it" in text
    assert LV.calibration_html({"rows": []}) == ""
    assert not any(w in text.lower() for w in BANNED)


def test_a_move_s_history_draws_from_the_second_read_and_says_what_it_is():
    one = {"title": "T", "rows": [{"as_of": "2026-11-10", "move": 0.2, "iv": 0.4,
                                   "expiry": "2027-03-19", "quoted_at": "2026-11-06T16:00"}]}
    assert LV.history_svg(one) == ""
    assert "One read so far" in _visible(LV.history_words(one))
    two = {"title": "T", "rows": one["rows"] + [
        {"as_of": "2026-11-20", "move": 0.25, "iv": 0.5, "expiry": "2027-04-16",
         "quoted_at": "2026-11-18T16:00"}]}
    assert LV.history_svg(two).startswith("<svg")
    words = _visible(LV.history_words(two))
    assert "±25.0% by 2027-04-16" in words and "quoted 2026-11-18, read 2026-11-20" in words
    assert "Read on 2 days from 2026-11-10, when it was ±20.0%" in words
    assert "The expiry read moved from 2027-03-19" in words
    assert "the event's own line is the one to compare across days" in words.replace("&#x27;", "'")
    assert "No read of this event" in _visible(LV.history_words(None))
    assert LV.history_event({"events": [two]}, "T") is two
    assert LV.history_event({"events": [two]}, "other") is None


def test_the_portfolio_tab_is_first_and_draws_its_holdings_largest_first():
    assert LV.TABS[0] == "portfolio" and LV.TAB_LABELS["portfolio"] == "Portfolio"
    p = {"run": "2026-12-07", "price_date": "2026-11-30", "eligible": 52,
         "registered": "P1", "signal_weights": {"street": 0.3, "value": 0.25},
         "cohort_mix": {"pharma": 0.5, "biotech": 0.43, "cellgene": 0.07},
         "benchmark": {"XLV": 0.5, "XBI": 0.5}, "builds": 1, "first_read": "2027-12-31",
         "medians": {"street_upside": {"held": 0.79, "eligible": 0.35}},
         "holdings": [
             {"ticker": "SMALL", "name": "<b>x</b>", "weight": 0.03, "rank": 9,
              "cohort": "biotech", "street_upside": None, "value_upside": -0.2,
              "ranks": {"street": 0.5, "value": 0.1}, "neutral": {"street": "mixed units"}},
             {"ticker": "BIG", "name": "Big Co", "weight": 0.08, "rank": 1,
              "cohort": "pharma", "street_upside": 0.13, "value_upside": 0.61,
              "ranks": {"street": 0.7}, "neutral": {}}],
         "outside": [{"ticker": "NEXT", "rank": 21}]}
    table = LV.portfolio_html(p)
    assert table.index("BIG") < table.index("SMALL")
    assert "<b>x</b>" not in table and "pf-pip neutral" in table
    assert "8.0%" in table and "none" in table
    notes = LV.portfolio_notes_html(p)
    assert "SMALL street target (mixed units)" in notes and "NEXT" in notes
    assert "Holdings" in LV.portfolio_stats_html(p)
    assert LV.portfolio_html({}) == "" and LV.portfolio_stats_html({"run": None}) == ""


CALIBRATION = {"edge_shown": False, "n": 13, "brier_book": 0.203, "brier_constant": 0.178,
               "auc": 0.583, "as_of": "2026-12-24",
               "line": "Not an edge: on 13 resolved gates the book's gate odds scored Brier "
                       "0.20 against 0.18 for a constant (2026-12-24)."}


def test_the_cockpits_gap_is_shown_with_the_calibration_line():
    """R7: a gap between the breakeven and the book's odds is the model's arithmetic until
    the odds beat a constant, so the cockpit says so beside the gap, from the live report."""
    odds = dict(COCKPIT, breakeven=0.78, p_book=0.5309, regime="odds", needs={"kind": "odds"},
                calibration=CALIBRATION)
    text = _visible(LV.cockpit_head_html(odds))
    assert "+25 points" in text and CALIBRATION["line"] in text
    assert "The book holds 53%" in text
    _clean(text)
    # No record with the payload still reads as no edge.
    assert "Not an edge" in _visible(LV.cockpit_head_html(COCKPIT))


def test_the_gate_list_ends_on_the_calibration_line():
    payload = {"calibration": CALIBRATION, "rows": [dict(GATE, p_mkt=0.7, regime="odds")]}
    assert CALIBRATION["line"] in _visible(LV.gate_odds_html(payload))


def test_the_record_is_the_live_reports_never_a_fixed_figure():
    words = LV.calibration_words(CALIBRATION)
    assert words == ("On 13 resolved gates the book's gate odds scored Brier 0.20 against "
                     "0.18 for a constant, AUC 0.58 (2026-12-24), so a gap is a question, "
                     "not an edge.")
    assert LV.calibration_words(None).startswith("Not an edge")
    page = (pathlib.Path(__file__).resolve().parents[2] / "frontend"
            / "strategy_page.py").read_text()
    assert "AUC 0.53" not in page and "145 readouts" not in page
    assert "LV.calibration_words(" in page
