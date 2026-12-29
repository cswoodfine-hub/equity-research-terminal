"""The Financials tab on one screen, as one component (docs/design/financials-tab.md).

``core.js`` is the arithmetic with no page behind it, ``panels.js`` the panels, ``main.js``
the clicks and the fitting, ``frame.js`` Streamlit's protocol and the height. Both bases come
in the payload, so a change of view, statement or basis is drawn here and asks Python for
nothing. Tested by ``node --test`` (frontend/tests/financials).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("financials", path=str(Path(__file__).resolve().parent))


def show(payload: dict, *, key: str) -> None:
    """Draw one company's page from ``financials_tab_view.payload``."""
    _component(data=payload, key=key, default=None)
