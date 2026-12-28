"""Which engine a company opens on, and which company a search names.

An engine narrows the picker to its own companies, and 25 of the 76 are on none
(``backend/engines.py``): the rule calls them biotech and the catalyst focus list leaves
them off. They are read with no engine open, which is the whole universe. So the engine
follows the company in hand. Until 2026-12-28 it went the other way: a link to BioMarin
opened it and the next click put the page back on big pharma's first company, and the
search box, which is how such a company is meant to be reached, looked only inside the
engine already open.

Pure. The app passes the list it read from ``/companies`` and applies what comes back.
"""
from __future__ import annotations


def engine_for(companies: list, asked, held: str = "") -> str:
    """The engine to open: that of the first ticker in ``asked`` the book covers, "" where
    it is on none, and ``held`` where none of them is covered."""
    homes = {c["ticker"]: c.get("engine") or "" for c in companies}
    return next((homes[t.upper()] for t in asked if t and t.upper() in homes), held)


def find(companies: list, engine: str, wanted: str) -> str | None:
    """The company a search names. A ticker typed in full wins wherever it sits. Short of
    that the open engine's companies come before the rest, each read by the start of the
    ticker and then by name."""
    wanted = (wanted or "").strip().upper()
    if not wanted:
        return None
    if any(c["ticker"] == wanted for c in companies):
        return wanted
    near = [c for c in companies if engine and c.get("engine") == engine]
    for group in (near, companies):
        for test in (lambda c: c["ticker"].startswith(wanted),
                     lambda c: wanted in (c.get("name") or "").upper()):
            hit = next((c["ticker"] for c in group if test(c)), None)
            if hit:
                return hit
    return None
