"""Themes and Runway: the two tabs about the group rather than the company, one screen each.

Drawn by ``components/companypage`` (cohort.js) from ``/themes`` and ``/runway``. Display
only: every figure is the API's own. The one thing sent back is a request for a theme's brief.
"""

from __future__ import annotations

import datetime as dt
import urllib.parse

import streamlit as st

from components import companypage

STALE = {"outdated": "Outdated: its source data has changed. Write it again for current figures.",
         "current": ""}
UNVERIFIED = ("Its source snapshot was not recorded, so it cannot be checked against current "
              "figures. Write it again.")


def brief_for_frame(got: dict, note_html) -> dict:
    """A brief as the frame shows it: its words, who wrote it and when, and any warning."""
    body = (got or {}).get("body")
    if not body:
        return {}
    at = got.get("generated_at") or ""
    return {"html": note_html(body), "stamp": at or str(len(body)),
            "by": (got.get("model") or "rules") + (f", {at[:16].replace('T', ' ')} UTC" if at else ""),
            "warn": STALE.get(got.get("freshness"), UNVERIFIED)}


def themes(api_base: str, api_get, api_post, note_html) -> None:
    got = api_get(api_base, "/themes")
    names = [r["theme"] for r in got["themes"]]
    slug = {n: urllib.parse.quote(n, safe="") for n in names}
    held = st.session_state.setdefault("_themes_frame", {"nonce": None})
    asked = companypage.show("themes", {
        "themes": got["themes"], "coverage": got["coverage"],
        "details": {n: api_get(api_base, f"/themes/{slug[n]}") for n in names},
        "briefs": {n: brief_for_frame(api_get(api_base, f"/themes/{slug[n]}/brief"), note_html)
                    for n in names}},
        key="themes_frame")
    if isinstance(asked, dict) and asked.get("nonce") != held["nonce"]:
        held["nonce"] = asked.get("nonce")
        if asked.get("brief") in slug:
            path = f"/themes/{slug[asked['brief']]}/brief"
            api_post(api_base, path)
            api_get.clear()
            st.rerun()


def runway(api_base: str, ticker: str, api_get, today: str | None = None) -> None:
    rows = api_get(api_base, "/runway")
    companypage.show("runway", {"rows": rows, "ticker": ticker,
                                "today": today or dt.date.today().isoformat()},
                     key="runway_frame")
