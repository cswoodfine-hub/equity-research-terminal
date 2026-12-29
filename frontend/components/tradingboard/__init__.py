"""The Trading tab's board, as one component (docs/design/trading-tab.md).

``kit.js`` is the arithmetic and drawing every panel shares, ``tree.js`` what a board is (rows
and columns of panels) with no page behind it, ``opportunities.js`` the funnel's panels,
``panels.js`` a company's, ``boards.js`` the ready-made boards, ``main.js`` the clicks, the
moving and the sizing, and ``frame.js`` Streamlit's protocol and the height. Tested by
``node --test`` (frontend/tests/tradingboard).

What comes back is the state the page needs (``open``, ``need``, ``showing``) and the last few
things the reader did (``acts``), each with an id, so an act is taken once however many runs see it.
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component("tradingboard", path=str(Path(__file__).resolve().parent))


def show(payload: dict, *, key: str):
    """Draw the board from ``trading_tab_page``'s payload; the frame's own state comes back."""
    return _component(data=payload, key=key, default=None)
