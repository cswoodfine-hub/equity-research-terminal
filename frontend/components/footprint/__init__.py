"""A bidirectional Streamlit component: the Footprint tab's globe, map, table and fact sheet.

One iframe holds the whole tab. The payload of ``GET /companies/{t}/footprint`` arrives
once, whole, and every choice of view, medicine, filter and place is worked out by
``core.js`` inside the frame, so a click never waits for the server. The frame fits itself
to the room the window leaves under the terminal's bar and fetches nothing: the map
libraries and the outlines are files beside it (``vendor/``).

Python hears two things only. ``{"action": "open", "ticker", "nonce"}`` opens another
company that uses the same plant. ``{"action": "goto", "ticker", "tab", "asset", "nonce"}``
opens a tab of this company on one medicine. The nonce makes a repeat of the same action a
fresh value.

The payload comes from the API's own JSON, so it carries no NaN and no numpy scalar; the
digest is taken with ``allow_nan=False`` and fails here, not inside the frame, if that ever
stops being so. The frame redraws only when the digest moves: a render message is also sent
when nothing but its size has changed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("footprint", path=str(_DIR))

# The first height, for the moment before the frame has measured the window, and for a page
# it cannot measure.
HEIGHT = 760


def digest(page: dict) -> str:
    """Twelve hex characters of the payload's canonical JSON."""
    blob = json.dumps(page, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def footprint(page: dict, *, tokens: dict, openable, key: str = "footprint"):
    """Draw the tab for the payload ``page`` and return the frame's last action, or None
    before the first. ``tokens`` is the map of custom properties the frame sets on its own
    root, and ``openable`` the tickers a shared plant may link to. The key is fixed, so
    another company redraws the frame rather than mounting a second one."""
    return _component(page=page, digest=digest(page), tokens=dict(tokens),
                      openable=list(openable), height=HEIGHT, key=key, default=None,
                      tab_index=0)
