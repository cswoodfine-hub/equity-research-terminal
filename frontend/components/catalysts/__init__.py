"""The Catalysts tab on one screen, as one component (docs/design/catalysts-tab.md).

``core.js`` is the words and the arithmetic with no page behind them, ``panels.js`` the panels,
``sheet.js`` everything on one readout, ``main.js`` the clicks, ``frame.js`` Streamlit's
protocol and the height. A company is one payload, so choosing and filtering ask Python for
nothing. Recording an outcome does: the frame's value is then what to record. Tested by
``node --test`` (frontend/tests/catalysts).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("catalysts", path=str(Path(__file__).resolve().parent))


def show(payload: dict, *, key: str, done: str | None = None):
    """Draw one company's page from ``catalysts_tab_view.payload``. The answer is None, or the
    outcome the reader asked to have recorded: {"do", "id", "outcome", "nonce"}. ``done`` is the
    nonce last dealt with, which frees the buttons again."""
    return _component(data=payload, done=done, key=key, default=None)
