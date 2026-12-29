"""The company page's one-screen frames, Key insights and Price, and the group's, Themes and Runway,
as one component.

They share a frame because they share everything but what they draw: the type scale that
follows the window, the side panel, the palette, and a height that ends where the window
does. ``page`` says which is drawn. The JavaScript is plain modules, tested by
``node --test`` (frontend/tests/companypage).

What comes back is the last thing the reader asked for, as ``{"want": ..., "nonce": ...}``
or ``{"drawings": [...], "nonce": ...}``; the caller acts on each nonce once.
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("companypage", path=str(_DIR))


def show(page: str, payload: dict, *, key: str):
    """Draw ``page`` ("price", "insights", "themes" or "runway") from ``payload`` and return what was asked."""
    return _component(page=page, **payload, key=key, default=None)
