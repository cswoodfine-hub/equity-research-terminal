"""What to print when a call to the API fails: the API's own reason where it gave one.

urllib raises an HTTPError whose words are the status line ("HTTP Error 503: Service
Unavailable") while the API's reason sits unread in the body as ``{"detail": ...}``. A busy
book answers 503 with "the book is busy, try again in a minute" (backend/main.py), and the
editor should say that, not the status line. Pure, so the suite can test it without
Streamlit; ``trading_page._send`` reads the detail the same way.
"""
from __future__ import annotations

import json
import urllib.error


def reason(exc: BaseException) -> str:
    """The API's ``detail`` where the failure is an HTTP answer that carries one as text,
    else the error's own words."""
    if isinstance(exc, urllib.error.HTTPError):
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except (ValueError, OSError, AttributeError):
            detail = None
        if isinstance(detail, str) and detail.strip():
            return detail.strip()
    return str(exc)
