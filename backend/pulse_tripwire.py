"""The daily pulse as a tripwire for the watch: a lead, never a source.

Step 9 of docs/plans/2026-12-08-news-to-valuation.md. The pulse is an AI-written summary
of the trade press (``pulse.py``), and it never writes a value. But it names companies
and events, and where it names a covered company's readout, approval or rejection that
none of the company's own sources has carried, the book is behind: J&J's ICONIC-CD and
Leqvio's ORION-4 were in the pulse days before any source of the book's had them
(``results_check.unconfirmed``, the tile that lists such leads on Book and data).

So the watch reads that list every few minutes, and for each lead it has not yet acted
on it runs a full look for that company at once (its press feed and filing list, then
the readers: ``watch.run(only=...)``), with the FDA's and EMA's feeds as well where the
lead is a regulatory decision, instead of waiting up to an hour for the next scheduled
look. What the look finds is read from the company's or the regulator's own document, as
any look's is; the pulse item itself is never read for a value, and a look that finds
nothing writes nothing.

Each lead trips once. The leads acted on are kept beside the watch's log
(``pulse_tripwire.json``), so a watch restarted on new code does not look again for the
same lead. Only leads from the last ``TRIP_DAYS`` trip: an older one the scheduled looks
have already had every chance to find.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib

import db

EVERY_MINUTES = 5
TRIP_DAYS = 3
KEEP_DAYS = 30
FILE_NAME = "pulse_tripwire.json"
REGULATORS = ("FDA", "EMA")          # the watch's own names for the regulators' feeds


def _path() -> pathlib.Path | None:
    import watch
    log = watch.log_path()
    return log.with_name(FILE_NAME) if log is not None else None


def _load(state: dict) -> dict:
    """{url: day tripped}, from the state or, on a fresh start, from the side file."""
    if "pulse_tripped" not in state:
        path, got = _path(), {}
        if path is not None and path.exists():
            try:
                got = json.loads(path.read_text(encoding="utf-8")) or {}
            except (OSError, ValueError):
                got = {}
        state["pulse_tripped"] = got
    return state["pulse_tripped"]


def _save(tripped: dict, today: dt.date) -> None:
    path = _path()
    if path is None:
        return
    cutoff = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({u: d for u, d in tripped.items() if d >= cutoff},
                                   sort_keys=True), encoding="utf-8")
    except OSError:
        pass


def due(state: dict, now: dt.datetime) -> bool:
    last = state.get("pulse_at")
    return last is None or (now - last).total_seconds() >= EVERY_MINUTES * 60


def leads(conn, today: dt.date) -> list[dict]:
    """Recent pulse items about a covered company's readout, approval or rejection that
    none of its own sources carried: [{ticker, kind, url, day, headline}]."""
    import results_check
    since = (today - dt.timedelta(days=TRIP_DAYS)).isoformat()
    out = []
    for r in results_check.unconfirmed(conn, today):
        why = r.get("why") or ""
        day = why[:10]
        if day < since or not r.get("url"):
            continue
        out.append({"ticker": r["ticker"], "kind": r["name"], "url": r["url"], "day": day,
                    "headline": why[12:]})
    return out


def _signature(conn) -> list:
    """What the pulse holds, cheaply: a new briefing or a swapped book changes it."""
    try:
        row = conn.execute("SELECT COUNT(*), MAX(id), MAX(fetched_at) FROM pulse_items").fetchone()
        return [row[0], row[1], row[2]]
    except Exception:                                               # noqa: BLE001
        return []


def check(db_path, state: dict, now: dt.datetime, leads_of=None) -> list[dict]:
    """The leads not yet acted on, each marked as acted on. ``leads_of(conn, today)``
    stands in for ``leads`` in tests."""
    today = now.date()
    tripped = _load(state)
    conn = db.get_connection(db_path)
    try:
        sig = _signature(conn)
        if leads_of is None and sig and sig == state.get("pulse_signature"):
            return []           # no new briefing since the last check, so no new lead
        found = (leads_of or leads)(conn, today)
    finally:
        conn.close()
    state["pulse_signature"] = sig
    fresh = [lead for lead in found if lead["url"] not in tripped]
    for lead in fresh:
        tripped[lead["url"]] = today.isoformat()
    if fresh:
        _save(tripped, today)
    return fresh


def sources_for(fresh: list[dict]) -> set:
    """The watch's sources to ask for these leads: each company's own, and the
    regulators' feeds where a lead is a decision."""
    only = {lead["ticker"] for lead in fresh}
    if any(lead["kind"] in ("approval", "rejection", "stop") for lead in fresh):
        only.update(REGULATORS)
    return only


def sentence(fresh: list[dict]) -> str:
    return "pulse lead " + "; ".join(
        f"{lead['ticker']} {lead['kind']} ({lead['day']})" for lead in fresh[:4])


def tell(db_path, fresh: list[dict], now: dt.datetime, leads_of=None) -> None:
    """A notification for each stop the pulse names that the look it set off has not
    found in any source the book reads (2026-12-31). The pulse still writes nothing: a
    person reads the page it links and decides."""
    stops = {lead["url"] for lead in fresh if lead["kind"] == "stop"}
    if not stops:
        return
    import notify
    conn = db.get_connection(db_path)
    try:
        still = [lead for lead in (leads_of or leads)(conn, now.date()) if lead["url"] in stops]
    finally:
        conn.close()
    for lead in still:
        text = f"{lead['headline'][:200]} (press summary; no company source found)"
        notify.send("Novatalis Lens: a drug may have stopped", text, phone=text)
