"""The Portfolio tab on one screen, as one component (docs/design/portfolio-tab.md).

``state.js`` holds the data, the reader's choices and the years the page runs over, ``core.js``
the arithmetic and wording, ``charts.js`` the drawings, ``panels.js`` the two sides,
``sheets.js`` what opens over them, ``main.js`` the clicks and ``frame.js`` Streamlit's
protocol and the height. Both sides come in the payload, so a change of side, shape or list is
drawn here and asks Python for nothing. Tested by ``node --test`` (frontend/tests/portfolio).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import streamlit.components.v1 as components

_component = components.declare_component("portfolio", path=str(Path(__file__).resolve().parent))


def show(payload: dict, *, key: str, opened: Optional[dict] = None) -> None:
    """Draw one company's page from ``portfolio_tab_view.payload``. ``opened`` names the drug
    whose card to open, ``{"id", "nonce"}``, acted on once for each nonce."""
    _component(data=payload, open=opened, key=key, default=None)
