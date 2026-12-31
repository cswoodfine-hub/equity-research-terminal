"""The Catalysts tab, drawn: what can move the share, on one screen (``components/catalysts``).

``catalysts_tab_view`` builds what the frame is given; this is the Streamlit side: the two
reads, the draw, and the one thing the frame asks for, an outcome to record. A result is
recorded through the same routes the older page uses (``/catalysts/{id}/resolve`` and
``/readout-reports/{id}/record``), after the reader has pressed twice. The page this replaced
on 2026-12-29 (``catalysts_page``) is drawn with ``ER_CATALYSTS_PAGE=0``, and wherever its own
read fails.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

import catalysts_page
import catalysts_tab_view as TV
from components import catalysts

FAILED = (urllib.error.URLError, OSError, ValueError)


def on() -> bool:
    return os.getenv("ER_CATALYSTS_PAGE", "1") != "0"


def read(api_base: str, ticker: str) -> tuple:
    """(the view, the tab's second read, why the second failed, the calendar). The second
    read and the calendar cost their own panels only."""
    path = f"/companies/{urllib.parse.quote(ticker)}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        asked = pool.submit(catalysts_page._get_json, api_base, path + "/catalysts/tab")
        dated = pool.submit(catalysts_page._get_json, api_base, path + "/calendar")
        view = catalysts_page.fetch(api_base, ticker)
        try:
            calendar = dated.result()
        except FAILED:
            calendar = None
        try:
            return view, asked.result(), "", calendar
        except FAILED as exc:
            return view, {}, str(exc) or type(exc).__name__, calendar


def takes(data: dict, asked) -> bool:
    """Whether the page offered to record this: only a priced readout it marked, or a held
    report whose study is certain, and only met or missed."""
    if not isinstance(asked, dict) or asked.get("outcome") not in ("met", "missed"):
        return False
    offered = {"resolve": {r["g"].get("rec") for r in data["rows"] if r.get("g")},
               "report": {x["id"] for x in data["reported"] if x["rec"]}}.get(asked.get("do"), set())
    return asked.get("id") is not None and asked["id"] in offered


def record(api_base: str, ticker: str, asked: dict, kit=None) -> bool:
    """Record what the reader confirmed. True where the book took it."""
    if asked["do"] == "resolve":
        path = f"/companies/{urllib.parse.quote(ticker)}/catalysts/{int(asked['id'])}/resolve"
    else:
        path = f"/readout-reports/{int(asked['id'])}/record"
    try:
        got = catalysts_page._post_json(api_base, path, {"outcome": asked["outcome"]})
    except FAILED as exc:
        st.toast(f"The outcome was not recorded: {exc}")
        return False
    catalysts_page._fetch_complete.clear()            # the book moved: read it again
    said = kit.stake_resolved_note(got) if kit is not None and asked["do"] == "resolve" else ""
    st.toast(said or f"Recorded {asked['outcome']}.")
    return True


def render(api_base: str, ticker: str, kit=None, moved=None) -> bool:
    """Draw the page. False where the view could not be read or the model was not, so the
    caller can draw the older page. ``moved`` is called once an outcome is recorded, for the
    caller's own caches."""
    try:
        view, extra, failed, calendar = read(api_base, ticker)
    except FAILED:
        return False
    if not view or not view.get("model_ok"):
        return False
    data = TV.payload(view, extra, kit, failed, calendar)
    held = "_catalysts_recorded"
    asked = catalysts.show(data, key="catalysts_frame", done=st.session_state.get(held))
    if isinstance(asked, dict) and asked.get("nonce") and asked["nonce"] != st.session_state.get(held):
        st.session_state[held] = asked["nonce"]
        if takes(data, asked) and record(api_base, ticker, asked, kit) and moved is not None:
            moved()
        st.rerun()
    return True
