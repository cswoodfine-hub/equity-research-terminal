"""Step 7 on synthetic months: the dates, the frozen pairs, and the blind read.

    cd backend && ER_TOOL_WATCH_MINUTES=0 .venv/bin/python -m pytest ../research/edge/test_value_call.py
"""

import datetime as dt
import importlib.util
import pathlib

import pytest

import db

_spec = importlib.util.spec_from_file_location(
    "value_call", pathlib.Path(__file__).resolve().parent / "value_call.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

D = dt.date


def test_a_month_is_logged_only_once_its_return_has_ended():
    assert V.month_ends(V.FIRST, D(2026, 12, 31)) == []
    assert V.month_ends(V.FIRST, D(2027, 1, 1)) == [D(2026, 11, 30)]
    assert V.month_ends(V.FIRST, D(2027, 3, 1)) == [D(2026, 11, 30), D(2026, 12, 31),
                                                    D(2027, 1, 31)]
    assert V.next_month_end(D(2027, 1, 31)) == D(2027, 2, 28)


def test_the_call_is_the_newest_within_a_week_and_the_scheduled_row_wins():
    rows = [{"ticker": "A", "as_of": "2026-11-20", "source": "scheduled"},   # too old
            {"ticker": "B", "as_of": "2026-11-27", "source": "scheduled"},
            {"ticker": "B", "as_of": "2026-11-30", "source": "terminal"},
            {"ticker": "B", "as_of": "2026-11-30", "source": "scheduled"},
            {"ticker": "C", "as_of": "2026-12-01", "source": "scheduled"}]   # after
    got = V.newest_within(rows, D(2026, 11, 30), "as_of")
    assert set(got) == {"B"}
    assert got["B"]["as_of"] == "2026-11-30" and got["B"]["source"] == "scheduled"


def test_a_lens_is_read_against_its_own_rerun_and_is_the_book_where_it_is_silent():
    # Sanofi on 7 December: the rerun read 72.61 against 55.80 stated.
    row = {"book": 55.80, "recompute_base": 72.61, "l2_beta_cap": 72.61 * 1.02,
           "l1_erosion": None}
    assert V.lens_value(row, "l2_beta_cap") == pytest.approx(55.80 * 1.02)
    assert V.lens_value(row, "l1_erosion") == 55.80
    # A lens added later (L5) is absent, not the book, on rows logged before it.
    assert V.lens_value(row, "l5_mid") is None


def test_fama_macbeth_and_the_placebo():
    got = V.fama_macbeth([0.1, 0.2, 0.3])
    assert got["mean_ic"] == pytest.approx(0.2)
    assert got["t"] == pytest.approx(0.2 / (0.1 / 3 ** 0.5))
    xs = list(range(20))
    months = [(xs, [x * 1.0 for x in xs])] * 3          # a perfect ranking
    p = V.placebo(months, 1.0, reps=200)
    assert p["p"] == pytest.approx(1 / 201)
    assert V.placebo(months, 1.0, reps=200) == p          # seeded: the same every time


def test_the_read_and_the_draw_refuse_before_their_dates():
    assert "refused" in V.read(D(2028, 10, 30))
    assert "refused" in V.draw12(D(2027, 11, 30))


def _book(tmp_path, names=12):
    path = str(tmp_path / "vc.db")
    db.init(path)
    conn = db.get_connection(path)
    days = {"2026-11-27": 1.0, "2026-11-30": 1.0, "2026-12-31": None}
    for i in range(names):
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     (i + 1, f"T{i}", f"Co {i}"))
        for day, _ in days.items():
            close = 100.0 if day != "2026-12-31" else 100.0 + i     # T11 returns most
            conn.execute("INSERT INTO prices (company_id, as_of, interval, close) "
                         "VALUES (?, ?, '1d', ?)", (i + 1, day, close))
    for day, close in (("2026-11-30", 50.0), ("2026-12-31", 51.0)):
        conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) "
                     "VALUES ('XBI', ?, ?)", (day, close))
    conn.commit()
    return conn


def test_a_month_freezes_each_companys_gap_and_its_return_less_xbi(tmp_path):
    conn = _book(tmp_path)
    calls = [{"ticker": f"T{i}", "as_of": "2026-11-30", "price_date": "2026-11-27",
              "price": 100.0, "fair_value": 100.0 + 5 * i, "cohort": "biotech",
              "source": "scheduled"} for i in range(12)]
    calls.append({"ticker": "T0", "as_of": "2026-11-30", "price_date": "2026-11-27",
                  "price": 100.0, "fair_value": None, "source": "terminal"})
    assert V.ready(conn, D(2026, 12, 31))
    lines = V.build_month(conn, D(2026, 11, 30), calls, [])
    [book] = lines[:1]
    assert book["forecaster"] == "book" and book["n"] == 12 and book["counts"]
    t3 = next(p for p in book["pairs"] if p[0] == "T3")
    assert t3[1] == pytest.approx(0.15)
    assert t3[2] == pytest.approx(0.03 - 0.02)            # 3% less XBI's 2%
    # No lens rows on file: the lenses log empty months that do not count.
    assert all(not l["counts"] for l in lines[1:])
    assert not V.ready(conn, D(2027, 1, 31))
