"""The Strategy lab's state: tries, the register write, drafts, what is firing (lab.py)."""

import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

import lab
import lab_blocks as L
import signal_test as S

HEADER = "name,rule,side,horizon_days,basis,written,status,note,spec\n"


def _days(n, start=dt.date(2023, 1, 2)):
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day.isoformat())
        day += dt.timedelta(days=1)
    return out


DAYS = _days(700)


def _series(level=20.0):
    closes = [level] * len(DAYS)
    return {"days": list(DAYS), "close": closes, "high": [c * 1.005 for c in closes],
            "low": [c * 0.995 for c in closes], "volume": [1e6] * len(closes)}


@pytest.fixture
def held(monkeypatch, tmp_path):
    prices = {cid: _series() for cid in range(1, 16)}
    book = {"prices": prices, "bench": (list(DAYS), [100.0] * len(DAYS)),
            "engines": {}, "shares": {},
            "tickers": {cid: (f"T{cid}", f"Company {cid}") for cid in prices}}
    events = [{"company_id": 1 + i % 15, "day": DAYS[20 + i * 9]} for i in range(60)]
    monkeypatch.setattr(lab, "inputs", lambda db_path=None: book)
    monkeypatch.setattr(lab, "_events", lambda db_path, spec, h: {
        "spec": L.normalise(spec), "events": list(events), "found": len(events),
        "left_out": {}, "notes": ["a note"]})
    register = tmp_path / "signals.csv"
    register.write_text(HEADER)
    monkeypatch.setenv("ER_TOOL_SIGNALS", str(register))
    monkeypatch.setenv("ER_TOOL_LAB_TRIES", str(tmp_path / "tries.ndjson"))
    monkeypatch.setenv("ER_TOOL_LAB_DRAFTS", str(tmp_path / "drafts.json"))
    return {"book": book, "events": events, "register": register,
            "tries": tmp_path / "tries.ndjson", "drafts": tmp_path / "drafts.json"}


RULE = {"block": "filing_item", "params": {"item": "2.02"}, "side": "underperform",
        "horizon": 21}


# --- tries ----------------------------------------------------------------------------------
def test_every_test_is_appended_and_none_is_ever_rewritten(held):
    first = lab.run_test(RULE)
    before = held["tries"].read_text()
    second = lab.run_test(RULE)
    after = held["tries"].read_text()
    assert after.startswith(before) and len(after.splitlines()) == 2
    assert first["tries"] == {"this_rule": 1, "lab": 1, "rules": 1}
    assert second["tries"] == {"this_rule": 2, "lab": 2, "rules": 1}
    third = lab.run_test(dict(RULE, horizon=63))
    assert third["tries"] == {"this_rule": 1, "lab": 3, "rules": 2}
    line = json.loads(after.splitlines()[0])
    assert line["hash"] == L.spec_hash(RULE) and line["spec"] == L.normalise(RULE)


def test_a_rule_tested_before_it_is_written_down_is_searched(held):
    got = lab.run_test(RULE)
    assert got["basis"] == "searched" and got["t_needed"] == S.T_SEARCHED
    assert got["registered"] is None and "searched" in got["warning"]
    row = lab.register_rule(RULE, today=dt.date(2026, 11, 24))
    assert row["basis"] == "searched" and row["tests_before"] == 1
    assert "after 1 test of this exact rule" in row["note"]
    again = lab.run_test(RULE)
    assert again["registered"] == row["name"] and again["basis"] == "searched"
    assert again["warning"] is None


def test_a_rule_written_down_first_is_written_first_and_cannot_be_written_twice(held):
    row = lab.register_rule(RULE, today=dt.date(2026, 11, 24))
    assert row["basis"] == "written_first" and row["written"] == "2026-11-24"
    on_file = S.register(held["register"])
    assert on_file[-1]["name"] == row["name"] and on_file[-1]["spec"] == L.normalise(RULE)
    assert on_file[-1]["rule"] == L.words(RULE)
    got = lab.run_test(RULE)
    assert got["basis"] == "written_first" and got["t_needed"] == S.T_WRITTEN_FIRST
    with pytest.raises(ValueError, match="already on the register"):
        lab.register_rule(dict(RULE, params={"item": "2.02"}))


def test_a_test_carries_the_figure_the_floors_and_the_other_horizons(held):
    got = lab.run_test(RULE)
    assert got["path"] and got["path"][-1]["day"] == 21
    assert {"median", "placebo", "q25", "q75", "n"} <= set(got["path"][0])
    assert [f["floor"] for f in got["by_liquidity_floor"]] == list(S.FLOORS)
    assert "1 month" not in got["other_horizons"] and "1 week" in got["other_horizons"]
    assert got["result"]["measured"] == 60 and got["words"] == L.words(RULE)


def test_a_forward_only_block_is_shown_not_measured(held):
    got = lab.run_test({"block": "gate_ahead", "horizon": 21})
    assert got["result"]["verdict"].startswith("forward only")
    assert got["path"] == [] and got["tries"]["this_rule"] == 1


# --- what is firing -------------------------------------------------------------------------
def test_firing_lists_live_rules_inside_the_window_newest_first(held):
    held["register"].write_text(
        HEADER
        + 'live,r,underperform,21,written_first,2026-01-01,registered,n,"'
        + json.dumps(L.normalise(RULE)).replace('"', '""') + '"\n'
        + 'gone,r,underperform,21,written_first,2026-01-01,dropped,n,"'
        + json.dumps(L.normalise(dict(RULE, horizon=63))).replace('"', '""') + '"\n'
        + "idea,no source yet,outperform,63,written_first,2026-01-01,registered,n,\n")
    today = dt.date.fromisoformat(DAYS[20 + 59 * 9])
    got = lab.firing(days=30, today=today)
    rules = [r for r in got["rows"] if r["kind"] == "rule"]
    assert rules and {r["rule"] for r in rules} == {"live"}
    assert [r["day"] for r in rules] == sorted((r["day"] for r in rules), reverse=True)
    assert all(r["day"] >= got["since"] for r in rules)
    assert got["unbuilt"] == [{"name": "idea", "rule": "no source yet",
                               "status": "registered"}]
    assert "never by a backtest" in got["reading"]


# --- drafts ---------------------------------------------------------------------------------
def test_drafts_save_replace_and_remove_without_touching_the_data_folder(held):
    rule = lab.save_draft({"kind": "rule", "spec": RULE})
    read = lab.save_draft({"kind": "read", "read": {
        "ticker": "dyn", "side": "underperform", "horizon_days": "63",
        "claim": "The price pays for a result the trial has not given.",
        "rests_on": "gate odds", "wrong_if": "the share holds into the readout"}})
    kept = lab.drafts()
    assert [d["id"] for d in kept] == [read["id"], rule["id"]]
    assert kept[0]["read"]["ticker"] == "DYN" and kept[0]["read"]["horizon_days"] == 63
    assert kept[1]["title"] == L.words(RULE)[:120]
    lab.save_draft(dict(rule, title="renamed"))
    assert [d["title"] for d in lab.drafts()][0] == "renamed" and len(lab.drafts()) == 2
    assert lab.remove_draft(rule["id"]) and not lab.remove_draft("nope")
    assert len(lab.drafts()) == 1



def test_drafts_and_tries_live_outside_the_data_folder_by_default(monkeypatch):
    import response_cache
    monkeypatch.delenv("ER_TOOL_LAB_DRAFTS", raising=False)
    monkeypatch.delenv("ER_TOOL_LAB_TRIES", raising=False)
    data = response_cache.DATA_DIR.resolve()
    for path in (lab.drafts_path(), lab.tries_path()):
        assert data not in path.resolve().parents
    assert lab.tries_path().parent.name == "ledger"


@pytest.mark.parametrize("bad", [None, {"kind": "poem"}, {"kind": "rule", "spec": {}},
                                 {"kind": "read", "read": {"side": "sideways"}}])
def test_a_draft_that_is_neither_a_rule_nor_a_read_is_refused(held, bad):
    with pytest.raises(ValueError):
        lab.save_draft(bad)


# --- routes ---------------------------------------------------------------------------------
def test_the_routes_test_register_and_refuse_a_bad_rule(held):
    import main
    client = TestClient(main.app)
    assert client.get("/lab/blocks").json()["standard"]["t_searched"] == S.T_SEARCHED
    ok = client.post("/lab/test", json={"spec": RULE})
    assert ok.status_code == 200 and ok.json()["basis"] == "searched"
    assert client.post("/lab/test", json={"spec": {"block": "nope"}}).status_code == 400
    reg = client.post("/lab/register", json={"spec": RULE, "note": "kept"})
    assert reg.status_code == 200 and reg.json()["basis"] == "searched"
    assert client.post("/lab/register", json={"spec": RULE}).status_code == 409
    assert client.get("/lab/tries").json()["tests"] == 1
    saved = client.put("/lab/drafts", json={"draft": {"kind": "rule", "spec": RULE}})
    assert saved.status_code == 200
    assert client.get("/lab/drafts").json()["drafts"][0]["id"] == saved.json()["id"]
    assert client.delete(f"/lab/drafts/{saved.json()['id']}").status_code == 200


def test_the_lab_is_never_cached_and_a_test_or_draft_clears_nothing():
    import response_cache as R
    assert not R.cacheable("/lab/firing", "")
    assert any("/lab/test".startswith(p) for p in R.QUIET_WRITES)
    assert any("/lab/drafts".startswith(p) for p in R.QUIET_WRITES)
    assert not any("/lab/register".startswith(p) for p in R.QUIET_WRITES)


def test_the_portfolio_read_is_the_newest_build_trimmed(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_PORTFOLIO_DIR", str(tmp_path))
    assert lab.investment_portfolio()["run"] is None
    row = lambda t, w, r: {"ticker": t, "weight": w, "rank": r, "cohort": "pharma",
                           "street_upside": 0.1, "value_upside": 0.2, "price_date":
                           "2026-11-30", "secret": "dropped"}
    for day, held in (("2026-11-30", ["OLD"]), ("2026-12-07", ["A", "B"])):
        ranked = [row(t, 0.5, i + 1) for i, t in enumerate(held)] + [
            row(f"X{i}", 0.0, 10 + i) for i in range(7)]
        (tmp_path / f"portfolio_{day}.json").write_text(json.dumps(
            {"run": day, "holdings": ranked[:len(held)], "ranked": ranked}))
    (tmp_path / "portfolio_ledger.ndjson").write_text(
        '{"run": "2026-11-30"}\n{"run": "2026-12-07"}\n{"run": "2026-12-07"}\n')
    got = lab.investment_portfolio()
    assert got["run"] == "2026-12-07" and [r["ticker"] for r in got["holdings"]] == ["A", "B"]
    assert "secret" not in got["holdings"][0]
    assert len(got["outside"]) == lab.PORTFOLIO_NEXT and got["builds"] == 2
    assert got["medians"]["street_upside"]["held"] == pytest.approx(0.1)
