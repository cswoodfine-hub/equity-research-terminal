"""Which engine a company opens on.

An engine narrows the page to its own companies, and 25 of the 76 are on none
(``backend/engines.py``): the rule calls them biotech and the catalyst focus list leaves
them off. They are read with no engine open, which is the whole universe. So the engine
follows the company in hand. Until 2026-12-28 it went the other way: a link to BioMarin
opened it and the next click put the page back on big pharma's first company. The top bar's
list holds every company whatever the engine (``topbar.in_order``).

Pure. The app passes the list it read from ``/companies`` and applies what comes back.
"""
from __future__ import annotations


def engine_for(companies: list, asked, held: str = "") -> str:
    """The engine to open: that of the first ticker in ``asked`` the book covers, "" where
    it is on none, and ``held`` where none of them is covered."""
    homes = {c["ticker"]: c.get("engine") or "" for c in companies}
    return next((homes[t.upper()] for t in asked if t and t.upper() in homes), held)
