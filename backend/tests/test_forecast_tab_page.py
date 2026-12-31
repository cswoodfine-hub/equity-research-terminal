"""The Forecast tab's Streamlit side (frontend/forecast_tab_page.py): what it hands the
frame, what it does with each thing the page asks, and what it falls back to. Offline."""

from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
HERE = pathlib.Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "forecast_tab" / "CRSP_casgevy.json"
BASE = os.getenv("ER_API_BASE", "http://localhost:8000")

_PAGE = '''
import json, sys, types
sys.path[:0] = [{frontend!r}, {here!r}]
import streamlit as st
import forecast_tab_page as FP
from components import forecasttab
from test_forecast_board_view import _board
raw = json.loads(open({fixture!r}).read())
seen = st.session_state.setdefault("seen", [])
reads = st.session_state.setdefault("reads", [])
did = st.session_state.setdefault("did", [])

def show(board, card=None, file=None, *, stamp, round, key):
    seen.append({{"stamp": stamp, "card": card, "file": file, "late": board["late"],
                  "lost": board["lost"], "others": board["others"]}})
    return st.session_state.get("asked")

def get(api_base, path, book=None):
    reads.append(path)
    for tail, name in (("/whatif", "whatif"), ("/verdict", "verdict"), ("/cash-profile", "cash"),
                       ("preset=price", "price"), ("preset=loe", "loe"),
                       ("/model-changes", "changes"), ("/forecast/3?", "detail")):
        if tail in path:
            return raw[name]
    if path.endswith("/forecast-board"):
        return _board()
    if path.startswith("/catalysts") or path == "/companies":
        return []
    raise OSError("not on file")

forecasttab.show = show
FP._get = get
FP._workbook = lambda api, t, asset, case, nonce: {{"nonce": nonce, "name": "x.xlsx", "b64": "eA=="}}
FP._book = lambda api: 1
FP.revision.current = lambda api_base: 1
say = lambda name: (lambda *a, **k: did.append(name) or "")
kit = types.SimpleNamespace(
    gate_summary=lambda v, d: {{}}, gate_rows=say("rows"), gate_table_html=say("table"),
    gate_lines=lambda s: [], gate_ladder_html=say("ladder"), gate_studies_html=say("studies"),
    lever_span=lambda lever: "1 to 2", medicare_html=say("medicare"), editor=say("editor"),
    importer=say("importer"), curve_shaper=say("curve"), share_shaper=say("share"),
    old_card=say("old card"), more=lambda a, t, k: did.append(k), more_names={{"peers": "Peers"}},
    open_key=lambda t: "fc_open_" + t, unit={{}})
{tweak}
st.session_state["drew"] = FP.render("http://api.invalid", "TEST", [1, 2, 3, 4, 9],
                                     {{9: "Nine  (start one)"}}, kit)
'''


@pytest.fixture(autouse=True)
def the_page(monkeypatch):
    monkeypatch.delenv("ER_FORECAST_PAGE", raising=False)
    # The scripts below replace the page's own reads; the module is as it was afterwards.
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    import forecast_tab_page as FP
    from components import forecasttab
    for owner, name in ((FP, "_get"), (FP, "_workbook"), (FP, "_book"), (FP, "V"),
                        (FP.revision, "current"), (forecasttab, "show")):
        monkeypatch.setattr(owner, name, getattr(owner, name))


def _page(tweak="", **state):
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_string(_PAGE.format(frontend=str(FRONTEND), here=str(HERE),
                                            fixture=str(FIXTURE), tweak=tweak),
                               default_timeout=60)
    for k, v in state.items():
        test.session_state[k] = v
    test.run()
    assert not test.exception, test.exception
    return test


def _last(test) -> dict:
    return test.session_state["seen"][-1]


def test_the_page_is_handed_the_company_and_no_card():
    test = _page()
    last = _last(test)
    assert test.session_state["drew"] is True and last["card"] is None and last["late"] == []
    assert last["others"] == [{"id": 9, "n": "Nine"}]
    assert "fair" in last["lost"]                                    # said, not hidden
    assert not [p for p in test.session_state["reads"] if "/forecast/" in p]


def test_an_opened_asset_is_read_once_and_the_page_stays_as_it_was():
    test = _page(asked={"card": 3, "scenario": "base", "nonce": "1"})
    last = _last(test)
    assert (last["card"]["id"], last["card"]["scenario"]) == (3, "base")
    assert last["card"]["ps"] and last["card"]["inputs"]
    assert len({s["stamp"] for s in test.session_state["seen"]}) == 1
    n = len(test.session_state["seen"])
    test.run()                                             # the same words are not heard twice
    assert len(test.session_state["seen"]) == n + 1


def test_a_moved_slider_comes_back_with_its_own_answer():
    test = _page(asked={"vary": {"id": 3, "scenario": "base", "moved": {"volume": 1.2}},
                        "nonce": "1"})
    card = _last(test)["card"]
    assert card["varied"]["for"] == {"volume": 1.2} and card["varied"]["ps"]
    assert any("/whatif?scenario=base&volume=1.2" in p for p in test.session_state["reads"])


def test_a_slider_put_back_asks_for_nothing():
    test = _page(asked={"vary": {"id": 3, "scenario": "base", "moved": {}}, "nonce": "1"})
    assert "varied" not in _last(test)["card"]
    assert not [p for p in test.session_state["reads"] if "/whatif" in p]


def test_a_case_that_is_not_one_reads_as_the_base():
    test = _page(asked={"card": 3, "scenario": "bull&x=1", "nonce": "1"})
    assert _last(test)["card"]["scenario"] == "base"


def test_a_workbook_is_handed_over_once():
    test = _page(asked={"excel": 3, "scenario": "base", "nonce": "7"})
    assert _last(test)["file"] == {"nonce": "7", "name": "x.xlsx", "b64": "eA=="}
    test.session_state["asked"] = {"closed": True, "nonce": "8"}
    test.run()
    assert _last(test)["file"] is None


def test_editing_opens_the_same_editor_and_the_workbook_coming_back():
    test = _page(asked={"edit": 3, "scenario": "base", "nonce": "1"})
    assert {"editor", "importer"} <= set(test.session_state["did"])
    assert "share" not in test.session_state["did"]


@pytest.mark.parametrize("saved", [True, False])
def test_a_save_closes_the_editor_and_a_click_inside_it_does_not(saved):
    test = _page("st.session_state.setdefault('rev', 1)\n"
                 "FP._book = lambda api: st.session_state['rev']\n"
                 "def editor(*a):\n"
                 "    did.append('editor')\n"
                 "    if len(did) < 3:\n"
                 f"        st.session_state['rev'] += {int(saved)}\n"
                 "        st.rerun()\n"
                 "kit.editor = editor", asked={"edit": 3, "scenario": "base", "nonce": "1"})
    assert ("edit" in test.session_state["fc_tab_TEST"]) is (not saved)


def test_peer_multiples_and_an_asset_with_no_forecast_open_what_they_did():
    assert "peers" in _page(asked={"peers": True, "nonce": "1"}).session_state["did"]
    assert "old card" in _page(asked={"old": 9, "nonce": "1"}).session_state["did"]


def test_an_asset_asked_for_from_another_tab_opens_its_card():
    test = _page(fc_open_TEST={"asset": 3})
    assert _last(test)["card"]["id"] == 3 and _last(test)["card"]["open"].startswith("3-")
    assert "fc_open_TEST" not in test.session_state


def test_an_asset_that_cannot_be_read_says_so():
    test = _page("real = FP._get\n"
                 "def broken(a, p, book=None):\n"
                 "    if '/forecast/3' in p: raise OSError('down')\n"
                 "    return real(a, p, book)\n"
                 "FP._get = broken", asked={"card": 3, "scenario": "base", "nonce": "1"})
    assert _last(test)["card"]["failed"] is True


@pytest.mark.parametrize("tweak", [
    "FP.V = types.SimpleNamespace(READS=FP.V.READS)",                    # cannot be built
    "FP._get = lambda a, p, book=None: {'ok': False}"])                  # no company forecast
def test_the_older_page_stands_in(tweak):
    test = _page(tweak)
    assert test.session_state["drew"] is False and test.session_state["seen"] == []


def test_the_switch(monkeypatch):
    import forecast_tab_page as FP
    assert FP.on()
    monkeypatch.setenv("ER_FORECAST_PAGE", "0")
    assert not FP.on()


def _api_up() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


@pytest.mark.skipif(not _api_up(), reason=f"API not running at {BASE}")
def test_live_app_draws_the_page():
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=300)
    test.query_params["ticker"] = "VRTX"
    test.session_state["_uv_tab_click"] = "Forecast"      # a Streamlit that draws the open tab alone
    test.run()
    try:
        assert not test.exception, test.exception
        frames = [e.proto.component_name for e in test.get("component_instance")]
        assert any(name.endswith("forecasttab") for name in frames), frames
    finally:
        _let_the_reads_land("VRTX")


def _let_the_reads_land(ticker: str) -> None:
    """Wait for what the page asked and did not wait for. It is drawn after ``BOARD_S`` with
    the slow reads still running, and on an API that has just started those take minutes:
    left behind, they held up the next file's page past its own limit
    (``test_forecast_tab_ui``, GitHub's run of 2026-12-29). An API that is warm answers at
    once. Nothing is tested here, so a read that fails is passed over."""
    import forecast_tab_view as V
    for read in V.READS.values():
        try:
            with urllib.request.urlopen(f"{BASE}/companies/{ticker}/{read}", timeout=300) as r:
                r.read()
        except (urllib.error.URLError, OSError):
            continue
