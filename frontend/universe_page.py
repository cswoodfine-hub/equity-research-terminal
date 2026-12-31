"""The Universe tab, drawn: the board on one screen, and a company's card over it.

``universe_board_view`` turns the terminal's own reads into the board's payload and
``company_card_view`` one company's into its card; ``components/universeboard`` draws both.
This module fetches and passes them on. A company's own reads (its forecast, its sales, its
cash) are made when its card is opened, so the page itself waits for none of them, and a
company whose stakes have not answered in time is named on the board and asked again.

Below that stands the page the board replaced on 2026-12-28, drawn with
``ER_UNIVERSE_BOARD=0`` and wherever the board cannot be built. What follows describes it.

``universe_cc`` builds every block as a string from the payload of ``GET /universe/command``;
this module is the Streamlit glue around it, kept out of streamlit_app.py so the change
there stays the switch and the calls.

The tab is the week across the group on one 1440 by 780 screen: a control row (the week,
the regions against the company picked over a window, and the close), the
group's equal-weighted index over the same window, then the band (the ranked feed beside the
company board, the cheap to expensive ribbon under them). The page reads the same whichever
company is picked: that company is washed where it falls, and only the control row's own
figure is about it.

The whole tab sits in one ``@st.fragment``, so the window switch reruns only the tab. A
click on a story's ticker, a board row or a ribbon tile comes back through the ``uvboard``
component and opens the company dialog inside the same fragment.

Every figure on the page comes from the payload; nothing here computes one.
"""

from __future__ import annotations

import hashlib
import json
import os
import traceback
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st
from streamlit.errors import StreamlitAPIException

import company_card_view as CV
import revision
import universe_board_view as BV

import universe_cc as UC
from components import tokens as TK

try:                                    # the click component; the page draws without it
    from components import uvboard as _uvboard
except Exception:                       # pragma: no cover - a broken install only
    _uvboard = None

# Bumped when the page's layout changes, for a server that holds the module in memory. 4:
# the class panel left the tab for the Comps tab's indication landscape (2026-12-26). 5: the
# board on one screen (2026-12-28).
REVISION = 6
WINDOW_KEYS = {label: key for key, label in UC.WINDOWS}
DEFAULT_WINDOW_LABEL = UC.WIN_LABEL["1y"]
TABS = ("Key insights", "Catalysts", "Comps")
# The token values the frame sets on its own root, for any rule that reads one before
# tokens.css has applied.
FRAME_TOKENS = {"ground": TK.GROUND, "panel": TK.PANEL, "rule": TK.RULE,
                "rule-strong": TK.RULE_STRONG, "text": TK.TEXT, "muted": TK.MUTED,
                "up": TK.UP, "down": TK.DOWN, "flag": TK.FLAG}


def _read(api_base: str, ticker: str, part: str) -> dict:
    """The payload as the book stands now, never the API's last saved copy.

    The API answers a broad read whose book has moved with the copy it holds and
    recomputes behind it (``x-cache: stale``). After a restart every copy is one read
    back from disk, so the first Universe page of the morning was the evening's, and
    this page then held it for five minutes: on 2026-12-02 the day's briefing was in
    the book at 10:53 UTC and the ranked list still led with Monday's at 10:58. A stale
    answer is asked for again past the cache, which takes a second or two once the
    company reads are warm, and that answer is the one the API keeps."""
    url = (api_base.rstrip("/") + f"/universe/command?ticker={urllib.parse.quote(ticker)}"
           f"&part={urllib.parse.quote(part)}")
    with urllib.request.urlopen(url, timeout=180) as resp:
        stale = (resp.headers.get("x-cache") or "").lower() == "stale"
        payload = json.loads(resp.read().decode("utf-8"))
    if not stale:
        return payload
    try:
        again = urllib.request.Request(url, headers={"x-cache-bypass": "1"})
        with urllib.request.urlopen(again, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return payload                    # the saved copy is better than no page


class _Incomplete(Exception):
    """Carries a read the API marked incomplete out of the cached function: an exception
    is never cached, so the read is used once and asked for again on the next run."""

    def __init__(self, payload: dict):
        super().__init__("incomplete read")
        self.payload = payload


@st.cache_data(ttl=300, show_spinner=False)
def _fetch_complete(api_base: str, ticker: str, part: str, revision=None) -> dict:
    payload = _read(api_base, ticker, part)
    if not payload.get("complete", True):
        raise _Incomplete(payload)
    return payload


def fetch(api_base: str, ticker: str, part: str = "all") -> dict:
    """The command centre's payload for one company in focus, held five minutes once it
    is complete. A read taken while the API is still valuing the group (``complete`` is
    false: most model values missing) is drawn as it is but never held, so the page does
    not show a partial map for five minutes after the API restarts."""
    try:
        return _fetch_complete(api_base, ticker, part, revision.current(api_base))
    except _Incomplete as exc:
        return exc.payload


def _md(markup: str) -> str:
    """Markup for st.markdown: a dollar sign is written as an entity, so a pair of them can
    never be read as a formula."""
    return markup.replace("$", "&#36;")


def _show(markup: str) -> None:
    if markup:
        st.markdown(_md(markup), unsafe_allow_html=True)


def _frame_css() -> str:
    """What the uvboard frame needs to draw the band as the page would: the tokens, the
    research primitives and universe.css, the same text the page carries."""
    import theme
    return theme._TOKENS_CSS + "\n" + theme._RESEARCH_CSS + "\n" + theme._UNIVERSE_CSS


# ------------------------------------------------------------------ navigation hooks
def apply_goto(tickers) -> None:
    """Called before the company picker reads its key: a dialog button that opens another
    company's tab names it here, and the picker takes it on this run."""
    goto = st.session_state.pop("_uv_goto", None)
    if not isinstance(goto, dict):
        return
    if goto.get("ticker") in tickers:
        st.session_state["company_pick"] = goto["ticker"]
    if goto.get("tab"):
        st.session_state["_uv_tab_click"] = goto["tab"]


def click_pending_tab() -> None:
    """Called once the tab strip exists: switches the page to the tab a dialog button
    named. Tabs cannot be switched from Python, so a zero-height frame clicks the tab's
    button in the parent document, as covnav does."""
    label = st.session_state.pop("_uv_tab_click", None)
    if not label:
        return
    import streamlit.components.v1 as components
    components.html(
        "<script>(function(){var n=0;function go(){try{var t=window.parent.document"
        ".querySelectorAll('button[data-baseweb=\"tab\"]');for(var i=0;i<t.length;i++)"
        "{if((t[i].textContent||'').trim()===" + json.dumps(label) + "){t[i].click();"
        "return;}}}catch(e){return;}if(++n<30)setTimeout(go,100);}go();})();</script>",
        height=0)


# ---------------------------------------------------------------------------- dialog
def _open_dialog(api_base: str, ticker: str, opened_from: str) -> None:
    try:
        with st.spinner(f"Reading {ticker} against the group"):
            p = fetch(api_base, ticker, "focal")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        st.warning(f"The detail for {ticker} did not load: {exc}")
        return
    name = (p.get("focal") or {}).get("short") or ticker

    @st.dialog(f"{name} in the group", width="large")
    def _body():
        _show(UC.dialog_html(p, opened_from))
        cols = st.columns([1.1, 1, 1, 3.4])
        for i, tab in enumerate(TABS):
            if cols[i].button(f"Open {tab}", key=f"uv_dlg_{tab}",
                              type="primary" if i == 0 else "secondary"):
                st.session_state["_uv_goto"] = {"ticker": ticker, "tab": tab}
                st.rerun()

    _body()


# ----------------------------------------------------------------------- the fragment
def _window_label() -> str:
    label = st.session_state.get("uv_window")
    if label in WINDOW_KEYS:
        st.session_state["_uv_window_last"] = label
        return label
    return st.session_state.get("_uv_window_last") or DEFAULT_WINDOW_LABEL


@st.fragment
def _command(api_base: str, p: dict) -> None:
    # One control line: the window's switch at the left, then the week, the regions over
    # that window and the close.
    win, kick, lead, right = st.columns([0.17, 0.13, 0.5, 0.2],
                                        vertical_alignment="center", gap="small")
    with win:
        st.segmented_control("Moves over", list(WINDOW_KEYS), default=DEFAULT_WINDOW_LABEL,
                             key="uv_window", label_visibility="collapsed")
    w = WINDOW_KEYS[_window_label()]
    with kick:
        _show(f'<div class="uv">{UC.week_kicker(p)}</div>')
    with lead:
        _show(f'<div class="uv">{UC.lead_line(p, w)}</div>')
    with right:
        _show(f'<div class="uv">{UC.status_line(p)}</div>')

    # The group's index heads the tab, outside the frame so its height can follow the
    # screen's (universe.css, .uw-idx).
    _show(UC.index_html(p, w))
    band = UC.front_html(p)
    clicked = None
    if _uvboard is not None:
        clicked = _uvboard.uv_board(band, css=_frame_css(), tokens=FRAME_TOKENS,
                                    key="uv_board")
    else:
        _show(band)
        pick = st.pills("Open detail", UC._tickers(p), key="uv_pick",
                        label_visibility="collapsed", on_change=_pill_picked)
        del pick
        clicked = st.session_state.pop("_uv_pill_click", None)
    if (isinstance(clicked, dict) and clicked.get("ticker")
            and clicked.get("nonce") != st.session_state.get("_uv_board_nonce")):
        st.session_state["_uv_board_nonce"] = clicked.get("nonce")
        _open_dialog(api_base, clicked["ticker"], clicked.get("from") or "the board")


def _pill_picked() -> None:
    t = st.session_state.get("uv_pick")
    if t:
        n = st.session_state.get("_uv_pill_n", 0) + 1
        st.session_state["_uv_pill_n"] = n
        st.session_state["_uv_pill_click"] = {"ticker": t, "from": "the board",
                                              "nonce": f"pill-{n}"}


# ------------------------------------------------------------------------- the board
STAKES_S = 8         # what a page load waits for the companies' readouts
WATCH_DAYS = 90      # how far ahead What to watch is read; the panel shows 30 of them or all
CARD_S = 60          # what an opened card waits for its own figures
AGAIN_S = 15         # how soon a board still missing some asks again
CARD_READS = {"verdict": "forecast-verdict", "forecast": "forecast", "revenue": "revenue",
              "financials": "financials", "runway": "runway", "at_risk": "revenue-at-risk"}


def board_on() -> bool:
    return os.getenv("ER_UNIVERSE_BOARD", "1") != "0"


@st.cache_data(ttl=300, show_spinner=False)
def _get(api_base: str, path: str, revision=None):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=CARD_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _together(api_base: str, paths: dict, seconds: float) -> dict:
    """{name: answer} for the reads that came back within ``seconds``. A read that failed
    is None; one still running is left out, and its answer is held for the next ask."""
    from concurrent.futures import ThreadPoolExecutor, wait
    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
    context, book = get_script_run_ctx(), revision.current(api_base)

    def one(path):
        add_script_run_ctx(ctx=context)
        try:
            return _get(api_base, path, book)
        except (urllib.error.URLError, OSError, ValueError):
            return None

    pool = ThreadPoolExecutor(max_workers=6)
    asked = {pool.submit(one, path): name for name, path in paths.items()}
    done, _ = wait(asked, timeout=seconds)
    pool.shutdown(wait=False, cancel_futures=True)
    return {asked[f]: f.result() for f in done}


def _company_path(ticker: str, read: str) -> str:
    return f"/companies/{urllib.parse.quote(ticker)}/{read}"


def board_payload(api_base: str, p: dict, engine: str) -> dict:
    """The board's payload: the group's read, each company's stakes and every runway."""
    names = [t for t in p.get("tickers") or [] if t in p["companies"]]
    stakes = _together(api_base, {t: _company_path(t, "catalysts/stakes") for t in names},
                       STAKES_S)
    got = _together(api_base, {"all": "/runway", "watch": f"/calendar?days={WATCH_DAYS}",
                               "news": "/news/recent"}, STAKES_S)
    runways = got.get("all")
    return BV.board(p, stakes, runways if isinstance(runways, list) else [], engine=engine,
                    waiting=[t for t in names if stakes.get(t) is None],
                    watch=got.get("watch"), news=got.get("news"))


def card_payload(api_base: str, ticker: str) -> dict:
    """One company's card, or ``failed`` where the value itself could not be read."""
    try:
        focal = fetch(api_base, ticker, "focal")
        got = _together(api_base, {k: _company_path(ticker, v) for k, v in CARD_READS.items()},
                        CARD_S)
        if got.get("verdict") is None:
            return {"t": ticker, "failed": True}
        if not (got["verdict"].get("modelled") or []):
            got.update(_together(api_base, {"trials": _company_path(ticker, "trials")}, CARD_S))
        return CV.card(ticker, focal, got)
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return {"t": ticker, "failed": True}


def _buildable(p: dict, engine: str) -> bool:
    """Whether the group's read makes a board. One that does not is written to the log, and
    the older page is drawn in its place."""
    try:
        BV.board(p, {}, [], engine=engine)
        return True
    except Exception:
        traceback.print_exc()
        return False


def _board(api_base: str, p: dict, engine: str) -> None:
    from components import universeboard
    if not st.session_state.pop("_uv_read_now", False) and not p.get("complete", True):
        try:                                      # the timer's turn: the group again too
            p = fetch(api_base, p["ticker"], "all")
        except (urllib.error.URLError, OSError, ValueError):
            pass
    payload = board_payload(api_base, p, engine)
    stamp = hashlib.sha1(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    held = st.session_state.get("_uv_card") or {}
    asked = universeboard.show(payload, held.get("card") if held.get("stamp") == stamp else None,
                               stamp=stamp, key="universeboard")
    if (isinstance(asked, dict) and asked.get("card") in payload["cos"]
            and asked.get("nonce") != st.session_state.get("_uv_card_nonce")):
        # The board has been handed back already, so it stays lit while the card is read.
        st.session_state["_uv_card_nonce"] = asked.get("nonce")
        st.session_state["_uv_card"] = {"stamp": stamp,
                                        "card": card_payload(api_base, asked["card"])}
        try:
            st.rerun(scope="fragment")
        except StreamlitAPIException:            # clicked before the page had finished
            st.rerun()
    # A first load after the API restarts can outrun some companies' readouts. The page then
    # asks again on a timer, which only a whole run can start or stop.
    waiting = bool(payload["waiting"] or payload["late"]) or not p.get("complete", True)
    if waiting != bool(st.session_state.get("_uv_waiting")):
        st.session_state["_uv_waiting"] = waiting
        st.rerun()


def render(api_base: str, ticker: str, engine: str = "pharma") -> bool:
    """Draw the tab for ``ticker``. False when the payload cannot be read, so the caller
    can draw today's overview instead of an empty tab."""
    try:
        p = fetch(api_base, ticker, "all")
    except (urllib.error.URLError, OSError, ValueError):
        return False
    if not p or not p.get("companies"):
        return False
    if board_on() and _buildable(p, engine):
        # A board still missing some companies' readouts asks for them again on a timer.
        waiting = st.session_state.get("_uv_waiting")
        st.session_state["_uv_read_now"] = True
        st.fragment(_board, run_every=AGAIN_S if waiting else None)(api_base, p, engine)
        return True
    _command(api_base, p)
    return True
