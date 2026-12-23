"""The watch list's read, held against the book, for the three pages that draw it
(watch_view.py): Key insights, Catalysts and Universe."""

from __future__ import annotations

import datetime as dt
import json
import urllib.request

import streamlit as st

import revision


class _Incomplete(Exception):
    """A read made before the stakes were warm, carried past the cache and never held."""

    def __init__(self, payload: dict):
        super().__init__("incomplete read")
        self.payload = payload


@st.cache_data(ttl=600, show_spinner=False)
def _held(api_base: str, path: str, today: str, book=None) -> dict:
    with urllib.request.urlopen(api_base.rstrip("/") + path, timeout=60) as resp:
        got = json.loads(resp.read().decode("utf-8"))
    if not got.get("complete", True):
        raise _Incomplete(got)
    return got


def fetch(api_base: str, path: str) -> dict:
    """The list at ``path``, reused while the book and the day are the same."""
    try:
        return _held(api_base, path, dt.date.today().isoformat(), revision.current(api_base))
    except _Incomplete as exc:
        return exc.payload


def day(payload: dict) -> dt.date:
    """The day the list was made for."""
    try:
        return dt.date.fromisoformat(str((payload or {}).get("from"))[:10])
    except (TypeError, ValueError):
        return dt.date.today()
