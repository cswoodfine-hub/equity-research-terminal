"""The Ask tab's Streamlit side (frontend/ask_page.py), and what its frame draws."""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import desk_chat
from test_ask_board import TODAY, saved
import ask_board

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
NODE = shutil.which("node")
JS = "frontend/tests/askboard/*.test.mjs"

_PAGE = '''
import sys
sys.path.insert(0, {frontend!r})
import streamlit as st
import ask_page as AP
from components import askboard
log = st.session_state.setdefault("log", [])

def show(ticker, name, *, board, turns, status, key):
    log.append(("show", ticker, bool(board), len(turns)))
    return st.session_state.get("said")

def get(api_base, path, timeout=20):
    log.append(("get", path))
    if path == "/ask/status":
        return {{"ready": True}}
    if {down!r}:
        raise OSError("no API")
    return {{"ticker": "DYN", "cards": [], "complete": {complete!r}}}

def post(api_base, path, body):
    log.append(("post", path, body))
    if {down!r}:
        raise OSError("no API")
    return {{"ok": True, "answer": "Yes.", "steps": []}}

askboard.show, AP._get, AP._post = show, get, post
AP.revision.current = lambda api_base: 1
AP.render("http://api.invalid", "DYN", "Dyne")
'''


@pytest.fixture(autouse=True)
def as_it_was(monkeypatch):
    """The page's own functions are replaced by the script and put back afterwards."""
    monkeypatch.delenv("ER_ASK_BOARD", raising=False)
    if str(FRONTEND) not in sys.path:
        sys.path.insert(0, str(FRONTEND))
    pytest.importorskip("streamlit")
    import ask_page as AP
    from components import askboard
    for owner, name in ((AP, "_get"), (AP, "_post"), (AP.revision, "current"),
                        (askboard, "show")):
        monkeypatch.setattr(owner, name, getattr(owner, name))
    AP._whole_board.clear()
    yield
    AP._whole_board.clear()


def page(down=False, complete=True):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_string(_PAGE.format(frontend=str(FRONTEND), down=down,
                                          complete=complete), default_timeout=30).run()
    assert not at.exception, at.exception
    return at


def say(at, **said):
    at.session_state["log"] = []
    at.session_state["said"] = {"ticker": "DYN", "nonce": said.pop("nonce", 1), **said}
    at.run()
    assert not at.exception, at.exception
    return at.session_state["log"]


def test_the_opening_questions_are_read_only_when_the_frame_asks():
    at = page()
    assert [x for x in at.session_state["log"] if x[0] == "get"] == [("get", "/ask/status")]
    log = say(at, load="DYN")
    assert ("get", "/ask/board?ticker=DYN") in log
    assert log[-1] == ("show", "DYN", True, 0)


def test_a_question_is_asked_once_and_kept_with_its_answer():
    at = page()
    log = say(at, ask=" Is it funded? ", card="funded")
    posts = [x for x in log if x[0] == "post"]
    assert len(posts) == 1
    assert posts[0][2] == {"question": "Is it funded?", "history": [], "ticker": "DYN",
                           "name": "Dyne", "page": "ask", "card": "funded"}
    # Streamlit hands the frame's last word back on every rerun; it is acted on once.
    at.run()
    assert len([x for x in at.session_state["log"] if x[0] == "post"]) == 1
    log = say(at, ask="And then?", nonce=2)
    assert [x for x in log if x[0] == "post"][0][2]["history"] == [
        {"role": "user", "text": "Is it funded?"}, {"role": "assistant", "text": "Yes."}]
    say(at, clear="DYN", nonce=3)
    assert at.session_state["ask_turns_DYN"] == []


def test_a_click_meant_for_the_last_company_is_ignored():
    at = page()
    log = say(at, ask="Is it funded?", ticker="AZN")
    assert not [x for x in log if x[0] == "post"]


def test_the_api_not_answering_is_said_and_nothing_breaks():
    at = page(down=True)
    say(at, load="DYN")
    assert at.session_state["_ask_board"]["failed"] is True
    say(at, ask="Is it funded?", nonce=2)
    turn = at.session_state["ask_turns_DYN"][0]
    assert turn["ok"] is False and "did not answer" in turn["reason"]


def test_a_board_with_a_read_missing_is_shown_and_asked_for_again():
    at = page(complete=False)
    for nonce in (1, 2):
        log = say(at, load="DYN", nonce=nonce)
        assert ("get", "/ask/board?ticker=DYN") in log


def test_the_older_box_is_one_setting_away(monkeypatch):
    import ask_page as AP
    monkeypatch.setenv("ER_ASK_BOARD", "0")
    assert AP.render("http://api.invalid", "DYN", "Dyne") is False


@pytest.fixture(scope="module")
def payloads(tmp_path_factory):
    from test_desk_chat import Scripted
    out = tmp_path_factory.mktemp("ask")
    board = ask_board.board("DYN", saved(), TODAY)
    says = ("Yes, on **$1,134m** of cash. It is enough for 24.1 months, to about 99% of the "
            "way.\n\nThe FDA decides by 21 Jan 2027.\n\nNot in these reads: its own guidance.")
    turn = desk_chat.answer(
        board["cards"][0]["q"], None,
        {"ticker": "DYN", "name": "Dyne", "page": "ask", "card": "funded"}, fetch=saved(),
        conversation_factory=Scripted([{"text": says, "calls": []}]), today=TODAY)
    turn.update(q="Is the next readout funded?", card="funded")
    (out / "board.json").write_text(json.dumps(board))
    (out / "turn.json").write_text(json.dumps(turn))
    return out


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_the_frame_draws_what_the_back_end_sends(payloads):
    assert list(ROOT.glob(JS)), f"no JavaScript tests match {JS}"
    result = subprocess.run([NODE, "--test", JS], cwd=ROOT, capture_output=True, text=True,
                            timeout=300, env={**os.environ, "ER_BOARD_DIR": str(payloads)})
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
