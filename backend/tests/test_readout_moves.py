"""The likely share move on a readout: the register it is made from, the method against the
results it had not seen, what a company's range needs, and the record of each range."""

import datetime as dt
import math
import re
import sys
from pathlib import Path

import pytest

import db
import history
import readout_moves as RM
import readout_range_log as RL

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "frontend"))
import share_range_view as SR  # noqa: E402


# --- the register ---------------------------------------------------------------------------
def test_every_past_result_carries_its_source_and_a_possible_move():
    rows = RM.load()
    assert len(rows) == 748
    assert len({(r["ticker"], r["announced"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["source_url"].startswith("https://"), r
        assert r["outcome"] in RM.OUTCOMES and r["phase"] in (2, 3)
        assert -1 < r["share_move"] < 10 and -1.2 < r["net_move"] < 10
        assert r["market_cap_musd"] >= RM.SMALLEST_MUSD and r["vol_21d"] > 0
        assert r["benchmark"] == ("PPH" if r["large"] else "XBI")
        dt.date.fromisoformat(r["announced"])


# --- the method -----------------------------------------------------------------------------
def test_the_ranges_held_on_results_they_had_not_seen():
    """The figures the page prints are computed from the register, so this holds the claim
    and not a copy of it: near eight in ten inside, and a miss read closer than one fixed
    range for every company would read it."""
    groups = {(g["large"], g["outcome"]): g for g in RM.evaluate()["groups"]}
    small, large = groups[(False, None)], groups[(True, None)]
    assert small["results"] > 400 and large["results"] > 150
    assert .77 <= small["inside"] <= .85 and .70 <= large["inside"] <= .85
    assert large["width"] < .10 < small["width"]
    miss, hit = groups[(False, "miss")], groups[(False, "pass")]
    assert miss["miss_by"] < miss["miss_by_fixed"] * .9
    # On a pass there is no such gain, which is why the page says to read the range.
    assert abs(hit["miss_by"] - hit["miss_by_fixed"]) < .01


def test_a_later_result_cannot_reach_an_earlier_prediction():
    rows = RM.load()
    before = [r for r in rows if r["year"] < 2023]
    model = RM._model(before, range(RM.FIRST_CHECK_YEAR, 2023))
    one = next(r for r in rows if r["year"] == 2023 and not r["large"])
    said = RM._percentiles(model, "miss", one)
    spoilt = [{**r, "net_move": -.9} if r["year"] >= 2023 else r for r in rows]
    again = RM._model([r for r in spoilt if r["year"] < 2023], range(RM.FIRST_CHECK_YEAR, 2023))
    assert list(RM._percentiles(again, "miss", one)) == list(said)


COMPANY = {"market_cap_musd": 2_000.0, "vol_21d": .8, "drugs_in_trials": 2, "sales_to_cap": 0.0,
           "phase": 3}


def test_a_miss_reaches_down_a_pass_up_and_size_and_calm_narrow_both():
    got = RM.ranges(COMPANY)
    for o in RM.OUTCOMES:
        assert -1 < got[o]["low"] < got[o]["mid"] < got[o]["high"]
    assert got["miss"]["mid"] < -.2 < 0 <= got["pass"]["mid"]
    assert got["pass"]["high"] > got["miss"]["high"]
    calm = RM.ranges({**COMPANY, "vol_21d": .3})
    big = RM.ranges({**COMPANY, "market_cap_musd": 200_000.0, "vol_21d": .25})
    width = lambda g, o: g[o]["high"] - g[o]["low"]  # noqa: E731
    for o in RM.OUTCOMES:
        assert width(big, o) < width(calm, o) < width(got, o)
    assert big["typical"] < .03 < got["typical"]


def test_the_past_results_shown_are_the_company_s_kind_one_a_company():
    for outcome in RM.OUTCOMES:
        like = RM.nearest(COMPANY, outcome)
        assert len(like) == 6 and len({r["ticker"] for r in like}) == 6
        assert all(r["market_cap_musd"] < RM.LARGE_MUSD for r in like)


@pytest.mark.parametrize("text, phase", [
    ("Phase 3, Drug", 3), ("Phase 2", 2), ("Phase 2/3", 3), ("Phase 1/2", None),
    ("Phase 1", None), ("Phase 4", None), ("Drug topline", None), (None, None)])
def test_the_phase_is_read_and_never_guessed(text, phase):
    assert RM.phase_of(text) == phase


# --- a company in the book ------------------------------------------------------------------
def _book(tmp_path, closes=60, shares=100e6, price=20.0):
    path = str(tmp_path / "r.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'AAA', 'AAA Bio', 'USD')")
    day, out = dt.date(2026, 9, 1), []
    while len(out) < closes:
        if day.weekday() < 5:
            out.append(day.isoformat())
        day += dt.timedelta(days=1)
    for i, d in enumerate(out):
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                     " VALUES (1, ?, ?, '1d', 'test')", (d, price * math.exp(.04 * (i % 2))))
        for symbol in ("XBI", "PPH"):
            conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES (?, ?, 100)",
                         (symbol, d))
    trial = "INSERT INTO trials (nct_id, title, phase, primary_outcome) VALUES (?, ?, ?, ?)"
    conn.execute(trial, ("NCT00000001", "Drug in Asthma", "Phase 3", "FEV1"))
    conn.execute(trial, ("NCT00000002", "Long-term Extension of Drug", "Phase 3",
                         "Number of participants with adverse events"))
    cat = ("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date, date_confidence,"
           " title, description, status, is_curated)"
           " VALUES (?, 1, ?, '2027-03-01', 'estimated', ?, ?, 'pending', ?)")
    # A readout entered by hand has no phase in its title; its study is in the description.
    conn.execute(cat, (1, "data readout", "BREATHE topline", "BREATHE (NCT00000001)", 1))
    conn.execute(cat, (2, "data readout", "Phase 3, Extension", "NCT00000002", 0))
    conn.execute(cat, (3, "PDUFA", "Drug PDUFA", None, 1))
    conn.commit()
    return path, conn, out, shares


def test_a_company_gets_a_range_for_its_results_and_not_for_a_decision(tmp_path, monkeypatch):
    import forecast_view
    _path, conn, _days, shares = _book(tmp_path)
    monkeypatch.setattr(forecast_view, "_diluted_shares", lambda c, i: shares)
    got = RM.for_company(conn, "aaa")
    assert [e["catalyst_id"] for e in got["events"]] == [1]     # not the extension, not the PDUFA
    assert got["ahead"] == [3] and got["why"] is None and got["options"] is None
    assert got["inputs"]["market_cap_musd"] == pytest.approx(20 * math.exp(.04) * 100, rel=1e-3)
    assert set(got["by_phase"]) == {"3", "2"}
    assert RM.for_company(conn, "ZZZ") is None
    conn.close()


@pytest.mark.parametrize("closes, shares, why", [
    (10, 100e6, "closes on file"), (60, None, "no share count"), (60, 1e6, "under $100mm")])
def test_a_missing_input_is_a_reason_and_never_a_range(tmp_path, monkeypatch, closes, shares, why):
    import forecast_view
    _path, conn, _days, _s = _book(tmp_path, closes=closes)
    monkeypatch.setattr(forecast_view, "_diluted_shares", lambda c, i: shares)
    got = RM.for_company(conn, "AAA")
    conn.close()
    assert got["by_phase"] == {} and why in got["why"]


# --- the record and the score ---------------------------------------------------------------
def test_a_range_is_filed_once_and_again_when_it_moves_or_a_week_has_gone(tmp_path, monkeypatch):
    import forecast_view
    path, conn, _days, shares = _book(tmp_path)
    conn.close()
    monkeypatch.setattr(forecast_view, "_diluted_shares", lambda c, i: shares)
    day = dt.date(2026, 11, 24)
    first = RL.record(path, day)
    assert (first["companies"], first["ranges"], first["written"]) == (1, 1, 1)
    assert RL.record(path, day)["written"] == 0
    assert RL.record(path, day + dt.timedelta(days=1))["written"] == 0       # nothing moved
    assert RL.record(path, day + dt.timedelta(days=7))["written"] == 1       # a week old
    monkeypatch.setattr(forecast_view, "_diluted_shares", lambda c, i: shares * 5)
    assert RL.record(path, day + dt.timedelta(days=8))["written"] == 1       # the cap moved it
    assert "readout_range_calls" in history.HISTORY_TABLES
    assert "readout_range_calls" in history.SAME_ROW


def test_a_result_is_scored_on_the_range_from_before_it(tmp_path, monkeypatch):
    import forecast_view
    path, conn, days, shares = _book(tmp_path)
    monkeypatch.setattr(forecast_view, "_diluted_shares", lambda c, i: shares)
    event = days[40]
    # The share halves on the day and stays there, against a flat fund.
    conn.execute("UPDATE prices SET close = close * 0.5 WHERE as_of >= ?", (event,))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at, source)"
                 " VALUES (1, 'missed', ?, ?, 'manual')", (event, event))
    conn.execute("UPDATE catalysts SET status = 'missed' WHERE id = 1")
    row = ("INSERT INTO readout_range_calls (as_of, ticker, phase, method, close_date,"
           " market_cap_musd, vol_21d, pass_low, pass_mid, pass_high, miss_low, miss_mid,"
           " miss_high, typical) VALUES (?, 'AAA', 3, 'm', ?, 2000, 0.8, -0.2, 0, 0.6, ?, -0.4,"
           " 0.1, 0.2)")
    conn.execute(row, (days[38], days[38], -.8))
    conn.execute(row, (event, event, -.1))              # made on the day itself: never the one read
    conn.commit()
    conn.close()
    got = RL.score(path, since=days[0])
    [r] = got["rows"]
    assert r["outcome"] == "miss" and r["benchmark"] == "XBI"
    assert r["move"] == pytest.approx(-.5, abs=.03)
    assert r["range"]["as_of"] == days[38] and r["inside"] is True
    assert r["options"] is None and r["book"] is None
    assert got["summary"]["range"] == {"results": 1, "inside": 1}
    assert got["summary"]["options"]["median_said"] is None


# --- the page -------------------------------------------------------------------------------
def _visible(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).replace("&#x27;", "'")


def _payload(company=COMPANY, **over):
    got = {str(p): {**RM.ranges({**company, "phase": p}),
                    "like": {o: RM.nearest({**company, "phase": p}, o) for o in RM.OUTCOMES}}
           for p in (3, 2)}
    return {"by_phase": got, "ahead": [3], "why": None, "events": [{"catalyst_id": 7}],
            "inputs": {**company, "why": None}, "record": RM.record_line(company),
            "options": None, **over}


def test_the_panel_prints_both_ranges_and_how_they_have_done():
    rng = _payload()
    text = _visible(SR.panel_html(rng))
    r = rng["by_phase"]["3"]
    assert f"Phase 3 passes {SR.span_words(r['pass'])}" in text
    assert f"Phase 3 misses {SR.span_words(r['miss'])}" in text
    t = rng["record"]["tested"]
    assert f"{t['inside'] * 100:.0f}% of {t['results']} past results fell inside when tested" in text


def test_two_phases_with_one_range_are_one_pair_of_bars():
    big = {**COMPANY, "market_cap_musd": 200_000.0, "vol_21d": .25}
    text = _visible(SR.panel_html(_payload(big, ahead=[3, 2])))
    assert "Phase 2 or 3 passes" in text and text.count("passes") == 1
    small = _visible(SR.panel_html(_payload(ahead=[3, 2])))
    assert "Phase 3 passes" in small and "Phase 2 passes" in small


def test_no_range_says_why_and_draws_no_bar():
    out = SR.panel_html(_payload(by_phase={}, why="no share count on file, so no market cap"))
    assert "<svg" not in out and "No range: no share count on file" in _visible(out)
    assert SR.panel_html(None) == "" and SR.phase_line_html(None, 3) == ""


def test_a_card_s_line_is_for_a_readout_the_ranges_cover():
    rng = _payload()
    assert "if it misses" in _visible(SR.phase_line_html(rng, 3, 7))
    assert SR.phase_line_html(rng, 3, 8) == ""          # an extension passes or misses nothing
    assert "Phase 2 and 3 results only" in _visible(SR.phase_line_html(rng, None))


def test_the_options_sentence_says_what_the_one_price_covers():
    o = {"move": .3, "event_move": .22, "expiry": "2027-02-19", "as_of": "2026-12-27",
         "quoted_at": "2026-12-23T16:00:00", "title": "Drug PDUFA", "events": 3}
    said = SR.options_words({"options": o})
    assert "Options price 22% either way by 19 Feb 2027" in said and "covers everything due by then" in said
    assert "no more than the share's ordinary days" in SR.options_words(
        {"options": {**o, "event_move": 0.0}})
    assert SR.options_words({"options": {**o, "event_move": None}}) == ""
    assert "Drug PDUFA" in _visible(SR.dialog_html(_payload(options=o)))


@pytest.mark.parametrize("value, text", [(.612, "+61%"), (-.0264, "−2.6%"), (.0004, "0%"),
                                         (None, "no free data"), (1.485, "+148%")])
def test_a_move_is_printed_with_the_precision_it_has(value, text):
    assert SR.move(value) == text
