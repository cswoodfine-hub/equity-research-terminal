"""The Financials tab, drawn: what a company reported, on one screen (``components/financials``).

``financials_tab_view`` builds what the frame is given; this is the Streamlit side: the
reads, all at once, and the draw. Both bases are read at the start, so Quarters and Years
switch in the frame without asking again. The page this replaced on 2026-12-29 is still in
``streamlit_app.py`` and is drawn with ``ER_FINANCIALS_PAGE=0``, and wherever the statements
themselves cannot be read.
"""

from __future__ import annotations

import os
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import financials_tab_view as FV
from components import financials

PERIODS = 12         # a year of history behind the oldest growth figure, and the seasons in view
WAIT_S = 45
READS = {"quarterly": f"statements?basis=quarterly&periods={PERIODS}",
         "annual": f"statements?basis=annual&periods={PERIODS}",
         "extra": "financials-tab", "report": "report", "cash": "cashflow", "run": "runway"}
# What a read that failed takes off the page, in the words the page names it by.
NAMES = {"extra": "products, the year so far and the group", "report": "the results report",
         "cash": "the cash summary", "run": "the runway"}


def on() -> bool:
    return os.getenv("ER_FINANCIALS_PAGE", "1") != "0"


def read_all(api_base: str, ticker: str, api_get) -> tuple:
    """({name: answer}, [names that failed]). One read failing costs its own panel only."""
    company = f"/companies/{urllib.parse.quote(ticker)}"
    with ThreadPoolExecutor(max_workers=len(READS)) as pool:
        asked = {name: pool.submit(api_get, api_base, f"{company}/{path}", WAIT_S)
                 for name, path in READS.items()}
    got, failed = {}, []
    for name, answer in asked.items():
        try:
            got[name] = answer.result() or {}
        except (OSError, ValueError):
            got[name] = {}
            failed.append(name)
    return got, failed


def render(api_base: str, ticker: str, api_get) -> bool:
    """Draw the page. False where neither basis of the statements could be read, so the
    caller can draw the older page, which says why."""
    got, failed = read_all(api_base, ticker, api_get)
    if "quarterly" in failed and "annual" in failed:
        return False
    named = [NAMES.get(name, f"the {name} statements") for name in failed]
    data = FV.payload(got["quarterly"], got["annual"], got["extra"], got["report"], got["cash"],
                      got["run"], failed=named)
    financials.show(data, key="financials_frame")
    return True
