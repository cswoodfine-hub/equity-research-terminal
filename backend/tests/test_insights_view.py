"""What the one-screen Key insights page is given (frontend/insights_view.py)."""

from __future__ import annotations

import datetime as dt
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))

import insights_view as IV  # noqa: E402
import share_range_view as SR  # noqa: E402

M = IV.MINUS
SOTP = {"equity_per_share": 922.75, "marketed": {"per_share": 801.49, "n": 13},
        "pipeline": {"per_share": 110.51, "n": 24}, "research": {"per_share": 95.55}}


def test_figures_print_with_a_true_minus_and_the_filers_currency():
    assert (IV.money(989.4), IV.money(12.456), IV.money(-26.5), IV.money(None)) == (
        "989", "12.46", f"{M}26.50", "")
    assert IV.money(-0.001) == "0.00"                         # no minus on nothing
    assert (IV.level(23_000), IV.level(548), IV.level(79_100, "DKK")) == (
        "$23.0bn", "$548mm", "DKK 79.1bn")


def test_what_the_price_pays_is_the_price_less_the_rest_of_the_sum():
    assert IV.price_asks(SOTP, 1349.81) == (
        "The price pays $633 for pipeline and research. We say $206.")
    # Priced under the marketed products and the balance sheet, the price pays for nothing.
    assert IV.price_asks(SOTP, 500.0).startswith("The price is $217 less than we give")
    # No drug in trials is valued: research alone, and at a loss it is said to cost.
    bare = {"equity_per_share": 134.5, "research": {"per_share": -0.5}}
    assert IV.price_asks(bare, 353.01) == (
        "The price pays $218 for research still to come. We say it costs more than it is worth.")
    assert IV.price_asks({}, 10.0) == "" and IV.price_asks(SOTP, None) == ""


def test_the_call_says_the_value_against_the_price():
    got = {"source": "model", "word": "Sell", "word_tone": "down", "value": "989.40",
           "move_tone": "down"}
    out = IV.call(got, {"forward_12m": 989.40, "upside_12m": -0.267}, SOTP, 1349.81)
    assert (out["word"], out["tone"], out["value"], out["ours"]) == ("Sell", "down", "989.40", True)
    assert "".join(out["line"].values()) == (
        "Our value in 12 months, 26.7% below the price of 1,349.81.")


def test_a_company_that_is_not_rated_shows_its_value_and_no_word():
    got = {"source": "model", "word": "·", "word_tone": "up", "value": f"{M}26.50"}
    out = IV.call(got, {"forward_12m": -26.5}, {}, 13.99)
    assert (out["word"], out["tone"]) == ("Not rated", "")
    assert "below nothing" in out["line"]["lead"] and out["line"]["move"] == ""


def test_with_no_value_of_ours_the_analysts_target_is_named_as_theirs():
    out = IV.call({"source": "street", "value": "9.00"}, {}, None, 2.70)
    assert not out["ours"] and out["word"] == "Not rated"
    assert "".join(out["line"].values()) == (
        "The analysts\u2019 target in 12 months, 233.3% above the price of 2.70.")
    none = IV.call({"sub": "Not modelled, and no consensus on file."}, {}, None, 0.024, "why")
    assert (none["word"], none["value"], none["why"]) == ("No value", "", "why")


def test_the_figures_lead_with_our_value_only_where_there_is_one():
    market = [("1,349.81", "close", "", ""), ("+1.5%", "24 hours", "up", ""),
              ("+25.3%", "1 year · +7 points vs XLV", "up", ""),
              ("1,593.55", "street target", "", "22 buy"),
              ("26.7×", "P/E NTM · median 15×", "", "2nd worst")]
    business = [("$1,205.9bn", "market cap", "", "shares × price"),
                ("$65.2bn", "FY2025 revenue · +44.7%", "", "as filed"),
                ("13", "products on sale", "", ""), ("3", "late-stage", "", "")]
    rated = {"ok": True, "forward_12m": 989.4, "value_today": 922.75, "forward_low": 882.0,
             "forward_high": 1124.0}
    out = IV.figures(rated, {"label": "Tier 2", "grade": "restricted"}, market, business)
    assert [(x["v"], x["k"]) for x in out] == [
        ("922.75", "Worth today"), ("882 to 1,124", "12-month range"), ("Tier 2", "Reliability"),
        ("1,593.55", "Analysts\u2019 target"), ("26.7×", "P/E"), ("+25.3%", "One year"),
        ("+1.5%", "24 hours"), ("$1,205.9bn", "Market cap"), ("$65.2bn", "FY2025 sales, +44.7%"),
        ("13", "Marketed"), ("3", "Late-stage")]
    assert "median 15×" in out[4]["tip"] and "+7 points vs XLV" in out[5]["tip"]
    none = IV.figures({"ok": False, "value_today": 0.1}, {}, market, business)
    assert "Worth today" not in [x["k"] for x in none]


def test_a_figure_not_on_file_is_left_out_and_a_foreign_year_keeps_a_short_name():
    out = IV.figures({}, {}, [("·", "street target", "", "")],
                     [("309.1bn", "FY2025 revenue DKK · +6.4%", "", "as filed, in DKK")])
    assert [(x["v"], x["k"]) for x in out] == [("309.1bn", "FY2025 DKK, +6.4%")]


BOARD = {"ok": True, "currency": "USD",
         "years": {"reported": [2024, 2025], "forecast": [2026, 2027]},
         "reported": {"revenue": {"2024": 100.0, "2025": 120.0}},
         "assets": [
             {"asset_id": 1, "name": "Alpha", "kind": "marketed", "peak_revenue": 90.0,
              "peak_year": 2027, "reported": {"2024": 60.0, "2025": 70.0},
              "years": [2026, 2027], "series": {"revenue": [80.0, 90.0]}},
             {"asset_id": 2, "name": "Beta", "kind": "marketed", "peak_revenue": 20.0,
              "peak_year": 2026, "reported": {}, "years": [2026, 2027],
              "series": {"revenue": [20.0, 10.0]}},
             {"asset_id": 3, "name": "Gamma", "kind": "pipeline", "peak_revenue": 500.0,
              "peak_year": 2034}],
         "weighted": {"groups": {"marketed": {"revenue": {"2026": 130.0, "2027": 140.0}},
                                 "pipeline": {"revenue": {"2027": 15.0}},
                                 "assumed": {"revenue": {}}, "lines": {"revenue": {}}}}}


def test_sales_are_the_full_year_or_the_quarters_held_and_say_which():
    year, out = IV.sales_and_peaks(BOARD, {"products": {
        "2": {"year": 2026, "quarters": ["Q1", "Q2"], "value": 9e6, "unit": "USD"}}})
    assert year == 2025
    assert out[1]["sales"] == ("$70mm", "Reported for 2025")
    assert out[2]["sales"][0] == "$9mm ytd" and out[2]["sales"][1].startswith("Q1 and Q2 2026.")
    assert out[3] == {"sales": None, "peak": ("$500mm", "Modelled for 2034, before its odds")}
    # Nothing on file is nothing said, never an estimate.
    assert IV.sales_and_peaks(BOARD, None)[1][2]["sales"] is None


def test_the_sales_bands_add_up_to_the_companys_own_total_in_every_year():
    out = IV.sales(BOARD)
    assert (out["years"], out["reportedTo"], out["sign"]) == ([2024, 2025, 2026, 2027], 2025, "$")
    totals = [round(sum(b["v"][j] for b in out["bands"]), 2) for j in range(4)]
    assert totals == [100.0, 120.0, 130.0, 155.0]
    assert next(b for b in out["bands"] if b["name"] == "Alpha")["v"] == [60, 70, 80, 90]
    assert IV.sales({"ok": False})["why"].startswith("This company is not modelled")


def _rows(**pipeline):
    return {"modelled": True, "marketed": {"rows": [
        {"asset_id": 1, "name": "Alpha", "value": 40.0, "text": "40.00", "meta": "Dec 2031"},
        {"asset_id": 2, "name": "Beta", "value": -4.0, "text": f"{M}4.00", "meta": "2029"}]},
        "pipeline": {"rows": [{"asset_id": 3, "name": "Gamma", "value": 5.0, "text": "5.00",
                               "meta": "Ph 3 · Dec 2026", "pos": 0.6, **pipeline}]}}


def test_each_asset_carries_its_value_sales_peak_and_odds():
    year, held = IV.sales_and_peaks(BOARD, None)
    verdict = {"modelled": [{"asset_id": 3, "pos_odds": {"short": "58% (56-60%)",
                                                         "display": "58% (56-60%)"}}]}
    out = IV.assets(_rows(), verdict, held, year)
    alpha, beta = out["marketed"]
    assert (alpha["bar"], alpha["when"], alpha["sales"][0]) == (100.0, "Dec 2031", "$70mm")
    assert beta["bar"] == 0 and beta["value"] == f"{M}4.00"
    gamma = out["pipeline"][0]
    assert gamma["odds"] == ("58%", "58% (56-60%)")     # the interval is in the tooltip
    assert gamma["when"] == "Dec 2026"


def test_a_next_readout_is_one_the_calendar_still_expects():
    """The registry goes on dating a study that has read out, so the date is the list's."""
    ahead = [{"name": "Gamma", "stage": "Ph 3", "when": "Jun 2027"},
             {"name": "Gamma", "stage": "Ph 2", "when": "Jan 2028"}]
    row = IV.assets(_rows(), {}, {}, 2025, ahead)["pipeline"][0]
    assert row["when"] == "Jun 2027" and "Dec 2026" not in row["card"]
    kept = IV.assets(_rows(), {}, {}, 2025, [{"name": "Gamma", "stage": "Ph 3",
                                              "when": "Dec 2026"}])["pipeline"][0]
    assert kept["when"] == "Dec 2026"


def test_a_priced_readout_gains_and_loses_what_its_odds_make_even():
    stakes = {"priced": [
        {"asset_name": "Gamma", "p_gate": 0.6, "per_share": 50.0, "expected_date": "2027-06-30",
         "gate_label": "Phase 3 readout", "trial": "NCT00000001",
         "p_gate_odds": {"short": "60% (55-65%)", "display": "60% (55-65%)"}},
        {"asset_name": "Old", "p_gate": 0.5, "per_share": 9.0, "expected_date": "2026-10-01"}]}
    listed = [{"asset": "Gamma", "date": "2027-06-30", "when": "Jun 2027", "short": "Ph 3",
               "tip": "registry NCT00000001", "pipeline": True, "indication": "obesity"},
              {"asset": "Delta", "date": "2027-01-29", "when": "29 Jan 2027", "short": "PDUFA",
               "tip": "", "pipeline": True}]
    out = IV.coming(stakes, listed, dt.date(2026, 12, 28))
    assert [r["name"] for r in out] == ["Delta", "Gamma"]     # soonest first, none past
    gamma = out[1]
    assert (gamma["up"], gamma["down"], gamma["odds"]) == (20.0, -30.0, "60%")
    assert 0.6 * gamma["up"] + 0.4 * gamma["down"] == pytest.approx(0)
    assert "up" not in out[0] and out[0]["stage"] == "FDA"


def test_a_readout_is_dated_in_the_companys_words_where_it_has_given_any():
    """The company guides to the first half of 2027 and the registry's own date is November:
    the row says the half, never its last day and never the registry's month."""
    stake = {"asset_name": "Gamma", "p_gate": 0.6, "per_share": 5.0, "trial": "NCT00000001",
             "expected_date": "2027-06-30", "date_confidence": "half", "guided_date": "2027-06-30",
             "guided_source_url": "https://example.com/q3.pdf"}
    listed = [{"asset": "Gamma", "date": "2027-11-01", "when": "Nov 2027", "short": "Ph 3",
               "tip": "registry NCT00000001", "estimated": True}]
    today = dt.date(2026, 12, 28)
    row, = IV.coming({"priced": [stake]}, listed, today)
    assert (row["when"], row["date"]) == ("H1 2027", "2027-06-30")
    assert "the company&#x27;s own timing" in row["card"] and "q3.pdf" in row["card"]
    for said, words in (("quarter", "Q2 2027"), ("year", "2027"), ("estimated", "Jun 2027"),
                        ("month", "Jun 2027"), ("confirmed", "30 Jun 2027")):
        got, = IV.coming({"priced": [dict(stake, date_confidence=said, guided_date=None)]}, [], today)
        assert got["when"] == words


def test_the_bridge_ends_where_its_steps_do_or_says_why_it_is_not_drawn():
    steps = [{"label": "marketed", "value": 40.0}, {"label": "pipeline", "value": 5.0},
             {"label": "research", "value": 3.0}, {"label": "G&A", "value": -8.0},
             {"label": "net debt", "value": -10.0}, {"label": "today", "kind": "end"},
             {"label": "a year on", "value": 2.0}, {"label": "12 months", "kind": "end"}]
    out = IV.bridge({"ok": True, "steps": steps},
                    {"marketed": {"per_share": 40.0}, "pipeline": {"per_share": 5.0}}, 33.0)
    assert [(b["label"], b["value"]) for b in out["bars"]] == [
        ("Marketed", 40.0), ("Pipeline", 5.0), ("Research", 3.0), ("Costs", -8.0),
        ("Debt", -10.0), ("Today", 30.0), ("1 year", 2.0), ("12 mths", 32.0)]
    assert out["end"] == "32.00" and out["steps"][-1]["value"] == "32.00"
    assert IV.bridge({"ok": False, "reason": "it does not add up"}, {}, 1)["why"] == (
        "it does not add up")


def test_the_bars_meet_though_each_is_a_fraction_of_a_cent_over():
    """Six parts rounded to the cent each came to 190.28 beside AstraZeneca's 190.29."""
    steps = [{"label": k, "value": 10.004} for k in ("marketed", "pipeline", "lines", "research")]
    got = IV.bridge({"ok": True, "steps": [*steps, {"label": "today", "kind": "end"}]},
                    {"marketed": {"per_share": 10.004}, "pipeline": {"per_share": 10.004}}, 33.0)
    *parts, end = [b["value"] for b in got["bars"]]
    assert sum(parts) == pytest.approx(end) and got["end"] == "40.02"


def test_the_lists_keep_what_is_on_file_and_drop_what_is_not():
    rows = [{"title": "Lilly (LLY): FDA approves it", "url": "javascript:alert(1)",
             "published_at": "2026-12-16T10:00:00"}]
    line, = IV.news(rows, "LLY")
    assert (line["when"], line["title"], line["url"], line["kind"]) == ("16 Dec 2026", "FDA approves it", "", "Approval")
    groups = [{"title": "Financials", "rows": [
        {"label": "Growth", "value": 0.4, "text": "40%", "place_text": "best of 18",
         "peers": [{"ticker": "PFE", "value": 0.1}]}, {"label": "Runway", "value": None}]}]
    assert [r["label"] for r in IV.peers(groups, "t")["rows"]] == ["Growth"]
    assert IV.china({"count": 0, "deals": [{}]}) == [] and IV.deals(None) == []
    shares = {"provenance": {"operating_shares": {"A": 0.64, "C": 0.15, "E": 0.001}}}
    assert [(s["k"], s["share"]) for s in IV.set_by(shares)] == [("A", 0.64), ("C", 0.15)]


def test_one_story_told_twice_is_one_line_led_by_the_companys_own_release():
    def row(source, title, day, url="https://x"):
        return {"source": source, "title": title, "published_at": day, "url": url}
    got = IV.news([
        row("press_ir", "Merck's LIPFENDRA (enlicitide) Met Primary and Key Secondary Endpoints in Phase 3 CORALreef", "2026-12-16"),
        row("pulse", "Merck (MRK): tulisokibart (TL1A) hits Phase 3 ATLAS-UC but underwhelms", "2026-12-15"),
        row("press_ir", "Merck's Tulisokibart Met Primary and Ranked Secondary Endpoints in Phase 3 ATLAS-UC Study", "2026-12-15"),
        row("press_ir", "Merck to Present at the J.P. Morgan Healthcare Conference", "2026-12-14"),
        row("edgar_8k", "8-K: Director or officer change", "2026-12-04"),
        row("pulse", "Merck (MRK) / Moderna (MRNA): FDA accepts the intismeran BLA with priority review", "2026-12-03"),
        row("press_ir", "Merck Receives Positive EU CHMP Opinion for LIPFENDRA", "2026-12-02")], "MRK")
    # two trials reported a day apart stay two stories; the pulse item joins its own
    assert [(r["kind"], r["from"], len(r["also"])) for r in got] == [
        ("Trial", "Release", 0), ("Trial", "Release", 1), ("Diary", "Release", 0), ("Filing", "Filing", 0),
        ("Regulatory", "Pulse", 0), ("Regulatory", "Release", 0)]      # an opinion is not an approval
    assert got[1]["also"][0]["title"].startswith("tulisokibart (TL1A)")
    assert [r["diary"] for r in got] == [False, False, True, True, False, False]
    assert got[4]["title"].startswith("FDA accepts the intismeran")


def test_a_disease_is_said_in_plain_words():
    assert IV.disease("non-small-cell lung carcinoma, breast neoplasms") == "NSCLC, breast cancer"
    assert IV.disease("small cell lung carcinoma") == "small-cell lung cancer"
    assert IV.disease("type 2 diabetes mellitus") == "type 2 diabetes"
    assert IV.disease("or kidney transplant) dialysis, anemia") == "anemia"      # a cut bracket is left out
    assert IV.disease(None) == ""


def _range(low, mid, high):
    return {"low": low, "mid": mid, "high": high, "n": 100, "companies": 50}


def _ranges():
    like = {"pass": [{"ticker": "AAA", "announced": "2026-05-14", "phase": 3, "net_move": .12,
                      "source_url": "https://example.com/a"}], "miss": []}
    return {"inputs": {"vol_21d": .8, "why": None}, "options": None,
            "by_phase": {"3": {"pass": _range(-.19, .02, .64), "miss": _range(-.71, -.31, .03),
                               "typical": .17, "like": like}},
            "record": {"tested": {"results": 414, "inside": .7995}}}


def test_a_readout_carries_how_far_the_share_is_likely_to_move():
    got = IV.share_moves(_ranges())
    three = got["phases"]["3"]
    assert (three["worksText"], three["failsText"]) == (f"{M}19% to +64%", f"{M}71% to +3.0%")
    assert got["quiet"] == pytest.approx(.6745 * .8 * (2 / 252) ** .5, abs=1e-5)
    assert "80% did" in got["past"] and got["why"] == ""
    assert [(q["name"], q["won"]) for q in got["like"]] == [("AAA", True)]
    listed = [{"date": "2027-03-01", "when": "Mar 2027", "asset": "Drug", "short": stage,
               "pipeline": True} for stage in ("Ph 3", "Ph 2/3", "Ph 2", "PDUFA")]
    for n, r in enumerate(listed):
        r["date"] = f"2027-03-0{n + 1}"
    rows = IV.coming({}, listed, dt.date(2026, 12, 28), got)
    assert [r["phase"] for r in rows] == ["3", "3", "2", ""]
    # A record for Phase 3 alone: the Phase 2 and the decision are not sized from it.
    assert [r["size"] and (r["size"]["step"], r["size"]["word"], r["size"]["by"]) for r in rows] == [
        (4, "Big", "shares"), (4, "Big", "shares"), None, None]


def test_an_events_size_is_the_larger_of_the_record_and_our_own_stake():
    assert [SR.event_size(v)["word"] for v in (.0149, .015, .04, .1, .25)] == [
        "Minor", "Small", "Medium", "Big", "Huge"]
    assert SR.event_size(None, None) is None and SR.event_size() is None
    assert SR.event_size(.17, .02) == {"step": 4, "word": "Big", "move": .17, "by": "shares"}
    # a flagship at a large company: the record is of ordinary results there, our stake is not
    assert SR.event_size(.015, .09) == {"step": 3, "word": "Medium", "move": .09, "by": "ours"}
    stake = {"p_gate": .6, "per_share": 20.0, "expected_date": "2027-03-01", "asset_name": "Drug",
             "gate_label": "FDA decision"}
    row, = IV.coming({"priced": [stake]}, [], dt.date(2026, 12, 28), IV.share_moves(_ranges()), 100.0)
    assert row["swing"] == [-.12, .08]                       # loses 12 at 40%, gains 8 at 60%
    assert (row["size"]["move"], row["size"]["by"]) == (.096, "ours")


def test_a_decision_the_book_prices_no_gate_for_is_sized_by_what_we_hold_on_the_drug():
    held = {"modelled": True, "pipeline": {"rows": [{"name": "Drug", "value": 30.0, "pos": .75}]}}
    listed = [{"date": f"2027-0{n}-01", "when": "2027", "asset": name, "short": stage, "pipeline": True}
              for n, (name, stage) in enumerate((("Drug", "PDUFA"), ("Drug", "Ph 1/2"), ("Drug", "Ph 2"),
                                                 ("Other", "PDUFA")), 1)]
    today = dt.date(2026, 12, 28)
    rows = IV.on_the_drug(IV.coming({}, listed, today, None, 100.0), held, 100.0)
    assert rows[0]["swing"] == [-.3, .1] and rows[0]["whole"]      # 30 to nil, or to 40 approved
    assert (rows[0]["size"]["word"], rows[0]["size"]["move"]) == ("Big", .15)
    assert [r["size"] for r in rows[1:]] == [None] * 3             # early studies settle a part of it
    assert rows[1]["holds"] == [30.0, .3] and "holds" not in rows[3]
    # a size already on file stands, and no price or an unmodelled company sizes nothing
    sized = IV.on_the_drug([{**listed[0], "name": "Drug", "stage": "FDA", "size": {"step": 1}}], held, 100.0)
    assert sized[0]["size"] == {"step": 1}
    for rows_, close in ((held, None), ({**held, "modelled": False}, 100.0), (None, 100.0)):
        assert IV.on_the_drug(IV.coming({}, listed, today), rows_, close)[0]["size"] is None


def test_no_share_range_says_why_and_is_never_guessed():
    small = {"by_phase": {}, "inputs": {"why": "a market cap of $32mm", "vol_21d": None}}
    got = IV.share_moves(small)
    assert got["phases"] == {} and got["why"] == "No share price range: a market cap of $32mm."
    assert IV.share_moves({}, "timed out")["why"] == "The share price ranges did not load: timed out."
    assert IV.share_moves({})["why"] == ""


def test_an_fda_date_listed_twice_is_one_decision():
    fda = {"name": "Drug", "date": "2027-02-28", "stage": "FDA"}
    one, = IV._one_decision([{**fda, "what": "", "up": 1.0}, {**fda, "what": "IgA nephropathy"}])
    assert (one["what"], one["up"]) == ("IgA nephropathy", 1.0)
    two = [{**fda, "what": "asthma", "up": 1.0}, {**fda, "what": "IgA nephropathy"}]
    assert len(IV._one_decision(two)) == 2                     # another use of it stands


def test_an_expiry_says_what_protects_the_product_without_its_name_again():
    row, = IV.expiries([{"asset": "Drug", "when": "2031", "tip": "Drug \u00b7 drug substance patent"}], "")
    assert row["why"] == "Drug substance patent"
    assert IV.expiries([{"asset": "Drug", "kind": "patent"}], "")[0]["why"] == "Patent"


def test_a_step_too_small_to_draw_still_counts_in_the_bridges_end():
    steps = [{"label": "marketed", "value": 40.0}, {"label": "lines", "value": 0.0049},
             {"label": "research", "value": -0.0031}, {"label": "net cash", "value": 10.0},
             {"label": "today", "kind": "end"}]
    got = IV.bridge({"ok": True, "steps": steps}, {"marketed": {"per_share": 40.0}}, 45.0)
    assert [b["label"] for b in got["bars"]] == ["Marketed", "Cash", "Today"]
    assert got["bars"][-1]["value"] == pytest.approx(50.0018)
    assert sum(b["value"] for b in got["bars"][:-1]) == pytest.approx(got["bars"][-1]["value"], abs=1e-4)


def test_the_morning_note_on_file_is_shown_only_on_the_value_it_was_written_on():
    got = {"lead": "One decision.", "rows": [["Next", "June."]], "by": "claude-opus-5-6", "date": "2026-12-31",
           "basis": {"value": 24.0}, "sources": {"lead": [
               {"source": "SEC filing", "url": "https://x.test/a", "day": "2026-12-22", "press": False}] * 2}}
    note = IV.morning(got, 24.3)
    assert note["by"] == "by Claude, 31 Dec" and note["rows"] == [["Next", "June."]]
    assert note["sources"] == [["Bottom line", [{"text": "SEC filing, 22 Dec", "url": "https://x.test/a"}]]]
    assert "Code checked each figure" in note["source"]
    assert IV.morning(got, 25.0) is None                      # the value has moved since
    assert IV.morning(got, None) is None and IV.morning({"lead": ""}, 24.0) is None
    assert IV.morning(dict(got, by="rules"), 24.0)["by"] == "31 Dec"
    unsafe = dict(got, sources={"Next": [{"source": "x", "url": "javascript:alert(1)", "day": None}]})
    assert IV.morning(unsafe, 24.0)["sources"] == [["Next", [{"text": "x", "url": ""}]]]
