"""The Comps tab, drawn: four comparisons, each on one screen (``components/compsboard``).

``comps_tab_view`` cuts the reads to what the frame draws; this is the Streamlit side: the
reads, held for as long as the book is the same book, and what the frame asks for. The pages
this replaced on 2026-12-29 are still in ``streamlit_app.py`` and are drawn with
``ER_COMPS_PAGE=0``, and wherever the companies themselves cannot be read.
"""

from __future__ import annotations

import json
import os
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait

import streamlit as st

import comps_tab_view as CV
import revision
from components import compsboard

KEY = "compsval"     # the page's hook for a new company reads this key (streamlit_app.py)
READ_S = 240         # a disease read for the first time after the API starts is slow
WAIT_S = 6           # how long one ask holds the page; what is not back is asked for again


def on() -> bool:
    return os.getenv("ER_COMPS_PAGE", "1") != "0"


def _get(api_base: str, path: str):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=READ_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


@st.cache_data(ttl=600, show_spinner=False, max_entries=4)
def _companies(api_base: str, book) -> tuple:
    got = _get(api_base, "/comps/valuation")
    if not CV.usable(got):
        raise ValueError("the companies came without a scorecard")
    data = CV.companies(got)
    return data, CV.stamp(data)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=400)
def _part(api_base: str, name: str, book) -> dict:
    data = CV.part(name, lambda path: _get(api_base, path))
    return {"data": data, "stamp": CV.stamp(data)}


def read_parts(api_base: str, names: list, book, seconds: float = WAIT_S) -> tuple:
    """({name: part}, [still being read], [failed]). Reads go together. One that outlasts
    ``seconds`` carries on, and its answer is held for the next ask."""
    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
    context = get_script_run_ctx()

    def one(name):
        add_script_run_ctx(ctx=context)
        try:
            return _part(api_base, name, book)
        except Exception:                                        # noqa: BLE001
            traceback.print_exc()                                # one part, not the page
            return None

    if not names:
        return {}, [], []
    pool = ThreadPoolExecutor(max_workers=6)
    asked = {name: pool.submit(one, name) for name in names}
    wait(asked.values(), timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    got = {n: f.result() for n, f in asked.items() if f.done() and not f.cancelled()}
    return ({n: p for n, p in got.items() if p}, [n for n in names if n not in got],
            [n for n, p in got.items() if not p])


def wanted(said) -> list:
    """The parts the frame last asked for, each once, in its order."""
    if not (isinstance(said, dict) and said.get("action") == "open"):
        return []
    return list(dict.fromkeys(n for n in said.get("need") or [] if isinstance(n, str)))[:40]


def render(api_base: str, ticker: str, *, live: bool, drug_dialog) -> bool:
    """Draw the tab. False where the companies could not be read, so the caller can draw
    the older page, which says why. ``drug_dialog(indication, asset, name)`` opens the full
    card of one drug."""
    try:
        _companies(api_base, revision.current(api_base))
    except (OSError, ValueError, KeyError, TypeError):
        traceback.print_exc()
        return False
    _board(api_base, ticker, live, drug_dialog)
    return True


# A fragment: a page opened or a disease read redraws this tab alone. A new company reruns
# the whole page, because the top bar and every other tab follow it.
@st.fragment
def _board(api_base: str, ticker: str, live: bool, drug_dialog) -> None:
    book = revision.current(api_base)
    try:
        data, stamp = _companies(api_base, book)
    except (OSError, ValueError, KeyError, TypeError):
        st.rerun()                                               # the page says why
    said = st.session_state.get(KEY)
    parts, waiting, failed = read_parts(api_base, wanted(said), book)
    said = compsboard.show({"t": ticker, "live": live, "book": book, "stamp": stamp,
                            "companies": data, "parts": parts, "waiting": waiting,
                            "failed": failed}, key=KEY)
    if not (isinstance(said, dict) and said.get("nonce")
            and said["nonce"] != st.session_state.get("_compsval_seen")):
        return
    st.session_state["_compsval_seen"] = said["nonce"]
    if said.get("action") == "drug":
        try:
            drug_dialog(int(said["ind"]), int(said["asset"]), str(said.get("name") or "The drug"))
        except (KeyError, TypeError, ValueError):
            return
    elif said.get("action") == "focus":
        # The hook above the company picker records each request it applies, which it can
        # only do in a whole run.
        to = str(said.get("ticker") or "").strip().upper()
        if to and to != ticker and said["nonce"] != st.session_state.get("_compsval_nonce"):
            st.rerun()
