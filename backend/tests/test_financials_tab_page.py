"""The Financials tab's Streamlit side: what it hands the frame, what a failed read costs,
and what it falls back to. Offline, with the API's answers stood in."""

from __future__ import annotations

import pathlib
import sys

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONTEND))

import financials_tab_page as page        # noqa: E402
import financials_tab_view as view        # noqa: E402


def line(key, values, **over):
    return {"key": key, "label": key, "unit": "USD", "role": "", "note": None,
            "cells": [{"value": v, "derived": False} for v in values], **over}


def statements(basis="quarterly", has_interim=True):
    ends = ["2026-09-30", "2026-06-30"]                       # the API gives the newest first
    periods = [{"label": "Q3 26", "period_end": ends[0], "months": 3},
               {"label": "Q2 26", "period_end": ends[1], "months": 3}]
    return {"ticker": "AAA", "name": "Alpha", "currency": "USD", "basis": basis,
            "has_interim": has_interim, "trend": None, "statements": {
                "income": {"periods": periods, "base": {"values": [20.0, 10.0]},
                           "lines": [line("Revenues", [20.0, 10.0]), line("Nothing", [None, None])]}}}


ANSWERS = {
    "statements?basis=quarterly": statements(),
    "statements?basis=annual": statements("annual"),
    "financials-tab": {"ticker": "AAA", "name": "Alpha", "products": {}, "year": None, "guidance": [],
                       "expected_eps": [{"period": "FY2026", "value": 1.5, "as_of": "2026-12-17", "note": None}],
                       "reports": {"2026-09-30": {"form": "10-Q", "filed": "2026-11-04", "url": "https://sec.example/q"},
                                   "2026-06-30": {"form": "10-Q", "filed": "2026-08-04", "url": "javascript:alert(1)"}},
                       "group": {"engine": "biotech", "clinical": True, "count": 3, "measures": {"run": [["AAA", 20]]}}},
    "report": {"report": {"reported_on": "2026-10-29"}, "history": [{"eps": 1}], "sentence": ["EPS beat."]},
    "cashflow": {"net_debt": -5.0, "inputs": {}}, "runway": {"stage": "clinical"},
}


def api(broken=()):
    def get(api_base, path, timeout=30):
        name = next(n for n in ANSWERS if f"/companies/AAA/{n}" in path)
        if name in broken:
            raise OSError("no answer")
        return ANSWERS[name]
    return get


@pytest.fixture
def drawn(monkeypatch):
    seen = []
    monkeypatch.setattr(page.financials, "show", lambda payload, *, key: seen.append(payload))
    return seen


def test_the_frame_gets_both_bases_oldest_first(drawn):
    assert page.render("http://api", "AAA", api())
    data = drawn[0]
    assert [p[0] for p in data["Q"]["st"]["income"]["p"]] == ["Q2 26", "Q3 26"]
    assert data["Q"]["st"]["income"]["l"][0][4] == [10.0, 20.0]
    assert data["Q"]["st"]["income"]["base"] == [10.0, 20.0]
    assert data["A"] and data["clin"] and data["e"] == "biotech" and data["failed"] == []


def test_a_line_with_no_figure_is_left_out_and_only_a_web_link_is_a_link(drawn):
    page.render("http://api", "AAA", api())
    data = drawn[0]
    assert [ln[0] for ln in data["Q"]["st"]["income"]["l"]] == ["Revenues"]
    assert list(data["Q"]["f"]) == ["2026-09-30"]
    assert data["eps"] == [{"p": "FY2026", "v": 1.5, "d": "2026-12-17", "note": ""}]


def test_one_read_failing_costs_its_own_panel_and_is_named(drawn):
    assert page.render("http://api", "AAA", api(broken=("report",)))
    assert drawn[0]["failed"] == ["the results report"] and drawn[0]["rep"]["history"] == []
    assert drawn[0]["Q"]


def test_with_no_statements_the_caller_draws_the_older_page(drawn):
    assert not page.render("http://api", "AAA", api(broken=("statements?basis=quarterly",
                                                            "statements?basis=annual")))
    assert drawn == []


def test_a_filer_with_no_quarters_has_years_only():
    assert view.basis(statements(has_interim=False), "quarterly", {}) is None
    assert view.basis(statements("annual"), "quarterly", {}) is None
    assert view.basis({}, "annual", {}) is None


def test_a_company_with_nothing_on_file_is_still_a_page():
    data = view.payload({}, {}, {}, {}, {}, {})
    assert data["Q"] is None and data["A"] is None and data["prod"] == {} and data["ytd"] is None
    assert data["ccy"] == "USD" and data["clin"] is False


def test_the_older_page_is_one_setting_away(monkeypatch):
    monkeypatch.delenv("ER_FINANCIALS_PAGE", raising=False)
    assert page.on()
    monkeypatch.setenv("ER_FINANCIALS_PAGE", "0")
    assert not page.on()


# --- in the app -----------------------------------------------------------------------------
from test_company_home import needs_api, opens        # noqa: E402,F401


@needs_api
@pytest.mark.parametrize("setting, older", [("1", False), ("0", True)])
def test_the_tab_draws_the_new_page_or_the_older_one(opens, monkeypatch, setting, older):  # noqa: F811
    monkeypatch.setenv("ER_FINANCIALS_PAGE", setting)
    test = opens("Financials", engine="pharma", ticker="AZN")
    assert ("fin_view_AZN" in test.session_state) is older          # the older page's own control
    assert ("financials_frame" in test.session_state) is not older
