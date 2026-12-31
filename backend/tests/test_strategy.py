"""The Strategy page's read: themes by horizon, risk from stated facts, the procurement
lab's fit and the size arithmetic.

Pure functions over plain inputs, so the suite needs no built book. The route is pinned
against a stand-in for the builder, and the register row the lab rests on is read from
data/signals.csv itself.
"""

import datetime as dt
import math
import re

import pytest
from fastapi.testclient import TestClient

import strategy as S

TODAY = dt.date(2026, 11, 24)
BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")
ADVICE = ("buy", "sell", "target price", "recommend", "overweight", "underweight")


def gate(ticker="AAA", cid=1, date="2026-12-15", now=4.0, up=10.0, down=0.0, price=20.0,
         share=None, asset="Drug A", p=0.6, asset_id=None):
    return {"ticker": ticker, "catalyst_id": cid, "asset_id": asset_id or cid,
            "asset_name": asset, "gate": "p3_to_nda", "gate_label": "Phase 3 readout",
            "trial": "NCT0", "expected_date": date, "date_confidence": "month", "p_gate": p,
            "per_share_now": now, "per_share_success": up, "per_share_failure": down,
            "price": price, "as_of": "2026-11-23", "share": share}


def inputs(**over):
    base = {
        "today": TODAY,
        "companies": {"AAA": {"name": "Alpha", "engine": "biotech"},
                      "BBB": {"name": "Beta", "engine": "pharma"},
                      "CCC": {"name": "Gamma", "engine": "cellgene"}},
        "calls": {"AAA": {"as_of": "2026-11-23", "price": 20.0, "fair_value": 30.0,
                          "upside_12m": 0.5},
                  "BBB": {"as_of": "2026-11-23", "price": 100.0, "fair_value": 110.0,
                          "upside_12m": 0.1}},
        "gates": [], "catalysts": [], "results": [], "deals": [], "reported": [],
        "pending": [], "screen": {}, "market_cap": {}, "runway": {}, "vol": {},
        "record": None,
    }
    base.update(over)
    return base


# --- dates ----------------------------------------------------------------------------
def test_a_month_only_date_spans_its_whole_month():
    assert S.span_of("2026-12") == (dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    assert S.span_of("2027-02") == (dt.date(2027, 2, 1), dt.date(2027, 2, 28))
    assert S.span_of("2026-12-08") == (dt.date(2026, 12, 8), dt.date(2026, 12, 8))
    assert S.span_of("soon") is None and S.span_of(None) is None


def test_the_three_horizons_take_their_own_windows_and_a_month_counts_where_it_overlaps():
    assert S.ahead_in("2026-11-28", "day", TODAY)
    assert not S.ahead_in("2026-12-08", "day", TODAY)
    assert S.ahead_in("2026-12-08", "swing", TODAY)
    assert S.ahead_in("2027-06-01", "growth", TODAY)
    assert not S.ahead_in("2027-06-01", "swing", TODAY)
    # December overlaps both the day window (to 1 December) and the swing window.
    assert S.ahead_in("2026-12", "day", TODAY) and S.ahead_in("2026-12", "swing", TODAY)
    assert S.behind_in("2026-11-21 16:52:38", "day", TODAY)
    assert not S.behind_in("2026-11-10", "day", TODAY)
    assert S.behind_in("2026-11-10", "swing", TODAY)
    assert not S.behind_in("2026-11-30", "swing", TODAY)


# --- risk -----------------------------------------------------------------------------
def test_volatility_needs_twenty_returns_and_annualises_the_daily_spread():
    assert S.volatility([10.0] * 10) is None
    closes = [100 * (1.01 if i % 2 else 0.99) ** 1 for i in range(64)]
    vol = S.volatility(closes)
    returns = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    import statistics
    assert vol == pytest.approx(statistics.stdev(returns) * math.sqrt(252))


def test_a_gate_carrying_a_fifth_of_the_value_makes_the_name_high_risk_and_says_which():
    got = S.risk_of("AAA", inputs(gates=[gate(share=0.4, asset="Big drug")],
                                  vol={"AAA": 0.25},
                                  runway={"AAA": {"stage": "clinical", "runway_months": 40}}))
    assert got["level"] == "high"
    assert got["carried_by"] == "Big drug"
    assert any("Big drug carries 40%" in r for r in got["reasons"])


def test_short_cash_or_high_volatility_is_high_risk_on_its_own():
    short = S.risk_of("AAA", inputs(vol={"AAA": 0.2},
                                    runway={"AAA": {"stage": "clinical", "runway_months": 8}}))
    assert short["level"] == "high" and "8 months of cash" in short["reasons"][0]
    wild = S.risk_of("BBB", inputs(vol={"BBB": 0.7}, runway={"BBB": {"stage": "commercial"}}))
    assert wild["level"] == "high"


def test_low_risk_needs_calm_prices_and_cash_and_an_unknown_fact_never_counts_as_low():
    calm = S.risk_of("BBB", inputs(vol={"BBB": 0.2}, runway={"BBB": {"stage": "commercial"}}))
    assert calm["level"] == "low" and calm["cash_generating"]
    unknown = S.risk_of("BBB", inputs(vol={}, runway={"BBB": {"stage": "commercial"}}))
    assert unknown["level"] == "medium" and "volatility" in unknown["unknown"]
    no_cash_figure = S.risk_of("AAA", inputs(vol={"AAA": 0.2}, runway={}))
    assert no_cash_figure["level"] == "medium" and "runway" in no_cash_figure["unknown"]


# --- catalysts ------------------------------------------------------------------------
def test_gates_in_the_window_are_ranked_by_their_swing_against_the_price():
    small = gate("AAA", 1, "2026-12-10", now=4, up=6, down=2, price=20)    # swing 20%
    big = gate("BBB", 2, "2026-12-20", now=10, up=60, down=0, price=100)   # swing 60%
    late = gate("AAA", 3, "2027-09-01")
    got = S.catalyst_rows(inputs(gates=[small, big, late]), "swing", TODAY)
    assert [r["catalyst_id"] for r in got["rows"]] == [2, 1]
    first = got["rows"][0]
    assert first["if_passes"] == 50 and first["if_fails"] == -10
    assert first["swing_to_price"] == pytest.approx(0.6)


def test_a_dated_event_with_no_priced_gate_is_listed_apart_not_dropped():
    cat = {"id": 9, "ticker": "CCC", "catalyst_type": "PDUFA", "title": "PDUFA, Drug C",
           "expected_date": "2026-11-27", "date_confidence": "confirmed", "asset_id": 5,
           "asset_name": "Drug C"}
    got = S.catalyst_rows(inputs(catalysts=[cat]), "day", TODAY)
    assert got["rows"] == []
    assert [r["catalyst_id"] for r in got["unpriced"]] == [9]
    assert got["unpriced"][0]["asset"] == "Drug C" and got["unpriced"][0]["phase"] is None


def test_a_registry_title_gives_its_phase_and_a_combined_phase_reads_as_the_later():
    assert S.phase_of("Phase 3, Rinvoq") == 3
    assert S.phase_of("Phase 2/3, Imaavy") == 3
    assert S.phase_of("phase 1, a first study") == 1
    assert S.phase_of("relutrigine PDUFA") is None
    assert S.phase_of(None) is None


def test_a_gate_missing_a_leg_is_left_out_rather_than_drawn_half():
    got = S.catalyst_rows(inputs(gates=[gate(up=None)]), "swing", TODAY)
    assert got["rows"] == []


# --- growth ---------------------------------------------------------------------------
def test_growth_ranks_only_revenue_of_100m_or_more_and_counts_the_rest():
    screen = {"AAA": {"revenue": 50e6, "revenue_growth": 9.0},
              "BBB": {"revenue": 5e9, "revenue_growth": 0.08, "loe_share_5y": 0.3},
              "CCC": {"revenue": 300e6, "revenue_growth": 0.4}}
    got = S.growth_rows(inputs(screen=screen), "growth", TODAY)
    assert [r["ticker"] for r in got["rows"]] == ["CCC", "BBB"]
    assert got["under_min_revenue"] == 1
    assert got["rows"][1]["upside_12m"] == 0.1


def test_the_swing_growth_view_wants_10_percent_growth_and_a_dated_event_inside_12_weeks():
    screen = {"BBB": {"revenue": 5e9, "revenue_growth": 0.12},
              "CCC": {"revenue": 300e6, "revenue_growth": 0.4}}
    cats = [{"id": 1, "ticker": "BBB", "catalyst_type": "data readout", "title": "Phase 3",
             "expected_date": "2027-01-10", "date_confidence": "month", "asset_id": 1}]
    got = S.growth_rows(inputs(screen=screen, catalysts=cats), "swing", TODAY)
    assert [r["ticker"] for r in got["rows"]] == ["BBB"]
    assert got["rows"][0]["next_date"] == "2027-01-10"


def test_the_day_growth_view_is_the_results_the_book_read_this_week():
    results = [{"ticker": "AAA", "headline": "Alpha reports Q3", "url": "https://x",
                "detected_at": "2026-11-21 16:00:00"},
               {"ticker": "BBB", "headline": "Beta reports Q2", "url": None,
                "detected_at": "2026-08-01 10:00:00"}]
    got = S.growth_rows(inputs(results=results), "day", TODAY)
    assert [(r["ticker"], r["read_at"]) for r in got["rows"]] == [("AAA", "2026-11-21")]


# --- buyouts --------------------------------------------------------------------------
def test_a_report_keeps_its_publisher_and_is_never_merged_into_an_announced_deal():
    deals = [{"ticker": "BBB", "counterparty": "Target Bio", "event_date": "2026-11-20",
              "announced_value": "$2.2 billion", "area": "oncology", "quote": "Beta to buy",
              "source_url": "https://f"}]
    reported = [{"ticker": "BBB", "counterparty": "Target Bio", "event_date": "2026-11-20",
                 "reported_value": "$3 billion", "publisher": "Reuters",
                 "quote": "Beta said to weigh", "article_url": "https://r"}]
    got = S.buyout_rows(inputs(deals=deals, reported=reported), "day", TODAY)
    kinds = sorted(r["kind"] for r in got["rows"])
    assert kinds == ["announced", "reported"]
    assert next(r for r in got["rows"] if r["kind"] == "reported")["publisher"] == "Reuters"


def test_one_buyers_headlines_on_one_day_are_one_row_naming_every_party():
    deals = [{"ticker": "BBB", "counterparty": "Ollin Biosciences", "event_date": "2026-11-16",
              "quote": "Beta to Buy Ollin Biosciences"},
             {"ticker": "BBB", "counterparty": "Austin", "event_date": "2026-11-16",
              "quote": "Beta to Acquire Austin's Ollin"}]
    got = S.buyout_rows(inputs(deals=deals), "swing", TODAY)
    assert len(got["rows"]) == 1
    row = got["rows"][0]
    assert row["headlines"] == 2 and row["counterparty"] == "Ollin Biosciences / Austin"


# --- the procurement lab --------------------------------------------------------------
TARGET = {"ticker": "AAA", "name": "Alpha", "engine": "biotech", "market_cap": 2e9,
          "platforms": ["RNA"],
          "lead": {"name": "Drug A", "stage": "Phase 3", "area": "Oncology"}}
ACQUIRER = {"ticker": "BBB", "name": "Beta", "market_cap": 100e9, "loe_share_5y": 0.35,
            "areas": {"Oncology": 12}, "platforms": ["RNA", "ADC"],
            "bought_areas": {"Oncology": [{"counterparty": "X", "date": "2025-01-01"}]}}


def test_all_six_conditions_hold_for_a_late_stage_aligned_affordable_target():
    got = S.fit(TARGET, ACQUIRER)
    assert got["count"] == 6 and got["unknown"] == []


def test_a_condition_the_book_cannot_judge_is_unknown_and_not_counted():
    target = dict(TARGET, market_cap=None, lead={"name": "Drug A", "stage": None, "area": None})
    got = S.fit(target, dict(ACQUIRER, loe_share_5y=None))
    assert set(got["unknown"]) == {"area", "bought_there", "needs", "affordable", "late"}
    assert got["count"] == 1      # only the shared platform is known and holds


def test_each_company_has_its_own_closest_pairs_and_a_buyer_only_small_targets():
    def pair(target, buyer, cap, count):
        return {"target": target, "target_name": target, "acquirer": buyer, "acquirer_name": buyer,
                "market_cap": cap, "met": {}, "count": count, "lead": {"name": "Drug " + target}}
    pairs = [pair("BIG", "BUY", S.SME_CAP * 2, 6), pair("SME", "BUY", S.SME_CAP / 2, 5),
             pair("SME", "OTH", S.SME_CAP / 2, 4), pair("UNK", "BUY", None, 3)]
    best = S.best_by_company(pairs)
    assert [p["acquirer"] for p in best["SME"]] == ["BUY", "OTH"]
    assert [p["target"] for p in best["BUY"]] == ["SME"]
    assert best["BIG"][0]["lead"] == "Drug BIG" and best["UNK"][0]["market_cap"] is None
    assert len(S.best_by_company(pairs[1:2] * 40)["BUY"]) == S.BEST_SHOWN


def test_the_lab_keeps_targets_under_the_cap_and_orders_by_conditions_met():
    other = dict(TARGET, ticker="CCC", name="Gamma", market_cap=1e9,
                 lead={"name": "Drug C", "stage": "Phase 1", "area": "Neuroscience"},
                 platforms=[])
    big = dict(TARGET, ticker="DDD", name="Delta", market_cap=40e9)
    got = S.lab_rows([TARGET, other, big], [ACQUIRER])
    assert [p["target"] for p in got["pairs"]] == ["AAA", "CCC"]
    assert got["pairs"][0]["count"] > got["pairs"][1]["count"]
    assert got["matrix"]["targets"] == ["AAA", "CCC"]
    assert sorted(n for _, _, n in got["matrix"]["counts"]) == sorted(
        p["count"] for p in got["pairs"])
    named = S.lab_rows([TARGET, other, big], [ACQUIRER], target="ddd")
    assert [p["target"] for p in named["pairs"]] == ["DDD"]
    # Named, it is shown over the cap, and the cap's own condition says it is not met.
    assert named["pairs"][0]["met"]["affordable"] is False


def test_a_target_with_no_market_value_is_named_as_left_out():
    got = S.lab_rows([dict(TARGET, market_cap=None)], [ACQUIRER])
    assert got["pairs"] == [] and got["unvalued_targets"] == ["AAA"]


def test_the_takeover_rule_is_registered_before_it_is_shown():
    import signal_test
    row = next(s for s in signal_test.register() if s["name"] == S.FIT_RULE)
    assert row["status"] == "registered" and row["basis"] == "written_first"
    assert row["horizon_days"] == 252 and len(S.FIT) == 6
    assert "four or more of the six" in row["rule"]


# --- size and exit --------------------------------------------------------------------
def test_size_is_shares_at_the_recorded_price_times_each_leg_of_the_book():
    g = gate(now=4.0, up=10.0, down=0.0, price=20.0, date="2027-01")
    got = S.sized(g, 10000.0, dt.date(2027, 3, 1), today=TODAY)
    assert got["ok"] and got["shares"] == 500
    assert got["book_value_now"] == 2000 and got["if_passes"] == 3000
    assert got["if_fails"] == -2000
    assert got["gate_settles"] == "before"
    assert "not a forecast of the price" in got["reading"]


def test_an_exit_date_inside_a_month_only_gate_says_so():
    g = gate(date="2027-01")
    assert S.sized(g, 1000, dt.date(2027, 1, 15), today=TODAY)["gate_settles"] == "inside its window"
    assert S.sized(g, 1000, dt.date(2026, 12, 15), today=TODAY)["gate_settles"] == "after"
    assert S.sized(g, 1000, None, today=TODAY)["gate_settles"] is None


def test_size_refuses_without_a_gate_a_price_or_a_sum():
    assert not S.sized(None, 1000)["ok"]
    assert not S.sized(gate(price=None), 1000)["ok"]
    assert not S.sized(gate(), 0)["ok"]


# --- the whole read -------------------------------------------------------------------
@pytest.fixture
def stood_in(monkeypatch):
    book = inputs(
        gates=[gate("AAA", 1, "2026-12-15", share=0.5), gate("BBB", 2, "2026-12-20")],
        vol={"AAA": 0.7, "BBB": 0.2}, runway={"BBB": {"stage": "commercial"}},
        record={"calls": 10, "horizons": {"1m": {"model_ic": -0.1, "street_ic": 0.2}}})
    monkeypatch.setattr(S, "inputs_for", lambda db_path=None, today=None: book)
    monkeypatch.setattr(S, "_signals", lambda: {"line": "None of the 5 signals in the "
                                                        "register has passed its test.",
                                                "passed": [], "tried": 5})
    return book


def test_the_read_filters_by_risk_engine_and_company_and_keeps_the_totals(stood_in):
    every = S.build(today=TODAY, horizon="swing")
    assert every["themes"]["catalysts"]["rows_total"] == 2
    high = S.build(today=TODAY, horizon="swing", risk="high")
    assert [r["ticker"] for r in high["themes"]["catalysts"]["rows"]] == ["AAA"]
    pharma = S.build(today=TODAY, horizon="swing", engine="pharma")
    assert [r["ticker"] for r in pharma["themes"]["catalysts"]["rows"]] == ["BBB"]
    one = S.build(today=TODAY, horizon="swing", ticker="BBB")
    assert [r["ticker"] for r in one["themes"]["catalysts"]["rows"]] == ["BBB"]
    assert high["themes"]["catalysts"]["rows_total"] == 2


def test_the_read_carries_the_register_verdict_the_record_and_the_advice_line(stood_in):
    got = S.build(today=TODAY, horizon="day")
    assert "has passed its test" in got["signals"]["line"]
    assert got["record"]["horizons"]["1m"]["model_ic"] == -0.1
    assert "nothing on this page is an edge" in got["edge_line"]
    assert "not advice" in got["advice_line"]
    assert got["as_of"] == "2026-11-23"


def test_a_horizon_risk_or_engine_it_does_not_know_is_refused(stood_in):
    for kwargs in ({"horizon": "week"}, {"risk": "none"}, {"engine": "medtech"}):
        with pytest.raises(ValueError):
            S.build(today=TODAY, **kwargs)


def test_the_route_answers_and_turns_a_bad_horizon_into_a_400(stood_in, monkeypatch):
    # The route reads at the real date; the gates above are fixed ones, and from
    # 2026-12-12 BBB's fell inside a week and out of the swing window. Read at TODAY.
    real_build = S.build
    monkeypatch.setattr(S, "build", lambda **kw: real_build(today=TODAY, **kw))
    import main
    client = TestClient(main.app)
    ok = client.get("/strategy", params={"horizon": "swing", "ticker": "bbb"})
    assert ok.status_code == 200
    assert [r["ticker"] for r in ok.json()["themes"]["catalysts"]["rows"]] == ["BBB"]
    assert client.get("/strategy", params={"horizon": "week"}).status_code == 400


def test_the_size_route_reads_the_gate_from_the_same_inputs(stood_in):
    import main
    client = TestClient(main.app)
    got = client.get("/strategy/size", params={"catalyst_id": 2, "size": 2000}).json()
    assert got["ok"] and got["ticker"] == "BBB" and got["shares"] == 100
    missing = client.get("/strategy/size", params={"catalyst_id": 99}).json()
    assert not missing["ok"]


# --- the words ------------------------------------------------------------------------
def test_every_sentence_the_read_carries_keeps_the_house_style_and_advises_nothing():
    words = [S.EDGE_LINE, S.ADVICE_LINE, *S.RISK_WORDS.values(), *S.HORIZON_WORDS.values(),
             *(w for _, w in S.FIT)]
    for text in words:
        low = text.lower()
        assert "—" not in text
        assert not [b for b in BANNED if b in low], text
        assert not [a for a in ADVICE if re.search(rf"\b{a}\b", low)], text


def test_a_gate_is_dated_by_the_company_where_it_has_said_when():
    gates = [{"catalyst_id": 1, "expected_date": "2026-09-30", "date_confidence": "estimated"},
             {"catalyst_id": 2, "expected_date": "2027-01-21", "date_confidence": "estimated"}]
    catalysts = [{"id": 1, "expected_date": "2026-12-31", "date_confidence": "month",
                  "guided": 1},
                 {"id": 2, "expected_date": "2027-01-21", "date_confidence": "estimated",
                  "guided": 0}]
    got = S.company_dates(gates, catalysts)
    # The registry had the study overdue; the company says December.
    assert (got[0]["expected_date"], got[0]["date_confidence"], got[0]["guided"]) == \
        ("2026-12-31", "month", True)
    assert (got[1]["expected_date"], got[1]["guided"]) == ("2027-01-21", False)


def test_a_study_that_decides_nothing_is_tagged_quiet_and_why():
    settled = {(7, "NCT04639986"): {"kind": "already_read_out"}}
    got = S.quiet_reason({"asset_id": 7, "study": "NCT04639986"}, settled)
    assert "already published" in got
    assert "extension" in S.quiet_reason({"trial_title": "Extended Access of Momelotinib"}, {})
    assert S.quiet_reason({"trial_title": "A Phase 3 Study of Nex-z in ATTR-CM"}, {}) is None


def test_a_period_the_company_guided_to_this_month_is_this_weeks_too():
    today = dt.date(2026, 12, 6)
    q4 = {"expected_date": "2026-12-31", "date_confidence": "quarter", "guided": True}
    assert S.due_in(q4, "day", today) and S.due_in(q4, "swing", today)
    assert not S.due_in({**q4, "guided": False}, "day", today)
    assert not S.due_in({**q4, "expected_date": "2027-03-31"}, "day", today)
    assert S.days_left({"expected_date": "2027-01-21", "date_confidence": "confirmed"}, today) == 46
    assert S.days_left({"expected_date": "2027-01-21", "date_confidence": "estimated"}, today) is None


def test_a_date_carries_the_sentence_and_page_it_rests_on():
    assert S.date_source({"guided_note": "Q1 2027", "guided_source_url": "u"}) == ("Q1 2027", "u")
    assert S.date_source({"is_curated": 1, "date_confidence": "confirmed", "study": "PDUFA text",
                          "source_url": "v"}) == ("PDUFA text", "v")
    assert S.date_source({"study": "NCT05678673", "date_confidence": "estimated"}) == \
        (None, "https://clinicaltrials.gov/study/NCT05678673")


def test_a_second_reader_never_gets_a_half_filled_read(monkeypatch):
    """The page raised KeyError: 'record' when it was opened while another request was still
    filling the memo: the entry went in before its record did."""
    seen = []

    class Conn:
        def close(self):
            pass

    def record(_db):
        seen.append(dict(S._MEMO))              # what another request would find just now
        return {"scores": []}
    S._MEMO.clear()
    monkeypatch.setattr(S, "_stamp", lambda db: ("s",))
    monkeypatch.setattr(S.db, "get_connection", lambda db: Conn())
    monkeypatch.setattr(S, "load", lambda conn, today: {"today": today})
    monkeypatch.setattr(S, "_record", record)
    try:
        got = S.inputs_for(None, TODAY)
        assert seen == [{}] and got["record"] == {"scores": []}
        assert S.inputs_for(None, TODAY) is got and len(seen) == 1
    finally:
        S._MEMO.clear()
