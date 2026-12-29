"""The passcode in front of the Holdings tab, which shows the reader's own account.

The check runs in the Streamlit server. Until the right code is given the tab asks the API
for nothing and sends the browser nothing, so a page that is locked holds no figure to
find. It opens for one browser page at a time and locks again after ten minutes in which
the app was not used, on the Lock button, and on a reload.

The passcode is never in the repository, which is public. A salted hash of it is kept
beside the trade journal, in ``backend/cache/holdings_lock.json``, which git ignores. With
no file, or one that cannot be read, the tab stays locked. Set or change it on the machine
the app runs on, and nowhere else:

    python3 frontend/holdings_lock.py set

Four digits are ten thousand codes, so the limit on tries is what protects them: after
every fifth wrong one nobody can try again for 30 seconds, then twice as long each time, up
to 15 minutes. The count is the server's, not the page's, so a reload does not clear it. It
keeps out someone who has the app open in a browser. It does not keep out someone signed in
to the machine itself, who can ask the API directly.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import threading
import time
from pathlib import Path

ROUNDS = 600_000
IDLE_S = 600
TRIES = 5
WAIT_S, WAIT_MOST_S = 30, 900
KEY, TYPED, SAID = "holdings_open", "holdings_typed", "holdings_said"


def path() -> Path:
    """Where the hash is kept. ``ER_TOOL_HOLDINGS_LOCK`` moves it, for a test or a copy."""
    return Path(os.getenv("ER_TOOL_HOLDINGS_LOCK")
                or Path(__file__).resolve().parents[1] / "backend" / "cache" / "holdings_lock.json")


def _hash(code: str, salt: bytes, rounds: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", code.encode(), salt, rounds).hex()


def set_code(code: str) -> None:
    if not (4 <= len(code) <= 64):
        raise ValueError("a passcode is at least four characters")
    salt = os.urandom(16)
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    # Opened for its owner alone, so the hash is never readable by another user of the machine.
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({"salt": salt.hex(), "rounds": ROUNDS, "hash": _hash(code, salt, ROUNDS)}, f)
    os.replace(tmp, p)


def stored() -> dict | None:
    """The hash on file, or None where there is none that can be checked against."""
    try:
        d = json.loads(path().read_text())
        bytes.fromhex(d["salt"])
        return d if d["hash"] and int(d["rounds"]) > 0 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def matches(code: str, kept: dict | None) -> bool:
    if not kept or not code:
        return False
    got = _hash(code, bytes.fromhex(kept["salt"]), int(kept["rounds"]))
    return hmac.compare_digest(got, str(kept["hash"]))


class Tries:
    """Wrong codes since the last right one, for everyone who has the app open."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.wrong, self.until, self.lock = clock, 0, 0.0, threading.Lock()

    def wait(self) -> int:
        """Seconds until a code can be tried, nought when one can be tried now."""
        left = self.until - self.clock()
        return int(left) + 1 if left > 0 else 0

    def attempt(self, code: str, kept: dict | None) -> bool:
        # One at a time, so that a burst of tries is counted try by try.
        with self.lock:
            if self.wait():
                return False
            if matches(code, kept):
                self.wrong = 0
                return True
            self.wrong += 1
            if self.wrong % TRIES == 0:
                self.until = self.clock() + min(
                    WAIT_MOST_S, WAIT_S * 2 ** min(self.wrong // TRIES - 1, 10))
            return False


def is_open(mark, kept: dict | None, now: float) -> bool:
    """Whether a page's mark, the time it was last used and the hash it was opened with,
    still opens the tab."""
    return bool(mark and kept and mark[1] == kept["hash"] and 0 <= now - mark[0] < IDLE_S)


_CSS = """<style>
.st-key-holdings_gate{max-width:340px;margin:9vh auto 0;padding:22px 26px 18px;
 background:var(--panel);border:1px solid var(--rule);border-top:3px solid var(--up);
 border-radius:6px}
.st-key-holdings_gate [data-testid="stForm"]{border:0;padding:0}
.st-key-holdings_gate [data-testid="InputInstructions"]{display:none}
.st-key-holdings_gate input{text-align:center}
.st-key-holdings_gate button[kind$="FormSubmit"]{background:var(--rule);color:var(--text);
 border-color:var(--rule)}
.hl{text-align:center;color:var(--text);padding-bottom:10px} .hl b{display:block;font-size:17px;font-weight:600}
.hl span{font-size:12.5px;color:var(--muted)} .hl span.bad{color:var(--down)}
</style>"""


def gate() -> bool:
    """True where the tab may be drawn. Otherwise it draws the passcode panel."""
    import streamlit as st

    @st.cache_resource(show_spinner=False)
    def _tries() -> Tries:
        return Tries()

    tries, kept, now = _tries(), stored(), time.time()
    if is_open(st.session_state.get(KEY), kept, now):
        st.session_state[KEY] = (now, kept["hash"])
        _watch(st)
        return True
    st.session_state.pop(KEY, None)
    said = st.session_state.pop(SAID, None)
    say, bad = said or "Enter your passcode", bool(said)
    with st.container(key="holdings_gate"):
        head = st.empty()
        if kept is None:
            say = ("No passcode is set on this computer. In the app's folder, run "
                   "python3 frontend/holdings_lock.py set")
        else:
            def check():
                code = st.session_state.pop(TYPED, "")
                if not code:
                    return
                if tries.attempt(code, kept):
                    st.session_state[KEY] = (time.time(), kept["hash"])
                elif code:
                    st.session_state[SAID] = "Wrong passcode, try again"

            with st.form("holdings_code", clear_on_submit=True):
                st.text_input("Passcode", type="password", max_chars=64, key=TYPED,
                              label_visibility="collapsed", placeholder="Passcode")
                st.form_submit_button("Open", width="stretch", on_click=check)
            if tries.wait():
                say, bad = f"Too many wrong tries. Try again in {tries.wait()} seconds", True
        head.markdown(f'{_CSS}<div class="hl"><b>Holdings are locked</b>'
                      f'<span class="{"bad" if bad else ""}">{say}</span></div>',
                      unsafe_allow_html=True)
    return False


def shut() -> None:
    """Lock this page. The caller runs the app again."""
    import streamlit as st
    st.session_state.pop(KEY, None)


def used() -> bool:
    """Count this moment as use of the page, where it is still open. The board says so while
    the reader moves on it, since reading it runs nothing else (components/holdingsboard)."""
    import streamlit as st
    kept, now = stored(), time.time()
    if not is_open(st.session_state.get(KEY), kept, now):
        return False
    st.session_state[KEY] = (now, kept["hash"])
    return True


def button() -> None:
    """The Lock button, for a page that does not draw its own."""
    import streamlit as st
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.button("Lock", key="holdings_lock", on_click=shut)


def _watch(st) -> None:
    # A page left on the screen locks itself: nothing else runs while it is not used.
    @st.fragment(run_every=20)
    def watch():
        if not is_open(st.session_state.get(KEY), stored(), time.time()):
            st.session_state.pop(KEY, None)
            st.rerun()
    with st.container(key="holdings_watch"):       # hidden by assets/holdings.css
        watch()


def main(argv: list[str]) -> int:
    import getpass
    if argv != ["set"]:
        print("usage: python3 frontend/holdings_lock.py set")
        return 2
    code = getpass.getpass("New passcode: ")
    if code != getpass.getpass("Again: "):
        print("The two did not match. Nothing changed.")
        return 1
    try:
        set_code(code)
    except ValueError as exc:
        print(f"Nothing changed: {exc}.")
        return 1
    print("Passcode set. Pages already open lock themselves.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
