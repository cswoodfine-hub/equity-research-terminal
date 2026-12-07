"""P1 on synthetic names: the ranks, the neutral inputs and the capped weights.

    cd backend && ER_TOOL_WATCH_MINUTES=0 .venv/bin/python -m pytest ../research/edge/test_portfolio.py
"""

import importlib.util
import pathlib

import pytest

_spec = importlib.util.spec_from_file_location(
    "portfolio", pathlib.Path(__file__).resolve().parent / "portfolio.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)


def test_ranks_share_ties_and_read_missing_as_neutral():
    got = P.pct_ranks({"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0, "e": None})
    assert got["a"] == 0.0 and got["d"] == 1.0
    assert got["b"] == got["c"] == pytest.approx(0.5)
    assert got["e"] == 0.5


def _held(n_pharma=12, n_bio=6, n_cg=2):
    rows = []
    for i in range(n_pharma):
        rows.append({"ticker": f"P{i}", "cohort": "pharma", "z": 2.0, "vol": 0.2})
    for i in range(n_bio):
        rows.append({"ticker": f"B{i}", "cohort": "biotech", "z": 0.5 + i / 10, "vol": 0.8})
    for i in range(n_cg):
        rows.append({"ticker": f"C{i}", "cohort": "cellgene", "z": 3.0, "vol": 0.3})
    return rows


def test_the_weights_sum_to_one_inside_every_cap():
    held = _held()
    w = P.weigh(held)
    assert sum(w.values()) == pytest.approx(1.0)
    assert max(w.values()) <= P.CAP + 1e-9 and min(w.values()) >= P.FLOOR - 1e-9
    by = {}
    for r in held:
        by[r["cohort"]] = by.get(r["cohort"], 0) + w[r["ticker"]]
    assert by["pharma"] <= P.COHORT_CAP + 1e-9
    assert by["cellgene"] <= P.CELLGENE_CAP + 1e-9


def test_steadier_and_stronger_names_weigh_more_when_no_cap_binds():
    held = [{"ticker": "A", "cohort": "biotech", "z": 1.0, "vol": 0.5},
            {"ticker": "B", "cohort": "biotech", "z": 1.0, "vol": 0.6},
            {"ticker": "C", "cohort": "pharma", "z": 0.9, "vol": 0.5}] + [
        {"ticker": f"X{i}", "cohort": ("pharma", "biotech")[i % 2], "z": 0.8, "vol": 0.55}
        for i in range(17)]
    w = P.weigh(held)
    assert w["A"] > w["B"] and w["A"] > w["C"]


def test_a_known_bad_input_is_out_of_the_ranks_and_reads_neutral(monkeypatch):
    monkeypatch.setattr(P, "NEUTRAL", {("A", "value"): "data gap"})
    rows = [{"ticker": t, "cohort": "biotech", "street_upside": s, "value_upside": v,
             "momentum": 0.0, "vol": 0.5, "funding": 1.0}
            for t, s, v in (("A", 0.1, 9.0), ("B", 0.2, 0.1), ("C", 0.3, 0.2),
                            ("D", 0.4, 0.3), ("E", 0.5, 0.4))]
    P.score(rows)
    a = next(r for r in rows if r["ticker"] == "A")
    assert a["ranks"]["value"] == 0.5 and a["neutral"] == {"value": "data gap"}
    e = next(r for r in rows if r["ticker"] == "E")
    assert e["ranks"]["value"] == 1.0          # A's 9.0 no longer tops the cohort


_bspec = importlib.util.spec_from_file_location(
    "portfolio_backtest", pathlib.Path(__file__).resolve().parent / "portfolio_backtest.py")
BT = importlib.util.module_from_spec(_bspec)
_bspec.loader.exec_module(BT)


def test_the_backtest_reads_only_balance_sheets_public_by_the_day():
    hist = [("2026-03-01", "2025-12-31", 30.0),      # a year end, public 90 days on
            ("2026-07-30", "2026-05-31", 10.0)]      # a quarter, public 60 days on
    assert BT.funding_on(hist, "2026-02-28") == (0.5, None, False)
    assert BT.funding_on(hist, "2026-06-30") == (0.67, 30.0, True)
    assert BT.funding_on(hist, "2026-07-31") == (0.0, 10.0, True)
    assert BT.funding_on([("2026-01-01", "2025-09-30", None)], "2026-02-01")[0] == 1.0


def test_the_backtest_months_and_closes_on_or_before_a_day():
    ends = BT.month_ends()
    assert ends[0] == "2025-11-30" and ends[-1] == "2026-11-30" and len(ends) == 13
    s = {"days": ["2026-01-02", "2026-01-05"], "close": [10.0, 11.0], "vol": [1, 1]}
    assert BT.close_on(s, "2026-01-04") == (10.0, 0)
    assert BT.close_on(s, "2026-01-01") == (None, None)


_fspec = importlib.util.spec_from_file_location(
    "forecast_set", pathlib.Path(__file__).resolve().parent / "forecast_set.py")
FS = importlib.util.module_from_spec(_fspec)
_fspec.loader.exec_module(FS)


def test_a_smile_fit_counts_only_where_it_can_be_the_readouts_own():
    base = {"read_on": "2026-12-04", "ticker": "Q", "e2": "2027-05-15", "version": 2,
            "q_smile": 0.33, "q_smile_interval": (0.30, 0.35), "gap": 0.39}
    assert FS.smile_counts(base, [base])
    assert not FS.smile_counts({**base, "q_smile": 0.98}, [base])          # at the bound
    assert not FS.smile_counts({**base, "q_smile_interval": (0.1, 0.9)}, [base])
    assert not FS.smile_counts({**base, "gap": 0.002}, [base])             # cannot move it
    twin = {**base, "catalyst_id": 2}
    assert not FS.smile_counts(base, [base, twin])                         # shared expiry


def test_the_recalibration_and_the_evidence_file():
    assert FS.recalibrated(0.58) == pytest.approx(0.81, abs=0.01)
    e1 = FS.evidence()
    assert e1[1617] == 0.50 and e1[932] == 0.95 and len(e1) == 21
