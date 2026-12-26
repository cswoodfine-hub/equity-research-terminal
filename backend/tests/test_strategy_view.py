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
    assert 'if tab == "hunt":' in source and 'if tab == "draft":' in source
    assert "@st.dialog(" in source              # the lookup opens over the deck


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


def test_the_hunt_deck_puts_every_signal_in_one_grid():
    """One screen: the moves and the price against the book first, then the week, the
    next twelve weeks and the year, each a set of short dated lists with a fold, and a
    gap said as a gap."""
    cat = {"ticker": "DYN", "name": "Dyne", "engine": "biotech", "asset": "DYNE-251",
           "gate": "Phase 3 readout", "expected_date": "2027-01-21",
           "date_confidence": "confirmed", "p_gate": 0.87, "if_passes": 0.5,
           "if_fails": -3.5, "swing_to_price": 0.227}
    growth = {"ticker": "LEGN", "name": "Legend", "engine": "biotech", "revenue": 9e8,
              "revenue_growth": 0.64, "upside_12m": 2.08}
    unvalued = {**growth, "ticker": "IPSC", "name": "Century", "upside_12m": None,
                "revenue_growth": 15.5}
    many = [{**cat, "ticker": f"T{i}", "catalyst_id": i} for i in range(SV.EVENT_ROWS + 2)]
    payloads = {
        "day": {"themes": {"catalysts": {"rows": []}, "growth": {"rows": []},
                           "buyouts": {"rows": []}}},
        "swing": {"themes": {"catalysts": {"rows": many}, "growth": {"rows": []},
                             "buyouts": {"rows": []}}},
        "growth": {"themes": {"catalysts": {"rows": [cat]},
                              "growth": {"rows": [unvalued, growth]},
                              "buyouts": {"rows": []}}},
    }
    page = SV.deck_html(payloads, odds={"rows": []}, firing={"rows": [], "rules_live": 3})
    assert page.count('class="sg-cell') == 4
    # The book's odds beside the price's are listed as sizes, not offered as a mispricing
    # (R7); with no gate to list there is no stake to caveat.
    assert "Biggest moves ahead" in page and SV.BOOK_GAP_TITLE in page
    assert "Price against the book" not in page
    assert "No live rule fired in the last 30 days (3 live)." in page
    assert "this week" in page and "next 12 weeks" in page and "12 months and more" in page
    assert "No event has a day set by the FDA or the company in the next seven days." in page
    assert "21 Jan 2027" in page and "22.7%" in page
    assert "2 more" in page                      # two past the fold
    long_term = page.split("12 months and more")[1]
    assert long_term.index("LEGN") < long_term.index("IPSC")   # valued first
    assert "not valued" in long_term
    failed = SV.horizons_band_html({}, {"day": "timed out"})
    assert "This horizon did not load: timed out." in failed


def test_a_company_with_several_trials_is_one_row_its_key_trial_first():
    """The trial the book stakes most on leads; trials it prices nothing on follow, by
    phase; the rest fold under the key trial with a count."""
    base = {"ticker": "AZN", "name": "AstraZeneca", "engine": "pharma"}
    priced = {**base, "catalyst_id": 1, "asset": "Datroway", "gate": "Phase 3 readout",
              "expected_date": "2027-01", "date_confidence": "month", "swing_to_price": 0.032,
              "p_gate": 0.6, "if_passes": 1, "if_fails": -1}
    bigger = {**priced, "catalyst_id": 2, "asset": "Baxdrostat", "swing_to_price": 0.05}
    ph2 = {**base, "catalyst_id": 3, "title": "Phase 2, A study of AZD0780",
           "phase": 2, "expected_date": "2027-02", "date_confidence": "month"}
    ph3 = {**ph2, "catalyst_id": 4, "title": "Phase 3, Imfinzi", "phase": 3,
           "asset": "Imfinzi"}
    other = {"ticker": "DYN", "name": "Dyne", "engine": "biotech", "catalyst_id": 9,
             "asset": "DYNE-251", "expected_date": "2027-01-21",
             "date_confidence": "confirmed", "swing_to_price": 0.227}
    part = {"rows": [priced, bigger, other], "unpriced": [ph2, ph3]}
    groups = SV.company_events(part)
    assert [t for t, _ in groups] == ["DYN", "AZN"]          # by the key trial's stake
    assert [r["catalyst_id"] for r in groups[1][1]] == [2, 1, 4, 3]
    page = SV.horizon_column_html({"themes": {"catalysts": part}}, "swing")
    assert "2 · 5 trials" in page
    assert '<span class="sg-n">+3</span>' in page
    assert "Key trial: the largest stake the book prices among the company&#x27;s 4" in page
    assert page.index("Baxdrostat") < page.index("Datroway") < page.index("Imfinzi")
    assert "Ph3" in page and "Ph2" in page


def test_a_date_is_a_day_only_where_the_fda_or_the_company_set_one():
    assert SV.day_text("2026-12-09") == "9 Dec 2026"
    assert SV.day_text("2027-12") == "Dec 2027"
    assert SV.day_text(None) == SV.NO_DATA
    assert SV.when("2026-12-27", "confirmed")[:2] == ("27 Dec 2026", True)
    assert SV.when("2027-02-01", "stated")[:2] == ("1 Feb 2027", True)
    # A registry date is when the last data is due, not when results are shared: a window.
    text, exact, why = SV.when("2026-12-08", "estimated")
    assert (text, exact) == ("Dec 2026 to Apr 2027", False) and "registry" in why
    assert SV.when("2026-12-31", "quarter")[0] == "Q4 2026"
    assert SV.when("2027-06-30", "half")[0] == "H1 2027"
    assert SV.when("2027-03", "month")[0] == "Mar to Jul 2027"



def test_a_period_the_company_gave_is_said_to_be_the_companys_and_drawn_apart():
    text, exact, why = SV.when("2026-12-31", "month", guided=True)
    assert (text, exact) == ("Dec 2026", False) and "company's own guidance" in why
    assert SV.when("2027-03-31", "quarter", guided=True)[2].endswith("Q1 2027")
    assert SV.when("2027-12-31", "year", guided=True)[0] == "2027"
    assert SV.when("2027-08-31", "mid", guided=True)[0] == "mid-2027"
    assert 'class="d g"' in SV._when_cell("2026-12-31", "month", True)
    # A registry month stays grey, and a day the company set stays bold.
    assert 'class="d"' in SV._when_cell("2026-12-08", "estimated")
    assert 'class="d x"' in SV._when_cell("2027-01-08", "stated", True)


def _market_row(**kw):
    row = {"ticker": "DYN", "title": "DYNE-251 PDUFA", "catalyst_type": "PDUFA",
           "expected_date": "2027-01-21", "implied_move": 0.79, "event_move": 0.725,
           "iv": 1.45, "ordinary_vol": 0.57, "expiry": "2027-02-19", "catalyst_id": 1218,
           "quoted_at": "2026-11-30T16:00:00"}
    return {**row, **kw}


def test_an_event_row_sets_the_options_move_beside_the_books_stake():
    cat = {"ticker": "DYN", "name": "Dyne", "engine": "biotech", "catalyst_id": 1218,
           "asset": "DYNE-251", "expected_date": "2027-01-21", "date_confidence": "confirmed",
           "p_gate": 0.87, "if_passes": 0.5, "if_fails": -3.5, "swing_to_price": 0.227}
    other = {**cat, "ticker": "AXSM", "catalyst_id": 9, "asset": "AXS-12"}
    payloads = {"swing": {"themes": {"catalysts": {"rows": [cat, other]},
                                     "growth": {"rows": []}, "buyouts": {"rows": []}}}}
    page = SV.horizons_band_html(payloads, market={"rows": [_market_row()]})
    swing = page.split("next 12 weeks")[1]
    assert ">book<" in swing and ">options<" in swing
    assert "72.5%" in swing                     # Dyne's event move, joined by catalyst
    assert "implied volatility 145% a year" in swing
    assert "no options read on file for this event" in swing     # AXSM has none


def test_the_biggest_moves_ahead_lead_with_the_options_and_flag_a_gap_to_the_book():
    book = {"ticker": "DYN", "catalyst_id": 1218, "asset": "DYNE-251",
            "expected_date": "2027-01-21", "swing_to_price": 0.227, "p_gate": 0.87}
    payloads = {"swing": {"themes": {"catalysts": {"rows": [book]}}}}
    market = {"rows": [_market_row(date_confidence="confirmed"),
                       _market_row(ticker="PRAX", catalyst_id=5, title="relutrigine PDUFA",
                                   event_move=0.23, expected_date="2026-12-27"),
                       _market_row(ticker="PRAX", catalyst_id=6, title="vormatrigine data",
                                   event_move=0.21, expected_date="2027-03",
                                   catalyst_type="data readout"),
                       _market_row(ticker="ZERO", event_move=0.0),
                       _market_row(ticker="NONE", event_move=None)]}
    page = SV.opportunities_html(market, payloads)
    assert page.count('class="sg-hr mv"') == 2              # a row a company
    assert page.count('class="sg-hr mv sub"') == 1          # Praxis's second event folds
    assert '<span class="sg-n">+1</span>' in page
    assert "ZERO" not in page and "NONE" not in page        # nil and unread left out
    assert page.index("DYN") < page.index("PRAX")           # largest move first
    assert "3.2×" in page                                   # 0.725 over 0.227
    assert "no stake in the book&#x27;s last call" in page
    assert "IV 145%" in page
    assert '<span class="d x"' in page and "21 Jan 2027" in page
    assert "No event ahead has an options read" in SV.opportunities_html({"rows": []})


# --- the Hunt tab made quicker to read: noise out, This week honest, days, the line, the card

def _payloads(day=(), swing=(), growth=(), today="2026-12-06"):
    def p(rows):
        return {"today": today, "themes": {"catalysts": {"rows": [r for r in rows if "swing_to_price" in r],
                                                         "unpriced": [r for r in rows if "swing_to_price" not in r]},
                                           "growth": {"rows": []}, "buyouts": {"rows": []}}}
    return {"day": p(day), "swing": p(swing), "growth": p(growth)}


def test_a_set_day_says_how_many_days_are_left_and_a_period_does_not():
    cell = SV._when_cell("2027-01-21", "confirmed", left=46)
    assert "21 Jan" in cell and "46d" in cell and "in 46 days" in cell
    assert "d</span>" not in SV._when_cell("2027-03-31", "quarter", True, left=None)
    assert "today" in SV._when_cell("2026-12-06", "stated", left=0)


def test_a_trial_and_its_ticker_open_its_card():
    row = {"ticker": "DYN", "catalyst_id": 1218, "asset": "DYNE-251", "swing_to_price": 0.2,
           "expected_date": "2027-01-21", "date_confidence": "confirmed"}
    line = SV._event_line(row, "swing", None)
    assert line.count("?engine=strategy&amp;t=hunt&amp;pick=DYN&amp;ev=1218") == 2
    assert SV.event_href("dyn; drop", 5).endswith("pick=&ev=5")


def test_studies_that_decide_nothing_are_left_out_and_said_and_the_unsized_fold():
    sized = {"ticker": "DYN", "catalyst_id": 1, "asset": "DYNE-251", "swing_to_price": 0.2,
             "expected_date": "2027-01-21", "date_confidence": "confirmed"}
    bare = {"ticker": "PFE", "catalyst_id": 2, "title": "Phase 3, Lorbrena",
            "expected_date": "2027-01", "date_confidence": "month"}
    quiet = {"ticker": "UTHR", "catalyst_id": 3, "title": "Phase 3, Ralinepag",
             "trial_title": "Long-Term Open-Label Extension of Ralinepag",
             "quiet": "an extension, access or long-term safety study, by its registry title",
             "expected_date": "2027-01", "date_confidence": "month"}
    col = SV.horizon_column_html(_payloads(swing=[sized, bare, quiet])["swing"], "swing")
    assert "1 left out: extension, access and settled studies" in col
    assert "Long-Term Open-Label Extension of Ralinepag" in col
    assert "1 company with no stake or options read · 1 trial" in col
    # The sized company comes before the fold, the bare one inside it.
    assert col.index("DYNE-251") < col.index("no stake or options read") < col.index("Lorbrena")


def test_this_week_separates_a_set_day_from_the_companys_month_and_the_registrys_guess():
    set_day = {"ticker": "PRAX", "catalyst_id": 1, "asset": "relutrigine",
               "expected_date": "2026-12-09", "date_confidence": "confirmed", "kind": "PDUFA"}
    guided = {"ticker": "NVO", "catalyst_id": 2, "asset": "CagriSema", "guided": True,
              "expected_date": "2026-12-31", "date_confidence": "quarter"}
    guess = {"ticker": "KRYS", "catalyst_id": 3, "asset": "VYJUVEK",
             "expected_date": "2026-12", "date_confidence": "month"}
    col = _visible(SV.horizon_column_html(_payloads(day=[set_day, guided, guess])["day"], "day"))
    a, b, c = (col.index(w) for w in ("Set for the next 7 days", "Company guidance, this month",
                                      "Registry estimates, this month"))
    assert a < col.index("relutrigine") < b < col.index("CagriSema") < c < col.index("VYJUVEK")
    assert "Show all 1" in col


def test_the_line_draws_set_days_and_guided_periods_and_leaves_the_registry_off():
    rows = [{"ticker": "DYN", "catalyst_id": 1, "asset": "DYNE-251", "swing_to_price": 0.23,
             "expected_date": "2027-01-21", "date_confidence": "confirmed"},
            {"ticker": "NVO", "catalyst_id": 2, "asset": "CagriSema", "guided": True,
             "expected_date": "2026-12-31", "date_confidence": "quarter"},
            {"ticker": "AZN", "catalyst_id": 3, "asset": "Datroway", "guided": True,
             "expected_date": "2027-06-30", "date_confidence": "half"},
            {"ticker": "KRYS", "catalyst_id": 4, "asset": "VYJUVEK",
             "expected_date": "2027-01-15", "date_confidence": "estimated"}]
    svg = SV.timeline_svg(_payloads(swing=rows), None)
    assert svg.count("<circle") == 1 and ">DYN</text>" in svg
    assert "Q4 2026 · 1 guided" in svg and "H1 2027" not in svg and "KRYS" not in svg
    assert "tl-d fda" not in svg and "tl-d co" in svg     # a gate day the company stated
    assert "ev=1" in svg
    assert SV.timeline_svg({}, None) == ""        # no day from the API, no line
    assert SV.period_span("2027-08-31", "mid")[0].isoformat() == "2027-05-01"


def test_the_card_says_whose_date_what_each_side_sizes_and_the_record():
    row = {"ticker": "EXEL", "catalyst_id": 707, "asset": "Zanzalintinib", "guided": True,
           "expected_date": "2027-03-31", "date_confidence": "quarter", "phase": 3,
           "swing_to_price": 0.001, "if_passes": 0.03, "if_fails": -0.03, "price": 67.25,
           "date_note": "'expects topline results ... in the first quarter of 2027.'",
           "date_url": "https://www.sec.gov/x.htm"}
    move = {"event_move": 0.142, "implied_move": 0.27, "expiry": "2027-05-21", "iv": 0.39,
            "quoted_at": "2026-11-30T16:00:00"}
    cal = {"rows": [{"phase": 3, "reaction": 0.10, "book_move": 0.02},
                    {"phase": 3, "reaction": -0.01, "book_move": 0.05},
                    {"phase": 2, "reaction": 0.30}]}
    card = _visible(SV.event_card_html(row, move, cal))
    assert "Q1 2027, the company's own guidance" in card and "first quarter of 2027" in card
    assert "The options price 142.0× the book's stake" in card
    assert "The book sets no odds on this gate." in card
    assert "2 signed readouts at Phase 3" in card and "further than the stake on 1" in card
    assert 'href="https://www.sec.gov/x.htm"' in SV.event_card_html(row, move, cal)
    _clean(card)
    assert SV.verdict_words(None, None).startswith("Neither")
    assert SV.verdict_words(0.2, 0.05).startswith("The book's stake is 4.0×")


def test_a_trial_clicked_in_the_deck_opens_the_popup_on_its_card():
    source = PAGE.read_text()
    assert 'st.query_params.get("ev")' in source and "_event_card(api_base, pick, ev)" in source
    assert 'st.session_state["sg_ev"] = None' in source     # a ticker chosen by hand: no card


CALIBRATION = {"edge_shown": False, "n": 13, "brier_book": 0.203, "brier_constant": 0.178,
               "auc": 0.583, "as_of": "2026-12-24",
               "line": "Not an edge: on 13 resolved gates the book's gate odds scored Brier "
                       "0.20 against 0.18 for a constant (2026-12-24)."}


def test_the_book_against_the_price_is_a_size_with_the_live_calibration_line():
    """R7, audit W2-09: until the odds beat a constant, the book's odds beside the price's
    are sizes and readings. The section is titled as such and carries the live line."""
    odds = {"calibration": CALIBRATION, "rows": [
        {"ticker": "DYN", "asset_id": 2070, "asset_name": "DYNE-251",
         "expected_date": "2027-01-21", "p_book": 0.5309, "p_mkt": 0.7036, "regime": "odds",
         "share": 0.4}]}
    page = SV.book_gap_html(odds)
    text = re.sub(r"<[^>]+>", " ", page)
    assert SV.BOOK_GAP_TITLE in page and CALIBRATION["line"] in html.unescape(page)
    assert "53%" in text and "70%" in text and "53.09" not in text
    assert "A size and a reading, not an edge." in html.unescape(page)


def test_the_options_against_the_stake_is_two_sizes_not_an_opportunity():
    book = {"ticker": "DYN", "catalyst_id": 1218, "asset": "DYNE-251",
            "expected_date": "2027-01-21", "swing_to_price": 0.227, "p_gate": 0.87}
    payloads = {"swing": {"themes": {"catalysts": {"rows": [book]}}}}
    page = html.unescape(SV.opportunities_html({"rows": [_market_row()]}, payloads,
                                               calibration=CALIBRATION))
    assert ">×stake<" in page and "two sizes, not an edge" in page
    assert CALIBRATION["line"] in page and ">×book<" not in page


def test_the_legend_carries_the_live_record_not_a_fixed_figure():
    legend = SV.deck_legend(CALIBRATION)
    assert CALIBRATION["line"] in legend and "{calibration}" not in legend
    assert "0.15 on 58" not in legend and "−0.15" not in legend
    assert "Not an edge" in SV.deck_legend(None)
