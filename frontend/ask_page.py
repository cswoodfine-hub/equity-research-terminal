"""The Ask tab, drawn: questions worth asking, a box, and an answer that shows its reads.

``components/askboard`` draws the screen from three things this module fetches and passes on:
the opening questions (``GET /ask/board``), the conversation, and whether a model key is set.
Nothing here computes a figure or words one.

The opening screen needs a dozen of the book's reads, some of them slow the first time each
day, so the page does not wait for them: the frame says when it can be seen and they are read
then. The whole tab is one fragment, so asking redraws this tab and not the other eleven.

The conversation is kept per company in the session, under the key the Trading tab's box
uses, so it is one conversation in both places. The older box (``streamlit_app._ask_tab``)
still stands on the Strategy page, beside the Trading board, and here with ``ER_ASK_BOARD=0``.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st
from streamlit.errors import StreamlitAPIException

import revision

BOARD_S = 90         # the longest an opening screen is waited for
ANSWER_S = 300
QUESTION_CHARS = 2000


def on() -> bool:
    return os.getenv("ER_ASK_BOARD", "1") != "0"


def _get(api_base: str, path: str, timeout: int = 20):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _post(api_base: str, path: str, body: dict):
    request = urllib.request.Request(
        api_base.rstrip("/") + path, method="POST", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=ANSWER_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


class _Incomplete(Exception):
    """Carries a board some of whose reads had not come back out of the cached function: an
    exception is never cached, so it is shown once and asked for again."""

    def __init__(self, payload: dict):
        super().__init__("incomplete board")
        self.payload = payload


@st.cache_data(ttl=300, show_spinner=False)
def _whole_board(api_base: str, ticker: str, book=None) -> dict:
    payload = _get(api_base, f"/ask/board?ticker={urllib.parse.quote(ticker)}", BOARD_S)
    if not payload.get("complete"):
        raise _Incomplete(payload)
    return payload


def board(api_base: str, ticker: str) -> dict:
    """The opening screen, or one that says it could not be read."""
    try:
        return _whole_board(api_base, ticker, revision.current(api_base))
    except _Incomplete as exc:
        return exc.payload
    except (urllib.error.URLError, OSError, ValueError):
        return {"ticker": ticker, "failed": True, "cards": [], "coverage": []}


def _history(turns: list) -> list:
    out = []
    for turn in turns:
        out.append({"role": "user", "text": turn["q"]})
        if turn.get("ok"):
            out.append({"role": "assistant", "text": turn["answer"]})
    return out


def _again() -> None:
    try:
        st.rerun(scope="fragment")
    except StreamlitAPIException:                # clicked before the page had finished
        st.rerun()


@st.fragment
def _draw(api_base: str, ticker: str, name: str) -> None:
    from components import askboard
    turns = st.session_state.setdefault(f"ask_turns_{ticker}", [])
    held = st.session_state.get("_ask_board") or {}
    try:
        status = _get(api_base, "/ask/status")
    except (urllib.error.URLError, OSError, ValueError):
        status = {}
    asked = askboard.show(ticker, name, status=status, turns=turns, key="askboard",
                          board=held if held.get("ticker") == ticker else None)
    if (not isinstance(asked, dict) or asked.get("ticker") != ticker
            or asked.get("nonce") == st.session_state.get("_ask_nonce")):
        return
    st.session_state["_ask_nonce"] = asked.get("nonce")
    if asked.get("load"):
        st.session_state["_ask_board"] = board(api_base, ticker)
    elif asked.get("clear"):
        turns.clear()
    elif isinstance(asked.get("ask"), str) and asked["ask"].strip():
        question, card = asked["ask"].strip()[:QUESTION_CHARS], asked.get("card")
        try:
            got = _post(api_base, "/ask", {
                "question": question, "history": _history(turns), "ticker": ticker,
                "name": name, "page": "ask", "card": card})
        except (urllib.error.URLError, OSError, ValueError) as exc:
            got = {"ok": False, "reason": f"The API did not answer: {exc}"}
        turns.append({"q": question, "card": card, **got})
    else:
        return
    _again()


def render(api_base: str, ticker: str, name: str) -> bool:
    """Draw the tab. False where it is switched off, so the caller draws the older box."""
    if not (on() and ticker):
        return False
    _draw(api_base, ticker, name)
    return True
