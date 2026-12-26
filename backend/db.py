"""SQLite connection and schema initialisation.

The database is built from the canonical ``schema.sql``. ``init()`` is idempotent:
running it twice does not error and does not drop data. Paths resolve from this
file's location so the module works regardless of the current directory.
"""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BACKEND_DIR / "schema.sql"
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
DB_PATH = Path(os.getenv("ER_TOOL_DB", str(BACKEND_DIR / "er_tool.db")))
# How long a connection waits for another's write lock before "database is locked". The
# API and the watch are two processes on one book; past this wait the API answers 503
# ("the book is busy") rather than 500 (main.book_busy).
BUSY_TIMEOUT_MS = 30000


def _make_idempotent(sql: str) -> str:
    """Rewrite ``CREATE TABLE``/``CREATE INDEX`` to ``... IF NOT EXISTS ...``.

    The committed schema uses bare ``CREATE`` statements so it stays clean and
    portable. Rewriting at load time lets ``init()`` run repeatedly without error
    while leaving ``schema.sql`` untouched.
    """
    sql = re.sub(
        r"CREATE\s+TABLE\s+(?!IF\s+NOT\s+EXISTS)",
        "CREATE TABLE IF NOT EXISTS ",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"CREATE\s+INDEX\s+(?!IF\s+NOT\s+EXISTS)",
        "CREATE INDEX IF NOT EXISTS ",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


class NoDatabase(FileNotFoundError):
    """Asked to open a database that is not there."""


def busy(exc: BaseException) -> bool:
    """Whether ``exc`` is SQLite giving up on a write lock another connection held past
    the busy timeout: the book was busy, not broken."""
    return isinstance(exc, sqlite3.OperationalError) and "database is locked" in str(exc)


def get_connection(db_path: str | Path | None = None, *,
                   create: bool = False) -> sqlite3.Connection:
    """Open a connection with foreign keys on and row access by column name.

    WAL and a busy timeout let the parallel refresh (one thread per company, each with
    its own connection) write concurrently instead of failing on "database is locked".
    Both are no-ops for the single-threaded paths.

    A path with no database at it is refused unless ``create`` is set, which only
    ``init()`` does. ``sqlite3.connect`` makes a file out of whatever path it is handed,
    so a call that put a ticker where a path belongs left an empty database named AZN
    beside the real one and failed three lines later on a missing table, with nothing
    tying the two together. Three of those were committed to the repository in August
    and nobody noticed what they were until October. Opening a database that does not
    exist is a mistake in every caller but the one whose job is to create it.
    """
    # Both branches through Path: DB_PATH is a module global a test may have replaced
    # with a string, and the existence check needs a Path either way.
    path = Path(db_path if db_path is not None else DB_PATH)
    if not create and not path.exists():
        raise NoDatabase(f"no database at {path}: db.init() is what creates one")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_MS)}")
    if os.getenv("RAILWAY_SERVICE_ID"):
        # Map read pages on demand instead of copying them on each short-lived
        # connection. SQLite keeps its normal WAL and transaction semantics.
        conn.execute("PRAGMA mmap_size = 2147483648")
    return conn


def version(target=None) -> tuple:
    """(file, its modification time, its write-ahead log's or 0): what a module cache of
    values read from the book should be keyed on, so a write, a checkpoint or a swap of
    the book under the link makes it stale. ``target`` is a connection, a path, or
    nothing for the default book.

    Resolved through links first. The book is ``backend/er_tool.db`` -> ``current.db``
    -> a dated file, and SQLite keeps the log beside the dated file: read beside the
    link, the log was an empty leftover and a committed write moved nothing until it
    was checkpointed (found 2026-12-08).
    """
    if isinstance(target, sqlite3.Connection):
        try:
            path = next((row[2] for row in target.execute("PRAGMA database_list")
                         if row[1] == "main"), "") or ""
        except sqlite3.Error:
            path = ""
    else:
        path = str(target if target is not None else DB_PATH)
    if not path:
        return ("", 0, 0)
    real = os.path.realpath(path)
    try:
        main = os.stat(real).st_mtime_ns
    except OSError:
        main = 0
    try:
        info = os.stat(real + "-wal")
        wal = info.st_mtime_ns if info.st_size else 0
    except OSError:
        wal = 0
    return (real, main, wal)


def init(db_path: str | Path | None = None) -> Path:
    """Create the database from ``schema.sql`` and apply migrations. Safe to re-run.

    Migrations are files under ``migrations/``, applied in name order, and each is
    recorded once applied so it runs exactly once against any database.

    The ledger is what makes a column addition possible. Until it existed every
    migration re-ran on every start, which worked only because each was written to be
    repeatable, and that ruled out ``ALTER TABLE``: SQLite has no ``IF NOT EXISTS`` for
    it, so the second run would fail on the duplicate column. Existing migrations are
    unaffected, since a repeatable migration is safe to record after one more run.

    Returns the path to the database file.
    """
    path = Path(db_path if db_path is not None else DB_PATH)
    schema_sql = _make_idempotent(SCHEMA_PATH.read_text())
    conn = get_connection(path, create=True)
    try:
        conn.executescript(schema_sql)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "  filename   TEXT PRIMARY KEY,"
            "  applied_at TEXT DEFAULT (datetime('now')))")
        applied = {r[0] for r in conn.execute(
            "SELECT filename FROM schema_migrations")}
        for migration in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if migration.name in applied:
                continue
            conn.executescript(_make_idempotent(migration.read_text()))
            conn.execute("INSERT INTO schema_migrations (filename) VALUES (?)",
                         (migration.name,))
        conn.commit()
    finally:
        conn.close()
    return path


if __name__ == "__main__":
    created = init()
    print(f"Initialised database at {created}")
