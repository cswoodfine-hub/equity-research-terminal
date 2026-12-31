"""The pieces a Strategy lab rule is built from (lab_blocks.py)."""

import datetime as dt
import inspect
import json

import pytest

import db
import lab_blocks as L
import signal_test as S


# --- the rule as data -------------------------------------------------------------------
def test_a_rule_gets_every_default_written_in():
    s = L.normalise({"block": "filing_item"})
    assert s == {"block": "filing_item", "params": {"item": "2.02"},
                 "filters": {"cap": "any", "engine": "any", "gap_days": 30,
                             "min_dollar_volume": S.MIN_DOLLAR_VOLUME},
                 "side": "outperform", "horizon": 63}


def test_the_hash_ignores_field_order_and_written_defaults_but_not_a_change():
    a = L.spec_hash({"block": "readout", "side": "outperform"})
    b = L.spec_hash({"horizon": 63, "side": "outperform", "block": "readout",
                     "params": {"phase": "any", "outcome": "positive"}})
    assert a == b and len(a) == 12
    assert L.spec_hash({"block": "readout", "horizon": 21}) != a
    assert L.spec_hash({"block": "readout", "params": {"outcome": "negative"}}) != a
    assert L.spec_hash({"block": "readout", "filters": {"gap_days": 7}}) != a


@pytest.mark.parametrize("bad", [
    None, {}, {"block": "astrology"},
    {"block": "filing_item", "params": {"item": "9.99"}},
    {"block": "price_move", "params": {"pct": 500}},
    {"block": "price_move", "params": {"pct": "lots"}},
    {"block": "readout", "side": "sideways"},
    {"block": "readout", "horizon": 10},
    {"block": "readout", "filters": {"cap": "huge"}},
    {"block": "readout", "filters": {"gap_days": 3}},
])
def test_a_rule_that_cannot_be_measured_is_refused(bad):
    with pytest.raises(ValueError):
        L.normalise(bad)


def test_a_rule_reads_as_a_sentence_built_from_its_fields():
    text = L.words({"block": "price_move", "params": {"direction": "up", "pct": 25},
                    "filters": {"cap": "under $1bn", "engine": "biotech"},
                    "side": "underperform", "horizon": 21})
    assert text.startswith("After a one-day move of 25% or more up")
    assert "under $1bn" in text and "biotech engine" in text
    assert "lags XBI over 21 trading days" in text and text.endswith(".")
    assert "—" not in text


# --- dating ---------------------------------------------------------------------------------
def test_a_filing_before_the_close_enters_at_that_close_and_after_it_the_next():
    # 15:00 New York on a Tuesday is 20:00 UTC in November.
    assert L.known_day("2026-11-17", "2026-11-17T20:00:00Z") == "2026-11-16"
    # 16:30 New York, after the close: the next session.
    assert L.known_day("2026-11-17", "2026-11-17T21:30:00Z") == "2026-11-17"
    # No time on file: the day itself, so the harness enters at the next close.
    assert L.known_day("2026-11-17", None) == "2026-11-17"
    bench = ["2026-11-16", "2026-11-17", "2026-11-18"]
    assert S.entry_day(bench, L.known_day("2026-11-17", "2026-11-17T20:00:00Z")) == "2026-11-17"
    assert S.entry_day(bench, L.known_day("2026-11-17", "2026-11-17T21:30:00Z")) == "2026-11-18"


def test_no_block_reads_a_column_that_is_not_dated():
    for name, finder in L.FINDERS.items():
        text = inspect.getsource(finder)
        for column in S.UNDATED_COLUMNS:
            assert column not in text, f"{name} reads {column}, which carries no date"
    for helper in (L.diluted_shares, L.market_value, L.events):
        text = inspect.getsource(helper)
        for column in S.UNDATED_COLUMNS:
            assert column not in text


def test_every_block_has_a_finder_words_and_a_start_and_says_whether_it_can_be_tested():
    assert set(L.BLOCKS) == set(L.FINDERS)
    for key, b in L.BLOCKS.items():
        assert b["label"] and b["words"] and b["note"] and b["anchor"], key
        dt.date.fromisoformat(b["since"])
        assert isinstance(b["testable"], bool)
    assert not L.BLOCKS["gate_ahead"]["testable"]


# --- the blocks, on a small book ------------------------------------------------------------
@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "lab.db")
    db.init(path)
    conn = db.get_connection(path)
    for t in ("AAA", "BBB", "CCC"):
        conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)", (t, t + " Inc"))
    conn.commit()
    yield conn
    conn.close()


def _filing(conn, cid, acc, filed, title, accepted=None, form="8-K"):
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title,"
                 " accepted_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (cid, form, filed, acc, title, accepted))


def test_the_filing_block_finds_the_item_by_its_label_on_8ks_only(book):
    _filing(book, 1, "a1", "2025-02-03", "Results of operations")
    _filing(book, 1, "a2", "2025-05-05", "Director or officer change, Results of operations",
            "2025-05-05T21:30:00Z")
    _filing(book, 2, "a3", "2025-02-04", "Material agreement signed")
    _filing(book, 3, "a4", "2025-02-04", "Results of operations", form="6-K")
    book.commit()
    got = L.events(book, {"block": "filing_item", "params": {"item": "2.02"}}, prices={})
    assert got["events"] == [{"company_id": 1, "day": "2025-02-03"},
                             {"company_id": 1, "day": "2025-05-05"}]
    officer = L.events(book, {"block": "filing_item", "params": {"item": "5.02"}}, prices={})
    assert [e["company_id"] for e in officer["events"]] == [1]


def test_the_first_event_in_a_gap_is_kept_and_the_rest_counted(book):
    for i, day in enumerate(("2025-01-06", "2025-01-20", "2025-03-10")):
        _filing(book, 1, f"g{i}", day, "Other events")
    book.commit()
    spec = {"block": "filing_item", "params": {"item": "8.01"}}
    gapped = L.events(book, dict(spec, filters={"gap_days": 30}), prices={})
    assert [e["day"] for e in gapped["events"]] == ["2025-01-06", "2025-03-10"]
    assert gapped["left_out"] == {"inside_gap": 1}
    every = L.events(book, dict(spec, filters={"gap_days": 0}), prices={})
    assert len(every["events"]) == 3


def test_a_readout_is_dated_by_its_filing_when_one_is_on_file(book):
    _filing(book, 2, "r1", "2025-06-02", "Other events", "2025-06-02T12:00:00Z")
    book.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date) VALUES ('r1', 2, 'x', 'Phase 3', 'negative', '2025-06-02')")
    book.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date) VALUES ('p1', 3, 'y', 'Phase 2', 'negative', '2025-07-01')")
    book.commit()
    got = L.events(book, {"block": "readout", "params": {"outcome": "negative"}}, prices={})
    assert got["events"] == [{"company_id": 2, "day": "2025-06-01"},
                             {"company_id": 3, "day": "2025-07-01"}]
    p3 = L.events(book, {"block": "readout",
                         "params": {"outcome": "negative", "phase": "3"}}, prices={})
    assert [e["company_id"] for e in p3["events"]] == [2]


def _prices(closes, start=dt.date(2024, 1, 1)):
    days, day = [], start
    while len(days) < len(closes):
        if day.weekday() < 5:
            days.append(day.isoformat())
        day += dt.timedelta(days=1)
    return {"days": days, "close": list(closes), "high": list(closes),
            "low": list(closes), "volume": [1e6] * len(closes)}


def test_a_one_day_move_is_found_at_the_close_it_happened(book):
    prices = {1: _prices([10, 10, 7, 7, 9])}
    down = L.events(book, {"block": "price_move", "params": {"pct": 20}}, prices)
    assert down["events"] == [{"company_id": 1, "day": prices[1]["days"][2]}]
    up = L.events(book, {"block": "price_move",
                         "params": {"pct": 20, "direction": "up"}}, prices)
    assert up["events"] == [{"company_id": 1, "day": prices[1]["days"][4]}]


def test_a_drawdown_fires_once_on_the_way_down_and_again_only_after_recovering(book):
    closes = [100.0] * 260 + [45.0, 40.0, 100.0, 40.0]
    prices = {1: _prices(closes)}
    got = L.events(book, {"block": "drawdown", "params": {"pct": 50},
                          "filters": {"gap_days": 0}}, prices)
    assert [e["day"] for e in got["events"]] == [prices[1]["days"][260],
                                                  prices[1]["days"][263]]


def test_market_value_uses_only_a_share_count_already_public(book):
    prices = {1: _prices([10.0] * 200)}
    shares = {1: (["2024-03-01", "2024-06-01"], [100.0, 200.0])}
    assert L.market_value(prices, shares, 1, "2024-02-15") is None
    assert L.market_value(prices, shares, 1, "2024-04-01") == 1000.0
    assert L.market_value(prices, shares, 1, "2024-07-01") == 2000.0


def test_market_value_counts_the_shares_the_price_is_for(book):
    """GSK's price is for a US-listed share worth two London shares, and its count is of
    London shares, so the count is halved. A company with no ratio is left as filed."""
    gsk, plain = [r["id"] for r in book.execute("SELECT id FROM companies ORDER BY id LIMIT 2")]
    book.execute("UPDATE companies SET ticker = 'GSK' WHERE id = ?", (gsk,))
    for cid in (gsk, plain):
        book.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                     " period_end, value, unit) VALUES (?, 'WeightedAverageDilutedShares', 'Q',"
                     " 2023, '2023-12-31', 100.0, 'shares')", (cid,))
    book.commit()
    shares = L.diluted_shares(book)
    prices = {gsk: _prices([10.0] * 200), plain: _prices([10.0] * 200)}
    assert L.market_value(prices, shares, gsk, "2024-07-01") == 500.0
    assert L.market_value(prices, shares, plain, "2024-07-01") == 1000.0


def test_the_cap_filter_keeps_the_band_and_counts_what_it_cannot_value(book):
    _filing(book, 1, "c1", "2024-07-01", "Other events")
    _filing(book, 2, "c2", "2024-07-01", "Other events")
    _filing(book, 3, "c3", "2024-07-01", "Other events")
    book.commit()
    prices = {1: _prices([10.0] * 200), 2: _prices([10.0] * 200)}
    shares = {1: (["2024-01-01"], [50e6]), 2: (["2024-01-01"], [5e9])}
    got = L.events(book, {"block": "filing_item", "params": {"item": "8.01"},
                          "filters": {"cap": "under $1bn"}}, prices, shares=shares)
    assert [e["company_id"] for e in got["events"]] == [1]
    assert got["left_out"] == {"outside_band": 1, "no_market_value": 1}


def test_an_engine_filter_says_the_engine_is_todays(book):
    _filing(book, 1, "e1", "2024-07-01", "Other events")
    _filing(book, 2, "e2", "2024-07-01", "Other events")
    book.commit()
    got = L.events(book, {"block": "filing_item", "params": {"item": "8.01"},
                          "filters": {"engine": "biotech"}}, prices={},
                   engines_now={1: "biotech", 2: "pharma"})
    assert [e["company_id"] for e in got["events"]] == [1]
    assert any("today" in n for n in got["notes"])


def _register(path, spec, side="underperform", horizon=63):
    cell = json.dumps(spec).replace('"', '""')
    path.write_text("name,rule,side,horizon_days,basis,written,status,note,spec\n"
                    f'r,a rule,{side},{horizon},written_first,2026-01-01,registered,n,"{cell}"\n')


def test_the_harness_measures_a_register_row_through_its_spec(book, tmp_path):
    _filing(book, 1, "s1", "2026-01-05", "Results of operations")
    _filing(book, 2, "s2", "2026-01-06", "Results of operations")
    book.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES "
                 "('XBI', '2026-01-05', 50)")
    book.commit()
    path = tmp_path / "signals.csv"
    spec = {"block": "filing_item", "params": {"item": "2.02"}, "side": "underperform",
            "horizon": 63}
    _register(path, spec)
    db_path = book.execute("PRAGMA database_list").fetchone()["file"]
    out = S.build(db_path, path)
    assert out["signals"][0]["result"]["events"] == 2


def test_a_spec_that_disagrees_with_its_row_is_refused(book, tmp_path):
    book.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES "
                 "('XBI', '2026-01-05', 50)")
    book.commit()
    path = tmp_path / "signals.csv"
    _register(path, {"block": "filing_item", "side": "outperform", "horizon": 63})
    db_path = book.execute("PRAGMA database_list").fetchone()["file"]
    with pytest.raises(ValueError, match="side or horizon"):
        S.build(db_path, path)
