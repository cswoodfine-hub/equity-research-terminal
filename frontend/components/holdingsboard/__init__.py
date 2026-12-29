"""The Holdings tab on one screen: the reader's account, and a card over the window for a
holding or a trade (docs/design/holdings.md).

The frame draws everything from one payload (``backend/holdings_board.py``) and asks for
nothing more. It says two things back: ``{"lock": true}`` from its Lock button, and
``{"alive": true}`` now and then while the reader moves on it, which keeps the passcode from
locking a page in use. The JavaScript is plain modules, tested by ``node --test``
(frontend/tests/holdingsboard).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("holdingsboard", path=str(_DIR))


def show(board: dict, *, stamp: str, key: str):
    """Draw ``board``; ``stamp`` changes when it does, so a rerun that brings nothing new
    leaves the page as the reader has it."""
    return _component(board=board, stamp=stamp, key=key, default=None)
