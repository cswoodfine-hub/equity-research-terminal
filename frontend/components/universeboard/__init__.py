"""The Universe tab on one screen: the group's board, and a company's card over the window.

The board draws everything it needs from one payload (``universe_board_view.board``). A click
on a company opens its card at once with what the board already holds, and asks Python for
the rest: what comes back is ``{"card": ticker, "nonce": ...}``, which the caller acts on
once, handing the answer in as ``card`` (``company_card_view.card``).

The JavaScript is plain modules, tested by ``node --test`` (frontend/tests/universeboard).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("universeboard", path=str(_DIR))


def show(board: dict, card: dict | None = None, *, stamp: str, key: str):
    """Draw ``board``; ``stamp`` changes when it does, so a rerun that only brings a card
    leaves the board as the reader has it."""
    return _component(board=board, card=card, stamp=stamp, key=key, default=None)
