"""Every figure in an answer is looked for in the reads it was made from (ask_answer.py)."""

import ask_answer as A

RUNWAY = {"runway": {"available": 1134400000.0, "runway_months": 24.113, "burn_annual": 564_600_000,
                     "cash_as_of": "2026-09-30",
                     "events": [{"asset_name": "zeleciment rostudirsen (DYNE-251)",
                                 "expected_date": "2027-01-21"},
                                {"asset_name": "DYNE-101", "expected_date": "2028-07-01"}]}}
GATES = {"priced": {"rows": [
    {"asset_name": "zeleciment rostudirsen (DYNE-251)", "p_book": 0.7031, "p_mkt": 0.0641,
     "p_book_display": "70%", "per_share": 5.78},
    {"asset_name": "DYNE-101", "p_book": 0.5307, "p_mkt": 0.3843, "p_gate_display": "53% (40-65%)",
     "per_share": 25.15, "rnpv_now": 2447.8}]}, "close": 17.97}


def one(text, *reads):
    got = A.figures(text, list(reads))
    assert len(got) == 1, got
    return got[0]


def test_a_figure_is_found_at_the_precision_it_is_written_to():
    assert one("It holds $1,134m in cash.", RUNWAY)["found"]
    assert one("It holds $1.13bn in cash.", RUNWAY)["found"]
    assert not one("It holds $1,135m in cash.", RUNWAY)["found"]
    assert not one("It holds $1.14bn in cash.", RUNWAY)["found"]
    assert one("That is 24.1 months.", RUNWAY)["label"] == "Months of cash"


def test_a_figure_kept_in_millions_is_found_as_billions():
    assert one("DYNE-101 is worth $2.4bn now.", GATES)["label"] == "DYNE-101, value now"


def test_a_percentage_is_matched_to_the_row_its_sentence_is_about():
    first = one("The price gives DYNE-251 odds of 6.4%.", GATES)
    assert (first["read"], first["label"]) == (0, "DYNE-251, odds in the price")
    assert one("The price gives DYNE-101 odds of 38%.", GATES)["label"] == "DYNE-101, odds in the price"
    assert one("Our range on DYNE-101 is 40-65%.", GATES)["label"] == "DYNE-101, odds it works"


def test_a_date_is_found_however_it_is_written():
    for said in ("21 Jan 2027", "January 21, 2027", "2027-01-21", "Jan 2027"):
        assert one(f"The FDA decides by {said}.", GATES, RUNWAY)["read"] == 1, said
    # A date no read holds is left as words: it may be the model's own reading of a period.
    assert A.figures("The FDA decides by 22 Jan 2027.", [RUNWAY]) == []


def test_a_figure_no_read_holds_is_marked_and_names_no_read():
    got = one("That is 32% of the price.", GATES, RUNWAY)
    assert got["found"] is False and got["read"] is None and got["label"] is None


def test_names_years_and_small_counts_are_not_figures():
    text = ("DYNE-101 and NCT05481879 are in Phase 3, Tier 2, a 12-month study at 5 sites in "
            "2028, PD-1 and IL-13 included.")
    assert A.figures(text, [RUNWAY]) == []


def test_a_minus_sign_and_a_plus_sign_are_part_of_the_figure():
    read = {"summary": [{"outcome": "negative", "windows": {"after_1d": {"median": -0.197}}}]}
    assert one("A failure took −19.7%.", read)["text"] == "−19.7%"
    assert one("A failure took -19.7% on the day.", read)["label"] == "Failure, day move, median"


def test_the_layout_keeps_every_word_and_puts_the_answer_first():
    text = ("Yes, on **$1,134m** of cash. It lasts 24.1 months.\n\nThe next date is 21 Jan 2027.\n"
            "- one thing\n- another\n\n| Drug | Odds |\n|---|---|\n| DYNE-251 | 70% |\n\n"
            "**Not in these reads:** its own guidance.")
    got = A.layout(text, [RUNWAY, GATES])
    said = lambda runs: "".join(r["s"] for r in runs)
    assert said(got["lead"]) == "Yes, on $1,134m of cash."
    assert [b["t"] for b in got["body"]] == ["p", "p", "li", "li", "row", "row"]
    assert said(got["body"][0]["r"]) == "It lasts 24.1 months."
    assert [said(c) for c in got["body"][5]["cells"]] == ["DYNE-251", "70%"]
    assert got["gap"] == "its own guidance."
    assert (got["matched"], got["stated"]) == (4, 4)
    marked = [r for r in got["lead"] if "f" in r]
    assert marked == [{"s": "$1,134m", "b": 1, "f": 0}]
    assert got["figures"][0]["label"] == "Cash and investments"


def test_a_full_stop_inside_a_figure_or_an_initial_does_not_end_the_answer():
    lead = lambda text: "".join(r["s"] for r in A.layout(text, [])["lead"])
    assert lead("It is 24.1 months. Then more.") == "It is 24.1 months."
    assert lead("The U.S. Food and Drug Administration decides. Soon.") == \
        "The U.S. Food and Drug Administration decides."


def test_an_empty_answer_and_a_read_that_is_not_a_table_do_not_break_it():
    assert A.layout("", [])["lead"] == []
    assert A.layout("It is $5m.", [None, "text", 7, [], {"a": None}])["figures"][0]["found"] is False
