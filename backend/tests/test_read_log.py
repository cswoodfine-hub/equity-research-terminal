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
