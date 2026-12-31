"""One identity for each piece of news, and the times it moved through the book.

Stage 1 of docs/plans/2026-12-08-backend-for-news-pipeline.md. ``news_events``
(migration 125) holds one row a document, keyed by what it is rather than by a row
number: a filing by its accession, a release by a hash of its canonical address. Both
books, the Mac's and the published one, therefore give the same story the same key, and
the swap can merge the two ledgers instead of replacing one with the other (``merge``).

Four times, each written once and never moved:

- ``published_at``, as the source states it, with its zone where it gives one;
- ``first_seen_at`` (UTC) and ``seen_by``, the machine and pass that saw it first;
- ``read_at``, when a reader first read it;
- ``applied_at``, when it first moved a model input.

``latency`` reports the median and 90th percentile of each stage, so a claim about how
fast the book reads news is measured, not asserted.

Every write here is soft: a book that has not had migration 125 yet (a published book
just swapped in, before the API restarts) loses the record, never the pass.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import sqlite3
import statistics
import urllib.parse

_TRACKING = re.compile(r"^(utm_|mc_|cmp|cid$|src$|ref$)", re.I)


# Which pass is looking, set by the watch for the length of its pass; anything else is
# the refresh. The machine is the published book's runner or this Mac.
_PASS = {"name": None}


def seen_by() -> str:
    import os
    machine = "runner" if os.getenv("GITHUB_ACTIONS") == "true" else "mac"
    return f"{_PASS['name'] or 'refresh'}@{machine}"


class passing:
    """``with events.passing("watch"):`` stamps sightings in the block as the watch's."""
    def __init__(self, name: str):
        self.name, self.before = name, None

    def __enter__(self):
        self.before, _PASS["name"] = _PASS["name"], self.name
        return self

    def __exit__(self, *exc):
        _PASS["name"] = self.before
        return False


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_url(url: str | None) -> str:
    """The address with what does not name the document taken off: scheme and host in
    lower case, no fragment, no tracking parameters, no trailing slash."""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url.strip())
    query = urllib.parse.urlencode(
        [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
         if not _TRACKING.match(k)])
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path,
                                    query, ""))


def event_id(*, accession: str | None = None, url: str | None = None) -> str | None:
    """The content key: a filing by its accession, anything else by its address."""
    if accession and not str(accession).startswith("news:"):
        return f"filing:{accession}"
    canon = canonical_url(url)
    if not canon:
        return None
    return "url:" + hashlib.sha1(canon.encode("utf-8")).hexdigest()[:20]


def observe(conn, *, kind: str, source: str | None, ticker: str | None = None,
            accession: str | None = None, url: str | None = None, title: str | None = None,
            form_type: str | None = None, published_at: str | None = None,
            seen_by: str | None = None, seen_at: str | None = None) -> str | None:
    """Record that a document was seen. Insert once: a later sighting, here or carried
    from another book, changes nothing, so first sight stays first. Returns the key."""
    key = event_id(accession=accession, url=url)
    if key is None:
        return None
    try:
        conn.execute(
            """INSERT OR IGNORE INTO news_events
                   (event_id, kind, source, ticker, accession, url, title, form_type,
                    published_at, first_seen_at, seen_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (key, kind, source, ticker, accession if kind == "filing" else None, url,
             (title or "")[:500] or None, form_type, published_at, seen_at or now(),
             seen_by))
    except sqlite3.OperationalError:
        return None
    return key


def _stamp_once(conn, column: str, key: str | None, when: str | None = None) -> None:
    if not key:
        return
    try:
        conn.execute(f"UPDATE news_events SET {column} = ? WHERE event_id = ?"
                     f" AND {column} IS NULL", (when or now(), key))
    except sqlite3.OperationalError:
        pass


def mark_read(conn, key: str | None, when: str | None = None) -> None:
    _stamp_once(conn, "read_at", key, when)


def mark_applied(conn, key: str | None, when: str | None = None) -> None:
    _stamp_once(conn, "applied_at", key, when)


def for_readout(conn, accession: str | None) -> str | None:
    """The event a trial_readouts row was read from. A filing's row carries its
    accession; a release's carries ``news:N``, a row number in this book only, so it is
    turned into the release's address here, the key that holds in any book."""
    if not accession:
        return None
    acc = str(accession)
    if not acc.startswith("news:"):
        return event_id(accession=acc)
    try:
        row = conn.execute("SELECT url FROM news WHERE id = ?", (acc[5:],)).fetchone()
    except sqlite3.OperationalError:
        return None
    return event_id(url=row[0]) if row and row[0] else None


def store_document(conn, text: str | None, *, key: str | None = None,
                   url: str | None = None) -> str | None:
    """Keep the exact text a reader handed the model, by its hash."""
    if not text:
        return None
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO documents (doc_hash, event_id, url, fetched_at, chars, text)"
            " VALUES (?, ?, ?, ?, ?, ?)", (digest, key, url, now(), len(text), text))
    except sqlite3.OperationalError:
        return None
    return digest


def decided_before_a_merge(conn, event_id: str, rule_id: str, ticker: str, key: str) -> bool:
    """Whether this event was decided for a row of the company that has since been folded
    into another. The event follows the merge and its marker names the row that is gone, so
    without this a hold that had cut the odds would cut them a second time."""
    for (mark,) in conn.execute(
            "SELECT change_key FROM input_changes WHERE event_id = ? AND rule_id = ?"
            " AND ticker = ?", (event_id, rule_id, ticker)):
        named = _MARKED.search(mark or "")
        if named and named.group(2) == key and conn.execute(
                "SELECT 1 FROM assets WHERE id = ?", (int(named.group(1)),)).fetchone() is None:
            return True
    return False


_MARKED = re.compile(r"\|asset:(\d+)\|(.+)$")


def sweep_read(conn) -> int:
    """Stamp read_at on each event a reader has read, at the reader row's own time.
    The readers keep their ledger in trial_readouts (one row a document read, a result
    or not); this joins it back to the event, by accession for a filing and by the
    release's address for a ``news:N`` row. Run after the readers (landed_readouts.run
    calls it). Returns events stamped."""
    stamped = 0
    try:
        stamped += conn.execute(
            """UPDATE news_events SET read_at = (
                   SELECT MIN(tr.fetched_at) FROM trial_readouts tr
                    WHERE tr.accession = news_events.accession)
                WHERE read_at IS NULL AND kind = 'filing' AND EXISTS (
                   SELECT 1 FROM trial_readouts tr WHERE tr.accession = news_events.accession
                      AND tr.fetched_at IS NOT NULL)""").rowcount
        for r in conn.execute(
                """SELECT n.url, MIN(tr.fetched_at) AS at FROM trial_readouts tr
                     JOIN news n ON 'news:' || n.id = tr.accession
                    WHERE tr.accession LIKE 'news:%' AND tr.fetched_at IS NOT NULL
                      AND tr.fetched_at >= datetime('now', '-30 days')
                    GROUP BY n.url""").fetchall():
            key = event_id(url=r[0])
            cur = conn.execute("UPDATE news_events SET read_at = ? WHERE event_id = ?"
                               " AND read_at IS NULL", (r[1], key))
            stamped += cur.rowcount
    except sqlite3.OperationalError:
        return stamped
    return stamped


EVENT_FIELDS = ("event_id", "kind", "source", "ticker", "accession", "url", "title",
                "form_type", "published_at", "first_seen_at", "seen_by", "read_at",
                "applied_at")


def rows(conn, seen_on: str | None = None) -> list:
    """Every event in ``conn`` as dicts, or only those first seen on one machine."""
    try:
        got = [dict(r) for r in conn.execute(
            f"SELECT {', '.join(EVENT_FIELDS)} FROM news_events ORDER BY first_seen_at")]
    except sqlite3.OperationalError:
        return []
    if seen_on:
        got = [r for r in got if str(r.get("seen_by") or "").endswith("@" + seen_on)]
    return got


def merge(src, dst) -> int:
    """Carry one book's events into another, by key (``merge_rows``)."""
    return merge_rows(rows(src), dst)


def merge_rows(rows_in: list, dst) -> int:
    """Add events by key. New keys are added; for a key both hold, the earlier first
    sight wins and a read or applied time fills a blank. Nothing is ever overwritten
    with a later time. Returns rows added or improved."""
    changed = 0
    rows = [{f: r.get(f) for f in EVENT_FIELDS} for r in rows_in
            if r.get("event_id") and r.get("first_seen_at") and r.get("kind")]
    for r in rows:
        try:
            cur = dst.execute(
                f"INSERT OR IGNORE INTO news_events ({', '.join(EVENT_FIELDS)})"
                f" VALUES ({', '.join('?' * len(EVENT_FIELDS))})",
                [r[f] for f in EVENT_FIELDS])
            if cur.rowcount:
                changed += 1
                continue
            cur = dst.execute(
                """UPDATE news_events SET
                       first_seen_at = MIN(first_seen_at, ?),
                       seen_by = CASE WHEN ? < first_seen_at THEN ? ELSE seen_by END,
                       read_at = COALESCE(MIN(read_at, ?), read_at, ?),
                       applied_at = COALESCE(MIN(applied_at, ?), applied_at, ?),
                       published_at = COALESCE(published_at, ?)
                   WHERE event_id = ? AND (first_seen_at > ?
                         OR (read_at IS NULL AND ? IS NOT NULL) OR read_at > ?
                         OR (applied_at IS NULL AND ? IS NOT NULL) OR applied_at > ?
                         OR (published_at IS NULL AND ? IS NOT NULL))""",
                (r["first_seen_at"], r["first_seen_at"], r["seen_by"],
                 r["read_at"], r["read_at"], r["applied_at"], r["applied_at"],
                 r["published_at"],
                 r["event_id"], r["first_seen_at"], r["read_at"], r["read_at"],
                 r["applied_at"], r["applied_at"], r["published_at"]))
            changed += cur.rowcount
        except sqlite3.OperationalError:
            return changed
    return changed


def _parse(ts: str | None):
    if not ts:
        return None
    text = str(ts).strip().replace("Z", "+00:00")
    try:
        got = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if got.tzinfo is None:
        got = got.replace(tzinfo=dt.timezone.utc)
    return got


def _spread(hours: list) -> dict:
    if not hours:
        return {"n": 0, "median_h": None, "p90_h": None}
    hours = sorted(hours)
    p90 = hours[min(len(hours) - 1, int(round(0.9 * (len(hours) - 1))))]
    return {"n": len(hours), "median_h": round(statistics.median(hours), 2),
            "p90_h": round(p90, 2)}


def latency(conn, since: str) -> dict:
    """Median and 90th percentile, in hours, of each stage for events first seen since
    ``since``: published to first seen (only where the source gave a time of day, so a
    date-only release does not count as midnight), first seen to read, read to applied."""
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT kind, published_at, first_seen_at, read_at, applied_at FROM news_events"
            " WHERE first_seen_at >= ?", (since,))]
    except sqlite3.OperationalError:
        return {}
    out = {}
    for kind in sorted({r["kind"] for r in rows}):
        mine = [r for r in rows if r["kind"] == kind]
        stages = {"published_to_seen": [], "seen_to_read": [], "read_to_applied": []}
        for r in mine:
            pub, seen = _parse(r["published_at"]), _parse(r["first_seen_at"])
            read, applied = _parse(r["read_at"]), _parse(r["applied_at"])
            if pub and seen and len(str(r["published_at"])) > 10:
                stages["published_to_seen"].append((seen - pub).total_seconds() / 3600)
            if seen and read:
                stages["seen_to_read"].append((read - seen).total_seconds() / 3600)
            if read and applied:
                stages["read_to_applied"].append((applied - read).total_seconds() / 3600)
        out[kind] = {"events": len(mine), **{k: _spread(v) for k, v in stages.items()}}
    return out
