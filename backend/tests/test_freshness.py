"""Freshness: a stale input or a dead source is named the day it happens, and a quiet
day stays quiet.

The replay at the end is the proof the finding asked for (accuracy swarm 2026-12-26,
FR-3): the run records of 7 November to 27 December 2026, through the rules as written.
"""

import datetime as dt
import json
from pathlib import Path

import pytest

import db
import freshness as F

FIX = Path(__file__).parent / "fixtures"
DAY = dt.date(2026, 12, 27)


def _run(run_id, day, **sources):
    """A run record with each source as (ran, skipped, rows, errors)."""
    return {"id": run_id, "started_at": f"{day} 06:01:00",
            "sources": [{"source": name, "ran": v[0], "skipped_ttl": v[1], "rows_fetched": v[2],
                         "errors": [v[4] if len(v) > 4 else "HTTP Error 404"] * v[3]}
                        for name, v in sources.items()]}


OK, FAILED, EMPTY, SKIPPED = (1, 0, 5, 0), (1, 0, 0, 1), (1, 0, 0, 0), (1, 1, 0, 0)
QUIET = (1, 0, 0, 1, f"{F.QUIET_MARK} returned 17 (2026-12-10)")
A = {"tier": "A", "quiet_runs": None, "after_business_day": False, "why": ""}
B = {**A, "tier": "B"}


# --- the registers -----------------------------------------------------------------

def test_every_source_a_fetcher_names_has_a_tier():
    import re
    named = set()
    for path in (Path(F.__file__).parent / "fetchers").glob("*.py"):
        text = path.read_text()
        named |= set(re.findall(r'^\s*source\s*=\s*"([a-z0-9_]+)"', text, re.M))
        named |= set(re.findall(r'^SOURCE\s*=\s*"([a-z0-9_]+)"', text, re.M))
    tiers = F.tiers()
    assert named and not sorted(named - set(tiers))
    assert {row["tier"] for row in tiers.values()} == {"A", "B"}
    assert tiers["prices"]["tier"] == "A" and tiers["consensus_nasdaq"]["tier"] == "B"


def test_a_mute_is_for_a_display_source_and_has_an_end_date():
    tiers = F.tiers()
    mutes = F.muted(DAY)
    assert mutes
    for source, mute in mutes.items():
        assert tiers[source]["tier"] == "B", source      # a value input is fixed, not muted
        assert mute["why"] and isinstance(mute["until"], dt.date)


def test_a_mute_holds_through_its_last_day_and_lapses_the_day_after(tmp_path):
    path = tmp_path / "muted.csv"
    path.write_text("# a note\nsource,why,until\nx,dead,2026-12-27\ny,no end date,\n")
    assert F.muted(dt.date(2026, 12, 27), path) == {
        "x": {"until": dt.date(2026, 12, 27), "why": "dead", "lapsed": False}}
    assert F.muted(dt.date(2026, 12, 28), path)["x"]["lapsed"] is True


def test_no_alert_is_switched_on_before_the_owner_says_so():
    switches = F.alerts()
    assert switches and not any(on for channels in switches.values() for on in channels.values())
    assert set(switches["source:*"]) == {"mac", "github"}
    assert F.alerting("source:fred", {"source:*": True}) is True
    assert F.alerting("source:fred", {"source:*": True, "source:fred": False}) is False
    assert F.alerting("travel", {"source:*": True}) is False


def test_each_channel_is_switched_on_by_itself(tmp_path):
    path = tmp_path / "alerts.csv"
    path.write_text("check,mac,github\nsource:*,yes,no\nfx,yes,yes\n")
    switches = F.alerts(path)
    assert F.alerting("source:fred", switches, "mac") is True
    assert F.alerting("source:fred", switches, "github") is False
    assert F.alerting("fx", switches, "github") is True


def test_only_a_value_input_or_a_lapsed_mute_counts():
    tiers = {"a": A, "b": B}
    live = {"m": {"until": DAY, "why": "", "lapsed": False}}
    lapsed = {"m": {"until": DAY, "why": "", "lapsed": True}}
    assert F.counts("a", DAY, tiers, {}) and not F.counts("b", DAY, tiers, {})
    assert not F.counts("m", DAY, tiers, live) and F.counts("m", DAY, tiers, lapsed)
    assert F.counts("never heard of it", DAY, tiers, {})


# --- one source, run by run --------------------------------------------------------

def test_what_one_source_did_on_one_run():
    entry = lambda v: _run(1, "2026-12-10", s=v)["sources"][0]          # noqa: E731
    assert F.outcome(entry(OK)) == "ok"
    assert F.outcome(entry(FAILED)) == "failed"
    assert F.outcome(entry(EMPTY)) == "empty"
    assert F.outcome(entry(SKIPPED)) == "skipped"
    # The note went_quiet writes rides in the errors, and it is a quiet run, not a failure.
    assert F.outcome(entry(QUIET)) == "empty"
    # One company of 76 erring is not the source failing.
    assert F.outcome({"ran": 76, "skipped_ttl": 0, "rows_fetched": 0, "errors": ["x"]}) == "empty"


def test_two_failed_runs_in_a_row_is_a_breach_and_one_is_not():
    one = [_run(1, "2026-12-18", fred=OK), _run(2, "2026-12-19", fred=FAILED)]
    assert F.source_checks(one, DAY, {"fred": A}, {}) == []
    two = one + [_run(3, "2026-12-20", fred=FAILED)]
    (check,) = F.source_checks(two, DAY, {"fred": A}, {})
    assert check["key"] == "source:fred" and check["state"] == "breach"
    assert "erred and fetched nothing on 2 runs in a row, since run 2 (2026-12-19)" in check["detail"]
    assert "HTTP Error 404" in check["detail"]


def test_a_run_that_did_not_ask_neither_extends_a_spell_nor_ends_it():
    runs = [_run(1, "2026-12-13", iv=FAILED), _run(2, "2026-12-14", iv=SKIPPED),
            _run(3, "2026-12-15", iv=FAILED)]
    found = F.spell(runs, "iv", A)
    assert found["runs"] == 2 and found["since_run"] == 1
    assert F.spell(runs + [_run(4, "2026-12-16", iv=OK)], "iv", A) is None


def test_an_empty_run_is_ordinary_unless_the_source_always_answers():
    runs = [_run(1, "2026-12-09", s=EMPTY), _run(2, "2026-12-10", s=EMPTY),
            _run(3, "2026-12-11", s=EMPTY)]
    assert F.source_checks(runs, DAY, {"s": A}, {}) == []
    always = {**A, "quiet_runs": 2}
    (check,) = F.source_checks(runs, DAY, {"s": always}, {})
    assert check["state"] == "breach" and "returned nothing on 3 runs in a row" in check["detail"]
    # An empty answer is an answer: it ends a spell of failures for a source that may be quiet.
    mixed = [_run(1, "2026-12-09", s=FAILED), _run(2, "2026-12-10", s=EMPTY),
             _run(3, "2026-12-11", s=FAILED)]
    assert F.spell(mixed, "s", A)["runs"] == 1


def test_a_feed_that_is_empty_every_weekend_is_not_flagged_for_it():
    rule = {**A, "quiet_runs": 2, "after_business_day": True}
    # Saturday's run has Friday's items; Sunday and Monday morning have none, every week.
    weekend = [_run(1, "2026-11-28", fda=OK), _run(2, "2026-11-29", fda=QUIET),
               _run(3, "2026-11-30", fda=QUIET)]
    assert F.source_checks(weekend, DAY, {"fda": rule}, {}) == []
    # Thursday and Friday empty is the feed refused: the FDA read of 10 and 11 December.
    week = [_run(1, "2026-12-09", fda=OK), _run(2, "2026-12-10", fda=QUIET),
            _run(3, "2026-12-11", fda=QUIET)]
    (check,) = F.source_checks(week, DAY, {"fda": rule}, {})
    assert check["state"] == "breach" and check["since_run"] == 2


def test_a_display_source_is_listed_and_a_muted_one_is_quiet():
    runs = [_run(1, "2026-12-18", nasdaq=FAILED, f13=FAILED),
            _run(2, "2026-12-19", nasdaq=FAILED, f13=FAILED)]
    mutes = {"nasdaq": {"until": dt.date(2027, 1, 31), "why": "times out", "lapsed": False}}
    checks = {c["key"]: c for c in F.source_checks(runs, DAY, {"nasdaq": B, "f13": B}, mutes)}
    assert checks["source:f13"]["state"] == "warn"
    assert checks["source:nasdaq"]["state"] == "muted"
    assert "muted until 2027-01-31: times out" in checks["source:nasdaq"]["detail"]


def test_a_muted_source_that_answers_again_asks_for_its_mute_to_go():
    runs = [_run(1, "2026-12-18", nasdaq=FAILED), _run(2, "2026-12-19", nasdaq=OK)]
    mutes = {"nasdaq": {"until": dt.date(2027, 1, 31), "why": "times out", "lapsed": False}}
    (check,) = F.source_checks(runs, DAY, {"nasdaq": B}, mutes)
    assert check["state"] == "warn" and "take the mute out" in check["detail"]


def test_a_lapsed_mute_on_a_source_that_still_says_nothing_is_a_fault_of_its_own():
    runs = [_run(1, "2026-12-18", nasdaq=FAILED)]
    mutes = {"nasdaq": {"until": dt.date(2026, 12, 20), "why": "times out", "lapsed": True}}
    (check,) = F.source_checks(runs, DAY, {"nasdaq": B}, mutes)
    assert check["key"] == "mute:nasdaq" and check["state"] == "breach" and check["tier"] == "A"
    assert "its mute lapsed on 2026-12-20" in check["detail"]


def test_a_source_in_no_register_counts_as_a_value_input():
    runs = [_run(1, "2026-12-18", new=FAILED), _run(2, "2026-12-19", new=FAILED)]
    (check,) = F.source_checks(runs, DAY, {}, {})
    assert check["state"] == "breach" and check["tier"] == "A"


# --- ages --------------------------------------------------------------------------

def test_business_days_are_weekdays():
    thu, sun, tue = dt.date(2026, 12, 24), dt.date(2026, 12, 27), dt.date(2026, 12, 29)
    assert F.business_days(thu, sun) == 1          # Friday
    assert F.business_days(thu, tue) == 3          # Friday, Monday, Tuesday
    assert F.business_days(thu, thu) == 0 and F.business_days(sun, thu) == 0
    assert F.business_days(dt.date(2026, 12, 1), dt.date(2026, 12, 31)) == 22


def _book(tmp_path, close="2026-12-24", fx="2026-12-24", dgs="2026-12-22",
          monthly="2026-11-01", iv="2026-12-20 06:02:38"):
    path = str(tmp_path / "fresh.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'NVO', 'Novo')")
    for company in (1, 2):
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval)"
                     " VALUES (?, ?, 100, '1d')", (company, close))
    conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of) VALUES ('DKK', 'USD', 0.14, ?)",
                 (fx,))
    conn.execute("INSERT INTO market_rates (series, as_of, value) VALUES ('DGS10', ?, 4.1)", (dgs,))
    conn.execute("INSERT INTO market_rates (series, as_of, value)"
                 " VALUES ('IRLTLT01DKM156N', ?, 2.4)", (monthly,))
    for source, entity, at in (("paragraph_iv", "fda", iv),
                               ("exclusivities", "orange_book", "2026-12-20 10:08:05")):
        conn.execute("INSERT INTO snapshots (source, entity_type, entity_key, payload,"
                     " captured_at) VALUES (?, 'source', ?, ?, ?)",
                     (source, entity, json.dumps({"fetch_kind": "live"}), at))
    conn.commit()
    return conn


def test_a_book_whose_inputs_are_inside_their_ages_says_so(tmp_path):
    conn = _book(tmp_path)
    checks = {c["key"]: c for c in F.book_checks(conn, DAY)}
    conn.close()
    assert set(checks) == {"prices", "fx", "rates:DGS10", "rates:IRLTLT01DKM156N",
                           "list:paragraph_iv", "list:exclusivities"}
    assert {c["state"] for c in checks.values()} == {"ok"}
    assert checks["rates:DGS10"]["age"] == 3 and checks["rates:IRLTLT01DKM156N"]["unit"] == "days"


def test_a_ten_day_old_rate_is_past_its_limit_and_the_line_names_its_age(tmp_path):
    conn = _book(tmp_path, dgs="2026-12-11", iv="2026-12-06 06:02:38")
    checks = {c["key"]: c for c in F.book_checks(conn, DAY)}
    conn.close()
    assert checks["rates:DGS10"]["state"] == "breach"
    assert "DGS10 is of 2026-12-11, 10 business days old (limit 5)" in checks["rates:DGS10"]["detail"]
    # The Paragraph IV list as it stood on 27 December: last read on the 6th.
    assert checks["list:paragraph_iv"]["state"] == "breach" and checks["list:paragraph_iv"]["age"] == 21


def test_a_company_with_no_close_for_the_newest_day_is_named(tmp_path):
    conn = _book(tmp_path)
    conn.execute("UPDATE prices SET as_of = '2026-12-23' WHERE company_id = 2")
    conn.commit()
    (prices,) = [c for c in F.book_checks(conn, DAY) if c["key"] == "prices"]
    conn.close()
    assert prices["state"] == "breach" and prices["behind"] == ["NVO"]
    assert "1 of 2 companies have no close for that day: NVO" in prices["detail"]


def test_the_macs_decisions_have_twelve_hours_to_travel():
    now = dt.datetime(2026, 12, 19, 10, 1, tzinfo=dt.timezone.utc)
    assert F.travel_check(None, now) is None            # the run did not look: no check
    assert F.travel_check("2026-12-19T00:01:00Z", now)["state"] == "ok"
    late = F.travel_check("2026-12-18T13:13:12+00:00", now)
    assert late["state"] == "breach" and late["age"] == 20.8
    assert "last travelled 21 hours ago (limit 12)" in late["detail"]
    # git writes the committer's own offset: 14:13 in a +01:00 summer is 13:13 UTC.
    assert F.travel_check("2026-12-18T14:13:12+01:00", now)["age"] == 20.8


# --- the document ------------------------------------------------------------------

def test_the_line_leads_with_the_inputs_past_their_limit():
    runs = [_run(1, "2026-12-19", fred=FAILED, nasdaq=FAILED, f13=FAILED),
            _run(2, "2026-12-20", fred=FAILED, nasdaq=FAILED, f13=FAILED)]
    mutes = {"nasdaq": {"until": dt.date(2027, 1, 31), "why": "times out", "lapsed": False}}
    now = dt.datetime(2026, 12, 20, 12, tzinfo=dt.timezone.utc)
    doc = F.document(runs, now=now, tiers_={"fred": A, "nasdaq": B, "f13": B}, muted_=mutes,
                     switches={"source:*": False})
    assert doc["line"] == ("freshness: 1 input past its limit: fred; display only: f13;"
                           " muted: nasdaq")
    assert doc["breaches"] == ["source:fred"] and doc["alerting"] == []
    assert any("[alert not switched on]" in line for line in F.report(doc))
    on = F.document(runs, now=now, tiers_={"fred": A, "nasdaq": B, "f13": B}, muted_=mutes,
                    switches={"source:*": True})
    assert on["alerting"] == ["source:fred"] and on["alerting_mac"] == ["source:fred"]
    mac_only = F.document(runs, now=now, tiers_={"fred": A, "nasdaq": B, "f13": B},
                          muted_=mutes, switches={"source:*": {"mac": True, "github": False}})
    assert mac_only["alerting"] == [] and mac_only["alerting_mac"] == ["source:fred"]
    assert any("[alert on: mac]" in line for line in F.report(mac_only))
    quiet = F.document([_run(1, "2026-12-19", fred=OK)], now=now, tiers_={"fred": A},
                       muted_={}, switches={})
    assert quiet["line"] == "freshness: every value input is inside its limit"


def test_the_command_turns_red_only_for_an_alert_that_is_switched_on(tmp_path, monkeypatch,
                                                                     capsys):
    conn = _book(tmp_path, dgs="2026-12-11")
    conn.close()
    path = str(tmp_path / "fresh.db")
    monkeypatch.setattr(F, "alerts", lambda path=None: {"rates:*": False})
    assert F.main(["check", path]) == 0
    out = capsys.readouterr().out
    assert " UTC  freshness: " in out and "rates:DGS10" in out
    assert F.main(["check", path, "--strict"]) == 1
    # The Mac's channel alone does not turn the GitHub step red.
    monkeypatch.setattr(F, "alerts", lambda path=None: {"rates:*": {"mac": True, "github": False}})
    assert F.main(["check", path]) == 0
    monkeypatch.setattr(F, "alerts", lambda path=None: {"rates:*": True})
    assert F.main(["check", path]) == 1


# --- the proof: December 2026, replayed --------------------------------------------

def _replay(first, last):
    """As of each run, the breaches the rules would have named, seeing only that run and
    the ones before it. The mutes are taken as in force throughout."""
    raw = json.loads((FIX / "refresh_runs_126_180_sources.json").read_text())
    pushes = sorted(F._instant(line) for line in
                    (FIX / "mac_edits_pushes_to_2026-12-27.txt").read_text().split())
    runs = [{"id": r["id"], "started_at": r["started_at"],
             "sources": {n: {"source": n, "ran": v[0], "skipped_ttl": v[1], "rows_fetched": v[2],
                             "errors": [v[4] or "error"] * v[3]} for n, v in r["sources"].items()}}
            for r in raw]
    tiers, mutes = F.tiers(), F.muted(DAY)
    opened, by_run = {}, {}
    for i, run in enumerate(runs):
        if not first <= run["id"] <= last:
            continue
        started = F._when(run["started_at"])
        mac_at = max((p for p in pushes if p <= started), default=None)
        doc = F.document(runs[:i + 1], now=started, mac_at=mac_at, tiers_=tiers, muted_=mutes,
                         switches={})
        by_run[run["id"]] = set(doc["breaches"])
        for key in doc["breaches"]:
            opened.setdefault(key, run["started_at"][:10])
    return opened, by_run


def test_december_replayed_names_each_stall_on_the_day_it_became_one():
    opened, by_run = _replay(160, 180)
    assert opened["source:regulatory_news"] == "2026-12-11"     # FDA's feeds, second empty run
    assert opened["source:paragraph_iv"] == "2026-12-14"        # 404 from the 13th
    assert opened["source:fred"] == "2026-12-20"                # refused on the 19th and 20th
    assert opened["source:exclusivities"] == "2026-12-15"       # the Orange Book, 404
    # Travel: the Mac was off from the 18th and its pushes failed from the 21st to the 24th.
    assert opened["travel"] == "2026-12-17"
    assert all("travel" in by_run[run] for run in (172, 173, 174, 175, 176, 177))
    assert "travel" not in by_run[178]
    # FRED healed on the 22nd, and the check let go of it.
    assert "source:fred" not in by_run[175]
    # Nothing else was named, and no muted source ever was.
    assert set(opened) == {"source:regulatory_news", "source:paragraph_iv", "source:fred",
                           "source:exclusivities", "travel"}
    assert by_run[160] == by_run[161] == by_run[162] == by_run[163] == set()


def test_the_five_weeks_before_it_replayed_name_nothing():
    opened, by_run = _replay(126, 162)
    assert opened == {} and len(by_run) == 37


def test_a_balance_sheet_a_filed_report_has_overtaken_is_a_breach():
    """FR-2, through S2's register_renewal.health: the 26 Dec book valued AZN, NVO and six
    more on balance sheets nine months old."""
    assert F.sheet_checks(None) == [] and F.sheet_checks({"lapsed": []}) == []
    (ok,) = F.sheet_checks({"stale_sheets": []})
    assert ok["state"] == "ok"
    (check,) = F.sheet_checks({"stale_sheets": ["NVO", "AZN"]})
    assert check["key"] == "balance_sheet" and check["state"] == "breach" and check["count"] == 2
    assert check["detail"].startswith("2 companies are valued on a balance sheet a filed report"
                                      " has overtaken: AZN, NVO")
    doc = F.document([], now=dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc), tiers_={},
                     muted_={}, switches={}, extra=[check])
    assert doc["breaches"] == ["balance_sheet"]


def test_debt_older_than_the_cash_it_is_netted_against_is_its_own_check():
    checks = {c["key"]: c for c in F.sheet_checks({"stale_sheets": [], "stale_debt": ["NVS"]})}
    assert checks["balance_sheet"]["state"] == "ok"
    assert checks["debt"]["state"] == "breach" and checks["debt"]["detail"].startswith(
        "1 company nets debt from a report more than 100 days older than the cash: NVS")
    assert "debt" not in {c["key"] for c in F.sheet_checks({"stale_sheets": []})}


def test_a_company_with_no_product_at_its_filed_quarter_is_a_breach():
    """FR-1, through S3's asset_revenue.quarters_behind: on 26 Dec twenty companies had no
    product at Q3 2026 though each one's Q3 release was in the book."""
    assert F.quarter_checks(None) == []
    (ok,) = F.quarter_checks([])
    assert ok["state"] == "ok"
    rows = [{"ticker": "JNJ", "company_behind": True}, {"ticker": "ABBV", "company_behind": True},
            {"ticker": "LLY", "company_behind": False}]
    (check,) = F.quarter_checks(rows)
    assert check["key"] == "product_quarters" and check["state"] == "breach"
    assert check["detail"] == ("2 companies have no product at the quarter their filed results"
                               " cover: ABBV, JNJ; 1 more have some products behind it")
