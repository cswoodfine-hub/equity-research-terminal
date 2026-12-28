"""The Price tab, drawn: one chart that fills the tab (``components/companypage``).

``price_tab_view`` builds what the chart is given; this is the Streamlit side. The tab is
a fragment on a timer: while the market is open it reads Yahoo's live bars again each
minute through the API, which writes nothing, and redraws this tab alone. The reader's
drawings are the one thing it saves, through ``/desk/drawings``, to a file beside the book
(backend/chart_drawings.py).
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request

import streamlit as st

import price_chart
import price_tab_view as PV
from components import companypage

QUICK_S = 6          # what a page load waits for the 12-month values
PATIENT_S = 90       # what a reader who asked for them waits


def _put_drawings(api_base: str, ticker: str, drawings: list) -> str:
    """Save the drawings. Returns why they were not, or nothing."""
    request = urllib.request.Request(
        f"{api_base.rstrip('/')}/desk/drawings/{urllib.parse.quote(ticker)}", method="PUT",
        data=json.dumps({"drawings": drawings}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            got = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        return f"Your drawings were not saved: {exc}."
    return "" if got.get("ok") else f"Your drawings were not saved: {got.get('reason')}."


def render(api_base: str, ticker: str, name: str, prices: dict, api_get) -> None:
    company = f"/companies/{urllib.parse.quote(ticker)}"
    key = f"price_frame_{ticker}"
    held = st.session_state.setdefault(f"price_tab_{ticker}", {"wants": set(), "nonce": None})

    def read(path: str, timeout: int = 30) -> dict:
        """An answer, or nothing where the API gives none: the chart draws what is left."""
        try:
            return api_get(api_base, path, timeout=timeout) or {}
        except (OSError, ValueError):
            return {}

    def live_read(fresh: bool = False) -> dict:
        try:
            return api_get(api_base, f"{company}/prices/live" + ("?fresh=1" if fresh else ""),
                           timeout=12)
        except (OSError, ValueError) as exc:
            return {"ok": False, "reason": f"the API did not answer: {exc}", "bars": {},
                    "live_daily": None, "market": None, "fetched_at": None}

    # A fragment's timer is fixed where the fragment is declared, so the market is asked once
    # here for what it should be: a minute while the session is open, the time to the bell
    # when it opens later today, none when it is closed. The API holds the answer, so the
    # read inside the fragment a moment later costs nothing.
    timer = price_chart.poll_seconds(live_read())

    @st.fragment(run_every=timer)
    def tab():
        # What the chart asked for since the last run, acted on once.
        asked, problem, fresh = st.session_state.get(key) or {}, "", False
        if asked.get("nonce") != held["nonce"]:
            held["nonce"] = asked.get("nonce")
            if "drawings" in asked:
                problem = _put_drawings(api_base, ticker, asked["drawings"])
            fresh = asked.get("want") == "refresh"
            if asked.get("want") in ("intraday", "targets", "moved"):
                held["wants"].add(asked["want"])

        live = live_read(fresh)
        # A run of the fragment alone cannot change its timer. So when the market is found
        # in another state, at the bell or at the close, the page is rerun once to set it,
        # and not again within half a minute, in case a read flickers between answers.
        now = dt.datetime.now().timestamp()
        if (price_chart.poll_kind(price_chart.poll_seconds(live)) != price_chart.poll_kind(timer)
                and now - st.session_state.get("_live_timer_set", 0) > 30):
            st.session_state["_live_timer_set"] = now
            st.rerun()

        bars, today = PV.daily(prices, live)
        said, warn = PV.notes(prices, live, today)
        payload = {
            "ticker": ticker, "name": name, "daily": PV.rows(bars), "five": [], "hour": [],
            "status": PV.status(bars, today, live), "warn": warn, "notes": said,
            "zone": ((live.get("market") or {}).get("timezone") or ""),
            "intraday": "intraday" in held["wants"], "saveProblem": problem,
            "empty": ("Refresh all, in the top bar, files the price history from Yahoo. The live "
                      f"read gave no bars either: {live.get('reason') or 'no free data'}."),
        }
        if not bars:
            companypage.show("price", payload, key=key)
            return
        if payload["intraday"]:
            for base, into in (("5m", "five"), ("60m", "hour")):
                stored = read(f"{company}/prices?interval={base}").get("points") or []
                payload[into] = PV.rows(price_chart.merge_live(
                    stored, (live.get("bars") or {}).get(base)))
        patience = PATIENT_S if "targets" in held["wants"] else QUICK_S
        verdict = read(f"{company}/fair-value?rating_only=true", patience)
        payload["targets"] = (PV.targets(read(f"{company}/street"), verdict)
                              if verdict or "targets" in held["wants"] else None)
        history = read(f"{company}/forecast-history")
        fair = PV.fair_values(history)
        payload.update(
            fair=fair, fairNote=PV.fair_note(history),
            events=read(f"{company}/price-events").get("events") or [],
            sector=read("/benchmarks/XLV/closes").get("points") or [],
            drawings=read(f"/desk/drawings/{urllib.parse.quote(ticker)}").get("drawings") or [])
        if "moved" in held["wants"] and len(fair) > 1:
            why = read(f"{company}/why-moved?start={fair[-2][0]}&end={fair[-1][0]}")
            payload["moved"] = why.get("reading") or [] if why.get("ok") else []
        companypage.show("price", payload, key=key)

    tab()
