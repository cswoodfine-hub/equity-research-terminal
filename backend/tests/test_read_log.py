"""Every reader call on record, and the reply cache (read_log.py, migration 126)."""
import db
import llm
import read_log


def test_a_reader_call_is_recorded_and_the_same_document_is_not_asked_twice(tmp_path, monkeypatch):
    path = tmp_path / "b.db"
    db.init(str(path))
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setenv("ER_TOOL_MODEL_LOG", "1")
    monkeypatch.setattr(llm, "provider", lambda prefer=None: "anthropic")
    asked = []

    def fake(system, user, max_tokens, prefer, thinking_budget, schema=None):
        asked.append(user)
        llm._LAST.meta = {"model": "claude-haiku-5-5", "input_tokens": 900,
                          "output_tokens": 40}
        return '{"outcome": "positive"}'
    monkeypatch.setattr(llm, "_complete", fake)
    first = llm.complete("read this", "the 8-K text", schema={"type": "object"})
    again = llm.complete("read this", "the 8-K text", schema={"type": "object"})
    assert first == again and len(asked) == 1                   # served from the record
    with read_log.fresh():
        llm.complete("read this", "the 8-K text", schema={"type": "object"})
    assert len(asked) == 2                                       # a deliberate second ask
    conn = db.get_connection(str(path))
    rows = conn.execute("SELECT model_reported, input_tokens, reader FROM model_reads").fetchall()
    assert len(rows) == 2 and rows[0]["model_reported"] == "claude-haiku-5-5"
    assert rows[0]["input_tokens"] == 900
    # A note (a provider named) is not a reader call and is not recorded.
    llm.complete("write a note", "facts", prefer="anthropic")
    assert conn.execute("SELECT COUNT(*) FROM model_reads").fetchone()[0] == 2


def test_the_schema_goes_in_output_config_beside_the_effort():
    got = llm.anthropic_request("s", "u", 900, reader=True, schema={"type": "object"})
    assert got["output_config"]["format"] == {"type": "json_schema", "schema": {"type": "object"}}
    assert got["output_config"]["effort"] == llm.ANTHROPIC_READER_EFFORT


def test_a_book_held_by_another_writer_costs_the_record_not_thirty_seconds(tmp_path, monkeypatch):
    """The record is soft: a locked book costs the record, never the read. It used to
    cost the API's whole 30 second busy wait as well, and a reader that called the model
    while holding a write of its own waited that long for its own lock on every call (the
    watch's readout timing reader, 2026-12-25: one call on record in ten minutes)."""
    import sqlite3
    import time
    path = tmp_path / "b.db"
    db.init(str(path))
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setenv("ER_TOOL_MODEL_LOG", "1")
    monkeypatch.setattr(read_log, "BUSY_TIMEOUT_MS", 100, raising=False)
    monkeypatch.setattr(llm, "provider", lambda prefer=None: "anthropic")

    def fake(system, user, max_tokens, prefer, thinking_budget, schema=None):
        llm._LAST.meta = {"model": "claude-haiku-5-5"}
        return '{"outcome": "positive"}'
    monkeypatch.setattr(llm, "_complete", fake)
    holder = sqlite3.connect(str(path), isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        start = time.monotonic()
        got = llm.complete("read this", "the 8-K text", schema={"type": "object"})
        took = time.monotonic() - start
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert got == '{"outcome": "positive"}' and took < 5
    conn = db.get_connection(str(path))
    try:
        assert conn.execute("SELECT COUNT(*) FROM model_reads").fetchone()[0] == 0
        llm.complete("read this", "another 8-K", schema={"type": "object"})
        assert conn.execute("SELECT COUNT(*) FROM model_reads").fetchone()[0] == 1
    finally:
        conn.close()
