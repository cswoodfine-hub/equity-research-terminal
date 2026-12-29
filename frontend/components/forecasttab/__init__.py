"""The Forecast tab on one screen: the company's forecast, and an asset's card over the window.

The page draws everything it needs from one payload (``forecast_tab_view.board``). A click
on an asset opens its card at once with what the page already holds and asks Python for the
rest; a moved slider, an edit and the workbook are asked for the same way. What comes back is
one plain object with a ``nonce``, which ``forecast_tab_page`` acts on once.

The JavaScript is plain modules, tested by ``node --test`` (frontend/tests/forecasttab).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("forecasttab", path=str(_DIR))


def show(board: dict, card: dict | None = None, file: dict | None = None, *, stamp: str,
         round: int, key: str):
    """Draw ``board``; ``stamp`` changes when it does, so a rerun that only brings a card
    leaves the page as the reader has it. ``round`` counts the drawings, so an answer that
    changed nothing is still heard. ``file`` is a workbook to hand over."""
    return _component(board=board, card=card, file=file, stamp=stamp, round=round,
                      key=key, default=None)
