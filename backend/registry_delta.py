"""The registry's daily changes, read once a day against the studies the book waits on.

Stage 3 of docs/plans/2026-12-08-backend-for-news-pipeline.md. ClinicalTrials.gov
publishes once a day, about 10:00 by its own stamp, four hours after the 06:00 UTC
refresh, so a status change was read a day late by schedule. And the pipeline query asks
for live studies only, so a study stopped before its readout fell due kept its last live
status until the due-readout pass reached it (registry_readouts.due).

Here: when the registry's ``dataTimestamp`` (``/api/v2/version``, 71 bytes) has moved,
one date-range query with no status filter (about 2,300 studies a day, three pages of
1,000 on 2026-12-08) is matched against every pending or unknown readout catalyst's
study, due or not, and handed to the same write the due-readout pass makes
(``registry_readouts.record``): the trial row's status and dates, and a stop for
futility as a negative pinned to the trial, which the resolver then reads.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import urllib.parse
import urllib.request

import db
import registry_readouts

VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
STUDIES_URL = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = ("NCTId,OverallStatus,WhyStopped,PrimaryCompletionDate,LastUpdatePostDate,"
          "ResultsFirstPostDate")
AFTER_UTC_HOUR = 10          # the registry's daily publication is stamped about 10:00
MAX_PAGES = 10


def _get(url: str, params: dict | None = None) -> dict:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Novatalis Lens research"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _mark() -> pathlib.Path | None:
    import watch
    log = watch.log_path()
    return log.with_name("registry_delta.json") if log is not None else None


def due(state: dict, now: dt.datetime) -> bool:
    """Once a day, after the registry publishes."""
    return now.hour >= AFTER_UTC_HOUR and state.get("delta_on") != now.date()


def held(conn) -> dict:
    """{nct: catalyst} for every pending or unknown derived readout, due or not."""
    return {r["nct"]: dict(r) for r in conn.execute(
        """SELECT c.id, c.company_id, c.description AS nct, c.expected_date, c.status
             FROM catalysts c
            WHERE c.catalyst_type = 'data readout' AND c.is_curated = 0
              AND c.status IN ('pending', 'unknown') AND c.description LIKE 'NCT%'""")}


def changed_since(day: str, get=_get) -> list:
    """Every study the registry updated on or after ``day``, parsed as the due pass
    parses them."""
    out, token = [], None
    for _ in range(MAX_PAGES):
        params = {"query.term": f"AREA[LastUpdatePostDate]RANGE[{day},MAX]",
                  "fields": FIELDS, "pageSize": 1000}
        if token:
            params["pageToken"] = token
        payload = get(STUDIES_URL, params)
        out.extend(registry_readouts.parse(payload))
        token = payload.get("nextPageToken")
        if not token:
            break
    return out


def run(db_path=None, today: dt.date | None = None, get=_get) -> dict:
    today = today or dt.date.today()
    stamp = (get(VERSION_URL) or {}).get("dataTimestamp")
    mark = _mark()
    last = None
    if mark is not None and mark.exists():
        try:
            last = json.loads(mark.read_text()).get("dataTimestamp")
        except (OSError, ValueError):
            last = None
    if stamp and stamp == last:
        return {"status": "unchanged", "dataTimestamp": stamp}
    since = (today - dt.timedelta(days=1)).isoformat()
    studies = changed_since(since, get)
    conn = db.get_connection(db_path)
    try:
        wanted = held(conn)
        mine = [s for s in studies if s["nct_id"] in wanted]
        got = registry_readouts.record(conn, mine, wanted, today) if mine else {
            "asked": 0, "negative": 0, "stopped": 0, "trials_updated": 0}
        conn.commit()
    finally:
        conn.close()
    if mark is not None:
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.write_text(json.dumps({"dataTimestamp": stamp, "read_on": today.isoformat()}))
        except OSError:
            pass
    return {"status": "read", "dataTimestamp": stamp, "updated": len(studies),
            "ours": len(mine), **got}


def sentence(got: dict) -> str:
    if got.get("status") == "unchanged":
        return f"registry delta: nothing published since {got.get('dataTimestamp')}"
    return (f"registry delta: {got.get('updated', 0)} studies updated, {got.get('ours', 0)} "
            f"the book waits on; {got.get('trials_updated', 0)} moved, "
            f"{got.get('negative', 0)} stopped for futility, {got.get('stopped', 0)} stopped")
