"""The Footprint tab: where a company's medicines are made, and what rests on each place.

The Streamlit side of one frame (``components/footprint``), kept out of streamlit_app.py so
that the change there stays the tab and the call. One read, ``GET /companies/{t}/footprint``,
drawn whole by the frame. Display only: nothing here writes, and the value printed beside a
medicine is the one its own page last worked out.

The read is not held. It takes milliseconds, and the registers behind it (``footprint/``)
sit outside the book on purpose, so no stamp of the book would say when they had changed.

Two clicks come back. A company that shares a plant opens on its own Footprint tab, and a
medicine opens on the tab that values it or describes it. Each is acted on once.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

from components import footprint as frame
from components import tokens as TK

TAB = "Footprint"

# An iframe inherits none of the page's custom properties, so the ones the frame's sheet
# reads are handed across by name.
FRAME_TOKENS = {"ground": TK.GROUND, "panel": TK.PANEL, "rule": TK.RULE,
                "rule-strong": TK.RULE_STRONG, "rule-faint": TK.RULE_FAINT,
                "text": TK.TEXT, "muted": TK.MUTED, "up": TK.UP, "down": TK.DOWN,
                "flag": TK.FLAG, "fda": TK.FDA, "font-ui": TK.FONT_UI,
                "font-mono": TK.FONT_MONO, "font-prose": TK.FONT_PROSE}


def read(api_base: str, ticker: str, as_of: str | None = None) -> dict:
    path = f"/companies/{urllib.parse.quote(ticker)}/footprint"
    if as_of:
        path += f"?as_of={urllib.parse.quote(as_of)}"
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def where_to(value, taken) -> dict | None:
    """What a click asks for, as the company and tab to open and the session key that opens
    the medicine on it. None before the first click, and for one already acted on: the
    frame's value stays put, so a rerun caused by anything else carries the same nonce."""
    if not isinstance(value, dict) or value.get("nonce") in (None, taken):
        return None
    ticker, asset = value.get("ticker"), value.get("asset")
    if value.get("action") == "open":
        return {"ticker": ticker, "tab": TAB, "set": {}}
    if value.get("action") == "goto" and value.get("tab") == "Forecast":
        # The card opens on the tab's own pick, so that is set with it, as its list does.
        return {"ticker": ticker, "tab": "Forecast",
                "set": {f"fc_open_{ticker}": {"asset": asset}, f"fc_pick_{ticker}": asset}}
    if value.get("action") == "goto" and value.get("tab") == "Portfolio":
        return {"ticker": ticker, "tab": "Portfolio", "set": {"profile_asset": asset}}
    return None


def render(api_base: str, ticker: str, openable, as_of: str | None = None) -> str | None:
    """Draw the tab for ``ticker``, as things stand or as they stood on ``as_of``. Returns
    why it could not be drawn, or None when it was."""
    try:
        page = read(api_base, ticker, as_of)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return str(exc)
    value = frame.footprint(page, tokens=FRAME_TOKENS, openable=openable)
    go = where_to(value, st.session_state.get("_footprint_nonce"))
    if go is not None:
        st.session_state["_footprint_nonce"] = value["nonce"]
        for key, asked in go["set"].items():
            st.session_state[key] = asked
        # The app applies it before the picker reads its key (universe_page.apply_goto).
        st.session_state["_uv_goto"] = {"ticker": go["ticker"], "tab": go["tab"]}
        st.rerun()
    return None
