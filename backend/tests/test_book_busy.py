"""An edit made while another writer holds the book answers 503 and says so.

2026-12-25 10:29:19Z: the editor's save of Zepbound's odds waited its 30 seconds for the
write lock the watch was holding, failed with "database is locked" and answered 500, an
Internal Server Error with nothing to say. The book is one SQLite file with one write lock,
shared by the API and the watch, so a save can always meet a writer that got there first.
It now answers 503 with the reason and when to try again, and writes nothing.
"""
import sqlite3

import pytest
from fastapi.testclient import TestClient

import db
import forecast_view
import main
from test_catalyst_outcomes import _book

SAVE = {"rows": [{"key": "pos", "value": 0.6, "source": "test label"}], "scenario": "base",
        "reason": "correction", "rationale": "a test"}
ROUTE = "/companies/AAA/forecast/10/assumptions"


@pytest.fixture
def book(tmp_path, monkeypatch):
    path, conn = _book(tmp_path)
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "BUSY_TIMEOUT_MS", 200)
    return path


def _odds(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT value FROM assumptions WHERE asset_id = 10 AND key = 'pos'"
                            ).fetchall()
    finally:
        conn.close()


def test_a_save_while_another_writer_holds_the_book_answers_503_and_writes_nothing(book):
    holder = sqlite3.connect(book, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        got = TestClient(main.app, raise_server_exceptions=False).post(ROUTE, json=SAVE)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert got.status_code == 503
    assert got.json() == {"detail": "the book is busy, try again in a minute"}
    assert got.headers["retry-after"] == "60"
    assert _odds(book) == []
    # Once the other writer is done, the same save goes through.
    again = TestClient(main.app).post(ROUTE, json=SAVE)
    assert again.status_code == 200 and again.json()["written"] == 1
    assert _odds(book) == [(0.6,)]


def test_any_other_database_error_is_not_dressed_up_as_busy(book, monkeypatch):
    def broken(*a, **kw):
        raise sqlite3.OperationalError("no such table: assumptions")
    monkeypatch.setattr(forecast_view, "save_assumptions", broken)
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        TestClient(main.app).post(ROUTE, json=SAVE)
    assert TestClient(main.app, raise_server_exceptions=False).post(
        ROUTE, json=SAVE).status_code == 500


def test_busy_is_the_lock_and_nothing_else():
    assert db.busy(sqlite3.OperationalError("database is locked"))
    assert not db.busy(sqlite3.OperationalError("no such table: x"))
    assert not db.busy(ValueError("database is locked"))
