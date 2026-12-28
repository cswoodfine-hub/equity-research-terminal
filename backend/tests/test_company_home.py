"""Which engine a company opens on, and which company a search names (company_home.py).

Twenty-five of the 76 companies are on no engine. A link to one opened it and the next
click put the page back on big pharma's first company, and the search box looked only
inside the open engine, so BioMarin and Legend could not be read at all. The app tests
need the API on localhost:8000 (or ER_API_BASE) and are skipped without it.
"""
from __future__ import annotations

import os
import pathlib
import sys
import urllib.error
import urllib.request

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import company_home as CH  # noqa: E402

BOOK = [{"ticker": "ABBV", "name": "AbbVie Inc.", "engine": "pharma"},
        {"ticker": "AZN", "name": "AstraZeneca PLC", "engine": "pharma"},
        {"ticker": "VRTX", "name": "Vertex Pharmaceuticals", "engine": "pharma"},
        {"ticker": "KRYS", "name": "Krystal Biotech, Inc.", "engine": "cellgene"},
        {"ticker": "ALLO", "name": "Allogene Therapeutics, Inc.", "engine": "cellgene"},
        {"ticker": "VKTX", "name": "Viking Therapeutics, Inc.", "engine": "biotech"},
        {"ticker": "ALT", "name": "Altimmune, Inc.", "engine": None},
        {"ticker": "BMRN", "name": "BioMarin Pharmaceutical Inc.", "engine": None}]


@pytest.mark.parametrize("asked, held, opens", [
    (("AZN",), "", "pharma"),                         # a link that names no engine
    (("BMRN",), "pharma", ""),                        # on none: the whole universe
    ((None, None, "KRYS"), "pharma", "cellgene"),     # the link names another engine
    (("VKTX", None, "AZN"), "pharma", "biotech"),     # asked for by a click, ahead of the picker
    (("", None, "BMRN", "AZN"), "", ""),              # the picker, ahead of the address bar
    (("nope", "azn"), "biotech", "pharma"),           # not covered: the next in line
    (("NOPE",), "biotech", "biotech"),
    ((), "cellgene", "cellgene"),                     # nothing in hand: the engine picked
])
def test_the_engine_follows_the_company_in_hand(asked, held, opens):
    assert CH.engine_for(BOOK, asked, held) == opens


@pytest.mark.parametrize("engine, wanted, found", [
    ("pharma", "bmrn", "BMRN"),               # a ticker in full, wherever it sits
    ("pharma", " krys ", "KRYS"),
    ("cellgene", "ALT", "ALT"),               # in full, ahead of a name in the open engine
    ("cellgene", "AL", "ALLO"),               # the open engine's companies come first
    ("pharma", "AL", "VRTX"),                 # by name there, before a ticker elsewhere
    ("", "AL", "ALLO"),
    ("pharma", "biomarin", "BMRN"),           # a name on no engine
    ("biotech", "krystal", "KRYS"),
    ("pharma", "V", "VRTX"),
    ("pharma", "zzz", None), ("pharma", "", None), ("pharma", None, None),
])
def test_a_search_reaches_every_company(engine, wanted, found):
    assert CH.find(BOOK, engine, wanted) == found


# --- in the app -----------------------------------------------------------------------------
def _api_up() -> bool:
    base = os.getenv("ER_API_BASE", "http://localhost:8000")
    try:
        with urllib.request.urlopen(base + "/health", timeout=3):
            return True
    except (urllib.error.URLError, OSError):
        return False


needs_api = pytest.mark.skipif(not _api_up(), reason="API not running on 8000")


@pytest.fixture
def opens(monkeypatch):
    """Opens the app on one tab, with the address and the session keys a test gives.

    The Mac's Streamlit draws every tab on every run. The Universe tab and the Comps
    scorecard read the whole universe, which is most of the time a run takes there, and no
    test that uses this looks at either, so both are left out."""
    from streamlit.testing.v1 import AppTest
    import universe_page
    from test_comps_tab_ui import _patch_button_group_serialisation

    read = urllib.request.urlopen

    def answered(asked, *args, **kwargs):
        if "/comps/valuation" in getattr(asked, "full_url", asked):
            raise urllib.error.URLError("left out of this test")
        return read(asked, *args, **kwargs)

    _patch_button_group_serialisation()
    monkeypatch.setattr(urllib.request, "urlopen", answered)
    monkeypatch.setattr(universe_page, "render", lambda *args, **kwargs: True)

    def go(tab: str, state: dict | None = None, **address):
        test = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=180)
        for key, value in address.items():
            test.query_params[key] = value
        for key, value in {"company_panel": tab, **(state or {})}.items():
            test.session_state[key] = value
        test.run()
        assert not test.exception, test.exception
        return test

    return go


def _at(test) -> tuple:
    """The company, the engine, and what the address bar says of each. A Streamlit version
    apart, AppTest hands a parameter back as a list or as a string."""
    bar = [test.query_params.get(k) for k in ("ticker", "engine")]
    return (test.session_state["company_pick"], test.session_state["engine"],
            *(v[0] if isinstance(v, list) else v for v in bar))


@needs_api
def test_a_company_on_no_engine_opens_from_a_link_and_stays_open(opens):
    test = opens("Financials", engine="pharma", ticker="BMRN")
    assert _at(test) == ("BMRN", "", "BMRN", None)
    test.run()
    assert _at(test) == ("BMRN", "", "BMRN", None) and not test.exception
    # The picker holds the whole universe, and a company on an engine opens that engine.
    picker = test.selectbox(key="company_pick")
    assert {"AZN", "KRYS", "VKTX", "LEGN"} <= set(picker.options)
    picker.set_value("KRYS").run()
    assert _at(test)[:2] == ("KRYS", "cellgene")
    assert "AZN" not in test.selectbox(key="company_pick").options


@needs_api
def test_a_search_opens_it_on_the_tab_the_reader_is_on(opens):
    test = opens("Financials", engine="pharma", ticker="AZN")
    test.text_input(key="global_search").set_value("legend").run()
    assert not test.exception, test.exception
    assert _at(test) == ("LEGN", "", "LEGN", None)
    # Legend has two tabs AstraZeneca has not, so the strip is a new one.
    assert test.session_state["company_panel"] == "Financials"
