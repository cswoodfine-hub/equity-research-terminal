"""The Portfolio tab, drawn: what a company sells and what it is developing, on one screen
(``components/portfolio``).

``portfolio_tab_view`` builds what the frame is given; this is the Streamlit side: the reads,
all at once, and the draw. Both sides are sent together, so Marketed and Pipeline switch in the
frame without asking again. A read that is slow (the patents and Medicare after a restart) does
not hold the page: it is drawn without them, says what is still coming, and fills in. The page
this replaced on 2026-12-29 is still in ``streamlit_app.py`` and is drawn with
``ER_PORTFOLIO_PAGE=0``, and wherever neither side can be read.
"""

from __future__ import annotations

import datetime as dt
import os
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, wait

import streamlit as st

import portfolio_tab_view as PV
from components import portfolio

WAIT_S = 120
PATIENCE_S = 4       # how long the page waits for everything before it is drawn with what is in
_AT = "/companies/{ticker}/"
READS = {"verdict": _AT + "forecast-verdict", "approvals": _AT + "approvals",
         "programmes": _AT + "programmes", "trials": _AT + "trials", "revenue": _AT + "revenue",
         "exclusivities": _AT + "exclusivities", "stack": _AT + "patent-stack",
         "split": _AT + "demand/split", "changes": "/changes?ticker={ticker}",
         "competitors": _AT + "competitors", "ira": _AT + "ira",
         "completed": _AT + "completed-trials", "launch": _AT + "launch-timing",
         "payer": _AT + "payer-access", "ytd": _AT + "sales-to-date",
         "labels": _AT + "label-changes", "at_risk": _AT + "revenue-at-risk",
         "rating": _AT + "fair-value?rating_only=true"}
# The page is not drawn until these are in: a side without them would be wrong, not short.
CORE = ("verdict", "approvals", "programmes", "trials", "revenue")
# What a read takes off the page, in the words the page names it by.
NAMES = {"verdict": "our forecast and values", "approvals": "the marketed products",
         "programmes": "the compounds in development", "trials": "the trials",
         "revenue": "reported sales", "exclusivities": "exclusivity dates",
         "stack": "patents and generic filers", "split": "Medicare demand",
         "changes": "moved study dates", "competitors": "copies on the market",
         "ira": "Medicare prices", "completed": "completed studies", "launch": "launch checks",
         "payer": "Medicare access", "ytd": "sales this year", "labels": "label changes",
         "at_risk": "sales losing protection", "rating": "the reliability tier"}


def on() -> bool:
    return os.getenv("ER_PORTFOLIO_PAGE", "1") != "0"


def _answers(asked: dict) -> tuple:
    """({name: answer}, [names that failed], [names still out]) of the reads as they stand."""
    got, failed, out = {}, [], []
    for name, answer in asked.items():
        if not answer.done():
            out.append(name)
            continue
        try:
            got[name] = answer.result()
        except (OSError, ValueError):
            failed.append(name)
    return got, failed, out


def wanted(ticker: str, approvals: list) -> dict | None:
    """The drug another tab asked this one to open, held under one nonce so that a rerun does
    not open it again: a product or compound by its asset, or an approval by its application
    number."""
    asset = st.session_state.pop("profile_asset", None)
    application = st.session_state.pop("pending_product", None)
    if asset is None and application:
        asset = PV.asset_for(application, approvals)
    if asset is not None:
        st.session_state["_pf_open"] = {"ticker": ticker, "id": asset, "nonce": time.time_ns()}
    held = st.session_state.get("_pf_open") or {}
    return {"id": held["id"], "nonce": str(held["nonce"])} if held.get("ticker") == ticker else None


def render(api_base: str, ticker: str, api_get, *, name: str, stage: str, group, build_colours,
           areas: dict, short: dict) -> bool:
    """Draw the page. False where neither the products nor the compounds could be read, so the
    caller can draw the older page, which says why. ``group``, ``build_colours``, ``areas`` and
    ``short`` are the app's own rules for a compound's phase, a product's colour and an area's."""
    company = urllib.parse.quote(ticker)
    pool = ThreadPoolExecutor(max_workers=len(READS))
    asked = {key: pool.submit(api_get, api_base, path.format(ticker=company), WAIT_S)
             for key, path in READS.items()}
    pool.shutdown(wait=False)

    def data() -> tuple:
        got, failed, out = _answers(asked)
        page = PV.payload(got, ticker=ticker, name=name, today=dt.date.today(), group=group,
                          colours=build_colours(got.get("verdict") or {}), areas=areas, short=short,
                          stage=stage, failed=[NAMES[k] for k in failed], waiting=[NAMES[k] for k in out])
        rating = (got.get("rating") or {}).get("rating") or {}
        page["tier"] = (rating.get("tier") or {}).get("label") or ""
        return page, (got.get("approvals") or {}).get("approvals") or [], failed, out

    spot = st.empty()
    if wait([asked[key] for key in CORE], timeout=1).not_done:      # the first time after a restart
        spot.caption(f"Working out {name or ticker}'s products and compounds.")
        wait([asked[key] for key in CORE])
    wait(asked.values(), timeout=PATIENCE_S)
    page, approvals, failed, out = data()
    if "approvals" in failed and "programmes" in failed:
        spot.empty()
        return False
    opened = wanted(ticker, approvals)
    if out:
        with spot.container():
            portfolio.show(page, key="portfolio_frame_first", opened=opened)
        wait(asked.values())
        page = data()[0]
    with spot.container():
        portfolio.show(page, key="portfolio_frame", opened=opened)
    return True
