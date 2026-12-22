"""Hosts that stopped answering, remembered for a while so a page waits on one once.

The display reads behind the Universe tab and the positioning panel (``market_reads``,
``event_moves``) ask Nasdaq and Cboe one symbol at a time. From about 2026-12-16 Nasdaq's
quote endpoints stopped answering this machine: a request connects and nothing comes back
until the timeout. The biotech overview asks short interest for each company of its
cohort in turn, so it waited 15 seconds a company on every load and did not finish in
two minutes (read 2026-12-22; the newest of 61 cached rows was six days old).

A host that times out or drops the connection is marked down for ``DOWN_MINUTES``, and
every read of it in that time returns nothing at once, which each page already shows as
no free data. An HTTP status is an answer, not a host that stopped answering: Cboe's 403
for one symbol says nothing about the next, so it marks nothing. The memory is the
process's own: a restarted API asks again, once.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.parse

DOWN_MINUTES = 120          # as long as market_reads keeps a read that found nothing

_down: dict[str, float] = {}


def host(url: str) -> str:
    """The host a URL names, lower case."""
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def is_down(url: str, now: float | None = None) -> bool:
    """Whether the URL's host stopped answering within the last ``DOWN_MINUTES``."""
    until = _down.get(host(url))
    return until is not None and (time.time() if now is None else now) < until


def mark_down(url: str, now: float | None = None) -> None:
    """Leave the URL's host alone for ``DOWN_MINUTES``."""
    _down[host(url)] = (time.time() if now is None else now) + DOWN_MINUTES * 60


def stopped_answering(exc: BaseException) -> bool:
    """A timeout or a failed connection, as opposed to an answer. urlopen raises an
    HTTPError for a status, a URLError for a connection that failed or timed out before
    the reply, and a bare socket timeout for a reply that stalls, all of them OSErrors."""
    if isinstance(exc, urllib.error.HTTPError):
        return False
    return isinstance(exc, OSError)


def clear() -> None:
    """Forget every host marked down (for tests)."""
    _down.clear()
