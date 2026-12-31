"""The Portfolio tab's Streamlit side and the data it hands the frame: one currency, each drug
once, what a failed or slow read costs, and what it falls back to. Offline, with the API's
answers stood in, and then the tab in the app where the API is up."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
import threading

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONTEND))

import portfolio_tab_page as page        # noqa: E402
import portfolio_tab_view as view        # noqa: E402

YEARS = [2026, 2027, 2028, 2029, 2030]


def model(asset, name, marketed, **over):
    return {"asset_id": asset, "name": name, "is_marketed": marketed, "counted": True, "share": 1.0,
            "per_share": 5.0, "pos": 1.0 if marketed else 0.5, "years": YEARS,
            "revenue_share": [1000.0] * 5, "peak_revenue": 1000.0, "peak_year": 2026,
            "loe_year": 2032, "base_revenue": 900.0, "wacc": 0.08, "per_share_success": None,
            "per_share_failure": None, **over}


def answers(**over):
    book = {
        "verdict": {"ok": True, "diluted_shares": 1e9, "modelled": [
                        model(1, "Bigdrug", True), model(2, "NEXT-1", False),
                        model(3, "NEXT-2", True)],
                    "streams": [{"line": "Royalties", "base_revenue": 100.0, "years": YEARS,
                                 "revenue": [100.0] * 5}],
                    "sotp": {"marketed": {"n": 2, "per_share": 10.0},
                             "pipeline": {"n": 1, "per_share": 5.0, "per_share_unrisked": 9.0}}},
        "approvals": {"approvals": [
            {"asset_id": 1, "brand_name": "Bigdrug", "generic_name": "bigdrugmab", "loe": "2032-05-01",
             "approval_date": "2018-01-02", "application_number": "BLA 761000", "revenue": 9e8},
            {"asset_id": 1, "brand_name": "Bigdrug", "generic_name": "bigdrugmab", "loe": "2032-05-01",
             "approval_date": "2016-01-02", "application_number": "BLA 761000", "revenue": 9e8}]},
        "programmes": {"programmes": [
            {"asset_id": 2, "name": "NEXT-1", "phase": "Phase 3", "studies": []},
            {"asset_id": 3, "name": "NEXT-2", "phase": "Phase 3", "studies": []}]},
        "trials": {"trials": []},
        "revenue": {"rows": [{"asset_id": 1, "fiscal_year": 2025, "value": 9e8, "unit": "USD"}],
                    "company_revenue": {"2025": {"value": 1e9, "unit": "USD"}}},
    }
    book.update(over)
    return book


def api(book=None, broken=()):
    names = {v.format(ticker="AAA"): k for k, v in page.READS.items()}
    book = book or answers()

    def get(api_base, path, timeout=30):
        name = names[path]
        if name in broken:
            raise OSError("no answer")
        return book.get(name) or ([] if name == "changes" else {})
    return get


ARGS = dict(name="Alpha", stage="commercial", group=lambda p: p.get("phase") or "unphased",
            build_colours=lambda v: {1: "#4C9A7A"}, areas={}, short={})


def built(book, **over):
    return view.payload(book, ticker="AAA", today=dt.date(2026, 12, 29),
                        **{**{"name": "Alpha", "group": ARGS["group"], "colours": {}, "areas": {},
                              "short": {}}, **over})


@pytest.fixture
def drawn(monkeypatch):
    seen = []

    class Spot:
        def caption(self, words):
            seen.append(words)

        def empty(self):
            return self

        def container(self):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False
    monkeypatch.setattr(page.st, "empty", Spot)
    monkeypatch.setattr(page.st, "session_state", {})
    monkeypatch.setattr(page.portfolio, "show",
                        lambda payload, *, key, opened=None: seen.append((key, payload, opened)))
    return seen


# --- the data -------------------------------------------------------------------------------

def test_every_drug_is_on_the_page_once():
    data = built(answers())
    assert [p["name"] for p in data["products"]] == ["Bigdrug", "NEXT-2"]
    assert [p["name"] for p in data["compounds"]] == ["NEXT-1"]      # NEXT-2 is approved since
    assert data["products"][0]["appr"] == "2016-01-02"               # the earliest approval stands


def test_the_values_are_the_verdicts_own():
    data = built(answers())
    assert data["mk"] == [2, 10.0] and data["pp"] == [1, 5.0, 9.0]
    assert data["products"][0]["ps"] == 5.0 and data["compounds"][0]["pos"] == 0.5
    assert data["products"][0]["fr"] == [1.0] * 5 and data["lines"][0]["fr"] == [0.1] * 5


def test_a_filer_in_another_currency_reads_in_dollars_throughout():
    book = answers()
    book["verdict"]["sotp"]["fx"] = {"currency": "EUR", "rate": 1.2, "as_of": "2026-12-24"}
    data = built(book)
    assert data["fx"] == ["EUR", 1.2, "2026-12-24"]
    assert data["products"][0]["fr"][0] == 1.2 and data["products"][0]["peak"] == 1.2
    assert data["products"][0]["hist"] == {2025: 0.9}                # /revenue is in dollars already
    assert data["products"][0]["ps"] == 5.0                          # so is a value a share


def test_a_peak_is_the_companys_share_with_the_whole_drugs_beside_it():
    book = answers()
    book["verdict"]["modelled"][0].update(share=0.5, peak_revenue=2000.0)
    p = built(book)["products"][0]
    assert p["peak"] == 1.0 and p["whole"] == 2.0
    assert "whole" not in built(answers())["products"][0]


def test_a_product_no_register_dates_says_its_year_is_the_forecasts():
    data = built(answers())
    held = {p["name"]: p for p in data["products"]}
    assert held["Bigdrug"]["loe"] == "2032-05-01" and not held["Bigdrug"].get("vloe")
    assert held["NEXT-2"]["vloe"] == "2032-12-31" and held["NEXT-2"]["vbasis"] == view.OUR_DATE


def test_the_chart_stops_in_the_last_year_every_forecast_reaches():
    book = answers()
    book["verdict"]["modelled"][2].update(years=YEARS[:3], revenue_share=[1.0] * 3)
    assert built(book)["end"] == 2028


def test_a_company_with_nothing_on_file_is_still_a_page():
    data = built({}, stage="clinical")
    assert data["products"] == [] and data["compounds"] == [] and "Nothing on the market" in data["none"]
    json.dumps(data, allow_nan=False)


def test_an_approval_is_found_by_its_application_number():
    approvals = answers()["approvals"]["approvals"]
    assert view.asset_for("BLA761000", approvals) == 1
    assert view.asset_for("NDA000001", approvals) is None and view.asset_for(None, approvals) is None


# --- the page -------------------------------------------------------------------------------

def test_the_frame_is_drawn_once_with_everything(drawn):
    assert page.render("http://api", "AAA", api(), **ARGS)
    [(key, data, opened)] = drawn
    assert key == "portfolio_frame" and data["failed"] == [] and data["waiting"] == [] and opened is None


def test_one_read_failing_costs_its_own_part_and_is_named(drawn):
    assert page.render("http://api", "AAA", api(broken=("payer", "rating")), **ARGS)
    data = drawn[0][1]
    assert data["failed"] == ["Medicare access", "the reliability tier"] and data["tier"] == ""
    assert len(data["products"]) == 2


def test_with_neither_side_readable_the_caller_draws_the_older_page(drawn):
    assert not page.render("http://api", "AAA", api(broken=("approvals", "programmes")), **ARGS)
    assert drawn == []


def test_a_slow_read_is_named_and_fills_in(drawn, monkeypatch):
    monkeypatch.setattr(page, "PATIENCE_S", 0.05)
    held, quick = threading.Event(), api()

    def get(api_base, path, timeout=30):
        if path.endswith("patent-stack"):
            held.wait(5)
        return quick(api_base, path, timeout)
    show = page.portfolio.show

    def shown(payload, *, key, opened=None):
        show(payload, key=key, opened=opened)
        held.set()
    monkeypatch.setattr(page.portfolio, "show", shown)
    assert page.render("http://api", "AAA", get, **ARGS)
    assert [k for k, _, _ in drawn] == ["portfolio_frame_first", "portfolio_frame"]
    assert drawn[0][1]["waiting"] == ["patents and generic filers"] and drawn[1][1]["waiting"] == []


def test_a_first_look_after_a_restart_says_it_is_working(drawn):
    quick = api()

    def get(api_base, path, timeout=30):
        if path.endswith("forecast-verdict"):
            threading.Event().wait(1.2)
        return quick(api_base, path, timeout)
    assert page.render("http://api", "AAA", get, **ARGS)
    assert drawn[0] == "Working out Alpha's products and compounds."
    assert drawn[1][0] == "portfolio_frame"


def test_a_drug_asked_for_elsewhere_opens_once(drawn):
    page.st.session_state["profile_asset"] = 1
    page.render("http://api", "AAA", api(), **ARGS)
    page.render("http://api", "AAA", api(), **ARGS)
    first, again = drawn[0][2], drawn[1][2]
    assert first["id"] == 1 and first == again                      # one nonce, so the frame acts once
    assert "profile_asset" not in page.st.session_state
    page.st.session_state["pending_product"] = "BLA761000"
    page.render("http://api", "AAA", api(), **ARGS)
    assert drawn[2][2]["id"] == 1 and drawn[2][2]["nonce"] != first["nonce"]


def test_the_older_page_is_one_setting_away(monkeypatch):
    monkeypatch.delenv("ER_PORTFOLIO_PAGE", raising=False)
    assert page.on()
    monkeypatch.setenv("ER_PORTFOLIO_PAGE", "0")
    assert not page.on()


# --- in the app -----------------------------------------------------------------------------
from test_company_home import needs_api, opens        # noqa: E402,F401


@needs_api
@pytest.mark.parametrize("setting, older", [("1", False), ("0", True)])
def test_the_tab_draws_the_new_page_or_the_older_one(opens, monkeypatch, setting, older):  # noqa: F811
    monkeypatch.setenv("ER_PORTFOLIO_PAGE", setting)
    test = opens("Portfolio", engine="pharma", ticker="AZN")
    assert ("pf_side_AZN" in test.session_state) is older           # the older page's own control
    assert ("portfolio_frame" in test.session_state) is not older
