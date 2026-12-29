"""The year of closes behind the Trading tab's Compare board (backend/trading_universe.py)."""

from __future__ import annotations

import pytest

import db
import trading_universe as U


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "universe.db")
    db.init(path)
    conn = db.get_connection(path)
    days = ["2026-12-01", "2026-12-02", "2026-12-03"]
    for symbol in ("XLV", "XBI"):
        for i, d in enumerate(days):
            conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES (?, ?, ?)",
                         (symbol, d, 100 + i))
    for ticker, closes in (("AAA", {"2026-12-01": 10.0, "2026-12-03": 12.0}),
                           ("BBB", {"2026-12-02": 0.0412}), ("CCC", {})):
        cid = conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)",
                           (ticker, ticker + " Inc")).lastrowid
        for d, c in closes.items():
            conn.execute("INSERT INTO prices (company_id, as_of, interval, close)"
                         " VALUES (?, ?, '1d', ?)", (cid, d, c))
    conn.commit()
    conn.close()
    return path


def test_every_share_is_on_one_calendar_and_a_quiet_day_carries_the_close_before(book):
    out = U.build(book, reader=lambda path, query="": None)
    assert out["days"] == ["2026-12-01", "2026-12-02", "2026-12-03"] and out["xlv"] == [100, 101, 102]
    assert out["co"]["AAA"]["c"] == [10.0, 10.0, 12.0] and out["co"]["AAA"]["px"] == 12.0
    # Before a share's first close there is none, and a share under a dollar keeps its places.
    assert out["co"]["BBB"]["c"] == [None, 0.0412, 0.0412]
    assert out["co"]["CCC"]["px"] is None


def test_the_figures_are_the_reads_own_and_null_where_they_are_not_warm(book):
    cold = U.build(book, reader=lambda path, query="": None)
    assert cold["complete"] is False
    assert {cold["co"]["AAA"][k] for k in ("cap", "beta", "up", "tg", "m")} == {None}

    def read(path, query=""):
        if path == "/screen":
            return [{"ticker": "AAA", "net_margin": 0.21}]
        return {"companies": [{"ticker": "AAA", "market": {"market_cap_usd_m": 5000, "beta": 0.8},
                               "model": {"upside_12m": 0.3, "tier": {"tier": 2}},
                               "street": {"price_target": {"value": 15.0}}}]}
    warm = U.build(book, reader=read)
    a = warm["co"]["AAA"]
    assert warm["complete"] and (a["cap"], a["beta"], a["up"], a["tier"], a["tg"], a["m"]) == \
        (5000, 0.8, 0.3, 2, 15.0, 0.21)
    assert warm["co"]["BBB"]["cap"] is None
