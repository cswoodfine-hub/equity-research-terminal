"""The written half of the forecast. Rules only, so every sentence is checkable.

insights.py earns its model call because it reads a month of unstructured change and has
to choose what matters. Here the facts are already chosen and already numeric, so a model
could only paraphrase them, and paraphrase is where invented numbers come from.
"""

import forecast_note


def _verdict(**over):
    v = {"ok": True, "name": "Casgevy", "per_share": 4.45, "close": 547.29,
         "pct_of_price": 0.00813, "owner_rnpv": 1147.0,
         "peak_revenue": 1512.0, "peak_year": 2031,
         "loe_year": 2035, "loe_basis": "reference product exclusivity (12y)",
         "terminal_share": 0.37, "wacc": 0.0985, "wacc_basis": "CAPM from components",
         "pos": 0.8075, "pos_basis": "composite factors",
         "spread": {"bear": {"per_share": 1.42}, "base": {"per_share": 4.45},
                    "bull": {"per_share": 8.91}},
         "levers": [{"lever": "net price", "span": 1889.0},
                    {"lever": "discount rate", "span": 774.0}],
         "next_catalyst": {"catalyst_type": "data readout",
                           "expected_date": "2027-11-14"},
         "has_range": True, "unsourced": []}
    v.update(over)
    return v


def test_the_headline_puts_the_asset_against_the_share_price():
    line = forecast_note.write(_verdict())["headline"]
    assert "$4.45" in line and "$547.29" in line and "0.8%" in line


def test_it_says_what_it_is_worth_when_there_is_no_price():
    line = forecast_note.write(_verdict(close=None, pct_of_price=None))["headline"]
    assert "$4.45" in line and "547" not in line


def test_it_declines_to_go_per_share_without_a_share_count():
    line = forecast_note.write(_verdict(per_share=None))["headline"]
    assert "no diluted share count" in line.lower()


def test_a_product_with_no_revenue_of_its_own_reads_as_that():
    """Kalydeco: a value of nil against a price once stopped the whole page."""
    out = forecast_note.write(_verdict(per_share=0.0, pct_of_price=None, owner_rnpv=0.0,
                                       peak_revenue=0.0, spread={}, levers=[],
                                       next_catalyst=None, has_range=False))
    assert "carries no value of its own" in out["headline"]


def test_the_body_carries_the_peak_the_range_and_the_lever():
    body = " ".join(forecast_note.write(_verdict())["body"])
    assert "$1.5bn in 2031" in body
    assert "$1.42 to $8.91" in body and "6.3x" in body
    # Half the span, either way. 944.5 formats to 944: Python rounds halves to even.
    assert "net price" in body and "$944mm" in body


def test_a_terminal_heavy_valuation_says_so():
    body = " ".join(forecast_note.write(_verdict())["body"])
    assert "37% of the NPV is terminal value" in body


def test_a_normal_terminal_share_is_not_flagged():
    body = " ".join(forecast_note.write(_verdict(terminal_share=0.12))["body"])
    assert "terminal value" not in body


def test_unsourced_assumptions_are_named_as_the_analyst_s_risk():
    body = " ".join(forecast_note.write(
        _verdict(unsourced=["net_price_per_patient", "beta"]))["body"])
    assert "no source" in body and "net_price_per_patient" in body


def test_a_blocked_forecast_says_what_is_missing_instead():
    out = forecast_note.write({"ok": False, "name": "Retatrutide",
                               "missing": ["penetration_peak_pct"]})
    assert out["ok"] is False
    assert "Retatrutide" in out["headline"]
    assert "penetration_peak_pct" in " ".join(out["body"])


def test_nothing_at_all_is_still_handled():
    assert forecast_note.write(None)["ok"] is False


def test_it_describes_rather_than_recommends():
    """What a share is worth against what it costs is the model's output. What to do
    about it is not this product's business."""
    text = " ".join([forecast_note.write(_verdict())["headline"]]
                    + forecast_note.write(_verdict())["body"]).lower()
    for word in ("buy", "sell", "overweight", "underweight", "we recommend",
                 "price target", "upside to"):
        assert word not in text


def test_a_scenario_that_only_inherits_is_not_a_range():
    """A scenario inherits base and restates only what it changes. One with no rows of
    its own is base wearing another name, and a range drawn across it would claim work
    nobody did."""
    body = " ".join(forecast_note.write(_verdict(has_range=False))["body"])
    assert "no bear or bull case on file" in body
    assert "$1.42 to $8.91" not in body


def test_a_real_range_is_still_reported():
    body = " ".join(forecast_note.write(_verdict(has_range=True))["body"])
    assert "$1.42 to $8.91" in body
    assert "no bear or bull case" not in body


def test_a_course_priced_drug_implies_courses_not_patients():
    """Journavx treats acute pain and its label says use has not been studied beyond 14
    days. Calling the count it implies "patients" would be a quiet lie."""
    body = " ".join(forecast_note.write(
        _verdict(implied_patients=256344, price_basis="course"))["body"])
    assert "256,344 courses" in body
    assert "patients" not in body


def test_a_yearly_price_still_implies_patients():
    body = " ".join(forecast_note.write(
        _verdict(implied_patients=39201))["body"])
    assert "39,201 patients" in body


def test_the_long_run_growth_is_printed_finely_enough_to_move():
    """It is usually expected inflation off the ten-year breakeven, which moves in
    single basis points. At no decimals 2.34% and 2.49% both printed as 2%, so a
    reader watching it move saw it stand still."""
    assert "2.34%" in "%.2f%%" % (0.0234 * 100)
    assert forecast_note._growth_whose(
        {"long_run_basis": "10-year breakeven inflation (FRED T10YIE), 2026-09-21: "
                           "2.34%, the same rates the discount rate reads"}
    ) == "the market prices into the ten-year breakeven"


def test_a_market_rate_is_not_described_as_the_books_own_assumption():
    """The sentence used to call whatever this was 'the long-run growth the book
    assumes for its own products'. That is true only where no series was fetched."""
    market = forecast_note._growth_whose({"long_run_basis": "FRED T10YIE, 2026-09-21"})
    book = forecast_note._growth_whose(
        {"long_run_basis": "the book's revenue-weighted long-run growth"})
    assert "market" in market and "book" not in market
    assert book == "the book assumes for its own products"
    # No basis on file claims neither one.
    assert forecast_note._growth_whose({}) == "the book is held to"


def test_the_company_headline_reads_as_prose_not_the_bridge():
    """The summary used to print the bridge as a list ("growth capital $3.63 off, $9.97
    carried to the close, net debt $15.28, other claims $0.55 off"), which the waterfall
    beside it already draws, and a first rewrite still read it out a sentence per step.
    It now says where the value comes from in shares, gives figures for the price, the
    pipeline and the balance sheet, and leaves the small steps to the waterfall."""
    s = {"close": 166.15, "equity_per_share": 175.38, "forward_12m": 185.34,
         "upside": 0.1155,
         "marketed": {"n": 32, "per_share": 90.40},
         "pipeline": {"n": 22, "per_share": 12.49},
         "future": {"per_share": 81.96},
         "growth_investment": {"per_share": -3.63},
         "carry_per_share": 9.97, "net_cash_per_share": -15.28,
         "other_claims_per_share": -0.55}
    line = forecast_note._sotp_headline({"ticker": "AZN", "sotp": s, "coverage": {}})
    assert line == (
        "On the model, AZN's equity is worth $175.38 a share, 6% above the $166.15 share "
        "price, and $185.34 in twelve months, 12% above it. About half of that value "
        "comes from the 32 products already on the market and most of the rest from "
        "the research programme, the launches its research budget buys less the budget. "
        "The 22 candidates in development add $12.49 once each is weighted by "
        "its chance of approval, and net debt takes off $15.28 a share.")
    assert line.count("$") == 5 and "$-" not in line


def test_a_second_part_larger_than_what_is_left_is_given_in_dollars():
    """Bristol's products were 56% of its equity and its launches more than the other
    44%, because net debt comes off after; two shares read "56% ... and about half"."""
    s = {"close": 62.40, "equity_per_share": 97.23, "forward_12m": 101.92,
         "marketed": {"n": 17, "per_share": 54.45}, "future": {"per_share": 50.13},
         "pipeline": {"n": 11, "per_share": 2.80}, "net_cash_per_share": -15.53}
    line = forecast_note._sotp_headline({"ticker": "BMY", "sotp": s, "coverage": {}})
    assert ("The 17 products already on the market supply 56% of that value and the "
            "research programme another $50.13 a share, the launches its research budget "
            "buys less the budget.") in line


def test_a_step_that_is_not_small_is_named_with_its_figure():
    """Viking's investment in plant and working capital was $12.33 of a $20.63 value;
    netting it into "smaller items" called a large charge small."""
    s = {"close": 32.60, "equity_per_share": None, "enterprise_per_share": 19.10,
         "enterprise_today_per_share": 20.63, "cash_per_share": 4.45,
         "marketed": {"n": 0, "per_share": 0.0},
         "pipeline": {"n": 1, "per_share": 23.89}, "future": {"per_share": 7.53},
         "growth_investment": {"per_share": -12.33}, "carry_per_share": 1.53}
    line = forecast_note._sotp_headline({"ticker": "VKTX", "sotp": s, "coverage": {}})
    assert line.startswith("On the model, VKTX's enterprise value is $20.63 a share, 37% "
                           "below the $32.60 share price.")
    assert "investment in plant and working capital for growth takes off $12.33" in line
    assert "rolling the value forward" not in line          # $1.53 is small: left out
    assert line.endswith("That is before $4.45 a share of cash; no debt figure is on file.")


def test_with_nothing_modelled_the_balance_sheet_is_not_called_a_value():
    s = {"close": 13.50, "equity_per_share": -8.93, "net_cash_per_share": -8.93,
         "enterprise_today_per_share": 0.0,
         "marketed": {"n": 0, "per_share": 0.0}, "pipeline": {"n": 0, "per_share": 0.0},
         "lines": {"n": 0, "per_share": 0.0}}
    line = forecast_note._sotp_headline({"ticker": "BAYN", "sotp": s, "coverage": {}})
    assert line == ("Nothing is modelled for BAYN yet, so there is no value to set "
                    "against the $13.50 share price. The balance sheet holds $8.93 a "
                    "share of net debt.")


def test_coverage_that_rounds_to_the_whole_is_all_of_it_and_names_no_gap():
    """Glaxo covered 99.976%, printed "100.0%", and then named what it left out."""
    v = {"ticker": "GSK", "modelled": [{"counted": True}] * 35, "streams": [{}] * 4,
         "coverage": {"share": 0.99976, "fiscal_year": 2025, "basis": "reported total",
                      "reported_revenue": 1000.0, "modelled_revenue": 999.76,
                      "unmodelled": [{"name": "PENMENVY", "revenue": 0.24}]}}
    assert forecast_note._coverage_clause(v) == (
        " The model's 35 assets and four revenue lines cover all of FY2025 reported "
        "revenue.")
    v["coverage"]["share"] = 0.968
    assert "cover 96.8% of FY2025" in forecast_note._coverage_clause(v)


# --- the next gate sets the range where no scenario does --------------------------------
BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _gated(**gate):
    base = {"gate": "p3_to_nda", "label": "Phase 3 readout", "date": "2028-01",
            "due": False, "per_share_now": 8.52, "per_share_success": 13.97,
            "per_share_failure": 0.0, "held": None, "legs_basis": "derived"}
    base.update(gate)
    return _verdict(name="Eloralintide", has_range=False, gate_range=True, gate=base)


def _body(v):
    return " ".join(forecast_note.write(v)["body"])


def _house_style(text):
    assert "—" not in text and "–" not in text, text
    assert not any(word in text.lower() for word in BANNED), text


def test_with_no_scenarios_the_next_gate_sets_the_range():
    body = _body(_gated())
    assert ("No bear or bull case is on file, so the next gate sets the range: $13.97 a "
            "share if its Phase 3 readout, est. Jan 2028, passes, nil if it fails, against "
            "$8.52 now.") in body
    assert "one set of assumptions" not in body
    _house_style(body)


def test_the_held_clause_says_where_a_miss_leaves_it():
    body = _body(_gated(held={"open": 4, "pos": 0.5552, "ncts": []}))
    assert ("A miss leaves 4 other Phase 3s open, and the model holds it at 56% until "
            "they read out.") in body
    one = _body(_gated(held={"open": 1, "pos": 0.4388, "ncts": []}))
    assert "1 other Phase 3 open, and the model holds it at 44% until it reads out." in one
    stated = _body(_gated(held={"open": 2, "pos": 0.5452, "stated_governs": True}))
    assert "but the stated PoS governs until it is cleared." in stated
    _house_style(body + one + stated)


def test_an_fda_decision_and_an_overdue_readout_are_dated_as_they_are():
    fda = _body(_gated(gate="nda_to_approval", label="FDA decision", date="2026-10-26"))
    assert ("$13.97 a share if the FDA approves it (decision due 26 Oct 2026), nil if it "
            "does not, against $8.52 now.") in fda
    due = _body(_gated(date="2024-10-30", due=True))
    assert "if its Phase 3 readout, due since Oct 2024 with no readout on file, passes" in due
    undated = _body(_gated(date=None))
    assert "if its Phase 3 readout passes, nil if it fails" in undated
    _house_style(fda + due + undated)


def test_a_scenario_range_still_outranks_the_gate():
    v = _gated()
    v["has_range"] = True
    body = _body(v)
    assert "$1.42 to $8.91" in body and "next gate sets the range" not in body


def test_without_a_gate_the_old_sentence_stands():
    body = _body(_verdict(has_range=False, gate=None, gate_range=False))
    assert "There is no bear or bull case on file" in body
