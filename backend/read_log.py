"""Every reader call on record, and its reply cache (``model_reads``, migration 126).

The model seam (``llm.complete``) used to return the text and keep nothing. Now each
reader call is written here with the model the response named, the prompt and document
hashes, the reply, the tokens and the time taken, and an error where there was one. The
same model, prompt and document return the stored reply instead of asking again: a
replay of a past day (stage 5) reads to the answer the book read then, and the second
machine reads a document the first has read for nothing.

``fresh()`` skips the cache for a deliberate second ask (a retry after a reply that did
not parse). Off with ``ER_TOOL_MODEL_LOG=0``, as the test suite runs. Soft throughout: a
book without migration 126, or a locked database, costs the record, never the read.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import inspect
import json
import os
import sqlite3
import threading
import time

_FRESH = threading.local()
# How long the record waits for the book's write lock, in milliseconds. Not the book's 30
# seconds: the record is soft, and a reader that asked the model while holding a write of
# its own waited the whole 30 seconds for its own lock on every call, and lost the record
# anyway (the watch's readout timing reader, 2026-12-25: ten minutes, one call on record).
BUSY_TIMEOUT_MS = 2000


def on() -> bool:
    return os.getenv("ER_TOOL_MODEL_LOG", "1") != "0"


@contextlib.contextmanager
def fresh():
    """Ask the model again inside this block, whatever the cache holds."""
    before = getattr(_FRESH, "on", False)
    _FRESH.on = True
    try:
        yield
    finally:
        _FRESH.on = before


def keys(system: str, user: str, schema: dict | None = None) -> tuple:
    prompt = (system or "") + ("\n" + json.dumps(schema, sort_keys=True) if schema else "")
    return (hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            hashlib.sha256((user or "").encode("utf-8")).hexdigest())


def _conn():
    import db
    return db.get_connection()


def cached(model: str | None, prompt_hash: str, doc_hash: str) -> str | None:
    if not on() or getattr(_FRESH, "on", False):
        return None
    try:
        conn = _conn()
    except Exception:                                            # noqa: BLE001
        return None
    try:
        row = conn.execute(
            "SELECT reply FROM model_reads WHERE model_asked IS ? AND prompt_hash = ?"
            " AND doc_hash = ? AND error IS NULL AND reply IS NOT NULL"
            " ORDER BY id DESC LIMIT 1", (model, prompt_hash, doc_hash)).fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def _caller() -> str | None:
    for frame in inspect.stack()[2:8]:
        name = frame.frame.f_globals.get("__name__", "")
        if name not in ("llm", "read_log", __name__):
            return name
    return None


def record(model: str | None, prompt_hash: str, doc_hash: str, *, reply: str | None,
           meta: dict | None, started: float, error: str | None = None,
           provider: str | None = None) -> None:
    if not on():
        return
    meta = meta or {}
    try:
        conn = _conn()
    except Exception:                                            # noqa: BLE001
        return
    try:
        conn.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_MS)}")
        conn.execute(
            """INSERT INTO model_reads (at, reader, provider, model_asked, model_reported,
                   prompt_hash, doc_hash, reply, input_tokens, output_tokens, latency_ms,
                   error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), _caller(),
             provider, model, meta.get("model"), prompt_hash, doc_hash, reply,
             meta.get("input_tokens"), meta.get("output_tokens"),
             int((time.monotonic() - started) * 1000), error))
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        conn.close()


def summary(conn, since: str) -> dict:
    """Calls, failures, tokens and the models the responses named, by reader."""
    try:
        rows = conn.execute(
            """SELECT reader, COUNT(*) n, SUM(error IS NOT NULL) failed,
                      SUM(COALESCE(input_tokens, 0)) tin, SUM(COALESCE(output_tokens, 0)) tout,
                      GROUP_CONCAT(DISTINCT model_reported) models
                 FROM model_reads WHERE at >= ? GROUP BY reader ORDER BY n DESC""",
            (since,)).fetchall()
    except sqlite3.Error:
        return {}
    return {r[0] or "unknown": {"calls": r[1], "failed": r[2], "input_tokens": r[3],
                                "output_tokens": r[4], "models": r[5]} for r in rows}


FIELDS = ("at", "reader", "provider", "model_asked", "model_reported", "prompt_hash",
          "doc_hash", "reply", "input_tokens", "output_tokens", "latency_ms", "error")
# What makes two rows one call: when it was made, by which reader, of which model, on what,
# and how long it took. Not the id: see carry.
SAME_CALL = ("at", "reader", "model_asked", "prompt_hash", "doc_hash", "latency_ms")


def carry(src, dst) -> int:
    """The Mac's reader calls onto the book that replaces its own at the morning swap
    (local_edits.carry). The published book holds the scheduled run's calls and none of
    the Mac's, so each swap dropped the Mac's record and its replies with it: the record
    of every call the Mac made, and the cache that answers the same prompt and document
    again for nothing.

    A call the new book lacks is added, in the order it was made, with a new id. Calls
    are matched by ``SAME_CALL``, never by id: both books number theirs from the same
    published book, so one id names a different call in each (508 on 2026-12-26). Soft:
    a book without migration 126 adds nothing. Returns the calls added."""
    cols = ", ".join(FIELDS)
    marks = ", ".join("?" * len(FIELDS))
    added = 0
    try:
        have = {tuple(r) for r in dst.execute(f"SELECT {', '.join(SAME_CALL)} FROM model_reads")}
        for row in src.execute(f"SELECT {cols} FROM model_reads ORDER BY id").fetchall():
            values = dict(zip(FIELDS, row))
            key = tuple(values[f] for f in SAME_CALL)
            if key in have:
                continue
            dst.execute(f"INSERT INTO model_reads ({cols}) VALUES ({marks})", tuple(row))
            have.add(key)
            added += 1
    except sqlite3.Error:
        pass
    return added
