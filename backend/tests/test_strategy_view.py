"""The Strategy page's markup, and the words around it.

Pure builders on plain dicts, so nothing here is skipped. What can go wrong is a figure
shown that the API did not send, a missing figure drawn as a nought, or a page next to
the words trade and size that slides into telling the reader what to do.
"""

import ast
import html
import pathlib
import re
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
BUILDERS = FRONTEND / "strategy_view.py"
PAGE = FRONTEND / "strategy_page.py"
PICKER = FRONTEND / "components" / "enginepick" / "index.html"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import strategy_view as SV  # noqa: E402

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


RISK = {"level": "high", "reasons": ["Drug A carries 40% of the book's value"],
        "unknown": []}
GATE = {"ticker": "DYN", "name": "Dyne", "engine": "biotech", "catalyst_id": 7,
        "asset": "DYNE-251", "gate": "Phase 3 readout", "expected_date": "2027-01-21",
        "p_gate": 0.55, "price": 16.5, "if_passes": 0.53, "if_fails": -3.46,
        "risk": RISK}
PAYLOAD = {
    "as_of": "2026-11-23", "horizon": "swing",
    "signals": {"line": "None of the 5 signals in the register has passed its test."},
    "edge_line": "So nothing on this page is an edge.",
    "advice_line": "Research, not advice.",
    "record": {"horizons": {"1m": {"model_ic": -0.15, "street_ic": 0.25,
                                   "independent_days": 1}}},
    "themes": {"growth": {"rows": []}, "catalysts": {"rows": [GATE], "unpriced": []},
               "buyouts": {"rows": [], "pending": []}},
}


# --- purity ---------------------------------------------------------------------------
def test_the_builders_touch_no_streamlit_network_or_clock():
    tree = ast.parse(BUILDERS.read_text(), feature_version=(3, 9))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert not imported & {"streamlit", "urllib", "requests", "os", "time", "random"}
    source = BUILDERS.read_text()
    assert "today()" not in source and ".now(" not in source


def test_the_page_writes_only_to_the_lab_and_the_thesis_log_and_reaches_no_broker():
    """The lab writes drafts, tries, register rows and reads on the record, through one
    helper that refuses any other path."""
    source = PAGE.read_text()
    assert source.count("urllib.request.Request(") == 1 and "api_post" not in source
    assert 'WRITES = ("/lab/test", "/lab/register", "/lab/drafts", "/theses")' in source
    assert "broker" not in source.lower().replace("reaches the broker", "")
    for path in ("/refresh", "/catalysts/", "/watch\")", "/desk/"):
        assert f'"{path}' not in source
    tree = ast.parse(source, feature_version=(3, 9))
    sent = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_send":
            target = node.args[2]
            if isinstance(target, ast.JoinedStr):
                target = target.values[0]
            assert isinstance(target, ast.Constant), ast.dump(node)
            sent.append(target.value)
    assert sent and all(p.startswith(("/lab/test", "/lab/register", "/lab/drafts",
                                      "/theses")) for p in sent), sent


# --- figures and their absence --------------------------------------------------------
def test_money_and_shares_read_as_the_house_writes_them_and_a_missing_one_says_so():
    assert SV.usd(2.2e9) == "$2.2bn" and SV.usd(450e6) == "$450m"
    assert SV.usd(8200) == "$8,200" and SV.usd(12.3) == "$12.30"
    assert SV.usd(-2096.1) == "−$2,096" and SV.signed_usd(321.5) == "+$321.50"
    assert SV.usd(None) == SV.NO_DATA and SV.pct(None) == SV.NO_DATA
    assert SV.pct(0.155, signed=True) == "+16%"


def test_a_company_link_opens_it_on_its_own_engine_and_refuses_a_strange_ticker():
    assert SV.company_href("DYN", "biotech") == "?ticker=DYN&engine=biotech"
    assert SV.company_href("ALNY", None) == "?ticker=ALNY"
    assert SV.company_href('"><script>', "pharma") == "?ticker=&engine=pharma"


def test_a_ticker_in_the_leads_draws_it_on_the_hunt_chart_at_the_same_horizon():
    assert SV.pick_href("DYN", "day") == "?engine=strategy&t=hunt&h=day&pick=DYN"
    assert SV.pick_href("DYN", "week") == "?engine=strategy&t=hunt&h=swing&pick=DYN"
    assert SV.pick_href("<x>", "growth") == "?engine=strategy&t=hunt&h=growth&pick="
    on_tab = SV.catalyst_rows_html([GATE], "swing")
    assert 'href="?engine=strategy&amp;t=hunt&amp;h=swing&amp;pick=DYN"' in on_tab
    assert "Draw DYN on the chart" in on_tab
    off_tab = SV.catalyst_rows_html([GATE])
    assert 'href="?ticker=DYN&amp;engine=biotech"' in off_tab


def test_before_a_stock_is_chosen_the_chart_says_what_to_do_and_draws_no_figure():
    markup = SV.empty_chart_html("day")
    text = _visible(markup)
    assert "Select a stock" in text and "the next five sessions" in text
    other = _visible(SV.empty_chart_html("swing", line="Marks go under the chart."))
    assert other.endswith("Marks go under the chart.") and "two to twelve" not in other
    assert "<svg" not in markup and 'aria-label="price chart, no stock chosen"' in markup


def test_the_standing_lines_say_no_signal_passed_and_give_the_models_record():
    text = _visible(SV.standing_html(PAYLOAD))
    assert "None of the 5 signals" in text and "nothing on this page is an edge" in text
    assert "-0.15 against the street's +0.25, on 1 independent day" in text
    assert "Research, not advice" in text


def test_a_gate_row_shows_both_legs_its_odds_and_its_risk_with_the_reason_on_hover():
    markup = SV.catalyst_rows_html([GATE])
    text = _visible(markup)
    assert "−$3.46" in text and "+$0.53" in text and "55%" in text
    assert "high" in text
    assert "Drug A carries 40%" in markup
    assert 'href="?ticker=DYN&amp;engine=biotech"' in markup


def test_the_page_opens_on_the_tab_a_link_names_and_draws_one_tab_at_a_time():
    source = PAGE.read_text()
    assert 'st.segmented_control("Lab", list(LV.TABS), key="sg_tab"' in source
    assert 'st.query_params.get("t")' in source
    assert "trading_page._price(" in source       # the Trading tab's own price panel
    assert 'if tab == "hunt":' in source and "elif tab == \"draft\":" in source


def test_a_gate_with_no_odds_says_so_instead_of_a_nought():
    text = _visible(SV.catalyst_rows_html([dict(GATE, p_gate=None)]))
    assert "odds not set" in text and " 0%" not in text


def test_the_catalyst_figure_draws_each_leg_against_the_price():
    svg = SV.catalyst_figure([GATE])
    assert svg.startswith("<svg") and "if it fails" in svg and "if it passes" in svg
    assert "−21% / +3%" in svg
    assert SV.catalyst_figure([dict(GATE, price=None)]) == ""


def test_growth_rows_follow_the_horizon_and_an_unvalued_company_says_so():
    row = {"ticker": "LLY", "engine": "pharma", "revenue": 45e9, "revenue_growth": 0.32,
           "loe_share_5y": 0.04, "upside_12m": None, "next_event": "Phase 3, " + "x" * 200,
           "next_date": "2026-12", "risk": RISK}
    long = _visible(SV.growth_rows_html([row], "growth"))
    assert "+32%" in long and "$45.0bn" in long and "not valued" in long
    swing = _visible(SV.growth_rows_html([row], "swing"))
    assert "2026-12" in swing and "…" in swing and len(swing) < 200


def test_buyout_rows_say_announced_or_who_reported_it_and_how_many_headlines():
    rows = [{"kind": "announced", "ticker": "JNJ", "engine": "pharma", "date": "2026-11-16",
             "counterparty": "Ollin Biosciences / Austin", "headlines": 2,
             "value": "up to $3.3 billion", "quote": "J&J to buy Ollin", "url": "https://x"},
            {"kind": "reported", "ticker": "AZN", "engine": "pharma", "date": "2026-11-05",
             "counterparty": "Rhythm", "publisher": "Reuters", "quote": "AZN said to weigh"}]
    text = _visible(SV.buyout_rows_html(rows))
    assert "announced, up to $3.3 billion, 2 headlines naming Ollin Biosciences / Austin" in text
    assert "reported by Reuters" in text


def test_the_lab_marks_each_condition_held_not_held_or_unknown_and_its_count():
    pair = {"target": "SMMT", "target_name": "Summit", "target_engine": "biotech",
            "market_cap": 8e9, "acquirer": "MRK", "acquirer_name": "Merck",
            "lead": {"name": "ivonescimab", "stage": "Phase 3", "area": "Oncology"},
            "met": {"area": True, "platform": False, "bought_there": None, "needs": True,
                    "affordable": True, "late": True},
            "count": 4, "assets_in_area": 20, "bought_in_area": []}
    markup = SV.lab_rows_html([pair])
    assert markup.count('class="sg-c yes"') == 4
    assert markup.count('class="sg-c no"') == 1 and markup.count('class="sg-c unk"') == 1
    assert "4 of 6" in _visible(markup)
    grid = SV.lab_figure({"pairs": [pair], "matrix": {
        "targets": ["SMMT"], "acquirers": ["LLY", "MRK"],
        "counts": [["SMMT", "MRK", 4], ["SMMT", "LLY", 0]]}})
    assert grid.startswith("<svg") and ">4<" in grid and ">0<" in grid


def test_the_size_block_says_what_the_figures_are_and_what_they_are_not():
    out = {"ok": True, "shares": 605.3, "price": 16.52, "book_value_now": 2096.1,
           "if_passes": 321.5, "if_fails": -2096.1, "p_gate": None,
           "expected_date": "2027-01-21", "date_confidence": "confirmed",
           "exit_by": "2027-01-10", "gate_settles": "after", "risk": RISK,
           "reading": "Not a forecast of the price, and not an instruction to trade."}
    text = _visible(SV.size_html(out))
    assert "605.3 at $16.52" in text and "+$321.50" in text and "−$2,096" in text
    assert "falls after your exit date" in text and "not set" in text
    assert "not a forecast of the price" in text.lower()
    refused = _visible(SV.size_html({"ok": False, "reason": "Enter a sum above nought."}))
    assert refused == "Enter a sum above nought."


# --- the words ------------------------------------------------------------------------
def test_every_word_the_page_and_its_builders_print_keeps_the_house_style():
    for path in (BUILDERS, PAGE):
        tree = ast.parse(path.read_text(), feature_version=(3, 9))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "\n" in node.value and node.value.strip().startswith(("The ", "A ")):
                    continue        # docstrings say what the page refuses to say
                _clean(node.value)


def test_the_dials_hub_opens_the_strategy_page_and_a_keyboard_reaches_it():
    source = PICKER.read_text()
    assert 'engine: "strategy"' in source
    assert 'setAttribute("data-engine", "strategy")' in source
    assert "if (r < g.hub) { setHover(HUB); return; }" in source
