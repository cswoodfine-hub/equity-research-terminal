"""The Strategy lab, drawn: the middle of the engine dial, across all three engines.

``lab_view`` and ``strategy_view`` build the markup; ``backend/lab.py``,
``backend/signal_test.py`` and ``backend/strategy.py`` make every figure. This module is
the Streamlit side. The house's helpers come in as ``kit`` (the section rule, the state
block, the folded note, the Ask box, and the Trading tab's kit for the price chart).

Four tabs, one drawn at a time:

- **Hunt.** A price chart for a chosen stock with every day a registered rule fired on it,
  where the register's live rules fired in the last month, the gates where the price and
  the book's odds disagree, and the book's reads by theme at a horizon as leads.
- **Draft.** The analyst's drafts: a rule built from the lab's blocks, written down and
  tested through the one harness, or a read on one company put on the thesis log.
- **Record.** The register, kept and dropped, the thesis log, and the lab's tests.
- **M&A lab.** Acquirer and target fit.

What it writes, and nothing else: a draft (``/lab/drafts``, a file beside the book), a
try (``/lab/test``, a line in ledger/), a rule on the register (``/lab/register``) and a
read on the thesis log (``/theses``). Every write goes through ``_send``, which refuses any
other path. No control reaches the broker or places an order, and nothing here tells the
reader to trade.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import streamlit as st

import lab_view as LV
import strategy_view as SV
import trading_page

# Bumped when the page's calls change, for a server running from a worktree.
REVISION = 6

HOLD_SECONDS = 60
FAIL_HOLD_S = 30
LOOK_EVERY = "300s"      # the leads re-read on this timer
CHART_ROWS = 16          # the price chart's height, in the Trading board's grid rows
STRIP_YEARS = 5          # the rule marks under the chart go back this far
WRITES = ("/lab/test", "/lab/register", "/lab/drafts", "/theses")
STARTERS = {
    "hunt": ("Which gates does the price disagree with the book on, and is it the odds or "
             "the payoff?",
             "What has the register's rules fired on this month?"),
    "draft": ("What does a result like this one need before it means anything?",
              "Which of the book's reads has this rule's events in it?"),
}


# --- reading and writing --------------------------------------------------------------------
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


def live(api_base: str, path: str, timeout: int = 30) -> tuple:
    """A read that must not be held: the lab's drafts and tries change under the page."""
    try:
        with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, str(exc).rstrip(".")


def _send(api_base: str, verb: str, path: str, body: dict | None = None,
          timeout: int = 120) -> tuple:
    """The page's only write. (payload, None), or (None, the API's reason)."""
    if not path.startswith(WRITES):
        raise ValueError(f"the lab does not write to {path}")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(api_base.rstrip("/") + path, data=data, method=verb,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except (ValueError, AttributeError):
            detail = None
        return None, str(detail or exc).rstrip(".")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return None, str(exc).rstrip(".")


def clear() -> None:
    _fetch.clear()


def _query(**params) -> str:
    kept = {k: v for k, v in params.items() if v not in (None, "", "any", "all")}
    return ("?" + urllib.parse.urlencode(kept)) if kept else ""


def _figure(svg: str) -> None:
    if svg:
        st.markdown(f'<div class="chart-mount stretch sg-fig">{svg}</div>',
                    unsafe_allow_html=True)


def _html(markup: str) -> None:
    if markup:
        st.markdown(markup, unsafe_allow_html=True)


def _fold(label: str, markup: str) -> None:
    if markup:
        with st.expander(label):
            st.markdown(markup, unsafe_allow_html=True)


# --- the tab and the links ------------------------------------------------------------------
def _apply_link() -> None:
    """A ticker clicked in a list arrives as ``?t=&h=&pick=``: apply it once, before the
    widgets it sets are drawn."""
    tab = (st.query_params.get("t") or "").lower()
    horizon = (st.query_params.get("h") or "").lower()
    pick = (st.query_params.get("pick") or "").upper()
    gate = (st.query_params.get("g") or "").upper()
    ev = st.query_params.get("ev") or ""
    seen = (tab, horizon, pick, gate, ev)
    if st.session_state.get("_sg_linked") == seen:
        return
    st.session_state["_sg_linked"] = seen
    if tab in LV.TABS:
        st.session_state["sg_tab"] = tab
    if horizon in SV.HORIZONS:
        st.session_state["sg_lead_h"] = horizon
    if pick:
        st.session_state["sg_pick"] = pick
        st.session_state["_sg_open_pick"] = True
        # A trial clicked in the deck opens on its card; a ticker alone on the chart.
        st.session_state["sg_ev"] = int(ev) if ev.isdigit() else None
    if gate:
        st.session_state["sg_gate"] = gate


def _go(tab: str, **state) -> None:
    """For a button's on_click: move to a tab and set what it opens on."""
    st.session_state["sg_tab"] = tab
    for key, value in state.items():
        st.session_state[key] = value


def _tab_bar() -> str:
    start = {} if "sg_tab" in st.session_state else {"default": "portfolio"}
    chosen = st.segmented_control("Lab", list(LV.TABS), key="sg_tab", **start,
                                  format_func=lambda t: LV.TAB_LABELS[t],
                                  label_visibility="collapsed")
    if chosen not in LV.TABS:
        chosen = st.session_state.get("_sg_tab_last", "portfolio")
    st.session_state["_sg_tab_last"] = chosen
    return chosen


# --- Hunt -----------------------------------------------------------------------------------
def _new_read(api_base: str, ticker: str, horizon_days: int = 90) -> None:
    got, problem = _send(api_base, "PUT", "/lab/drafts", {"draft": {
        "kind": "read", "read": {"ticker": ticker, "side": "outperform",
                                 "horizon_days": horizon_days}}})
    if got:
        _go("draft", _sg_sel_next=got["id"])
    else:
        st.session_state["_sg_flash"] = f"The draft was not saved: {problem}"


def _open_pick() -> None:
    st.session_state["_sg_open_pick"] = True
    st.session_state["sg_ev"] = None


def _picker(companies: list):
    names = {c["ticker"]: c.get("name") or "" for c in companies}
    held = st.session_state.get("sg_pick")
    if held and held not in names:
        st.session_state["sg_pick"] = None
    start = {} if "sg_pick" in st.session_state else {"index": None}
    return st.selectbox("Stock", sorted(names), key="sg_pick", **start,
                        placeholder="Look up a stock", on_change=_open_pick,
                        label_visibility="collapsed",
                        format_func=lambda t: f"{t}  {names.get(t, '')}")


def _marks(api_base: str, pick: str) -> None:
    marks, problem = read(api_base, f"/lab/marks/{urllib.parse.quote(pick)}")
    if problem:
        return
    start = (dt.date.today() - dt.timedelta(days=365 * STRIP_YEARS)).isoformat()
    _figure(LV.marks_strip(marks, start))
    _html(LV.marks_summary(marks))


def _hunt_controls(companies: list) -> dict:
    """The Hunt tab's filters and its stock lookup, on the tab bar's own line."""
    risk = st.segmented_control(
        "Risk", ["any", *SV.RISKS], default="any", key="sg_risk",
        format_func=lambda r: "Any risk" if r == "any" else r.capitalize(),
        label_visibility="collapsed",
        help="High: a gate carrying a fifth of the book's value, under 12 months of "
             "cash, or volatility of 60% a year or more. Low: none of those, "
             "cash-generating or 24 months of cash, and volatility under 30%.") or "any"
    engine = st.selectbox(
        "Engine", ["all", *SV.ENGINE_LABELS], key="sg_engine", label_visibility="collapsed",
        format_func=lambda e: "All engines" if e == "all" else SV.ENGINE_LABELS[e])
    pick = _picker(companies)
    return {"risk": risk, "engine": engine, "pick": pick}


@st.fragment(run_every=LOOK_EVERY)
def _deck(api_base: str, kit, controls: dict) -> None:
    """The whole tab in one grid the height of the window (``SV.deck_html``)."""
    payloads, problems = {}, {}
    for horizon in SV.HORIZONS:
        payloads[horizon], problems[horizon] = read(api_base, "/strategy" + _query(
            horizon=horizon, risk=controls["risk"], engine=controls["engine"]))
    gates, _problem = read(api_base, "/lab/gates")
    odds, _problem = read(api_base, "/gate-odds")
    firing, _problem = read(api_base, "/lab/firing")
    _html(SV.deck_html(payloads, problems, (gates or {}).get("market"), odds, firing))
    pending = ((payloads.get("growth") or {}).get("themes") or {}).get("buyouts") or {}
    standing, _ = read(api_base, "/strategy?horizon=swing")
    watch, _ = read(api_base, "/watch", timeout=10)
    foot = [f'<div>{SV.esc(SV.deck_legend((odds or {}).get("calibration")))}</div>']
    if standing:
        foot.append(SV.standing_html(standing))
        foot.append(SV.watch_line(watch, standing.get("as_of")))
    foot.append(SV.pending_html(pending.get("pending") or []))
    foot.append(LV.unbuilt_line(firing))
    _html(f'<details class="sg-foot"><summary>{SV.esc(SV.DECK_SHORT)}</summary>'
          + "".join(foot) + "</details>")


def _event_card(api_base: str, pick: str, ev: int) -> None:
    """The trial's card: its date and on whose word, the book's stake, the options' move
    and its path, and the record on readouts like it (``SV.event_card_html``)."""
    row = None
    for horizon in SV.HORIZONS:
        payload, _p = read(api_base, f"/strategy?horizon={horizon}")
        cat = ((payload or {}).get("themes") or {}).get("catalysts") or {}
        row = next((r for r in list(cat.get("rows") or []) + list(cat.get("unpriced") or [])
                    if r.get("catalyst_id") == ev), None)
        if row:
            break
    gates, _p = read(api_base, "/lab/gates")
    move = next((m for m in ((gates or {}).get("market") or {}).get("rows") or []
                 if m.get("catalyst_id") == ev), None)
    if row is None and move is None:
        _html('<div class="ki-empty">That trial is no longer on the calendar.</div>')
        return
    row = dict(row or {"ticker": pick, "catalyst_id": ev, "title": move.get("title"),
                       "kind": move.get("catalyst_type"),
                       "expected_date": move.get("expected_date"),
                       "date_confidence": move.get("date_confidence"),
                       "guided": move.get("guided")})
    if not row.get("phase"):
        tag = SV._phase_tag(row) or SV._phase_tag({"title": (move or {}).get("title")
                                                   or row.get("trial")})
        row["phase"] = int(tag[2]) if tag.startswith("Ph") else None
    cal, _p = read(api_base, "/lab/gates/calibration")
    _html(SV.event_card_html(row, move, cal))
    if move:
        implied, _p = read(api_base, f"/companies/{urllib.parse.quote(pick)}/implied")
        event = next((e for e in (implied or {}).get("events") or []
                      if e.get("title") == move.get("title")), None)
        path = LV.history_svg(event) if event else ""
        if path:
            _html('<div class="sg-hsub"><span>The options\' move by the day it was read'
                  '</span></div>' + path)


@st.dialog("Look up a stock", width="large")
def _lookup(api_base: str, kit, companies: list, pick: str) -> None:
    """One company's price with the days each rule fired on it, a draft, and the Ask
    box, over the deck rather than under it."""
    engine = next((c.get("engine") for c in companies if c["ticker"] == pick), None)
    name = next((c.get("name") for c in companies if c["ticker"] == pick), "") or ""
    with st.container(key="sg_pickrow", horizontal=True, vertical_alignment="center"):
        _html(f'<div class="sg-pickname"><b>{SV.esc(pick)}</b> {SV.esc(name)}</div>')
        st.button(f"Draft a read on {pick}", key="sg_draft_read",
                  on_click=_new_read, args=(api_base, pick))
        _html(f'<div class="byline sg-hw"><a href="{SV.esc(SV.company_href(pick, engine))}"'
              f' target="_self">Open {SV.esc(pick)}\'s page</a></div>')
    ev = st.session_state.get("sg_ev")
    if isinstance(ev, int):
        _event_card(api_base, pick, ev)
    trading_page._price(api_base, pick, kit.trading, ("Price chart", pick),
                        "sg_hunt", {"h": CHART_ROWS, "width": 900}, {})
    _marks(api_base, pick)
    st.session_state["sg_context_hunt"] = {"tab": "hunt", "ticker": pick}
    kit.ask(api_base, "sg_context_hunt", STARTERS["hunt"], "sg_hunt_")


def _hunt(api_base: str, kit, companies: list, controls: dict) -> None:
    st.session_state.setdefault("sg_context_hunt", {"tab": "hunt"})
    _deck(api_base, kit, controls)
    pick = controls.get("pick")
    if pick and st.session_state.pop("_sg_open_pick", False):
        _lookup(api_base, kit, companies, pick)


# --- the gate cockpit ------------------------------------------------------------------------
def _gate_key(row: dict) -> str:
    return f'{row.get("ticker")}-{row.get("asset_id")}'


def _reset_settings() -> None:
    for key in ("sg_g_peak", "sg_g_price", "sg_g_launch", "sg_g_wacc"):
        st.session_state.pop(key, None)


def _market(api_base: str, kit, market: dict | None) -> None:
    """The events ahead by what the options market prices, above the cockpit's own list:
    a gate the book sizes under a fifth of its company never reaches that list, and a
    company the book does not value has no gate at all."""
    rows = (market or {}).get("rows") or []
    kit.section("Sized by the market", count=len(rows),
                basis="events ahead, largest options-implied move first")
    cal, _problem = read(api_base, "/lab/gates/calibration")
    score, _problem = read(api_base, "/lab/readout-ranges/score")
    _html(LV.score_line(score) or LV.calibration_line(cal))
    if rows:
        _html(LV.market_html(market))
        _history(api_base, rows)
    else:
        kit.state("No implied move on file", SV.esc((market or {}).get("reason")
                                                    or "Nothing has been recorded yet."))
    # Since the call log began: before it the book had recorded no stake to set a
    # readout against, and the options record is younger still.
    readouts = [r for r in (cal or {}).get("rows") or [] if r.get("state") != "before_log"]
    if (score or {}).get("rows"):
        _fold(f"Each result against what was on file before it ({len(score['rows'])})",
              LV.score_html(score))
    if readouts:
        _fold(f"Each signed readout against the gate priced on its drug ({len(readouts)})",
              LV.calibration_html({"rows": readouts}))


def _history(api_base: str, rows: list) -> None:
    """One priced event's move by the day it was read, from the daily record."""
    with st.expander("How a priced move has changed"):
        keys = list(range(len(rows)))
        chosen = st.selectbox("Event", keys, key="sg_implied",
                              format_func=lambda i: LV.history_option(rows[i]))
        row = rows[chosen if chosen in keys else 0]
        got, problem = read(api_base, f'/companies/{urllib.parse.quote(str(row["ticker"]))}'
                                      "/implied")
        if problem:
            _html(f'<div class="byline">The record did not load: {SV.esc(problem)}</div>')
            return
        event = LV.history_event(got, row.get("title"))
        _figure(LV.history_svg(event))
        _html(LV.history_words(event))


def _gates(api_base: str, kit) -> None:
    """One priced gate at a time: the breakeven odds against the book's, what the price
    needs where it sits outside the legs, and the inputs that move the breakeven most.
    Settings re-run the asset's forecast through the API; nothing is saved."""
    listed, problem = read(api_base, "/lab/gates")
    # Two panes side by side, each the height of the window and moving on its own
    # (assets/fixedpage.css): what the market sizes, and the one gate that is open.
    sized, opened = st.columns(2, gap="medium")
    with sized, st.container(key="fx_pane_market"):
        _market(api_base, kit, (listed or {}).get("market"))
    with opened, st.container(key="fx_pane_gate"):
        _gate(api_base, kit, listed, problem)


def _gate(api_base: str, kit, listed: dict | None, problem) -> None:
    rows = (listed or {}).get("rows") or []
    kit.section("Gate cockpit", count=len(rows),
                basis="gates that carry a fifth of their company, soonest first")
    if problem:
        kit.state("The gates did not load", SV.esc(problem), error=True)
        return
    if not rows:
        kit.state("No gate to open", SV.esc((listed or {}).get("reason")
                                           or "No priced gate carries its company."))
        return
    keys = [_gate_key(r) for r in rows]
    by_key = dict(zip(keys, rows))
    if st.session_state.get("sg_gate") not in by_key:
        st.session_state["sg_gate"] = keys[0]
    chosen = st.selectbox("Gate", keys, key="sg_gate", on_change=_reset_settings,
                          format_func=lambda k: LV.gate_option(by_key[k]))
    row = by_key[chosen]
    path = f'/lab/gates/{row["ticker"]}/{row["asset_id"]}'

    base, problem = live(api_base, path)
    if problem or not base:
        kit.state("The cockpit did not load", SV.esc(problem or "no answer"), error=True)
        return
    inputs = base.get("inputs") or {}
    # The figures first and the settings under them, though the settings are read first.
    left, right = st.container(), st.container()
    with right:
        _html('<div class="sg-sub">Settings</div>')
        with st.form("sg_gate_form", border=False):
            one, two, three, four = st.columns(4, gap="small")
            peak = one.number_input("Peak sales (x the book's)", 0.1, 10.0, step=0.1,
                                   key="sg_g_peak", value=1.0, format="%.2f")
            price = two.number_input("Net price (x the book's)", 0.1, 10.0, step=0.1,
                                    key="sg_g_price", value=1.0, format="%.2f")
            launch = (three.number_input("Launch year", int(inputs["launch"]) - 5,
                                      int(inputs["launch"]) + 10, step=1,
                                      key="sg_g_launch", value=int(inputs["launch"]))
                      if inputs.get("launch") else None)
            wacc = (four.number_input("Discount rate (%)", 1.0, 30.0, step=0.5,
                                    key="sg_g_wacc", value=round(inputs["wacc"] * 100, 2),
                                    format="%.2f")
                    if inputs.get("wacc") is not None else None)
            st.form_submit_button("Run the settings")
        _html('<div class="byline">Each setting re-runs the asset\'s forecast. The rest of '
              'the company and the odds at each leg are held. Nothing is saved.</div>')
    # The rate goes only when it was moved: the box shows it rounded, and sending the
    # rounded figure back would move the breakeven by the rounding.
    wacc_moved = wacc is not None and abs(wacc - round(inputs["wacc"] * 100, 2)) > 1e-9
    params = {"peak": peak, "price": price, "launch": launch,
              "wacc": (wacc / 100.0) if wacc_moved else None}
    moved = (abs(peak - 1.0) > 1e-9 or abs(price - 1.0) > 1e-9
             or (launch is not None and launch != inputs.get("launch"))
             or (wacc is not None and abs(wacc - round(inputs["wacc"] * 100, 2)) > 1e-9))
    cockpit = base
    if moved:
        cockpit, problem = live(api_base, path + _query(**params))
        if problem or not cockpit:
            with right:
                kit.state("Those settings did not run", SV.esc(problem or "no answer"),
                          error=True)
            cockpit = base
    with left:
        _html(LV.cockpit_head_html(base))
        rng, _problem = read(api_base, f'/companies/{urllib.parse.quote(str(row["ticker"]))}'
                                       "/readout-ranges")
        _html(LV.ranges_line(rng))
        _figure(LV.legs_figure(base))
        if base.get("reason"):
            kit.state("Nothing to move", SV.esc(base["reason"]))
            return
        if moved and cockpit is not base:
            _html(f'<div class="lb-sentence">At these settings the breakeven is '
                  f'{SV.esc(LV.share(cockpit.get("breakeven_set")))}, against '
                  f'{SV.esc(LV.share(base.get("breakeven")))} at the book\'s inputs.</div>')
    with left:
        kit.section("What moves the breakeven",
                    basis="each input moved one step either way from the settings in force")
        _figure(LV.tornado_figure(cockpit))
        _html(LV.tornado_note(cockpit))
    # The record as it stands, from the live report (odds_calibration), never a figure
    # fixed in the copy: the AUC the note once quoted was a Phase 2 study's, and stale.
    kit.note("Indicative, like the forecast sliders it is built on: it calibrates which "
             "input the gap rests on, not a new value. "
             + LV.calibration_words(base.get("calibration") or (listed or {}).get("calibration"))
             + " Whether the book's odds beat the market's is what the call log measures "
             "as gates resolve.")


# --- Draft ----------------------------------------------------------------------------------
def _new_rule(api_base: str) -> None:
    got, problem = _send(api_base, "PUT", "/lab/drafts", {"draft": {
        "kind": "rule", "spec": {"block": "filing_item"}}})
    if got:
        st.session_state["_sg_sel_next"] = got["id"]
    else:
        st.session_state["_sg_flash"] = f"The draft was not saved: {problem}"


def _new_blank_read(api_base: str) -> None:
    got, problem = _send(api_base, "PUT", "/lab/drafts", {"draft": {
        "kind": "read", "read": {"side": "outperform", "horizon_days": 90}}})
    if got:
        st.session_state["_sg_sel_next"] = got["id"]
    else:
        st.session_state["_sg_flash"] = f"The draft was not saved: {problem}"


def _remove(api_base: str, draft_id: str) -> None:
    _send(api_base, "DELETE", f"/lab/drafts/{urllib.parse.quote(draft_id)}")
    st.session_state["_sg_sel_next"] = None


def _choice(label, options, key, current, fmt=None, **kw):
    """A selectbox that opens on the draft's value the first time it is drawn."""
    options = list(options)
    start = {} if key in st.session_state else {
        "index": options.index(current) if current in options else 0}
    return st.selectbox(label, options, key=key, format_func=fmt or str, **start, **kw)


def _rule_editor(api_base: str, kit, draft: dict, catalogue: dict) -> dict:
    """The rule's fields, laid out as the sentence reads. Returns the spec as drawn."""
    did, spec = draft["id"], draft["spec"]
    blocks = {b["key"]: b for b in catalogue["blocks"]}
    filters = {f["key"]: f for f in catalogue["filters"]}
    k = lambda name: f"sg_r_{did}_{name}"
    with st.container(key=f"sg_rule_{did}", horizontal=True):
        block_key = _choice("After", list(blocks), k("block"), spec["block"],
                            fmt=lambda b: blocks[b]["label"]
                            + ("" if blocks[b]["testable"] else " (forward only)"))
        block = blocks[block_key]
        params = {}
        for p in block["params"]:
            current = spec["params"].get(p["name"]) if block_key == spec["block"] else None
            if p["kind"] == "choice":
                labels = dict(p["choices"])
                params[p["name"]] = _choice(p["name"].replace("_", " ").capitalize(),
                                            [c[0] for c in p["choices"]],
                                            k(f"{block_key}_{p['name']}"),
                                            current if current is not None else p["default"],
                                            fmt=lambda v, labels=labels: labels.get(v, v))
            else:
                key = k(f"{block_key}_{p['name']}")
                value = st.number_input(
                    p["name"].capitalize(), min_value=float(p["min"]),
                    max_value=float(p["max"]), step=1.0, key=key,
                    **({} if key in st.session_state else
                       {"value": float(current if current is not None else p["default"])}))
                params[p["name"]] = int(value) if value == int(value) else value
    with st.container(key=f"sg_rule_f_{did}", horizontal=True):
        chosen = {}
        for name in ("cap", "engine", "gap_days", "min_dollar_volume"):
            f = filters[name]
            fmt = {"gap_days": lambda v: "every event" if not v else f"first in {v} days",
                   "min_dollar_volume": lambda v: "no floor" if not v else LV.money(v),
                   "engine": lambda v: "any engine" if v == "any"
                   else SV.ENGINE_LABELS.get(v, v)}.get(name)
            chosen[name] = _choice(f["label"], f["choices"], k(name),
                                   spec["filters"].get(name, f["default"]), fmt=fmt)
        side = _choice("The share", catalogue["sides"], k("side"), spec["side"],
                       fmt=lambda s: LV.SIDE_WORDS[s])
        horizons = dict((d, label) for label, d in catalogue["horizons"])
        horizon = _choice("Over", list(horizons), k("horizon"), spec["horizon"],
                          fmt=lambda d: f"{horizons[d]}, {d} sessions")
    return {"block": block_key, "params": params, "filters": chosen, "side": side,
            "horizon": horizon}


def _rule(api_base: str, kit, draft: dict, catalogue: dict) -> None:
    spec = _rule_editor(api_base, kit, draft, catalogue)
    sent = f"_sg_sent_{draft['id']}"
    if spec != draft["spec"] and st.session_state.get(sent) != spec:
        # Saved once a change, so a value the API writes back differently (a float for
        # an int) cannot set the page saving and rerunning forever.
        st.session_state[sent] = spec
        _send(api_base, "PUT", "/lab/drafts",
              {"draft": {"id": draft["id"], "kind": "rule", "spec": spec,
                         "title": ""}})
        st.rerun()
    _html(f'<div class="lb-sentence">{SV.esc(draft.get("words") or "")}</div>')
    _html(LV.draft_status(draft, catalogue.get("standard")))
    result_key = f"sg_res_{draft['id']}"
    with st.container(key=f"sg_rule_act_{draft['id']}", horizontal=True):
        if not draft.get("registered"):
            if st.button("Write it down", key=f"sg_reg_{draft['id']}",
                         help="Puts the rule on the register as it stands. Written down "
                              "before any test, it needs t of 2 to pass; after one, 3."):
                got, problem = _send(api_base, "POST", "/lab/register", {"spec": spec})
                if got:
                    clear()
                    st.session_state["_sg_flash"] = (
                        f"On the register as {got['name']}, "
                        f"{got['basis'].replace('_', ' ')}.")
                else:
                    st.session_state["_sg_flash"] = f"Not written down: {problem}"
                st.rerun()
        if st.button("Test", key=f"sg_test_{draft['id']}", type="primary",
                     help="Measures the rule against XBI and a same-day placebo after "
                          "costs, and keeps the try."):
            with st.spinner("Measuring against XBI and the placebo"):
                got, problem = _send(api_base, "POST", "/lab/test", {"spec": spec})
            if got:
                st.session_state[result_key] = got
            else:
                st.session_state["_sg_flash"] = f"The test did not run: {problem}"
            st.rerun()
        st.button("Remove draft", key=f"sg_rm_{draft['id']}", on_click=_remove,
                  args=(api_base, draft["id"]))
    test = st.session_state.get(result_key)
    if test and test.get("hash") != draft.get("hash"):
        test = None
    if test:
        kit.section("Result", basis=f"against {test.get('benchmark', 'XBI')}")
        _figure(LV.path_figure(test))
        _html(LV.result_html(test))
        _fold("At each liquidity floor", LV.floors_html(test))
        _fold("At the other horizons", LV.horizons_html(test))


def _read(api_base: str, kit, draft: dict, companies: list) -> None:
    did, read = draft["id"], draft.get("read") or {}
    names = {c["ticker"]: c.get("name") or "" for c in companies}
    k = lambda name: f"sg_t_{did}_{name}"
    with st.container(key=f"sg_read_{did}", horizontal=True):
        options = sorted(names)
        start = ({} if k("ticker") in st.session_state else
                 {"index": options.index(read["ticker"])
                  if read.get("ticker") in options else None})
        ticker = st.selectbox("Company", options, key=k("ticker"), **start,
                              placeholder="Select a company",
                              format_func=lambda t: f"{t}  {names.get(t, '')}")
        side = _choice("The share will", ["outperform", "underperform"], k("side"),
                       read.get("side") or "outperform", fmt=lambda s: LV.SIDE_WORDS[s])
        horizons = dict(LV.READ_HORIZONS)
        horizon = _choice("Over", list(horizons), k("horizon"),
                          read.get("horizon_days") or 90, fmt=lambda d: horizons[d])
    claim = st.text_area("The claim, in a sentence", value=read.get("claim") or "",
                         key=k("claim"), height=70)
    rests = st.text_area("What in the book it rests on", value=read.get("rests_on") or "",
                         key=k("rests"), height=70)
    wrong = st.text_area("What would show it was wrong", value=read.get("wrong_if") or "",
                         key=k("wrong"), height=70)
    now = {"ticker": ticker, "side": side, "horizon_days": horizon, "claim": claim,
           "rests_on": rests, "wrong_if": wrong}
    if any(str(now[f] or "") != str(read.get(f) or "") for f in now):
        _send(api_base, "PUT", "/lab/drafts",
              {"draft": {"id": did, "kind": "read", "read": now, "title": ""}})
    with st.container(key=f"sg_read_act_{did}", horizontal=True):
        if st.button("Put on the record", key=f"sg_rec_{did}", type="primary",
                     help="Appends the read to the thesis log. It is marked against XBI on "
                          "its due date and can never be changed."):
            got, problem = _send(api_base, "POST", "/theses", LV.thesis_body(now))
            if got:
                _send(api_base, "DELETE", f"/lab/drafts/{urllib.parse.quote(did)}")
                st.session_state["_sg_sel_next"] = None
                st.session_state["_sg_flash"] = (
                    f"On the record as thesis {got.get('id')}, due {got.get('due')}.")
            else:
                st.session_state["_sg_flash"] = f"Not put on the record: {problem}"
            st.rerun()
        st.button("Remove draft", key=f"sg_rm_{did}", on_click=_remove,
                  args=(api_base, did))
    kit.note("A read is marked against XBI from the last close on the day it is put on the "
             "record to the due date, and is right when the excess falls on its side. It "
             "is never re-marked or edited; a second thought is a new read.")


def _size_fold(api_base: str, kit) -> None:
    with st.expander("Size and exit on a priced gate"):
        horizon = st.segmented_control("Window", list(SV.HORIZONS), key="sg_size_h",
                                       default="swing",
                                       format_func=lambda h: SV.HORIZON_LABELS[h]) or "swing"
        payload, problem = read(api_base, "/strategy" + _query(horizon=horizon))
        rows = ((payload or {}).get("themes") or {}).get("catalysts", {}).get("rows") or []
        if problem or not rows:
            kit.state("No priced gate in this window", "Choose another window.")
            return
        with st.container(key="sg_size_controls", horizontal=True):
            choice = st.selectbox("Gate", range(len(rows)), key=f"sg_size_gate_{horizon}",
                                  format_func=lambda i: SV.size_option(rows[i]))
            size = st.number_input("Sum, USD", min_value=0.0, value=10000.0, step=1000.0,
                                   key="sg_size_sum")
            how = st.segmented_control("Exit", ["gate", "date"], default="gate",
                                       key="sg_exit", format_func=lambda e: {
                                           "gate": "At the gate", "date": "By a date"}[e]) \
                or "gate"
            when = (st.date_input("Exit by", value=dt.date.today() + dt.timedelta(days=90),
                                  key="sg_exit_by") if how == "date" else None)
        chosen = rows[min(choice or 0, len(rows) - 1)]
        params = {"catalyst_id": chosen["catalyst_id"], "size": size}
        if when:
            params["exit_by"] = when.isoformat()
        out, problem = read(api_base, "/strategy/size?" + urllib.parse.urlencode(params))
        if problem:
            kit.state("The arithmetic did not load", SV.esc(problem), error=True)
            return
        _html(SV.size_html(out))


def _draft(api_base: str, kit, companies: list) -> None:
    catalogue, problem = read(api_base, "/lab/blocks")
    if problem:
        kit.state("The lab did not load", SV.esc(problem), error=True)
        return
    got, problem = live(api_base, "/lab/drafts")
    drafts = (got or {}).get("drafts") or []
    ids = [d["id"] for d in drafts]
    if "_sg_sel_next" in st.session_state:
        st.session_state["sg_draft_sel"] = st.session_state.pop("_sg_sel_next")
    if st.session_state.get("sg_draft_sel") not in ids:
        st.session_state["sg_draft_sel"] = ids[0] if ids else None
    rail, main, side = st.columns([2, 5, 2], gap="medium")
    with rail:
        with st.container(key="sg_new", horizontal=True):
            st.button("New rule", key="sg_new_rule", on_click=_new_rule, args=(api_base,))
            st.button("New read", key="sg_new_read", on_click=_new_blank_read,
                      args=(api_base,))
        if drafts:
            titles = {d["id"]: (("Rule: " if d["kind"] == "rule" else "Read: ")
                                + LV.short(d.get("title"), 60)) for d in drafts}
            st.radio("Drafts", ids, key="sg_draft_sel", format_func=titles.get,
                     label_visibility="collapsed")
        else:
            _html('<div class="byline">No drafts yet. A rule is built from the lab\'s '
                  'blocks and tested against XBI; a read is a claim on one company put '
                  'on the record.</div>')
    draft = next((d for d in drafts if d["id"] == st.session_state.get("sg_draft_sel")),
                 None)
    context = {"tab": "draft"}
    if draft:
        context["kind"] = draft["kind"]
        if draft["kind"] == "rule":
            context.update(block=draft["spec"]["block"], side=draft["spec"]["side"],
                           horizon=draft["spec"]["horizon"])
        else:
            context["side"] = (draft.get("read") or {}).get("side")
    st.session_state["sg_context_draft"] = context
    with main:
        if problem:
            kit.state("The drafts did not load", SV.esc(problem), error=True)
        elif not draft:
            kit.state("Start with an idea", "New rule: an event the book records, and "
                      "what the share does after it. New read: a claim on one company, "
                      "with what would show it wrong.")
        elif draft["kind"] == "rule":
            _rule(api_base, kit, draft, catalogue)
        else:
            _read(api_base, kit, draft, companies)
        _size_fold(api_base, kit)
    with side:
        kit.ask(api_base, "sg_context_draft", STARTERS["draft"], "sg_draft_")


# --- Record ---------------------------------------------------------------------------------
def _record(api_base: str, kit) -> None:
    st.session_state["sg_context_record"] = {"tab": "record"}
    register, problem = read(api_base, "/signals", timeout=120)
    tries, _ = live(api_base, "/lab/tries")
    kit.section("The register", count=len((register or {}).get("signals") or []),
                basis="every rule tried, kept or dropped")
    if problem:
        kit.state("The register did not load", SV.esc(problem), error=True)
    else:
        _html(LV.register_line(register, tries))
        _html(LV.register_html(register))
    theses, problem = live(api_base, "/theses")
    kit.section("Reads on the record", basis="the thesis log, marked against XBI")
    if problem:
        kit.state("The thesis log did not load", SV.esc(problem), error=True)
    else:
        _html(LV.theses_html(theses))
    recent = (tries or {}).get("recent") or []
    kit.section("Recent tests", count=(tries or {}).get("tests", 0),
                basis="every test is kept")
    if recent:
        _html('<div class="lb-rows">' + "".join(
            f'<div class="lb-row"><span class="lb-day">{SV.esc(str(t.get("at"))[:10])}</span>'
            f'<span class="lb-words">{SV.esc(LV.short(t.get("words") or t.get("hash"), 120))}'
            f'</span><span class="lb-meta">{SV.esc(t.get("verdict") or "")}</span></div>'
            for t in recent) + "</div>")
    else:
        kit.state("No test yet", "Tests run in Draft are kept here, one line each.")


# --- Portfolio ------------------------------------------------------------------------------
def _portfolio(api_base: str, kit) -> None:
    st.session_state["sg_context_portfolio"] = {"tab": "portfolio"}
    got, problem = read(api_base, "/lab/portfolio")
    if problem:
        kit.state("The portfolio did not load", SV.esc(problem), error=True)
        return
    if not (got or {}).get("run"):
        kit.state("No portfolio built yet", SV.esc((got or {}).get("reason") or ""))
        return
    _html(LV.portfolio_stats_html(got))
    kit.section("Holdings", count=len(got.get("holdings") or []),
                basis=f"built {got.get('run')}, closes of {got.get('price_date')}")
    _html(LV.portfolio_html(got))
    _html(LV.portfolio_notes_html(got))


# --- M&A lab --------------------------------------------------------------------------------
def _ma(api_base: str, kit) -> None:
    st.session_state["sg_context_ma"] = {"tab": "ma"}
    kit.section("Procurement lab", basis="acquirer and target fit")
    first, _ = read(api_base, "/strategy/lab")
    targets = (first or {}).get("target_list") or []
    acquirers = (first or {}).get("acquirer_list") or []
    chart, pairs = st.columns([1, 1.2], gap="medium")
    with chart, st.container(key="fx_pane_map"):
        with st.container(key="sg_lab_controls", horizontal=True):
            target = st.selectbox("Target", ["any", *targets], key="sg_lab_target",
                                  format_func=lambda t: "Any target" if t == "any" else t)
            acquirer = st.selectbox("Acquirer", ["any", *acquirers], key="sg_lab_acquirer",
                                    format_func=lambda t: "Any acquirer" if t == "any" else t)
            cap = st.select_slider("Largest target, USD bn", options=[1, 2, 5, 10, 20, 50],
                                   value=10, key="sg_lab_cap")
        lab, problem = read(api_base, "/strategy/lab" + _query(
            target=target, acquirer=acquirer, max_cap_bn=None if cap == 10 else cap))
        if problem:
            kit.state("The procurement lab did not load", SV.esc(problem), error=True)
            return
        if not lab.get("pairs"):
            kit.state("No pair under these choices",
                      "No target under the size limit, or the target named is worth more "
                      "than it, or has no market value on file.")
            return
        _figure(SV.lab_figure(lab))
        _html(SV.lab_reading_html(lab))
    with pairs, st.container(key="fx_pane_pairs"):
        _html(f'<div class="byline">{lab["targets"]} targets against {lab["acquirers"]} '
              f'acquirers, {lab["total"]} pairs; the {len(lab["pairs"])} with most conditions '
              f'met are listed.</div>')
        _html(SV.lab_rows_html(lab["pairs"], "growth"))


# --- the page -------------------------------------------------------------------------------
def render(api_base: str, kit) -> None:
    """The whole page. ``kit`` carries section, state, note, ask(api_base, context_key,
    starters, slot) and trading, the Trading tab's kit for the price chart."""
    _apply_link()
    companies, problem = read(api_base, "/companies")
    _html('<div class="sg-title">Investment Portfolio</div>')
    controls = {}
    with st.container(key="sg_head", horizontal=True, vertical_alignment="center"):
        tab = _tab_bar()
        if tab == "hunt" and not problem:
            controls = _hunt_controls(companies or [])
        if st.button("Read again", key="sg_reload"):
            clear()
            st.rerun()
        if st.button("Back to the engines", key="sg_back"):
            for key in ("engine", "t", "h", "pick", "g"):
                st.query_params.pop(key, None)
            st.session_state.pop("engine", None)
            st.rerun()
    flash = st.session_state.pop("_sg_flash", None)
    if flash:
        _html(f'<div class="lb-flash">{SV.esc(flash)}</div>')
    # The heading and the pages' switch stay; what a page holds is fitted under them, and a
    # list longer than the window moves inside this container (assets/fixedpage.css).
    with st.container(key="fx_page"):
        _page(api_base, kit, tab, companies or [], problem, controls)


def _page(api_base: str, kit, tab: str, companies: list, problem, controls: dict) -> None:
    if problem:
        kit.state("The company list did not load", SV.esc(problem), error=True)
        return
    if tab == "hunt":
        # One screen: the standing lines and the watch move to the deck's foot.
        _hunt(api_base, kit, companies, controls)
        return
    _html(f'<div class="byline lb-tagline">{SV.esc(LV.TAB_WORDS[tab])}</div>')
    if tab == "portfolio":
        _portfolio(api_base, kit)
        return
    standing, _ = read(api_base, "/strategy?horizon=swing")
    watch, _ = read(api_base, "/watch", timeout=10)
    if standing:
        _html(SV.standing_html(standing))
        _html(SV.watch_line(watch, standing.get("as_of")))
    if tab == "draft":
        _draft(api_base, kit, companies)
    elif tab == "gates":
        _gates(api_base, kit)
    elif tab == "record":
        _record(api_base, kit)
    else:
        _ma(api_base, kit)
