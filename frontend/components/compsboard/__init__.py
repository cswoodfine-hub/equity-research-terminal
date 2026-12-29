"""The Comps tab on one screen, as one component (docs/design/comps-tab.md).

Four pages: Companies, Indications, Disease areas and Pipelines. ``kit.js`` is words and
figures, ``state.js`` what the board knows, ``charts.js`` the drawings, ``panels.js`` and
``pages.js`` the pages, ``main.js`` the clicks and the asking, ``frame.js`` Streamlit's
protocol and the height. Every multiple, median and implied value is worked out by the
comparables component's own ``core.js``, which this frame imports by the address Streamlit
serves it at, so ``compsval`` is imported here to register it. Tested by ``node --test``
(frontend/tests/compsboard).

The frame says three things, each with a nonce: ``{"action": "focus", "ticker"}`` for a new
company, ``{"action": "open", "tab", "ind", "end", "need"}`` for figures it does not hold,
and ``{"action": "drug", "ind", "asset", "name"}`` for the full card of one drug.
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

from components import compsval  # noqa: F401  registers the core.js main.js imports

_component = components.declare_component("compsboard", path=str(Path(__file__).resolve().parent))


def show(payload: dict, *, key: str):
    """Draw the board from ``comps_tab_view``; the last thing the frame said, or None."""
    return _component(data=payload, key=key, default=None)
