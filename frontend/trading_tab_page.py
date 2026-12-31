"""The Trading tab, drawn: a board that opens on where news has moved a price further than
the book says it should (``components/tradingboard``).

``trading_tab_view`` builds what the frame is given; this is the Streamlit side: the reads,
all at once, the Ask box's sending and the saved boards. The tab is a fragment on the Price
tab's timer, so while the market is open the company's price moves each minute and nothing
else on the page is drawn again.

- The app can run every tab on every rerun, so a board nobody is looking at costs three held
  reads. The frame says when it is first seen, and only then is a company read.
- A read that is slow (a value on a cold book) is waited for a few seconds and named in the
  payload as late. The frame asks again; the API has it by then.
- The board reads. Its one write is its own arrangement, through ``/desk/layouts`` to a file
  beside the book.

The page this replaced on 2026-12-29 is ``trading_page``. It is drawn with
``ER_TRADING_BOARD=0``, and wherever the funnel and the universe read cannot be had.
"""

from __future__ import annotations

import datetime as dt
import os
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

import price_chart
import trading_page as TP
import trading_tab_view as TT
from components import tradingboard

KEY = "trading_board"
QUICK_S, PATIENT_S = 8, 30       # a read's wait at first, and when the frame asks again
MOST = 6                         # companies on one board, the top bar's included
WORKERS = 12

GLOBAL = {"opp": "/trading/opportunities", "universe": "/trading/universe",
          "record": "/trading/record"}
# One company's reads, by the name the view knows each by. ``{t}`` is the ticker.
CHART = {"prices": "/companies/{t}/prices", "five": "/companies/{t}/prices?interval=5m",
         "price events": "/companies/{t}/price-events",
         "value": "/companies/{t}/fair-value?rating_only=true"}
READS = {
    **CHART, "report": "/companies/{t}/report", "relative": "/companies/{t}/relative",
    "street": "/companies/{t}/street", "cashflow": "/companies/{t}/cashflow",
    "runway": "/companies/{t}/runway", "quarterly": "/companies/{t}/statements?basis=quarterly",
    "annual": "/companies/{t}/statements?basis=annual", "stakes": "/companies/{t}/catalysts/stakes",
    "events": "/companies/{t}/comps-context", "programmes": "/companies/{t}/programmes",
    "ranges": "/companies/{t}/readout-ranges", "implied": "/companies/{t}/implied",
    "news": "/companies/{t}/news", "insiders": "/companies/{t}/insiders",
    "holders": "/companies/{t}/holders", "filings": "/companies/{t}/filings",
    "exclusivities": "/companies/{t}/exclusivities", "forecast": "/companies/{t}/forecast-verdict",
}
# Read once for every company and held warm by the API: each company's part is cut from them.
SHARED = {"XLV": "/benchmarks/XLV/closes", "XBI": "/benchmarks/XBI/closes", "screen": "/screen",
          "fit": "/strategy/lab", "swing": "/strategy?horizon=swing",
          "growth": "/strategy?horizon=growth"}


def on() -> bool:
    return os.getenv("ER_TRADING_BOARD", "1") != "0"


def read_all(api_base: str, paths: dict, timeout: int, again: bool = False) -> tuple:
    """({name: answer}, {names still being worked out}, {names that failed}). ``again`` asks
    afresh for whatever is held, which is only ever done for an answer that was not complete."""
    ctx = get_script_run_ctx()

    def one(path: str):
        add_script_run_ctx(ctx=ctx)
        if again:
            TP._fetch.clear(api_base, path, QUICK_S)
        # Held under one wait whichever was used, so a patient read answers the next quick one.
        try:
            return TP._fetch(api_base, path, QUICK_S if not again else timeout)
        except TimeoutError:
            return "late"
        except (OSError, ValueError) as exc:
            return "late" if isinstance(getattr(exc, "reason", None), TimeoutError) else "failed"

    if not paths:
        return {}, set(), set()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        asked = {name: pool.submit(one, path) for name, path in paths.items()}
    got = {name: answer.result() for name, answer in asked.items()}
    return ({n: a or {} for n, a in got.items() if not isinstance(a, str)},
            {n for n, a in got.items() if a == "late"}, {n for n, a in got.items() if a == "failed"})


def _companies(api_base: str, ticker: str, held: dict, opp: dict, kit, prices, live,
               timeout: int) -> dict:
    """{ticker: payload} for the top bar's company and each one pinned on the board."""
    known = opp.get("co") or {}
    need = held["need"] if isinstance(held.get("need"), dict) else {}
    full = [ticker] + [t for t in need.get("all") or [] if t != ticker and t in known]
    chart = [t for t in need.get("price") or [] if t not in full and t in known]
    full, chart = full[:MOST], chart[:max(0, MOST - len(full))]

    paths = {("", name): path for name, path in SHARED.items()}
    for t in full + chart:
        for name, path in (READS if t in full else CHART).items():
            if not (name == "prices" and t == ticker and prices):
                paths[t, name] = path.format(t=urllib.parse.quote(t))
    got, late, failed = read_all(api_base, paths, timeout)
    shared = {name: answer for (who, name), answer in got.items() if not who}
    buyers = set((shared.get("fit") or {}).get("acquirer_list") or [])
    try:
        records = {c.get("ticker"): c for c in (kit.comps(api_base) or {}).get("companies") or []}
    except (OSError, ValueError):
        records = {}
    screen = shared.get("screen")
    screens = {r.get("ticker"): r for r in screen} if isinstance(screen, list) else {}
    today = dt.date.today()
    out = {}
    for t in full + chart:
        mine = {**{name: shared.get(name) or {} for name in ("fit", "swing", "growth")},
                **{name: answer for (who, name), answer in got.items() if who == t}}
        if t == ticker and prices:
            mine["prices"] = prices
        engine = (known.get(t) or {}).get("e") or "pharma"
        out[t] = TT.company(
            t, (known.get(t) or {}).get("n") or t, engine, mine, today, record=records.get(t),
            screen=screens.get(t), sector=shared.get("XLV" if engine == "pharma" else "XBI"),
            live=live if t == ticker else None,
            late={name for who, name in late if who in (t, "")},
            failed={name for who, name in failed if who in (t, "")},
            ahead=kit.events_ahead,
            losses=lambda reads, day, t=t: kit.expiries(reads, records.get(t) or {}, day),
            buyer=t in buyers, whole_page=t in full)
    return out


def _act(api_base: str, ticker: str, name: str, kit, held: dict, act: dict) -> str:
    """Do one thing the reader did on the board. Returns what to tell them, if anything."""
    turns = f"ask_turns_{ticker}"
    if act.get("ask"):
        st.session_state[TP.SHOWING_KEY] = TT.showing(held.get("showing"), ticker)
        # The frame says it is reading; the house's own spinner would move the board.
        with st.container(key="tb_ask_wait"):
            kit.ask_send(api_base, ticker, name, turns, str(act["ask"])[:4000],
                         showing_key=TP.SHOWING_KEY)
    elif act.get("clear"):
        st.session_state[turns] = []
    elif isinstance(act.get("save"), dict):
        wanted = act["save"]
        try:
            st.session_state[TP.BOARDS_KEY] = TP._send(
                api_base, "PUT", TP.BOARDS_PATH,
                {"name": wanted.get("name"), "layout": TT.saved_layout(wanted.get("tree") or {})})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return f"The board was not saved: {str(exc).rstrip('.')}."
    elif act.get("remove"):
        try:
            st.session_state[TP.BOARDS_KEY] = TP._send(
                api_base, "DELETE", f"{TP.BOARDS_PATH}/{urllib.parse.quote(str(act['remove']))}")
        except (OSError, ValueError) as exc:
            return f"The board was not deleted: {str(exc).rstrip('.')}."
    return ""


def render(api_base: str, ticker: str, name: str, kit, prices=None, tickers=None) -> bool:
    """Draw the board. False where neither the funnel nor the universe read can be had, so
    the caller can draw the older page, which reads one company at a time."""
    first, _, _ = read_all(api_base, {k: GLOBAL[k] for k in ("opp", "universe")}, QUICK_S)
    if not (first.get("opp") or {}).get("co") or not (first.get("universe") or {}).get("co"):
        return False
    held = st.session_state.setdefault("_tb_held", {"done": 0, "open": False, "need": {}})

    def live_read() -> dict:
        got, _late, _failed = read_all(
            api_base, {"live": f"/companies/{urllib.parse.quote(ticker)}/prices/live"}, 12)
        return got.get("live") or {}

    # As on the Price tab: a fragment's timer is fixed where the fragment is declared.
    timer = price_chart.poll_seconds(live_read()) if held["open"] else None

    @st.fragment(run_every=timer)
    def board():
        said, again = "", False
        back = st.session_state.get(KEY) or {}
        held["open"] = held["open"] or bool(back.get("open"))
        held["need"], held["showing"] = back.get("need") or {}, back.get("showing")
        for act in back.get("acts") or []:
            number = act.get("id") or 0
            if number <= held["done"]:
                continue
            held["done"] = number
            if act.get("go"):
                if act["go"] in (tickers or []) and act["go"] != ticker:
                    st.session_state["_uv_goto"] = {"ticker": act["go"], "tab": "Trading"}
                    st.rerun()
                continue
            again = again or bool(act.get("again"))
            said = _act(api_base, ticker, name, kit, held, act) or said

        shared, _late, _failed = read_all(api_base, GLOBAL, PATIENT_S if again else QUICK_S,
                                          again and held.get("part", False))
        opp, universe = shared.get("opp") or first["opp"], shared.get("universe") or first["universe"]
        held["part"] = not (opp.get("complete") and universe.get("complete"))
        live, companies, line = {}, {}, ""
        if held["open"]:
            live = live_read()
            now = dt.datetime.now().timestamp()
            if (price_chart.poll_kind(price_chart.poll_seconds(live)) != price_chart.poll_kind(timer)
                    and now - st.session_state.get("_live_timer_set", 0) > 30):
                st.session_state["_live_timer_set"] = now
                st.rerun()
            companies = _companies(api_base, ticker, held, opp, kit, prices, live,
                                   PATIENT_S if again else QUICK_S)
        status, _late, _failed = read_all(
            api_base, {"ask": "/ask/status", "signals": SHARED["swing"]} if held["open"] else {}, QUICK_S)
        line = ((status.get("signals") or {}).get("signals") or {}).get("line") or ""
        ask = status.get("ask") or {}
        saved = TP.boards(api_base) if held["open"] else {}
        tradingboard.show({
            "ticker": ticker, "panels": TT.registry(), "unnamed": list(TT.UNNAMED),
            "most": TT.MAX_PANELS, "opp": opp, "record": shared.get("record") or None,
            "universe": universe, "part": held["part"], "co": companies, "line": line,
            "ask": {"ready": bool(ask.get("ready")), "model": ask.get("model") or "",
                    "known": bool(ask), "turns": TT.answers(st.session_state.get(f"ask_turns_{ticker}"))},
            "boards": {n: tree for n, tree in ((n, TT.board_tree(b)) for n, b in
                                               (saved.get("boards") or {}).items()) if tree},
            "boardsProblem": saved.get("problem") or "", "done": held["done"], "said": said,
        }, key=KEY)

    board()
    return True
