"""The passcode in front of the Holdings tab (frontend/holdings_lock.py)."""

import os
import stat
import subprocess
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
def read(base, path):
    st.session_state["asked"] = st.session_state.get("asked", 0) + 1
    return {{}} if path.endswith("journal") else {{"ok": False}}
H._read = H._read_live = read
H.render("http://nowhere.test")
"""


@pytest.fixture(autouse=True)
def lock_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_HOLDINGS_LOCK", str(tmp_path / "cache" / "lock.json"))
    monkeypatch.setattr(L, "ROUNDS", 1000)
    import streamlit as st
    st.cache_resource.clear()


def _page():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_string(PAGE, default_timeout=20).run()


def _enter(page, code):
    page.text_input[0].input(code)
    return page.button[0].click().run()


def _asked(page):
    return page.session_state["asked"] if "asked" in page.session_state else 0


def _text(page):
    return " ".join(m.value for m in page.markdown)


def test_the_file_holds_a_salted_hash_for_its_owner_alone():
    L.set_code(CODE)
    first = L.path().read_text()
    # The file keeps a salt, a count and a hash, and none of them is the passcode. Whole
    # values, not digits: a random hash holds any four given digits about once in 700.
    assert set(L.stored()) == {"salt", "rounds", "hash"}
    assert CODE not in map(str, L.stored().values()) and len(L.stored()["hash"]) >= 40
    assert stat.S_IMODE(os.stat(L.path()).st_mode) == 0o600
    L.set_code(CODE)
    assert L.path().read_text() != first
    assert L.matches(CODE, L.stored()) and not L.matches("4208", L.stored())
    with pytest.raises(ValueError):
        L.set_code("123")


@pytest.mark.parametrize("text", [None, "", "{}", '{"salt": "zz", "rounds": 1, "hash": "a"}',
                                  '{"salt": "aa", "rounds": 1, "hash": ""}', "[]"])
def test_no_passcode_on_file_is_locked(text):
    if text is not None:
        L.path().parent.mkdir(parents=True)
        L.path().write_text(text)
    assert L.stored() is None and not L.matches("", L.stored())
    page = _page()
    assert not page.exception and not page.text_input and _asked(page) == 0
    assert "No passcode is set" in _text(page)


def test_a_locked_tab_asks_the_api_for_nothing():
    L.set_code(CODE)
    page = _page()
    assert not page.exception and _asked(page) == 0 and "Holdings are locked" in _text(page)
    assert "Enter your passcode" in _text(_enter(page, ""))
    page = _enter(page, "0000")
    assert _asked(page) == 0 and "Wrong passcode" in _text(page)
    page = _enter(page, CODE)
    assert not page.exception and _asked(page) > 0 and "are locked" not in _text(page)
    # A second page, a reload among them, starts locked.
    assert _asked(_page()) == 0


def test_the_lock_button_and_ten_idle_minutes_lock_it():
    L.set_code(CODE)
    page = _enter(_page(), CODE)
    page = page.button(key="holdings_lock").click().run()
    assert "Holdings are locked" in _text(page)
    page = _enter(page, CODE)
    asked = _asked(page)
    mark = page.session_state[L.KEY]
    page.session_state[L.KEY] = (mark[0] - L.IDLE_S - 1, mark[1])
    page.run()
    assert "Holdings are locked" in _text(page) and _asked(page) == asked


def test_a_new_passcode_locks_the_pages_already_open():
    L.set_code(CODE)
    page = _enter(_page(), CODE)
    L.set_code("5318")
    assert "Holdings are locked" in _text(page.run())


def test_every_fifth_wrong_code_waits_longer_and_a_right_one_clears_it():
    L.set_code(CODE)
    now, kept = [100.0], L.stored()
    t = L.Tries(clock=lambda: now[0])
    waits = []
    for _ in range(7):
        assert [t.attempt("0000", kept) for _ in range(5)] == [False] * 5
        waits.append(t.wait())
        assert not t.attempt(CODE, kept)          # the right code waits too
        now[0] += t.until - now[0] + 0.5
    assert waits == [31, 61, 121, 241, 481, 901, 901]
    assert t.attempt(CODE, kept) and t.wrong == 0


def test_the_wait_is_shared_by_every_page():
    L.set_code(CODE)
    page = _page()
    for _ in range(5):
        page = _enter(page, "0000")
    other = _enter(_page(), CODE)
    assert _asked(other) == 0 and "Too many wrong tries" in _text(other)


def test_no_passcode_is_in_the_repository_and_nothing_else_reads_the_account():
    out = subprocess.run(["git", "check-ignore", "backend/cache/holdings_lock.json"], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0
    for f in (ROOT / "frontend").glob("*.py"):
        if f.name != "holdings_view.py":
            assert '"/portfolio/' not in f.read_text(), f.name
