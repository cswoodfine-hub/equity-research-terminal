"""The Universe tab's Streamlit side (frontend/universe_page.py): what it hands the frame,
what it does with a click, and what it falls back to. Run offline on the saved read."""

from __future__ import annotations

import json
import os
import pathlib
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "universe" / "command_AZN.json"
BASE = os.getenv("ER_API_BASE", "http://localhost:8000")

_PAGE = '''
import json, sys
sys.path.insert(0, {frontend!r})
import streamlit as st
import universe_page as UP
from components import universeboard
payload = json.loads(open({fixture!r}).read())
seen = st.session_state.setdefault("seen", [])
reads = st.session_state.setdefault("reads", [])

def show(board, card=None, *, stamp, key):
    seen.append((stamp, card, len(board["order"]), list(board["waiting"])))
    return st.session_state.get("asked")

def get(api_base, path, revision=None):
    reads.append(path)
    if path.endswith("/stakes"):
        return {{"priced": []}}
    if path == "/runway":
        return []
    raise OSError("not on file")

universeboard.show = show
UP.fetch = lambda api_base, ticker, part="all": payload
UP._get = get
UP.revision.current = lambda api_base: 1
{tweak}
UP.render("http://api.invalid", "AZN", "pharma")
'''


@pytest.fixture(autouse=True)
def the_board(monkeypatch):
    monkeypatch.delenv("ER_UNIVERSE_BOARD", raising=False)
    # The scripts below replace the page's own reads; the module is as it was afterwards.
    import sys
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    import universe_page as UP
    from components import universeboard
    for owner, name in ((UP, "fetch"), (UP, "_get"), (UP, "card_payload"), (UP, "_buildable"),
                        (UP, "_command"), (UP.revision, "current"), (universeboard, "show")):
        monkeypatch.setattr(owner, name, getattr(owner, name))


def _page(tweak="", **state):
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_string(_PAGE.format(frontend=str(FRONTEND), fixture=str(FIXTURE),
                                            tweak=tweak), default_timeout=60)
    for k, v in state.items():
        test.session_state[k] = v
    test.run()
    assert not test.exception, test.exception
    return test


def test_the_frame_is_handed_the_whole_group_and_no_card():
    test = _page()
    read = json.loads(FIXTURE.read_text())
    stamp, card, n, waiting = test.session_state["seen"][-1]
    assert (card, n, waiting) == (None, len(read["companies"]), [])
    assert not [p for p in test.session_state["reads"] if "forecast" in p]   # none until a card opens


def test_a_click_is_read_once_and_leaves_the_board_as_it_was():
    test = _page("UP.card_payload = lambda api, t: reads.append('card ' + t) or {'t': t}",
                 asked={"card": "AZN", "nonce": "1"})
    stamps = {row[0] for row in test.session_state["seen"]}
    assert len(stamps) == 1 and test.session_state["seen"][-1][1] == {"t": "AZN"}
    test.run()
    assert test.session_state["reads"].count("card AZN") == 1


def test_a_ticker_outside_the_group_is_not_read():
    test = _page("UP.card_payload = lambda api, t: reads.append('card ' + t) or {'t': t}",
                 asked={"card": "../x", "nonce": "1"})
    assert not [r for r in test.session_state["reads"] if r.startswith("card")]


def test_a_company_whose_value_cannot_be_read_says_so():
    test = _page(asked={"card": "AZN", "nonce": "1"})
    assert test.session_state["seen"][-1][1] == {"t": "AZN", "failed": True}


def test_a_readout_read_that_fails_names_the_company_as_waiting():
    test = _page("real = UP._get\n"
                 "UP._get = lambda a, p, revision=None: None if '/AZN/' in p else real(a, p)")
    assert test.session_state["seen"][-1][3] == ["AZN"]


@pytest.mark.parametrize("tweak", ["UP.BV = None", ""])
def test_the_older_page_stands_in(tweak, monkeypatch):
    """Where the board cannot be built, and where it is switched off."""
    if not tweak:
        monkeypatch.setenv("ER_UNIVERSE_BOARD", "0")
    import universe_page as UP
    monkeypatch.setattr(UP, "BV", UP.BV)
    test = _page(tweak + "\nUP._command = lambda api_base, p: reads.append('older')")
    assert test.session_state["reads"] == ["older"] and test.session_state["seen"] == []


def _api_up() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


@pytest.mark.skipif(not _api_up(), reason=f"API not running at {BASE}")
@pytest.mark.parametrize("ticker", ["AZN", "CRSP"])
def test_live_app_draws_the_board(ticker):
    from streamlit.testing.v1 import AppTest
    test = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=300)
    test.query_params["ticker"] = ticker
    test.run()
    assert not test.exception, test.exception
    frames = [e.proto.component_name for e in test.get("component_instance")]
    assert "components.universeboard.universeboard" in frames or \
        any(name.endswith("universeboard") for name in frames), frames
