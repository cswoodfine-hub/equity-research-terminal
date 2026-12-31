"""The audit's reliability tiers and the call a page shows (reliability.py, roadmap R11a).

The model audit of 2026-12-18 graded each company on whether its value can carry a
directional call. A Tier 3 company is not rated; on Tier 1 and Tier 2 a call other than
Hold needs the close at least 15% from the value. Nothing here moves a value: the model's
own call is kept beside the shown one, and call_log records the model's own.
"""

import collections
import random
import re

import pytest

import call_log
import db
import fair_value as F
import reliability as R

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _lenses(low, high, mid=100.0):
    return [{"key": "sotp_wacc", "lens": "sum of the parts, discount rate ±1 point",
             "low": low, "mid": mid, "high": high}]


def _call(ticker, value, close, low, high):
    """The call a page shows for one company, from the model's own range."""
    return R.shown(F.rating(value, close, 0.08, 0.0, _lenses(low, high, value)),
                   ticker)["rating"]


# --- the register -------------------------------------------------------------------------
def test_the_register_carries_every_company_the_audit_graded():
    rows = R.load()
    assert len(rows) == 76
    assert collections.Counter(r["tier"] for r in rows.values()) == {1: 4, 2: 25, 3: 47}
    assert sorted(t for t, r in rows.items() if r["tier"] == 1) == ["JNJ", "KRYS", "NVO",
                                                                     "ROG"]
    for row in rows.values():
        assert row["grade"] == R.TIERS[row["tier"]]["grade"], row
        assert row["reason"], row
        # The reason is printed beside the value, so it is held to the house style.
        assert "—" not in row["reason"]
        assert not [w for w in BANNED if re.search(rf"\b{w}\b", row["reason"].lower())]


def test_the_register_says_where_it_came_from_and_that_it_is_to_be_revisited():
    head = " ".join(line.lstrip("# ") for line in R.DATA.read_text().splitlines()
                    if line.startswith("#"))
    assert "AUDIT-2026-12-18/company_reliability.csv" in head
    assert "2026-12-18" in head
    assert "Revisit the tiers as remediation lands" in head
    # Read from the repository's own data folder, never from the audit package.
    assert R.DATA.parent == db.BACKEND_DIR.parent / "data"


def test_a_company_the_register_does_not_carry_is_not_graded_and_not_rated():
    tag = R.grade("ZZZZ")
    assert tag["tier"] is None and tag["label"] == "not graded"
    got = R.shown(F.rating(100.0, 50.0, 0.08, 0.0, _lenses(80.0, 120.0)), "ZZZZ")
    assert got["rating"] is None and got["rated"] is False
    assert got["model_rating"] == "Strong buy"
    assert got["not_rated"].startswith("Not rated: not graded")


def test_a_tier_the_code_does_not_define_reads_as_not_graded(tmp_path):
    path = tmp_path / "r.csv"
    path.write_text("# c\nticker,tier,grade,reason\nAAA,4,made up,x\nBBB,2,"
                    "\"restricted, indicative only pending remediation\",y\n")
    assert R.grade("AAA", path)["tier"] is None
    assert R.grade("BBB", path)["tier"] == 2


# --- Tier 3 -------------------------------------------------------------------------------
def test_a_tier_3_company_is_never_strong_buy_buy_or_sell():
    tier3 = sorted(t for t, r in R.load().items() if r["tier"] == 3)
    assert len(tier3) == 47
    for ticker in tier3:
        for close in (1.0, 50.0, 79.0, 85.0, 95.0, 100.0, 105.0, 115.0, 121.0, 300.0, 5e3):
            raw = F.rating(100.0, close, 0.08, 2.0, _lenses(80.0, 120.0))
            got = R.shown(raw, ticker)
            assert got["rating"] is None and got["rated"] is False, (ticker, close)
            assert got["model_rating"] == raw["rating"]
            assert got["not_rated"].startswith("Not rated: Tier 3 in the model audit of "
                                               "2026-12-18, exclude from directional signals")
            assert got["reason"] == got["not_rated"]
            # The value and its range stay: only the call is withheld.
            for key in ("value_today", "low_today", "high_today", "forward_12m",
                        "forward_low", "forward_high", "upside_12m", "close"):
                assert got[key] == raw[key]
            for call in R.CALLS:
                assert R.shown_call(call, 100.0, close, ticker) is None


def test_the_reason_a_tier_3_company_is_not_rated_is_the_audits_own():
    got = R.shown(F.rating(100.0, 50.0, 0.08, 0.0, _lenses(80.0, 120.0)), "PRAX")
    assert got["tier"]["label"] == "Tier 3"
    assert R.load()["PRAX"]["reason"] in got["not_rated"]
    assert "broker/consensus revenue 81% of operating value (W3-01)" in got["not_rated"]


# --- the dead band ------------------------------------------------------------------------
@pytest.mark.parametrize("tier, ticker", [(1, "JNJ"), (2, "NBIX")])
def test_a_one_percent_move_in_value_never_changes_a_call(tier, ticker):
    """W1-10's regression test. A close inside the band, a point clear of either edge,
    keeps its call when the value moves 1% either way, with the lenses still or moving
    with it. The model's own call changes there: it is taken against the central value."""
    width = R.TIERS[tier]["band"]
    lowest = 1.01 * (1.0 - width) - 1.0 + 1e-6         # the edge a 1% rise reaches
    highest = 0.99 * (1.0 + width) - 1.0 - 1e-6        # the edge a 1% fall reaches
    rng = random.Random(20261218)
    flipped = 0
    for _ in range(3000):
        value = rng.uniform(0.5, 1500.0)
        low, high = value * rng.uniform(0.55, 0.999), value * rng.uniform(1.001, 1.45)
        close = value * (1.0 + rng.uniform(lowest, highest))
        assert _call(ticker, value, close, low, high) == "Hold"
        for k in (0.99, 1.01):
            assert _call(ticker, value * k, close, low, high) == "Hold"
            assert _call(ticker, value * k, close, low * k, high * k) == "Hold"
            model = [F.rating(v, close, 0.08, 0.0, _lenses(low, high, v))["rating"]
                     for v in (value, value * k)]
            flipped += model[0] != model[1]
    assert flipped > 100          # the model's own call does move on these, so the band binds


def test_neurocrine_and_astrazeneca_hold_through_the_corrections_that_flipped_them():
    """The audit's two cases (outputs/W1/ratings_focus.json). Neurocrine 160.06 against
    161.27 was a Buy and a Hold after the -$3.44 stub correction; AstraZeneca 173.58
    against 182.47 was a Buy and a Hold on the 2027-01-02 clock roll."""
    nbix = [{"key": "sotp_wacc", "low": 141.16, "mid": 161.27, "high": 187.62},
            {"key": "sotp_fade", "low": 140.52, "mid": 161.27, "high": 179.66}]
    azn = [{"key": "sotp_wacc", "low": 154.86, "mid": 182.47, "high": 219.13},
           {"key": "sotp_fade", "low": 165.72, "mid": 182.47, "high": 202.98}]
    for ticker, lenses, close, value, moved in (
            ("NBIX", nbix, 160.06, 161.27175840383242, 161.27175840383242 - 3.44),
            ("AZN", azn, 173.58, 182.47213684863596, 173.28516888014434)):
        before = F.rating(value, close, 0.0753, 0.0, lenses)
        after = F.rating(moved, close, 0.0753, 0.0, lenses)
        assert (before["rating"], after["rating"]) == ("Buy", "Hold")   # the model's own
        shown_before, shown_after = R.shown(before, ticker), R.shown(after, ticker)
        assert shown_before["rating"] == shown_after["rating"] == "Hold"
        assert shown_before["banded"] and shown_before["model_rating"] == "Buy"
        assert not shown_after["banded"]


@pytest.mark.parametrize("tier, ticker", [(1, "JNJ"), (1, "ROG"), (2, "NBIX"), (2, "AZN")])
def test_the_band_edges_on_tier_1_and_tier_2(tier, ticker):
    """At least 15% either way: at the edge the model's call stands, a cent inside it is a
    Hold. Lenses inside the band (90 to 110) and outside it (70 to 130)."""
    width = R.TIERS[tier]["band"]
    assert width == 0.15
    below, above = 100.0 * (1.0 - width), 100.0 * (1.0 + width)
    assert _call(ticker, 100.0, below, 90.0, 110.0) == "Strong buy"
    assert _call(ticker, 100.0, below + 0.01, 90.0, 110.0) == "Hold"
    assert _call(ticker, 100.0, above - 0.01, 90.0, 110.0) == "Hold"
    assert _call(ticker, 100.0, above, 90.0, 110.0) == "Sell"
    # Wide lenses: the band is the edge for a Buy; a Sell still needs the high lens.
    assert _call(ticker, 100.0, below, 70.0, 130.0) == "Buy"
    assert _call(ticker, 100.0, below + 0.01, 70.0, 130.0) == "Hold"
    assert _call(ticker, 100.0, 69.99, 70.0, 130.0) == "Strong buy"
    assert _call(ticker, 100.0, above, 70.0, 130.0) == "Hold"
    assert _call(ticker, 100.0, 130.01, 70.0, 130.0) == "Sell"
    got = R.shown(F.rating(100.0, 95.0, 0.08, 0.0, _lenses(70.0, 130.0)), ticker)
    assert (got["band"], got["band_low"], got["band_high"]) == (width, below, above)
    assert got["rated"] and got["not_rated"] is None and got["tier"]["tier"] == tier
    assert got["rating"] == "Hold" and got["model_rating"] == "Buy" and got["banded"]
    assert "at least 15% from today's value" in got["basis"]


def test_a_value_at_or_below_nil_carries_no_call():
    for value in (0.0, -1.7):
        got = R.shown(F.rating(value, 1.04, 0.08, 0.0, _lenses(value - 1, value + 1, value)),
                      "JNJ")
        assert got["rating"] is None
    assert R.shown_call("Sell", -1.7, 1.04, "JNJ") is None


def test_a_recorded_call_reads_back_as_the_call_the_page_showed():
    """The record keeps the model's own call; read back for a page it is the shown one."""
    rng = random.Random(7)
    for ticker in ("JNJ", "NBIX", "PRAX", "ZZZZ"):
        for _ in range(300):
            value = rng.uniform(1.0, 500.0)
            close = value * rng.uniform(0.5, 1.6)
            raw = F.rating(value, close, 0.08, 0.0,
                           _lenses(value * rng.uniform(0.6, 1.0), value * rng.uniform(1.0, 1.4),
                                   value))
            assert R.shown(raw, ticker)["rating"] == R.shown_call(
                raw["rating"], raw["value_today"], raw["close"], ticker)


def test_no_call_without_a_value_or_a_price_still_carries_the_tier():
    got = R.shown(F.rating(None, 100.0, 0.08, 0.0, []), "NBIX")
    assert got["ok"] is False and got["rating"] is None and got["tier"]["label"] == "Tier 2"
    lone = R.shown(F.rating(100.0, 50.0, 0.08, 0.0, []), "NBIX")
    assert lone["rating"] is None and lone["reason"] == (
        "no lens to range the sum of the parts, so no rating")


# --- the record ---------------------------------------------------------------------------
def test_the_call_log_records_the_models_own_call_not_the_shown_one():
    """Only the scheduled run writes model_calls, and the track record means what it meant
    before R11a: the model's call from its own range, with no tier or band applied."""
    raw = F.rating(100.0, 50.0, 0.08, 0.0, _lenses(80.0, 120.0))
    fair = {"ok": True, "equity_per_share": 100.0, "close": 50.0, "lenses": [],
            "price_date": "2026-12-22", "rating": R.shown(raw, "PRAX")}
    assert fair["rating"]["rating"] is None
    row = call_log._call_row("2026-12-23", "PRAX", fair, "biotech", "abc", 1)
    assert row["rating"] == "Strong buy"
    banded = dict(fair, rating=R.shown(F.rating(100.0, 95.0, 0.08, 0.0,
                                                _lenses(80.0, 120.0)), "NBIX"))
    assert banded["rating"]["rating"] == "Hold"
    assert call_log._call_row("2026-12-23", "NBIX", banded, "pharma", "abc", 1)["rating"] == "Buy"


# --- the company view ---------------------------------------------------------------------
def _book(tmp_path, ticker, close):
    """One company with one marketed product, valued by the real engine."""
    import assumptions
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = str(tmp_path / "fv.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, ?, 'Co')", (ticker,))
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Drug', 1)")
    rows = [("therapy_mode", None, "marketed", "approved and selling"),
            ("base_revenue", 3000, None, "10-K"), ("revenue_growth_pct", 0.10, None, "10-Q"),
            ("terminal_growth_pct", 0.0, None, "convention"),
            ("forecast_start_year", 2026, None, "convention"),
            ("forecast_years", 10, None, "convention"), ("wacc", 0.08, None, "judgement"),
            ("pos", 1.0, None, "selling"), ("cogs_pct", 0.3, None, "filed"),
            ("sga_pct", 0.2, None, "filed"), ("rd_pct", 0.1, None, "filed"),
            ("tax_rate", 0.15, None, "filed")]
    assumptions.save(conn, 1, [{"key": k, "value": v, "text_value": t, "source": s}
                               for k, v, t, s in rows])
    for metric, value in (("Revenues", 3000e6), ("WeightedAverageDilutedShares", 100e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'FY', 2025, '2025-12-31', ?,"
                     " 'USD')", (metric, value))
    for metric, value in (("CashAndEquivalents", 1000e6), ("TotalDebt", 3000e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (1, ?, 'instant', 2025, '2025-12-31',"
                     " ?, 'USD')", (metric, value))
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source)"
                 " VALUES (1, '2025-12-31', ?, '1d', 't')", (close,))
    conn.commit()
    conn.close()
    return path


@pytest.mark.parametrize("ticker, tier", [("AMGN", 2), ("PRAX", 3), ("ZZZZ", None)])
def test_the_company_view_carries_the_tier_and_moves_no_figure(tmp_path, monkeypatch,
                                                                ticker, tier):
    monkeypatch.setattr(F.GA, "measure", lambda path=None: {"bands": []})
    path = _book(tmp_path / ticker, ticker, 30.0)
    got = F.company(path, ticker, peers=[], rating_only=True)
    rated = got["rating"]
    assert got["tier"]["tier"] == rated["tier"]["tier"] == tier
    # The model's own call, read off the same lenses, is what model_rating keeps.
    own = F.rating(got["equity_per_share"], got["close"], rated["cost_of_equity"],
                   rated["dps"], got["lenses"])
    assert rated["model_rating"] == own["rating"] == "Strong buy"
    for key in ("value_today", "low_today", "high_today", "forward_12m", "upside_12m"):
        assert rated[key] == own[key]
    assert rated["rating"] == ("Strong buy" if tier == 2 else None)
    assert rated["rated"] is (tier == 2)


# --- the labels: the payloads -------------------------------------------------------------
def _fair(ticker, value, close, low, high):
    """A fair value payload as the API serves it, for a payload that reads one."""
    return {"ok": True, "ticker": ticker, "equity_per_share": value, "close": close,
            "price_date": "2026-12-22", "lenses": _lenses(low, high, value),
            "tier": R.grade(ticker),
            "rating": R.shown(F.rating(value, close, 0.08, 0.0, _lenses(low, high, value)),
                              ticker)}


def test_the_comps_model_block_carries_the_tier_and_says_why_tier_3_is_not_rated(monkeypatch):
    import comps_valuation as cv
    import response_cache
    reads = {"/companies/PCVX/fair-value": _fair("PCVX", 9.9, 47.4, 8.0, 12.0),
             "/companies/PCVX/forecast-verdict": {"ok": False},
             "/companies/NBIX/fair-value": _fair("NBIX", 161.27, 160.06, 140.52, 187.62),
             "/companies/NBIX/forecast-verdict": {"ok": False}}
    monkeypatch.setattr(response_cache, "cached_json", lambda path, query="": reads.get(path))

    class Universe:
        modelled = {"PCVX", "NBIX"}
    rec = cv._Rec()
    pcvx, _ = cv._model("PCVX", Universe(), rec, "USD", {"USD": 1.0})
    assert pcvx["rating"] is None and pcvx["rated"] is False
    assert pcvx["tier"]["label"] == "Tier 3" and pcvx["tier"]["reason"]
    assert pcvx["fair_value_per_share"] == 9.9 and pcvx["range_today"] == [8.0, 12.0]
    assert rec.na["model.rating"] == "not_rated"
    nbix, _ = cv._model("NBIX", Universe(), cv._Rec(), "USD", {"USD": 1.0})
    assert (nbix["rating"], nbix["rated"], nbix["tier"]["label"]) == ("Hold", True, "Tier 2")
    # Every state carries the tier, a company with no model included.
    bare, _ = cv._model("ARCT", type("U", (), {"modelled": set()})(), cv._Rec(), "USD", {})
    assert bare["state"] == "not_modelled" and bare["tier"]["label"] == "Tier 3"


def test_the_universe_payload_labels_each_value_and_the_focal_one():
    import universe_command as uc
    record = {"ticker": "PRAX", "name": "Praxis", "market": {"price": 339.62},
              "model": {"state": "modelled", "rating": None, "rated": False,
                        "upside_12m": -0.21, "forward_12m": 268.0,
                        "fair_value_per_share": 267.32, "range_today": [250.0, 290.0],
                        "tier": R.grade("PRAX")},
              "street": {}, "healthcare": {}}
    model = uc._company(record, {})["model"]
    assert model["rated"] is False and model["rating"] is None
    assert model["tier"]["label"] == "Tier 3" and set(model["tier"]) == {
        "tier", "label", "grade", "reason"}
    assert model["value_today"] == 267.32


def test_the_desk_tools_give_the_tier_and_not_the_withheld_call():
    import mcp_tools as T
    fair = _fair("PRAX", 100.0, 50.0, 80.0, 120.0)
    payloads = {"/companies/PRAX/fair-value": fair}

    def fetch(method, path, params, body):
        return (200, payloads[path]) if path in payloads else (404, {"detail": "none"})
    out = T.call("lens_company", {"ticker": "PRAX"}, fetch)
    assert out["tier"]["label"] == "Tier 3" and "Tier 3 is not rated" in out["tier_note"]
    rated = out["fair_value"]["rating"]
    assert rated["rating"] is None and rated["rated"] is False
    assert "model_rating" not in rated
    assert "Strong buy" not in str(out)
    assert "state the tier beside any value" in T.INSTRUCTIONS


def test_a_recorded_call_is_read_back_with_its_tier_and_the_call_a_page_shows(tmp_path,
                                                                             monkeypatch):
    import forecast_history
    import main
    path = str(tmp_path / "calls.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NBIX', 'Neurocrine')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'PRAX', 'Praxis')")
    for day, ticker, fair, price, rating in (
            ("2026-12-21", "NBIX", 161.27, 160.06, "Buy"),
            ("2026-12-22", "NBIX", 120.0, 160.06, "Sell"),
            ("2026-12-22", "PRAX", 267.32, 339.62, "Sell")):
        conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value, price, rating)"
                     " VALUES (?, ?, ?, ?, ?)", (day, ticker, fair, price, rating))
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    rows = main.calls_for("NBIX")
    assert [(r["rating"], r["rating_shown"]) for r in rows] == [("Buy", "Hold"),
                                                                ("Sell", "Sell")]
    assert (rows[0]["tier"], rows[0]["tier_label"]) == (2, "Tier 2")
    (prax,) = main.calls_for("PRAX")
    assert (prax["rating"], prax["rating_shown"], prax["tier_label"]) == (
        "Sell", None, "Tier 3")
    # The record itself is untouched.
    conn = db.get_connection(path)
    assert [r[0] for r in conn.execute("SELECT rating FROM model_calls ORDER BY id")] == [
        "Buy", "Sell", "Sell"]
    conn.close()
    series = forecast_history.series(path, "NBIX")
    assert series["tier"]["label"] == "Tier 2"
    stated = [p for p in series["points"] if p["stated"]]
    assert [(p["rating"], p["rating_recorded"]) for p in stated] == [("Hold", "Buy"),
                                                                     ("Sell", "Sell")]
    assert forecast_history.series(path, "PRAX")["points"][0]["rating"] is None


def test_the_holdings_carry_the_tier_and_the_shown_call(tmp_path, monkeypatch):
    import my_portfolio
    from fetchers import broker_t212
    path = str(tmp_path / "p.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name) VALUES ('PRAX', 'Praxis')")
    conn.execute("INSERT INTO companies (ticker, name) VALUES ('NBIX', 'Neurocrine')")
    for day, ticker, fair, price, rating in (
            ("2026-12-21", "PRAX", 100.0, 50.0, "Strong buy"),
            ("2026-12-22", "PRAX", 100.0, 200.0, "Sell"),
            ("2026-12-21", "NBIX", 161.27, 120.0, "Strong buy"),
            ("2026-12-22", "NBIX", 161.27, 160.06, "Buy")):
        conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value, price, rating,"
                     " upside_12m) VALUES (?, ?, ?, ?, ?, 0.1)", (day, ticker, fair, price,
                                                                  rating))
    conn.commit()
    conn.close()
    monkeypatch.setattr(broker_t212, "summary", lambda: {"ok": True, "cash": 0.0})
    monkeypatch.setattr(my_portfolio, "CONFIG", tmp_path / "none.json")
    monkeypatch.setattr(my_portfolio, "_theme", lambda *a: "Healthcare")
    monkeypatch.setattr(broker_t212, "positions", lambda: {"ok": True, "currency": "GBP",
                                                           "rows": [
        {"t212_ticker": "PRAX_US_EQ", "ticker": "PRAX", "name": "Praxis", "value": 100.0},
        {"t212_ticker": "NBIX_US_EQ", "ticker": "NBIX", "name": "Neurocrine", "value": 90.0}]})
    rows = {r["ticker"]: r for r in my_portfolio.mine(path)["rows"]}
    prax, nbix = rows["PRAX"], rows["NBIX"]
    assert prax["model"]["rating"] is None and prax["model"]["rated"] is False
    assert prax["model"]["rating_recorded"] == "Sell" and prax["previous_rating"] is None
    assert prax["model"]["tier"]["label"] == "Tier 3"
    assert (nbix["model"]["rating"], nbix["previous_rating"]) == ("Hold", "Strong buy")
    assert nbix["model"]["tier"]["label"] == "Tier 2"


def test_a_thesis_keeps_the_tier_and_the_shown_call_beside_the_recorded_one(tmp_path):
    import datetime as dt
    import thesis_log
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'PRAX', 'Praxis')")
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval)"
                 " VALUES (1, '2026-12-22', 339.62, '1d')")
    conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close)"
                 " VALUES ('XBI', '2026-12-22', 100.0)")
    conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value, price, rating,"
                 " upside_12m) VALUES ('2026-12-22', 'PRAX', 267.32, 339.62, 'Sell', -0.21)")
    conn.commit()
    conn.close()
    row = thesis_log.record(path, today=dt.date(2026, 12, 22), path=tmp_path / "t.ndjson",
                            ticker="PRAX", side="underperform", horizon_days=30,
                            claim="c" * 40, rests_on="r" * 40, wrong_if="w" * 40)
    assert row["book"]["rating"] == "Sell"
    assert row["book"]["rating_shown"] is None and row["book"]["tier"] == "Tier 3"


def test_the_strategy_rows_carry_the_tier_of_the_value_they_show():
    import datetime as dt
    import strategy
    inputs = {"companies": {"PRAX": {"name": "Praxis", "engine": "biotech"},
                            "NBIX": {"name": "Neurocrine", "engine": "biotech"}},
              "screen": {"PRAX": {"revenue": 2e8, "revenue_growth": 0.5},
                         "NBIX": {"revenue": 2.5e9, "revenue_growth": 0.2}},
              "calls": {"PRAX": {"price": 339.62, "fair_value": 267.32, "upside_12m": -0.21},
                        "NBIX": {"price": 160.06, "fair_value": 161.27, "upside_12m": 0.08}},
              "market_cap": {}, "results": [], "gates": [], "catalysts": [],
              "runway": {}, "vol": {}, "deals": []}
    got = strategy.growth_rows(inputs, "growth", dt.date(2026, 12, 23))
    tiers = {r["ticker"]: (r["tier"], r["tier_label"]) for r in got["rows"]}
    assert tiers["NBIX"] == (2, "Tier 2")


# --- the labels: the view builders --------------------------------------------------------
import ast as _ast
import html as _html
import pathlib as _pathlib
import sys as _sys

_FRONTEND = _pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(_FRONTEND) not in _sys.path:
    _sys.path.insert(0, str(_FRONTEND))


@pytest.fixture(scope="module")
def ki():
    """The Key insights builders, read out of the Streamlit script by name as its own
    tests read them (the script runs the whole app on import)."""
    import datetime as dt
    app = _FRONTEND / "streamlit_app.py"
    shared = ("html_escape", "change_row", "_launch_flag", "_launch_flagged", "_LAUNCH_TONES",
              "_tier_words", "_tier_note")
    keep = []
    for node in _ast.parse(app.read_text(), feature_version=(3, 9)).body:
        if isinstance(node, _ast.FunctionDef):
            name = node.name
        elif (isinstance(node, _ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], _ast.Name)):
            name = node.targets[0].id
        else:
            continue
        if name.startswith(("_ki_", "_KI_")) or name in shared:
            keep.append(node)
    space = {"html": _html, "re": re, "dt": dt}
    exec(compile(_ast.Module(body=keep, type_ignores=[]), str(app), "exec"), space)
    return space


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _house(text: str) -> None:
    assert "—" not in text, text
    assert not [w for w in BANNED if re.search(rf"\b{w}\b", text.lower())], text


def _rated_for(ticker, value, close, low, high):
    rated = R.shown(F.rating(value, close, 0.08, 1.0, _lenses(low, high, value)), ticker)
    return rated


def test_the_key_insights_call_names_the_tier_and_a_tier_3_is_not_rated(ki):
    prax = ki["_ki_call"](_rated_for("PRAX", 100.0, 50.0, 80.0, 120.0), None,
                          {"close": 50.0}, None)
    assert prax["key"] == "12-month value · model · Tier 3"
    assert prax["word"] == "" and prax["note"] == "not rated"
    assert prax["note_tip"].startswith("Not rated: Tier 3")
    assert prax["value"] == "107.00" and prax["move_tone"] == ""     # shown, not toned
    for text in (prax["key"], prax["note"], prax["note_tip"]):
        assert "Strong buy" not in text
        _house(text)
    nbix = ki["_ki_call"](_rated_for("NBIX", 161.27, 160.06, 140.52, 187.62), None,
                          {"close": 160.06}, None)
    assert nbix["key"] == "12-month value · model · Tier 2" and nbix["word"] == "Hold"
    assert "at least 15% from today's value" in nbix["word_tip"]


def test_the_morning_note_states_the_tier_and_never_rates_a_tier_3(ki):
    def brief(rated):
        return ki["_ki_brief"]("PRAX", {"close": 50.0}, rated, {}, None, None, [], {}, {},
                               {}, [], [], {}, {}, street=None, modelled=True)
    out = brief(_rated_for("PRAX", 100.0, 50.0, 80.0, 120.0))
    first = out["paragraphs"][0]
    assert first.startswith("Not rated, with a 12-month value of 107.00")
    assert ("The model audit grades the value Tier 3: exclude from directional signals."
            in first)
    facts = out["facts"].splitlines()
    assert facts[0].startswith("rating: not rated;")
    assert any(f.startswith("tier: Tier 3, exclude from directional signals, from the "
                            "model audit of 2026-12-18; not rated") for f in facts)
    assert "buy" not in first.lower() and "sell" not in first.lower()
    _house(" ".join(out["paragraphs"]))
    # The same lines under the note's headings, for a company with no note on file.
    assert out["rows"][0][0] == "Changed"
    said = f"{out['lead']} " + " ".join(t for _, t in out["rows"])
    assert "Tier 3" in dict(out["rows"])["Our read"] and out["lead"] not in dict(out["rows"])["Our read"]
    assert sorted(said.split()) == sorted(" ".join(out["paragraphs"]).split())
    held = brief(_rated_for("NBIX", 161.27, 160.06, 140.52, 187.62))
    assert held["paragraphs"][0].startswith("Hold, with a 12-month value")
    assert "grades the value Tier 2: restricted, indicative only pending remediation." in \
        held["paragraphs"][0]


def test_the_forecast_strip_labels_the_value_and_says_not_rated():
    import forecast_board_view as FB
    board = {"strip": {"value": 267.32, "price": 339.62, "gap": -0.21, "twelve_month": 290.0}}
    rated = _rated_for("PRAX", 267.32, 339.62, 250.0, 290.0)
    items = FB.strip_items(board, rated.get("rating"), tier=rated)
    assert items[0][5] == "sum of the parts, today · Tier 3"
    assert items[2][3] == "not rated" and items[2][4] == "" and items[2][5] == "Tier 3"
    assert items[3][5] == "rolled at the cost of equity · Tier 3"
    plain = FB.strip_items(board, "Buy")                         # no tier: as before
    assert plain[0][5] == "sum of the parts, today" and plain[2][3] == "Buy"


def test_the_universe_tab_labels_values_and_leaves_a_tier_3_uncoloured():
    import copy
    import json
    import universe_cc as UC
    fixture = _pathlib.Path(__file__).resolve().parent / "fixtures" / "universe" / \
        "command_AZN.json"
    p = copy.deepcopy(json.loads(fixture.read_text()))
    p["companies"]["SNY"]["model"].update(rating=None, rated=False,
                                          tier={"tier": 3, "label": "Tier 3"})
    p["companies"]["AZN"]["model"].update(rating="Hold", rated=True,
                                          tier={"tier": 2, "label": "Tier 2"})
    p["focal"]["fair_value"]["rating"].update(rating="Hold", rated=True,
                                              tier={"tier": 2, "label": "Tier 2"})
    rib = UC.ribbon_html(p)
    sny = rib.split('data-ticker="SNY"')[1].split("</div></div>")[0]
    assert "not rated, Tier 3" in _text(sny) and "Strong buy" not in sny
    assert "var(--muted) 12%" in rib.split('data-ticker="SNY"')[0].rsplit("<div", 1)[1] + sny
    azn = rib.split('data-ticker="AZN"')[1].split("</div></div>")[0]
    assert "Hold, Tier 2" in _text(azn)
    figs = _text(UC.dialog_figs(p))
    assert "model today, Tier 2" in figs and "Hold" in figs
    assert UC.call_words({"rating": None, "rated": False, "tier": {"label": "Tier 3"}}) == \
        "not rated, Tier 3"
    assert UC.call_words({"rating": "Sell"}) == "Sell"            # no tier: as before
    _house(_text(rib) + " " + figs)


def test_the_holdings_line_names_the_tier_and_not_rated():
    import holdings_view as H
    row = {"covered": True, "previous_rating": None,
           "model": {"rating": None, "rated": False, "upside_12m": 0.4,
                     "tier": {"tier": 3, "label": "Tier 3"}}}
    line = _text(H._detail(row, "GBP"))
    assert line.startswith("not rated model +40.0% 12-month upside, Tier 3")
    held = dict(row, previous_rating="Strong buy",
                model={"rating": "Hold", "rated": True, "upside_12m": 0.01,
                       "tier": {"tier": 2, "label": "Tier 2"}})
    assert "Hold (was Strong buy)" in _text(H._detail(held, "GBP"))
    assert "Tier 2" in _text(H._detail(held, "GBP"))


def test_the_trading_board_and_strategy_rows_name_the_tier():
    import strategy_view as SV
    row = {"ticker": "PRAX", "name": "Praxis", "engine": "biotech", "revenue": 2e8,
           "revenue_growth": 0.5, "loe_share_5y": 0.0, "upside_12m": -0.21,
           "tier": 3, "tier_label": "Tier 3", "risk": {}}
    assert "book −21%, Tier 3" in _text(SV.growth_rows_html([row], "growth", link=False))
    gate = {"ticker": "PRAX", "engine": "biotech", "asset": "ulixacaltamide",
            "gate": "NDA", "p_gate": 0.73, "expected_date": "2027-03-01",
            "if_fails": -80.0, "if_passes": 40.0, "tier": 3, "tier_label": "Tier 3",
            "risk": {}}
    assert "NDA, 73%, Tier 3" in _text(SV.catalyst_rows_html([gate]))
    assert SV.tier_suffix({}) == "" and SV.tier_sentence({}) == ""


def test_the_tier_reads_plainly_for_a_graded_and_an_ungraded_company(ki):
    assert ki["_tier_words"](R.grade("PRAX")) == "Tier 3, exclude from directional signals"
    assert ki["_tier_words"](R.grade("ZZZZ")) == "not graded by the model audit of 2026-12-18"
    assert ki["_tier_words"](None) == ""
    assert ki["_tier_note"]({"tier": R.grade("NBIX")}, "sum of the parts, today") == (
        "sum of the parts, today · Tier 2")
    assert ki["_tier_note"]({}, "sum of the parts, today") == "sum of the parts, today"
    ungraded = ki["_ki_tier"](_rated_for("ZZZZ", 100.0, 50.0, 80.0, 120.0))
    assert ungraded["rated"] is False and ungraded["sentence"] == (
        "The model audit did not grade this company, so its value carries no call.")
    assert ungraded["fact"] == "tier: not graded by the model audit of 2026-12-18; not rated"
    assert ki["_ki_tier"]({"ok": True, "rating": "Buy"}) == {
        "label": "", "grade": "", "rated": True, "why": "", "sentence": "", "fact": ""}


def test_the_desk_tools_past_call_keeps_the_recorded_call_beside_the_shown_one():
    import mcp_tools as T
    calls = [{"as_of": "2026-12-22", "ticker": "NBIX", "fair_value": 161.27,
              "price": 160.06, "rating": "Buy", "tier": 2, "tier_label": "Tier 2",
              "rating_shown": "Hold"}]

    def fetch(method, path, params, body):
        return (200, calls) if path == "/calls/NBIX" else (404, {"detail": "none"})
    out = T.call("lens_as_of", {"ticker": "NBIX", "date": "2026-12-23"}, fetch)
    call = out["call_on_or_before"]
    assert (call["rating"], call["rating_shown"], call["tier_label"]) == ("Buy", "Hold",
                                                                         "Tier 2")
    assert "rating_shown is the call a page shows" in out["note"]
