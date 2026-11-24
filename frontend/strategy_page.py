"""The Strategy page, drawn: the middle of the engine dial, across all three engines.

``strategy_view`` builds the markup and ``backend/strategy.py`` builds every figure; this
module is the Streamlit side. The house's helpers come in as ``kit`` (the section rule,
the state block, the folded note, the Ask box, and the Trading tab's kit for the price
chart), as they do for the Trading tab.

The page reads like an engine's pages: a tab a horizon (day, swing, growth) along the
top, where an engine has Universe and Key insights. Each tab leads with a price chart,
empty until a stock is chosen, beside the Ask box, the way the Trading tab lays its board
out. Under the chart sit the three themes at that horizon, the size and exit arithmetic,
and on the growth tab the procurement lab. A ticker in any list draws that company on
the tab's chart.

How it stays current without anyone pressing a button: the themes are a fragment that
re-reads every five minutes. A read is held for a minute here and against the database's
stamp in the API, so a re-read costs nothing unless the refresh or the watch has written
to the book since, and then it is the new book.

It reads. No control here writes to the book, places an order or reaches the broker, and
nothing here tells the reader to buy, sell, size or exit: the size and exit block is the
book's own arithmetic for a sum the reader types (``/strategy/size``).
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

import strategy_view as SV
import trading_page

# Bumped when the page's calls change, for a server running from a worktree.
REVISION = 2

HOLD_SECONDS = 60
FAIL_HOLD_S = 30
LOOK_EVERY = "300s"      # the themes re-read on this timer
CHART_ROWS = 16          # the price chart's height, in the Trading board's grid rows
STARTERS = {
    "day": ("Which priced gates fall in the next five sessions, and what rides on each?",
            "Whose results did the book read this week?"),
    "swing": ("Which swing-horizon gates carry the most of their company's value?",
              "Which growth names have a dated event inside twelve weeks?"),
    "growth": ("Which big pharma acquirers have the most revenue losing exclusivity, and "
               "what have they bought?",
               "Which growth names does the book value furthest above their price?"),
}


@st.cache_data(ttl=HOLD_SECONDS, show_spinner=False)
def _fetch(api_base: str, path: str, timeout: int):
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def read(api_base: str, path: str, timeout: int = 60) -> tuple:
    """(the payload, None), or (None, why it could not be read). Never raises; a failure
    is held for half a minute so a cold read is not asked for twice at once."""
    held = st.session_state.setdefault("_sg_failed", {})
    failed = held.get((api_base, path))
    if failed and time.monotonic() - failed[0] < FAIL_HOLD_S:
        return None, failed[1]
    try:
        return _fetch(api_base, path, timeout), None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = str(exc).rstrip(".")
        held[(api_base, path)] = (time.monotonic(), reason)
        return None, reason


def clear() -> None:
    _fetch.clear()


def _query(**params) -> str:
    kept = {k: v for k, v in params.items() if v not in (None, "", "any", "all")}
    return ("?" + urllib.parse.urlencode(kept)) if kept else ""


def _path(controls: dict, horizon: str, **extra) -> str:
    return "/strategy" + _query(horizon=horizon, risk=controls["risk"],
                                engine=controls["engine"], **extra)


def _controls() -> dict:
    """Risk and engine, shared by the three tabs. Held in the session only."""
    with st.container(key="sg_controls", horizontal=True):
        risk = st.segmented_control(
            "Risk", ["any", *SV.RISKS], default="any", key="sg_risk",
            format_func=lambda r: r.capitalize(),
            help="High: a gate carrying a fifth of the book's value, under 12 months of "
                 "cash, or volatility of 60% a year or more. Low: none of those, "
                 "cash-generating or 24 months of cash, and volatility under 30%.") or "any"
        engine = st.selectbox(
            "Engine", ["all", *SV.ENGINE_LABELS], key="sg_engine",
            format_func=lambda e: "All engines" if e == "all" else SV.ENGINE_LABELS[e])
    return {"risk": risk, "engine": engine}


def _figure(svg: str) -> None:
    if svg:
        st.markdown(f'<div class="chart-mount stretch sg-fig">{svg}</div>',
                    unsafe_allow_html=True)


def _fold(label: str, markup: str) -> None:
    if markup:
        with st.expander(label):
            st.markdown(markup, unsafe_allow_html=True)


# --- the chart and the pick -----------------------------------------------------------

def _apply_link() -> str:
    """A ticker clicked in a list arrives as ``?h=&pick=``: put it on that tab's picker
    once, before the picker is drawn, and open on that tab."""
    tab = (st.query_params.get("h") or "").lower()
    tab = tab if tab in SV.HORIZONS else "swing"
    pick = (st.query_params.get("pick") or "").upper()
    if pick and st.session_state.get("_sg_linked") != (tab, pick):
        st.session_state["_sg_linked"] = (tab, pick)
        st.session_state[f"sg_pick_{tab}"] = pick
    return tab


def _picker(companies: list, horizon: str):
    names = {c["ticker"]: c.get("name") or "" for c in companies}
    options = sorted(names)
    held = st.session_state.get(f"sg_pick_{horizon}")
    if held and held not in names:
        st.session_state[f"sg_pick_{horizon}"] = None
    with st.container(key=f"sg_pickrow_{horizon}", horizontal=True,
                      vertical_alignment="bottom"):
        # A pick set by a clicked ticker is already in the session, and a widget given a
        # default as well as a session value warns; so the default goes only when none is.
        start = {} if f"sg_pick_{horizon}" in st.session_state else {"index": None}
        pick = st.selectbox("Stock", options, key=f"sg_pick_{horizon}", **start,
                            placeholder="Select a stock",
                            format_func=lambda t: f"{t}  {names.get(t, '')}")
        st.markdown(f'<div class="byline sg-hw">{SV.esc(SV.HORIZON_LABELS[horizon])}: '
                    f'{SV.esc({"day": "the next five sessions, and the week behind", "swing": "two to twelve weeks ahead, and 90 days behind", "growth": "past twelve weeks ahead, and five years behind"}[horizon])}.'
                    + (f' <a href="{SV.esc(SV.company_href(pick, next((c.get("engine") for c in companies if c["ticker"] == pick), None)))}"'
                       f' target="_self">Open {SV.esc(pick)}\'s page</a>' if pick else "")
                    + "</div>", unsafe_allow_html=True)
    return pick


def _chart(api_base: str, kit, horizon: str, pick) -> None:
    if not pick:
        st.markdown(SV.empty_chart_html(horizon), unsafe_allow_html=True)
        return
    trading_page._price(api_base, pick, kit.trading, ("Price chart", pick),
                        f"sg_{horizon}", {"h": CHART_ROWS, "width": 900}, {})


def _picked_line(api_base: str, controls: dict, horizon: str, pick) -> None:
    """What this tab holds on the chosen company: its risk and its rows by theme."""
    if not pick:
        return
    got, problem = read(api_base, "/strategy?" + urllib.parse.urlencode(
        {"horizon": horizon, "ticker": pick}))
    if problem or not got:
        return
    themes = got.get("themes") or {}
    rows = [r for part in themes.values() for key in ("rows", "unpriced")
            for r in part.get(key) or []]
    risk = next((r.get("risk") for r in rows if r.get("risk")), None)
    counts = [f'{len(themes.get(t, {}).get("rows") or [])} in {SV.THEME_LABELS[t].lower()}'
              for t in SV.THEMES]
    facts = "; ".join((risk or {}).get("reasons") or []) if risk else ""
    st.markdown(f'<div class="byline">{SV.esc(pick)} at this horizon: '
                f'{SV.esc(", ".join(counts))}.'
                + (f' Risk {SV.risk_chip(risk)}{": " + SV.esc(facts) if facts else ""}.'
                   if risk else " No row here carries its risk.")
                + "</div>", unsafe_allow_html=True)


# --- the three themes -----------------------------------------------------------------

def _growth(kit, payload, horizon) -> None:
    part = payload["themes"]["growth"]
    rows = part.get("rows") or []
    kit.section("Growth", count=len(rows), basis=SV.HORIZON_LABELS[horizon].lower())
    if not rows:
        kit.state("Nothing at this horizon",
                  {"day": "No results were read in the last week.",
                   "swing": "No company growing revenue 10% or more has a dated event "
                            "in the next twelve weeks.",
                   "growth": "No company with revenue of $100m or more passes the "
                             "filters."}[horizon])
        return
    if horizon != "day":
        _figure(SV.growth_figure(rows))
    st.markdown(SV.growth_rows_html(rows[:SV.SHOWN], horizon), unsafe_allow_html=True)
    _fold(f"All {len(rows)}", SV.growth_rows_html(rows[SV.SHOWN:], horizon))
    if part.get("under_min_revenue"):
        kit.note(f"{part['under_min_revenue']} companies with revenue under $100m are "
                 "counted, not ranked: a growth rate on a small base is the base moving. "
                 "Book value against price is the model's twelve-month figure from its "
                 "last recorded call.")


def _catalysts(kit, payload, horizon) -> None:
    part = payload["themes"]["catalysts"]
    rows, unpriced = part.get("rows") or [], part.get("unpriced") or []
    kit.section("Catalysts and volatility", count=len(rows),
                basis=SV.HORIZON_LABELS[horizon].lower())
    if not rows and not unpriced:
        kit.state("Nothing dated at this horizon",
                  "No pending catalyst falls in the window under these filters.")
        return
    _figure(SV.catalyst_figure(rows))
    st.markdown(SV.catalyst_rows_html(rows[:SV.SHOWN], horizon), unsafe_allow_html=True)
    _fold(f"All {len(rows)} priced", SV.catalyst_rows_html(rows[SV.SHOWN:], horizon))
    _fold(f"{len(unpriced)} dated with no priced gate", SV.unpriced_html(unpriced, horizon))
    kit.note("Each gate's legs are the change in the book's value per share if it passes "
             "or fails, from the last refresh's recorded gates; the list shows them per "
             "share. Ranked by the swing against the recorded price. A dated event with "
             "no priced gate is listed apart, so a gap in the pricing is not read as a "
             "quiet week. The Phase 3 odds have not ranked outcomes so far.")


def _buyouts(kit, payload, horizon) -> None:
    part = payload["themes"]["buyouts"]
    rows = part.get("rows") or []
    kit.section("Buyouts", count=len(rows), basis=SV.HORIZON_LABELS[horizon].lower())
    if rows:
        _figure(SV.buyout_figure(rows))
        st.markdown(SV.buyout_rows_html(rows[:SV.SHOWN], horizon), unsafe_allow_html=True)
        _fold(f"All {len(rows)}", SV.buyout_rows_html(rows[SV.SHOWN:], horizon))
    else:
        kit.state("No deal in the window",
                  "No acquisition was announced or reported for a company in the book "
                  "in the look back.")
    st.markdown(SV.pending_html(part.get("pending") or []), unsafe_allow_html=True)
    kit.note("Announced deals are read from filings and headlines; a reported deal is a "
             "report, carried with its publisher and never merged into a deal. The "
             "counterparty is as the source named it. The procurement lab, on the growth "
             "tab, lines up targets against acquirers.")


@st.fragment(run_every=LOOK_EVERY)
def _themes(api_base: str, kit, controls: dict, horizon: str) -> None:
    payload, problem = read(api_base, _path(controls, horizon))
    if problem:
        kit.state("The strategy read did not load", SV.esc(problem), error=True)
        return
    cols = st.columns(3, gap="medium")
    with cols[0]:
        _growth(kit, payload, horizon)
    with cols[1]:
        _catalysts(kit, payload, horizon)
    with cols[2]:
        _buyouts(kit, payload, horizon)


def _size(api_base: str, kit, controls: dict, horizon: str, pick) -> None:
    """Size and exit: a sum the reader types, against one priced gate in the window. The
    chosen stock's first gate is offered first."""
    payload, problem = read(api_base, _path(controls, horizon))
    rows = ((payload or {}).get("themes") or {}).get("catalysts", {}).get("rows") or []
    kit.section("Size and exit", basis="the book's arithmetic")
    if problem or not rows:
        kit.state("No priced gate to work on",
                  "Choose filters with a priced gate in the window, or another tab.")
        return
    if pick:
        rows = ([r for r in rows if r["ticker"] == pick]
                + [r for r in rows if r["ticker"] != pick])
    with st.container(key=f"sg_size_controls_{horizon}", horizontal=True):
        choice = st.selectbox("Gate", range(len(rows)), key=f"sg_size_gate_{horizon}_{pick or ''}",
                              format_func=lambda i: SV.size_option(rows[i]))
        size = st.number_input("Sum, USD", min_value=0.0, value=10000.0, step=1000.0,
                               key=f"sg_size_sum_{horizon}")
        how = st.segmented_control("Exit", ["gate", "date"], default="gate",
                                   key=f"sg_exit_{horizon}", format_func=lambda e: {
                                       "gate": "At the gate", "date": "By a date"}[e]) or "gate"
        when = (st.date_input("Exit by", value=dt.date.today() + dt.timedelta(days=90),
                              key=f"sg_exit_by_{horizon}") if how == "date" else None)
    chosen = rows[min(choice or 0, len(rows) - 1)]
    params = {"catalyst_id": chosen["catalyst_id"], "size": size}
    if when:
        params["exit_by"] = when.isoformat()
    out, problem = read(api_base, "/strategy/size?" + urllib.parse.urlencode(params))
    if problem:
        kit.state("The arithmetic did not load", SV.esc(problem), error=True)
        return
    st.markdown(SV.size_html(out), unsafe_allow_html=True)


def _lab(api_base: str, kit, horizon: str) -> None:
    """The procurement lab: which small and mid-cap targets fit which acquirers."""
    kit.section("Procurement lab", basis="acquirer and target fit")
    first, _ = read(api_base, "/strategy/lab")
    targets = (first or {}).get("target_list") or []
    acquirers = (first or {}).get("acquirer_list") or []
    with st.container(key="sg_lab_controls", horizontal=True):
        target = st.selectbox("Target", ["any", *targets], key="sg_lab_target",
                              format_func=lambda t: "Any target" if t == "any" else t)
        acquirer = st.selectbox("Acquirer", ["any", *acquirers], key="sg_lab_acquirer",
                                format_func=lambda t: "Any acquirer" if t == "any" else t)
        cap = st.select_slider("Largest target, USD bn", options=[1, 2, 5, 10, 20, 50],
                               value=10, key="sg_lab_cap")
    path = "/strategy/lab" + _query(target=target, acquirer=acquirer,
                                    max_cap_bn=None if cap == 10 else cap)
    lab, problem = read(api_base, path)
    if problem:
        kit.state("The procurement lab did not load", SV.esc(problem), error=True)
        return
    if not lab.get("pairs"):
        kit.state("No pair under these choices",
                  "No target under the size limit, or the target named is worth more "
                  "than it, or has no market value on file.")
        return
    st.markdown(f'<div class="byline">{lab["targets"]} targets against '
                f'{lab["acquirers"]} acquirers, {lab["total"]} pairs; the {len(lab["pairs"])} '
                f'with most conditions met are listed.</div>', unsafe_allow_html=True)
    _figure(SV.lab_figure(lab))
    st.markdown(SV.lab_rows_html(lab["pairs"][:12], horizon), unsafe_allow_html=True)
    _fold(f"All {len(lab['pairs'])} listed pairs", SV.lab_rows_html(lab["pairs"][12:], horizon))
    st.markdown(SV.lab_reading_html(lab), unsafe_allow_html=True)


# --- the page -------------------------------------------------------------------------

def _tab(api_base: str, kit, controls: dict, horizon: str, companies: list) -> None:
    context_key = f"sg_context_{horizon}"
    st.session_state[context_key] = {"horizon": horizon,
                                     "risk": None if controls["risk"] == "any" else controls["risk"],
                                     "engine": None if controls["engine"] == "all" else controls["engine"]}
    pick = _picker(companies, horizon)
    left, right = st.columns([5, 2], gap="medium")
    with left:
        _chart(api_base, kit, horizon, pick)
        _picked_line(api_base, controls, horizon, pick)
    with right:
        kit.ask(api_base, context_key, STARTERS[horizon], f"sg_{horizon}_")
    _themes(api_base, kit, controls, horizon)
    _size(api_base, kit, controls, horizon, pick)
    if horizon == "growth":
        _lab(api_base, kit, horizon)


def render(api_base: str, kit) -> None:
    """The whole page. ``kit`` carries section, state, note, ask(api_base, context_key,
    starters, slot) and trading, the Trading tab's kit for the price chart."""
    opening = _apply_link()
    st.markdown('<div class="sg-title">Strategy</div>', unsafe_allow_html=True)
    with st.container(key="sg_head", horizontal=True):
        controls = _controls()
        if st.button("Read again", key="sg_reload"):
            clear()
            st.rerun()
        if st.button("Back to the engines", key="sg_back"):
            for key in ("engine", "h", "pick"):
                st.query_params.pop(key, None)
            st.session_state.pop("engine", None)
            st.rerun()
    standing, _ = read(api_base, _path(controls, "swing"))
    watch, _ = read(api_base, "/watch", timeout=10)
    if standing:
        st.markdown(SV.standing_html(standing), unsafe_allow_html=True)
        st.markdown(SV.watch_line(watch, standing.get("as_of")), unsafe_allow_html=True)
    companies, problem = read(api_base, "/companies")
    if problem:
        kit.state("The company list did not load", SV.esc(problem), error=True)
        return
    tabs = st.tabs([SV.HORIZON_LABELS[h] for h in SV.HORIZONS],
                   default=SV.HORIZON_LABELS[opening])
    for tab, horizon in zip(tabs, SV.HORIZONS):
        with tab:
            _tab(api_base, kit, controls, horizon, companies or [])
