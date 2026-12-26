"""Whether another connection could write to the book at this moment.

The watch and the API are two processes on one book, and SQLite gives the book one write
lock. A write left open across a call out (a page fetch, a model's read) holds that lock for
as long as the call takes: on 2026-12-25 the watch's readout timing reader held it for minutes
at a time and the editor's save answered 500. A stand-in model or fetch records ``free(path)``
when it is called, and the test asserts afterwards that every call found the lock free. Not
asserted inside the stand-in: the readers catch what their model raises, and an assertion
there would be counted as a failed read and pass unseen.
"""
from __future__ import annotations

import sqlite3


def free(path) -> bool:
    """True when a writer that will not wait could take the lock now."""
    conn = sqlite3.connect(str(path), timeout=0, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("ROLLBACK")
        return True
    except sqlite3.OperationalError as exc:
        if "locked" not in str(exc):
            raise
        return False
    finally:
        conn.close()
