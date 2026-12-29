"""The Holdings tab's page: the board where its read answers, the older page where it does
not, and what the frame says back (frontend/holdings_view.py)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

pytest.importorskip("streamlit")
import holdings_lock as L  # noqa: E402

CODE = "4207"            # a test's own, not the one in use
PAGE = f"""
import sys
sys.path.insert(0, {str(ROOT / "frontend")!r})
import streamlit as st
import holdings_view as H
from components import holdingsboard
asked = st.session_state.setdefault("asked", [])
shown = st.session_state.setdefault("shown", [])
def read(base, path):
    asked.append(path)
    if path.endswith("board"):
        got = st.session_state.get("answer", {{"ok": True, "acct": {{"total": 1.0}}}})
        if got == "down":
            raise OSError("no API")
        return got
    return {{}} if path.endswith("journal") else {{"ok": False}}
def show(board, *, stamp, key):
    shown.append(stamp)
H._read = H._read_live = read
holdingsboard.show = show
H.render("http://nowhere.test")
"""


@pytest.fixture(autouse=True)
def the_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_HOLDINGS_LOCK", str(tmp_path / "cache" / "lock.json"))
    monkeypatch.delenv("ER_HOLDINGS_BOARD", raising=False)
    monkeypatch.setattr(L, "ROUNDS", 1000)
    import holdings_view as H
    import streamlit as st
    from components import holdingsboard
    for owner, name in ((H, "_read"), (H, "_read_live"), (holdingsboard, "show")):
        monkeypatch.setattr(owner, name, getattr(owner, name))
    st.cache_resource.clear()
    L.set_code(CODE)


def _page(**state):
    from streamlit.testing.v1 import AppTest
    page = AppTest.from_string(PAGE, default_timeout=20)
    for k, v in state.items():
        page.session_state[k] = v
    page.run()
    assert not page.exception and page.session_state["asked"] == []    # locked: nothing read
    page.text_input[0].input(CODE)
    page.button[0].click().run()
    assert not page.exception, page.exception
    return page


def _locked(page):
    return "Holdings are locked" in " ".join(m.value for m in page.markdown)


def test_the_board_is_the_whole_tab_from_one_read():
    page = _page()
    assert page.session_state["asked"] == ["/portfolio/board"]
    assert len(set(page.session_state["shown"])) == 1 and not page.button    # its own Lock button


@pytest.mark.parametrize("answer", ["down", {}, {"ok": False, "reason": "no key"}])
def test_the_older_page_stands_in_where_the_read_fails(answer):
    page = _page(answer=answer)
    assert page.session_state["shown"] == [] and len(page.session_state["asked"]) > 1
    assert page.button(key="holdings_lock")


def test_the_board_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("ER_HOLDINGS_BOARD", "0")
    page = _page()
    assert page.session_state["shown"] == []
    assert "/portfolio/board" not in page.session_state["asked"]


def test_lock_on_the_board_locks_the_tab_once():
    page = _page()
    page.session_state["holdingsboard"] = {"lock": True, "nonce": "1"}
    page.run()
    assert _locked(page)
    # The frame's last word is still there when the reader comes back, and is not read again.
    page.text_input[0].input(CODE)
    page.button[0].click().run()
    assert not _locked(page)


def test_moving_on_the_board_keeps_it_open_and_never_opens_a_locked_one():
    page = _page()
    now, kept = page.session_state[L.KEY]
    page.session_state[L.KEY] = (now - L.IDLE_S + 60, kept)
    page.session_state["holdingsboard"] = {"alive": True, "nonce": "2"}
    page.run()
    assert not _locked(page) and page.session_state[L.KEY][0] >= now
    page.session_state[L.KEY] = (now - L.IDLE_S - 60, kept)
    page.session_state["holdingsboard"] = {"alive": True, "nonce": "3"}
    page.run()
    assert _locked(page)
