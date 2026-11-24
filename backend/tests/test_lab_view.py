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
    assert "the price sits outside both of its legs, so it implies no odds" in text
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
