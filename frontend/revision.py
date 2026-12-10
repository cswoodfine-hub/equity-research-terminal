"""The API's book revision, for the page caches to key on.

A Streamlit cache held an API read for up to ten minutes, and only a write made in the
page cleared it: a readout the watch landed sat behind that hold. Keyed on the revision
(``GET /book/revision``, which moves whenever any cached read would), a held read is
reused only while the book is the same book. Read with a short timeout and held two
seconds; with the API away it is None, and the hold's own clock decides as before.
"""
from __future__ import annotations

import json
import time
import urllib.request

_HELD = {"at": 0.0, "base": None, "value": None}
HOLD_S = 2.0


def current(api_base: str) -> str | None:
    now = time.monotonic()
    if _HELD["base"] == api_base and now - _HELD["at"] < HOLD_S:
        return _HELD["value"]
    try:
        with urllib.request.urlopen(f"{api_base}/book/revision", timeout=2) as resp:
            value = json.loads(resp.read().decode("utf-8")).get("revision")
    except Exception:                                            # noqa: BLE001
        value = None
    _HELD.update(at=now, base=api_base, value=value)
    return value
