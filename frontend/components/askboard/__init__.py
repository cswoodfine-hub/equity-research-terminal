"""The Ask tab on one screen: a box, questions worth asking with their figure in view, and an
answer whose every figure leads to the read it came from.

What it draws comes from the API: the opening screen from ``GET /ask/board``
(backend/ask_board.py) and each answer from ``POST /ask`` (backend/desk_chat.py), whose
figures ``ask_answer.py`` has traced. The frame marks nothing itself.

It answers with one of ``{"load": ticker}`` once it can be seen, ``{"ask": text, "card": id}``
and ``{"clear": ticker}``, each with the ticker it is about and a nonce, acted on once.

The JavaScript is plain modules, tested by ``node --test`` (frontend/tests/askboard).
"""

from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).resolve().parent
_component = components.declare_component("askboard", path=str(_DIR))


def show(ticker: str, name: str, *, board: dict | None, turns: list, status: dict, key: str):
    """Draw the tab. ``board`` is None until it has been read, ``turns`` the conversation."""
    return _component(ticker=ticker, name=name, board=board, turns=turns, status=status,
                      key=key, default=None)
