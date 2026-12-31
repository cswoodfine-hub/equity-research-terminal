"""The Holdings tab's one read (backend/holdings_board.py) and its frame's JavaScript.

The account is made up: a fake broker, fake daily prices and a database of three rows. The
frame's own tests (frontend/tests/holdingsboard) then draw every panel and card from the
payload built here, so the two sides cannot drift apart."""

import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess

import pytest

import db
import holdings_board as HB
import my_portfolio
import portfolio_history as PH
import response_cache
import trade_journal
from fetchers import broker_t212

ROOT = pathlib.Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
JS = "frontend/tests/holdingsboard/*.test.mjs"
TODAY = dt.date(2026, 12, 29)
NOW = dt.datetime(2026, 12, 29, 10, 12, tzinfo=HB.LONDON)
# ticker, name, currency, shares, price now, bought, price then
HELD = [("AZNl_EQ", "AstraZeneca", "GBX", 10, 13000.0, "2026-08-18", 10000.0),
        ("OLD_US_EQ", "Renamed", "USD", 4, 60.0, "2026-10-02", 75.0),
        ("LOST_US_EQ", "No Such Price", "USD", 2, 50.0, "2026-09-01", 40.0)]
SYMBOL = {"AZNl_EQ": "AZN.L", "OLD_US_EQ": "NEWN"}


def _line(start, end, first, last):
    """A straight run of weekday closes from one price to another."""
    days = [start + dt.timedelta(n) for n in range((end - start).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    return {d.isoformat(): first + (last - first) * i / (len(days) - 1)
            for i, d in enumerate(days)}


@pytest.fixture
def account(tmp_path, monkeypatch):
    path = str(tmp_path / "h.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AZN', 'AstraZeneca')")
    for i, (name, on_sale) in enumerate((("Imfinzi", 1), ("Newdrug", 0)), 1):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                     " VALUES (?, 1, ?, ?)", (i, name, on_sale))
        conn.execute("INSERT INTO gate_calls (as_of, ticker, asset_id, asset_name, gate_label,"
                     " expected_date, p_gate, per_share_now, per_share_success, per_share_failure,"
                     " price) VALUES ('2026-12-28', 'AZN', ?, ?, 'Phase 3 readout', ?, .6, 10, 14,"
                     " 4, 180)", (i, name, f"2027-0{i}-28"))
    conn.execute("INSERT INTO trials (nct_id, asset_id, phase, conditions) VALUES"
                 " ('NCT00000001', 1, 'PHASE2', '[\"Small-cell Lung Cancer\"]')")
    for day, value in (("2026-12-27", 170), ("2026-12-28", 200)):
        conn.execute("INSERT INTO model_calls (as_of, ticker, price, fair_value, value_today,"
                     " low_today, high_today, forward_12m, upside_12m, rating, target_mid) VALUES"
                     " (?, 'AZN', 180, ?, ?, 150, 240, 210, .16, 'Hold', 215)", (day, value, value))
    conn.commit()
    conn.close()

    series = {SYMBOL[t]: (_line(dt.date(2026, 6, 1), TODAY, was, now), "GBp" if c == "GBX" else c)
              for t, _n, c, _q, now, _d, was in HELD if t in SYMBOL}
    flat = {"^GSPC": (6000.0, 6600.0, "USD"), "PPH": (100.0, 110.0, "USD"),
            "GBPUSD=X": (1.25, 1.25, "USD"), "USDGBP=X": (.8, .8, "GBP")}
    series.update({s: (_line(dt.date(2026, 6, 1), TODAY, a, b), c)
                   for s, (a, b, c) in flat.items()})
    asked = []

    def closes(symbol, start, adjusted=False):
        asked.append(symbol)
        found, cur = series.get(symbol, ({}, None))
        return {d: v for d, v in found.items()
                if d >= (start - dt.timedelta(days=7)).isoformat()}, cur
    monkeypatch.setattr(PH, "closes", closes)
    monkeypatch.setattr(PH, "_candidates", lambda t, isin: [SYMBOL[t]] if t in SYMBOL else [])
    monkeypatch.setattr(my_portfolio, "CONFIG", tmp_path / "none.json")
    monkeypatch.setattr(my_portfolio, "_theme",
                        lambda t, isin, covered, groups: "Healthcare" if covered else "Technology")
    monkeypatch.setattr(my_portfolio, "_usd_per", lambda db_path, cur, day: 1.25)

    def pounds(currency):
        return .01 if currency == "GBX" else .8
    positions = [{"t212_ticker": t, "ticker": broker_t212.universe_ticker(t), "name": n,
                  "isin": t, "currency": c, "quantity": q, "average_price": was,
                  "current_price": now, "opened": f"{day}T14:31:00Z", "value": q * now * pounds(c),
                  "cost": q * was * pounds(c), "fx_effect": None if c == "GBX" else 1.0,
                  "account_currency": "GBP"} for t, n, c, q, now, day, was in HELD]
    orders = [{"order": {"id": i, "ticker": p["t212_ticker"], "side": "BUY", "instrument": {
                   "isin": "x", "currency": p["currency"], "name": p["name"],
                   "ticker": p["t212_ticker"]}},
               "fill": {"type": "TRADE", "filledAt": p["opened"], "quantity": p["quantity"],
                        "walletImpact": {"netValue": p["cost"]}}} for i, p in enumerate(positions)]
    put, invested = 1500.0, sum(p["value"] for p in positions)
    cash = put - sum(p["cost"] for p in positions)
    rows = {"orders": orders, "dividends": [],
            "transactions": [{"type": "DEPOSIT", "amount": put, "dateTime": "2026-08-10T09:00:00Z"}]}
    monkeypatch.setattr(broker_t212, "positions", lambda: {
        "ok": True, "currency": "GBP", "rows": [dict(p) for p in positions]})
    monkeypatch.setattr(broker_t212, "summary", lambda: {
        "ok": True, "currency": "GBP", "total": invested + cash, "cash": cash,
        "invested": invested, "realised": 0.0, "unrealised": invested + cash - put})
    monkeypatch.setattr(broker_t212, "history",
                        lambda kind, pause=None: {"ok": True, "rows": rows[kind]})

    entries = {"placed": [{"kind": "placed", "ticker": "AZN", "symbol": "AZN.L",
                           "name": "AstraZeneca", "venue": "London", "currency": "GBX",
                           "why": "A made-up <reason>.", "move_since_first": .3,
                           "latest": {"price": 13000.0, "as_of": "2026-12-29 10:05"},
                           "position": {"shares": 9}, "fills": [
                               {"side": "buy", "at": "2026-08-18T07:01:00Z", "quantity": 10,
                                "price": 10000.0, "value": 1000.0, "value_currency": "GBP"},
                               {"side": "sell", "at": "2026-11-02T08:00:00Z", "quantity": 1,
                                "price": 12000.0, "value": 120.0, "value_currency": "GBP",
                                "realised": 20.0}]}],
               "passed": [{"kind": "passed", "ticker": "ZZZ", "symbol": "ZZZ", "name": "Unlisted",
                           "venue": "Paris", "currency": "EUR", "side": "buy", "why": "Made up.",
                           "at": "2026-11-24T10:30:00Z", "not_placed": "Thin market.",
                           "reference": {"price": 97.0}, "latest": {}, "move_since": None}]}
    monkeypatch.setattr(trade_journal, "build", lambda: entries)
    import whatchanged
    monkeypatch.setattr(whatchanged, "build_feed", lambda *a, **k: [])
    return {"path": path, "asked": asked, "positions": positions, "entries": entries}


@pytest.fixture
def board(account):
    return HB.build(account["path"], now=NOW)


def test_the_page_is_one_read_of_the_account(board):
    a = board["acct"]
    assert board["ok"] and (board["today"], board["read"], board["wk"]) == \
        ("2026-12-29", "10:12", "2026-12-22")
    assert a["total"] == pytest.approx(a["inv"] + a["cash"])
    assert a["put"] == 1500.0 and a["gain"] == pytest.approx(a["total"] - 1500.0)
    assert {b[0] for b in a["bench"]} <= {"S&P 500", "PPH"}
    json.dumps(board, allow_nan=False)


def test_the_account_line_ends_on_the_brokers_own_total(board):
    h = board["h"]
    assert h["v"][-1] == board["acct"]["total"] and len(h["v"]) == len(h["d"]) == len(h["s"])


def test_a_holding_carries_its_prices_and_the_name_it_trades_under(board):
    azn, new, lost = board["rows"]
    assert (azn["t"], azn["old"]) == ("AZN", None) and (new["t"], new["old"]) == ("NEWN", "OLD")
    assert azn["s"][-1][:2] == ["2026-12-29", 13000.0]
    assert azn["s"][0][0] < azn["op"] and azn["s"][0][0] >= "2026-07-04"      # 45 days before
    assert next(p for p in azn["s"] if p[0] == azn["op"])[2] == 1.0            # the index from then
    assert azn["wk"] > 0 > new["wk"] and azn["gain"] == pytest.approx(300.0)
    # No price series matches it: Trading 212's own figures stay and there is no line.
    assert (lost["s"], lost["wk"], lost["mo"]) == ([], None, None) and lost["val"] == 80.0


def test_no_listing_is_looked_up_twice(account, board):
    assert account["asked"].count("NEWN") == 1


def test_only_a_covered_holding_carries_the_model(board):
    azn, new, _lost = board["rows"]
    m = azn["m"]
    assert azn["model_ticker"] == "AZN" and new["model_ticker"] is None and new["m"] is None
    assert (m["asof"], m["px"], m["now"], m["f12"], m["lo"], m["hi"], m["tgt"]) == \
        ("2026-12-28", 180, 200, 210, 150, 240, 215) and m["tier"]
    # 10 shares at £130 against 180 a share: a result's swing is on the holding, in pounds.
    first, second = azn["g"]
    assert (first["a"], first["p"], first["o"], first["k"], second["k"]) == \
        ("Imfinzi", "Ph 3", .6, True, False)
    assert first["u"] == pytest.approx(1300 * 4 / 180, abs=.01)
    assert first["m"] == pytest.approx(-1300 * 6 / 180, abs=.01)


def test_a_trade_is_followed_from_its_own_price(board):
    placed, passed = board["tr"]
    assert (placed["k"], placed["entry"], placed["at"], placed["row"]) == \
        ("placed", 10000.0, "2026-08-18", 0)
    assert [m[2] for m in placed["marks"]] == ["b", "s"] and placed["s"][-1][1] == 13000.0
    assert placed["fills"][0]["when"] == "18 Aug, 08:01 UK"                    # summer time
    assert placed["asof"] == "10:05 London" and placed["pph"] > 0 and placed["m"]["f12"] == 210
    # One with no price anywhere still shows its reason.
    assert (passed["k"], passed["s"], passed["px"], passed["mv"], passed["m"]) == \
        ("passed", [], None, None, None) and passed["non"] == "Thin market."


def test_no_covered_holding_reads_no_change_feed(account, monkeypatch):
    import whatchanged
    monkeypatch.setattr(whatchanged, "build_feed", lambda *a, **k: pytest.fail("not needed"))
    rest = account["positions"][1:]
    monkeypatch.setattr(broker_t212, "positions",
                        lambda: {"ok": True, "currency": "GBP", "rows": [dict(p) for p in rest]})
    out = HB.build(account["path"], now=NOW)
    assert out["ok"] and [r["m"] for r in out["rows"]] == [None, None]
    assert out["tr"][0]["row"] is None


def test_a_broker_that_does_not_answer_is_said_and_nothing_is_made_up(account, monkeypatch):
    monkeypatch.setattr(broker_t212, "positions", lambda: {"ok": False, "reason": "no key"})
    assert HB.build(account["path"], now=NOW) == {"ok": False, "reason": "no key"}


def test_a_part_that_fails_leaves_only_itself_out(account, monkeypatch):
    def broken(*a, **k):
        raise ValueError("no")
    monkeypatch.setattr(PH, "build", broken)
    monkeypatch.setattr(trade_journal, "build", broken)
    out = HB.build(account["path"], now=NOW)
    assert out["ok"] and out["h"] is None and out["tr"] == [] and len(out["rows"]) == 3


def test_a_weekend_has_no_day_of_its_own():
    series = {"2026-12-24": 10.0, "2026-12-25": 11.0}
    assert HB._through(series, 12.0, dt.date(2026, 12, 27)) == {"2026-12-24": 10.0,
                                                                "2026-12-25": 12.0}
    assert HB._through({}, 12.0, TODAY) == {}


def test_the_week_names_the_drug_and_leaves_registry_updates_out(account, monkeypatch):
    import universe_command as UC
    rows = [{"change_type": k, "significance": s, "text": t, "date": "2026-12-28"} for k, s, t in (
        ("status_change", "low", "NCT00000001 status Recruiting to Terminated"),
        ("status_change", "low", "NCT00000001 status Not yet recruiting to Recruiting"),
        ("status_change", "high", "NCT99999999 status Recruiting to Terminated"),
        ("date_slip", "low", "NCT00000001 completion slipped a month"),
        ("label_change", "low", "Label edited"),
        ("pulse_news", "high", "Another company (XYZ): news"))]
    monkeypatch.setattr(UC, "_week_rows", lambda *a: rows)
    monkeypatch.setattr(UC, "_row_text", lambda r: (r["text"], True))
    conn = db.get_connection(account["path"])
    out = HB.week(conn, [], "AZN", TODAY)
    conn.close()
    assert out == {"count": 6, "items": [{"d": "2026-12-28", "k": "down",
                   "x": "Imfinzi, Phase 2 in small-cell lung cancer: study terminated"}]}


def test_the_read_is_never_cached():
    assert not response_cache.cacheable("/portfolio/board", "")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_the_frame_draws_what_the_read_holds(board, tmp_path):
    (tmp_path / "board.json").write_text(json.dumps(board))
    assert list(ROOT.glob(JS)), f"no JavaScript tests match {JS}"
    result = subprocess.run([NODE, "--test", JS], cwd=ROOT, capture_output=True, text=True,
                            timeout=300, env={**os.environ, "ER_BOARD_DIR": str(tmp_path)})
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
