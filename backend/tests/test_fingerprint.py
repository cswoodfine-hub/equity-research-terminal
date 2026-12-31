"""Each day's value carries what made it: the code, uncommitted edits included, and the
inputs it read (fingerprint.py, migration 136, roadmap R12 of the 2026-12-18 audit)."""

import datetime as dt
import json
import shutil
import subprocess

import pytest

import call_log
import call_sync
import db
import fingerprint
import history
import valuation_history
from test_forecast import _sotp_db

MIGRATION = "136_value_fingerprints.sql"
ENGINE_MIGRATION = "202612271431_engine_fingerprint.sql"
PRINTS = {"code_fingerprint": "f1e41ee83fb8+0123456789abcdef",
          "inputs_fingerprint": "00112233aabbccdd.44556677eeff0011"}
OTHER = {"code_fingerprint": "aa24d06a1b2c",
         "inputs_fingerprint": "ffffffffffffffff.eeeeeeeeeeeeeeee"}


# --- the code fingerprint ---------------------------------------------------------------

def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={repo / '.no-hooks'}",
         *args], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    """A checkout shaped like this one: the engine, its data, its tests, the record."""
    repo = tmp_path / "repo"
    files = {".gitignore": "*.db\n",
             "backend/engine.py": "RATE = 0.09\n",
             "backend/tests/test_engine.py": "def test_rate():\n    pass\n",
             "data/register.csv": "ticker,value\nAAA,1\n",
             "data/history/model_calls.ndjson": "{}\n",
             "frontend/page.py": "TITLE = 'book'\n"}
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "start")
    return repo


def test_a_clean_checkout_is_its_commit_and_two_sets_of_edits_on_it_are_told_apart(tmp_path):
    repo = _repo(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")[:12]
    clean = fingerprint.code_of(repo)
    assert clean == head
    engine = repo / "backend" / "engine.py"
    engine.write_text("RATE = 0.10\n")
    one = fingerprint.code_of(repo)
    engine.write_text("RATE = 0.11\n")
    two = fingerprint.code_of(repo)
    assert one.startswith(head + "+") and two.startswith(head + "+")
    assert len(one) == len(head) + 1 + 16 and one != two
    # The same edit is the same code, staged or not.
    engine.write_text("RATE = 0.10\n")
    assert fingerprint.code_of(repo) == one
    _git(repo, "add", "backend/engine.py")
    assert fingerprint.code_of(repo) == one
    _git(repo, "reset", "-q")
    engine.write_text("RATE = 0.09\n")
    assert fingerprint.code_of(repo) == clean


def test_a_file_added_or_deleted_is_a_change_and_the_tests_the_record_and_the_ui_are_not(
        tmp_path):
    repo = _repo(tmp_path)
    clean = fingerprint.code_of(repo)
    (repo / "backend" / "tests" / "test_engine.py").write_text("def test_rate():\n    1\n")
    (repo / "data" / "history" / "model_calls.ndjson").write_text('{"id": 1}\n')
    (repo / "frontend" / "page.py").write_text("TITLE = 'other'\n")
    (repo / "data" / "book.db").write_bytes(b"ignored by git")
    (repo / "notes.txt").write_text("outside the scope")
    # The random audit register is a record no value reads, like the history.
    (repo / "data" / "random_audits.csv").write_text("month,ticker,status\n2026-12,AAA,done\n")
    assert fingerprint.code_of(repo) == clean
    (repo / "data" / "new_register.csv").write_text("ticker\nBBB\n")
    added = fingerprint.code_of(repo)
    assert added != clean and added.startswith(clean + "+")
    (repo / "data" / "new_register.csv").unlink()
    (repo / "data" / "register.csv").unlink()
    deleted = fingerprint.code_of(repo)
    assert deleted not in (clean, added) and deleted.startswith(clean + "+")


def test_no_repository_is_no_code_fingerprint(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    (plain / "backend").mkdir(parents=True)
    assert fingerprint.code_of(plain) is None


def test_the_code_fingerprint_is_read_once_a_process(monkeypatch):
    fingerprint.at_start.cache_clear()
    seen = []
    real = fingerprint.tree_of
    monkeypatch.setattr(fingerprint, "tree_of", lambda root: seen.append(root) or real(root))
    try:
        assert fingerprint.code() == fingerprint.code()
        assert len(seen) == 1
    finally:
        fingerprint.at_start.cache_clear()


# --- the engine fingerprint: the identity of a model version -----------------------------

def _commit(repo, message):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")[:12]


def test_a_commit_that_only_adds_a_day_of_history_is_the_same_engine(tmp_path):
    """The scheduled refresh commits data/history every day, so the commit moved daily:
    79 commits in 78 call days where 44 engines had run. The engine fingerprint reads
    what the commit holds of backend/ and data/, so a day of history, a test or a page
    leaves it where it was, and the code fingerprint still names the new commit."""
    repo = _repo(tmp_path)
    first, engine = fingerprint.code_of(repo), fingerprint.engine_of(repo)
    assert len(engine) == 25 and engine[12] == "."
    (repo / "data" / "history" / "model_calls.ndjson").write_text('{"id": 1}\n')
    (repo / "backend" / "tests" / "test_engine.py").write_text("def test_rate():\n    1\n")
    (repo / "frontend" / "page.py").write_text("TITLE = 'other'\n")
    (repo / "data" / "random_audits.csv").write_text("month,ticker,status\n")
    head = _commit(repo, "chore(history): daily refresh")
    assert fingerprint.code_of(repo) == head != first
    assert fingerprint.engine_of(repo) == engine


def test_the_side_of_the_dot_that_moves_says_whether_it_was_the_code_or_the_data(tmp_path):
    repo = _repo(tmp_path)
    code, data = fingerprint.engine_of(repo).split(".")
    (repo / "backend" / "engine.py").write_text("RATE = 0.10\n")
    _commit(repo, "the model")
    moved_code, same_data = fingerprint.engine_of(repo).split(".")
    assert moved_code != code and same_data == data
    (repo / "data" / "register.csv").write_text("ticker,value\nAAA,2\n")
    _commit(repo, "a register row")
    same_code, moved_data = fingerprint.engine_of(repo).split(".")
    assert same_code == moved_code and moved_data != data
    # The same files committed another way are the same engine.
    other = _repo(tmp_path / "other")
    (other / "backend" / "engine.py").write_text("RATE = 0.10\n")
    (other / "data" / "register.csv").write_text("ticker,value\nAAA,2\n")
    _commit(other, "both at once")
    assert fingerprint.engine_of(other) == fingerprint.engine_of(repo)
    assert fingerprint.code_of(other) != fingerprint.code_of(repo)


def test_uncommitted_edits_are_part_of_the_engine_as_they_are_of_the_code(tmp_path):
    repo = _repo(tmp_path)
    clean = fingerprint.engine_of(repo)
    (repo / "backend" / "engine.py").write_text("RATE = 0.10\n")
    edited, code = fingerprint.engine_of(repo), fingerprint.code_of(repo)
    assert edited.startswith(clean + "+") and edited.split("+")[1] == code.split("+")[1]
    (repo / "backend" / "engine.py").write_text("RATE = 0.09\n")
    assert fingerprint.engine_of(repo) == clean


def test_no_repository_is_no_engine_fingerprint(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    (plain / "backend").mkdir(parents=True)
    assert fingerprint.engine_of(plain) is None


# --- the code a run's values carry: the checkout as the run found it --------------------

@pytest.fixture
def run_on(monkeypatch):
    """Run this process from a test checkout, its code not yet read; put both back after."""
    def point(repo):
        monkeypatch.setattr(db, "BACKEND_DIR", repo / "backend")
        fingerprint.at_start.cache_clear()
    yield point
    fingerprint.at_start.cache_clear()


# A readout timing row shaped as one of the two the Mac's folder carried to run 177 on
# 2026-12-24 (local_registers.ndjson): ABBV's NCT05139602, dated by a 10-Q of 2026-10-30.
# The quote and the address are stand-ins.
TIMING = {"ticker": "ABBV", "nct_id": "NCT05139602", "guided_date": "2027-12-31",
          "width": "year", "basis": "company", "event": "results", "period": "next year",
          "quote": "Additional data from this study are expected next year.",
          "source_url": "https://www.sec.gov/Archives/edgar/data/1551152/abbv-10q.htm",
          "source_date": "2026-10-30", "read_on": "2026-12-18", "second_read": "next year",
          "note": ""}


def _run_177(tmp_path):
    """A clean checkout with the readout timing register, and the Mac's folder carrying a
    row it does not hold: (checkout, its commit, the folder)."""
    import readout_timing
    repo = _repo(tmp_path)
    (repo / "data" / "readout_timing.csv").write_text(",".join(readout_timing.FIELDS) + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "the register")
    folder = tmp_path / "mac"
    folder.mkdir()
    (folder / "local_registers.ndjson").write_text(json.dumps(
        {"event_key": "0713ed46", "ticker": "ABBV", "kind": "readout_timing",
         "register": "readout_timing.csv", "row_json": json.dumps(TIMING),
         "status": "written"}) + "\n")
    return repo, _git(repo, "rev-parse", "HEAD")[:12], folder


def test_a_register_row_the_run_appends_is_an_input_and_its_values_carry_the_commit(
        tmp_path, monkeypatch, run_on):
    """Run 177: one_writer.apply appended the Mac's rows to data/readout_timing.csv, and the
    stamp, read at the recording, called a clean checkout of 28d0099a an edited one."""
    import one_writer
    import refresh
    repo, head, folder = _run_177(tmp_path)
    run_on(repo)

    def the_run(path, force, run_id):
        """The refresh's own order, its fetching left out: the Mac's decisions, then the
        valuations recorded with their fingerprints (valuation_history.record)."""
        conn = db.get_connection(path)
        try:
            got = one_writer.apply(conn, folder, root=repo / "data")
            conn.commit()
            stamp = fingerprint.Stamp(conn, "valuation_snapshots", data_dir=repo / "data")
        finally:
            conn.close()
        return {"registers": got["registers"], "stamp": stamp}

    monkeypatch.setattr(refresh, "_run_refresh_all", the_run)
    out = refresh.run_refresh_all(tmp_path / "book.db")
    assert out["registers"] == 1
    read_now = fingerprint.tree_of(repo)
    assert read_now.paths == ["data/readout_timing.csv"] and read_now.code != head
    assert out["stamp"].code == fingerprint.code() == head and out["stamp"].errors == []
    engine = fingerprint.engine()
    assert engine and "+" not in engine and out["stamp"].engine == engine
    # The register row the run appended is not committed, so it is no part of the commit's
    # engine; read now, the checkout carries it as an edit.
    assert read_now.engine.startswith(engine + "+")
    assert fingerprint.report() == {
        "fingerprint": head, "engine": engine, "dirty": [],
        "changed_since": ["data/readout_timing.csv"],
        "now": read_now.code, "engine_now": read_now.engine,
        "line": f"{head}, engine {engine}, clean at the start; changed in the checkout "
                "since: data/readout_timing.csv"}


def test_a_whole_run_keeps_its_commit_and_its_health_names_the_register_it_wrote(
        tmp_path, monkeypatch, run_on):
    """The same through a whole universe refresh with its fetching off (test_health_line):
    the Mac's folder applied by the refresh's own step, the valuation step run (an empty
    book, so it stamps and writes no row), and the code block stored with the run, which
    is how the history export carries it."""
    import company_events
    from test_health_line import _run
    repo, head, folder = _run_177(tmp_path)
    run_on(repo)
    monkeypatch.setenv("ER_MAC_EDITS_DIR", str(folder))
    monkeypatch.setattr(company_events, "ROOT", repo / "data")
    path, run = _run(tmp_path / "run", monkeypatch)
    assert run["detail"]["trial_mapping"]["one_writer"]["registers"] == 1
    assert "valuations" in run["detail"] and "code_error" not in run["detail"]["health"]
    code = run["detail"]["health"]["code"]
    assert (code["fingerprint"], code["dirty"], code["changed_since"]) == (
        head, [], ["data/readout_timing.csv"])
    conn = db.get_connection(path)
    try:
        stored = json.loads(conn.execute("SELECT detail FROM refresh_runs WHERE id = ?",
                                         (run["id"],)).fetchone()[0])
    finally:
        conn.close()
    assert stored["health"]["code"] == code


def test_an_edit_in_the_checkout_as_the_run_starts_is_code_and_is_named(tmp_path, run_on):
    repo = _repo(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")[:12]
    run_on(repo)
    (repo / "backend" / "engine.py").write_text("RATE = 0.10\n")
    (repo / "data" / "register.csv").write_text("ticker,value\nAAA,2\n")
    stamped = fingerprint.code()
    assert stamped.startswith(head + "+") and stamped == fingerprint.code_of(repo)
    # Edited again after the stamp: the values keep the code the run started on, and the
    # report names the file as changed since.
    (repo / "backend" / "engine.py").write_text("RATE = 0.11\n")
    report = fingerprint.report()
    assert fingerprint.code() == report["fingerprint"] == stamped
    assert report["dirty"] == ["backend/engine.py", "data/register.csv"]
    assert report["changed_since"] == ["backend/engine.py"]
    assert report["now"] == fingerprint.code_of(repo) != stamped
    assert report["engine"] == fingerprint.engine() and report["engine"].endswith(
        "+" + stamped.split("+")[1])
    assert report["line"] == (f"{stamped}, engine {report['engine']}, dirty at the start: "
                              "backend/engine.py, data/register.csv; changed in the "
                              "checkout since: backend/engine.py")


def test_a_long_list_is_counted_in_the_line_and_whole_in_the_report(tmp_path, run_on):
    repo = _repo(tmp_path)
    run_on(repo)
    names = [f"data/new_{i:02d}.csv" for i in range(fingerprint.NAMED + 2)]
    for name in names:
        (repo / name).write_text("ticker\nAAA\n")
    report = fingerprint.report()
    assert report["dirty"] == names
    assert report["line"].endswith(
        f"{', '.join(names[:fingerprint.NAMED])} and 2 more; changed in the checkout "
        "since: none")


def test_a_checkout_git_cannot_read_reports_that_it_does_not_know(
        tmp_path, monkeypatch, run_on):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = tmp_path / "plain"
    (plain / "backend").mkdir(parents=True)
    run_on(plain)
    assert fingerprint.code() is None and fingerprint.engine() is None
    report = fingerprint.report()
    assert report["fingerprint"] is None and report["line"].startswith("not known")
    assert report["engine"] is None and report["engine_now"] is None


def test_a_databases_sidecars_are_not_code_under_this_repositorys_ignore_rules(tmp_path):
    repo = _repo(tmp_path)
    shutil.copy(db.BACKEND_DIR.parent / ".gitignore", repo / ".gitignore")
    _git(repo, "add", ".gitignore")
    _git(repo, "commit", "-q", "-m", "the repository's ignore rules")
    head = _git(repo, "rev-parse", "HEAD")[:12]
    for rel in ("backend/er_tool.db", "backend/er_tool.db-wal", "backend/er_tool.db-shm",
                "backend/er_tool.db-journal", "data/scratch.db-journal"):
        (repo / rel).write_bytes(b"SQLite format 3\x00")
    assert fingerprint.code_of(repo) == head


def test_a_refresh_reads_the_code_before_it_writes_anything(monkeypatch):
    import refresh
    order = []
    fingerprint.at_start.cache_clear()
    monkeypatch.setattr(fingerprint, "tree_of", lambda root: order.append("code read"))
    monkeypatch.setattr(refresh.db, "init", lambda path=None: order.append("schema"))
    monkeypatch.setattr(refresh, "_start_run", lambda path: order.append("run opened") or 7)
    monkeypatch.setattr(refresh, "_run_refresh_all", lambda path, force, run_id: (
        order.append("fetch, read, write and record") or {"id": run_id}))
    try:
        assert refresh.run_refresh_all("book.db") == {"id": 7}
    finally:
        fingerprint.at_start.cache_clear()
    assert order == ["code read", "schema", "run opened", "fetch, read, write and record"]


def test_the_runs_health_and_its_job_log_name_the_paths(tmp_path, monkeypatch):
    import run_health
    import scheduled_refresh
    code = {"fingerprint": "28d0099a06be+b9c0ea48fdaf24fa",
            "dirty": ["data/readout_timing.csv"], "changed_since": [],
            "now": "28d0099a06be+b9c0ea48fdaf24fa",
            "line": "28d0099a06be+b9c0ea48fdaf24fa, dirty at the start: "
                    "data/readout_timing.csv; changed in the checkout since: none"}
    plain = {"abnormal": False, "line": "normal: started 06:01 UTC", "reasons": []}
    health = run_health.with_code(plain, code)
    assert health["code"] == code and "code" not in plain
    # Beside the health, never in its line and never a reason.
    assert (health["abnormal"], health["line"], health["reasons"]) == (
        False, plain["line"], [])
    assert run_health.with_code(plain, None) is plain
    logs = tmp_path / "logs"
    monkeypatch.setattr(scheduled_refresh, "LOG_DIR", logs)
    monkeypatch.setattr(scheduled_refresh, "LOG_FILE", logs / "refresh.log")
    monkeypatch.setattr(scheduled_refresh, "LOCK_FILE", logs / "refresh.lock")
    monkeypatch.setattr(scheduled_refresh, "wait_for_network", lambda *a, **k: True)
    for step in ("_record_calls", "_record_corrections", "_record_implied"):
        monkeypatch.setattr(scheduled_refresh, step, lambda *a, **k: None)
    assert scheduled_refresh.run(refresh_fn=lambda: {
        "id": 177, "status": "partial", "detail": {"health": health}}) == 0
    log = (logs / "refresh.log").read_text()
    assert f"run 177 code {code['line']}\n" in log


# --- the inputs fingerprint -------------------------------------------------------------

def _book(tmp_path):
    """The forecast suite's one-company book, with a trial and a second company."""
    import assumptions as A
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (2, 'OTH', 'Other Bio', 'USD')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (3, 2, 'Otherdrug', 1)")
    A.save(conn, 3, [{"key": "base_revenue", "value": 50.0, "source": "t"}])
    conn.execute("INSERT INTO trials (nct_id, asset_id, title, phase, fetched_at)"
                 " VALUES ('NCT0000001', 2, 'A study', 'Phase 3', '2026-09-01 06:00:00')")
    conn.commit()
    conn.close()
    return path


def _data(tmp_path):
    data = tmp_path / "data"
    (data / "assumptions").mkdir(parents=True)
    (data / "history").mkdir()
    (data / "register.csv").write_text("ticker,value\nTST,1\n")
    (data / "assumptions" / "tst_azd1.csv").write_text("key,value\npos,0.5\n")
    (data / "history" / "model_calls.ndjson").write_text("{}\n")
    (data / "er_tool.db.gz").write_bytes(b"the compressed book")
    (data / ".DS_Store").write_bytes(b"finder")
    return data


def _prints(path, data):
    conn = db.get_connection(path)
    try:
        inputs = fingerprint.Inputs(conn, data)
        return {t: inputs.of(conn, ticker=t) for t in ("TST", "OTH")}
    finally:
        conn.close()


def _own(value):
    return value.split(".")[0]


def _shared(value):
    return value.split(".")[1]


def _write(path, sql, args=()):
    conn = db.get_connection(path)
    conn.execute(sql, args)
    conn.commit()
    conn.close()


def test_the_same_book_and_files_give_the_same_inputs_fingerprint(tmp_path):
    path, data = _book(tmp_path), _data(tmp_path)
    first = _prints(path, data)
    assert _prints(path, data) == first
    assert first["TST"] != first["OTH"]
    assert _shared(first["TST"]) == _shared(first["OTH"])     # one recording, one book
    assert len(_own(first["TST"])) == len(_shared(first["TST"])) == 16


def test_an_assumption_row_moves_its_company_and_what_every_other_call_reads(tmp_path):
    path, data = _book(tmp_path), _data(tmp_path)
    before = _prints(path, data)
    _write(path, "UPDATE assumptions SET value = 1100.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    after = _prints(path, data)
    assert _own(after["TST"]) != _own(before["TST"])
    assert _shared(after["TST"]) != _shared(before["TST"])
    # Other Bio's own rows did not move; the book its call reads did.
    assert _own(after["OTH"]) == _own(before["OTH"]) and after["OTH"] != before["OTH"]
    _write(path, "UPDATE assumptions SET value = 1000.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    assert _prints(path, data) == before


def test_a_close_a_fetch_date_and_a_register_move_the_book_and_not_the_companys_own(
        tmp_path):
    path, data = _book(tmp_path), _data(tmp_path)
    steps = [
        lambda: _write(path, "INSERT INTO prices (company_id, interval, as_of, close)"
                             " VALUES (1, '1d', '2026-09-11', 21.0)"),
        lambda: _write(path, "UPDATE trials SET fetched_at = '2026-09-12 06:00:00'"),
        lambda: (data / "register.csv").write_text("ticker,value\nTST,2\n"),
        lambda: (data / "assumptions" / "tst_azd1.csv").write_text("key,value\npos,0.6\n"),
    ]
    last = _prints(path, data)
    for step in steps:
        step()
        now = _prints(path, data)
        assert _own(now["TST"]) == _own(last["TST"])
        assert _shared(now["TST"]) != _shared(last["TST"])
        last = now


def test_what_is_not_an_input_under_data_leaves_the_fingerprint_alone(tmp_path):
    path, data = _book(tmp_path), _data(tmp_path)
    before = _prints(path, data)
    (data / "history" / "model_calls.ndjson").write_text('{"id": 1}\n')
    (data / "er_tool.db.gz").write_bytes(b"another compressed book")
    (data / ".DS_Store").write_bytes(b"finder again")
    (data / "random_audits.csv").write_text("month,ticker,status\n2026-12,TST,open\n")
    assert _prints(path, data) == before


def test_the_same_rows_stored_in_another_order_hash_the_same(tmp_path):
    # Both books start from one schema, since a fresh one dates the rows it seeds by the
    # clock (adr_ratios, indication_groups), and the fetch date is stated for the same
    # reason: two books built either side of a second are not the same rows.
    template = tmp_path / "template.db"
    db.init(template)

    def build(name, order):
        path = tmp_path / name
        shutil.copy(template, path)
        conn = db.get_connection(path)
        for nct in order:
            conn.execute("INSERT INTO completed_trials (nct_id, title, fetched_at)"
                         " VALUES (?, 't', '2026-12-23 06:00:00')", (nct,))
        conn.commit()
        digest = fingerprint.book_digest(conn)
        conn.close()
        return digest

    assert build("a.db", ["NCT1", "NCT2"]) == build("b.db", ["NCT2", "NCT1"])


def test_a_company_the_book_does_not_hold_has_no_inputs_fingerprint(tmp_path):
    path, data = _book(tmp_path), _data(tmp_path)
    conn = db.get_connection(path)
    try:
        assert fingerprint.Inputs(conn, data).of(conn, ticker="NOPE") is None
    finally:
        conn.close()


def test_everything_the_call_reads_is_in_the_fingerprint(tmp_path):
    """The lists are what the call read on the 2026-12-23 book: the value, its lenses
    and its rating. A read added since, of a table, or of a company's own column by the
    value, fails here where this book reaches it."""
    got = fingerprint.check(_sotp_db(tmp_path), ["TST"])
    assert got == {"companies": 1, "tables": [], "columns": {}, "errors": []}


def test_a_companys_own_rows_are_inside_the_book_half(tmp_path):
    """``own`` says which side moved and adds nothing: every table it reads is hashed whole
    in ``book``. And every column it names is in the schema, since one it cannot find is
    passed over in silence, so a misspelt name would never be hashed."""
    assert set(fingerprint.OWN) <= set(fingerprint.BOOK_TABLES)
    assert len(fingerprint.BOOK_TABLES) == len(set(fingerprint.BOOK_TABLES)) == 43
    assert len(fingerprint.OWN) == 27
    path = tmp_path / "schema.db"
    db.init(path)
    conn = db.get_connection(path)
    try:
        for table in fingerprint.BOOK_TABLES:
            assert fingerprint._columns(conn, table), table
        for table, (column, kind, columns) in fingerprint.OWN.items():
            held = set(fingerprint._columns(conn, table))
            assert column in held and set(columns) <= held, table
            assert kind in ("company", "ticker", "asset", "catalyst"), table
        for table, column in fingerprint.OWN_LEFT_OUT:
            assert column in set(fingerprint._columns(conn, table))
    finally:
        conn.close()


def test_a_read_outside_the_lists_is_named():
    value = {"prices": {"close"}, "a_new_register": {"value"}, "sqlite_master": {"name"},
             "assets": {"brand_name", "mechanism"}, "trials": {"fetched_at", "phase"}}
    assert fingerprint.uncovered(value) == {"tables": ["a_new_register"],
                                            "columns": {"assets": ["mechanism"]}}
    # The lenses and the rating are held to their tables: a column they read is the
    # call's, not the value's, and ``own`` is the value's.
    call = {"a_lens_table": {"x"}, "financials": {"id"}}
    assert fingerprint.uncovered(value, call) == {
        "tables": ["a_lens_table", "a_new_register"], "columns": {"assets": ["mechanism"]}}


def test_fingerprinting_moves_no_value(tmp_path):
    import forecast_view as V
    path, data = _book(tmp_path), _data(tmp_path)
    before = V.company_verdict(path, "TST")["sotp"]["equity_per_share"]
    _prints(path, data)
    assert V.company_verdict(path, "TST")["sotp"]["equity_per_share"] == before


# --- the migration ---------------------------------------------------------------------

def _before_the_migration(tmp_path, monkeypatch):
    """A book main initialised before this migration existed."""
    older = tmp_path / "migrations"
    older.mkdir()
    for sql in db.MIGRATIONS_DIR.glob("*.sql"):
        if sql.name != MIGRATION:
            shutil.copy(sql, older / sql.name)
    path = tmp_path / "old.db"
    with monkeypatch.context() as m:
        m.setattr(db, "MIGRATIONS_DIR", older)
        db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A Inc')")
    conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value, code_version)"
                 " VALUES ('2026-12-22', 'AAA', 10.0, 'fb41da5cb02a')")
    conn.execute("INSERT INTO valuation_snapshots (company_id, as_of, captured_at, close,"
                 " equity_per_share) VALUES (1, '2026-12-22', '2026-12-22 07:21:21', 9.0, 10.0)")
    conn.commit()
    conn.close()
    return path


def _columns(path, table):
    conn = db.get_connection(path)
    try:
        return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    finally:
        conn.close()


def _applied(path):
    conn = db.get_connection(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE filename = ?",
                            (MIGRATION,)).fetchone()[0]
    finally:
        conn.close()


def test_a_book_from_before_the_migration_takes_it_once_and_keeps_every_row(
        tmp_path, monkeypatch):
    path = _before_the_migration(tmp_path, monkeypatch)
    assert "code_fingerprint" not in _columns(path, "model_calls") and _applied(path) == 0
    db.init(path)
    db.init(path)                       # a second start applies nothing: no duplicate column
    assert _applied(path) == 1
    for table in ("model_calls", "valuation_snapshots"):
        assert set(fingerprint.COLUMNS) <= set(_columns(path, table))
    conn = db.get_connection(path)
    try:
        call = dict(conn.execute("SELECT * FROM model_calls").fetchone())
        snap = dict(conn.execute("SELECT * FROM valuation_snapshots").fetchone())
    finally:
        conn.close()
    assert (call["fair_value"], call["code_version"]) == (10.0, "fb41da5cb02a")
    assert snap["equity_per_share"] == 10.0
    for row in (call, snap):
        assert row["code_fingerprint"] is None and row["inputs_fingerprint"] is None


# --- what the recordings write ------------------------------------------------------------

def _fair(price=20.0, upside=0.2):
    return {"ok": True, "equity_per_share": price * (1 + upside), "price_date": "2026-09-10",
            "rating": {"ok": True, "close": price, "value_today": price * (1 + upside),
                       "forward_12m": price * (1 + upside), "upside_12m": upside,
                       "rating": "Buy"}, "lenses": []}


def test_each_call_carries_the_code_and_the_inputs_that_made_it(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    path = _book(tmp_path)
    out = call_log.record(path, as_of="2026-09-11", tickers=["TST", "OTH"],
                          fair_fn=lambda t: _fair(), stakes_fn=lambda t: {})
    assert out["calls"] == 2 and out["errors"] == []
    conn = db.get_connection(path)
    try:
        inputs = fingerprint.Inputs(conn)
        for ticker in ("TST", "OTH"):
            call = call_log.history(path, ticker)[0]
            assert call["code_fingerprint"] == fingerprint.code()
            assert call["engine_fingerprint"] == fingerprint.engine() is not None
            assert call["inputs_fingerprint"] == inputs.of(conn, ticker=ticker)
    finally:
        conn.close()


def test_a_book_without_the_columns_still_records_its_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    path = _before_the_migration(tmp_path, monkeypatch)
    out = call_log.record(path, as_of="2026-12-23", tickers=["AAA"],
                          fair_fn=lambda t: _fair(), stakes_fn=lambda t: {})
    assert (out["calls"], out["errors"]) == (1, [])
    assert [c["as_of"] for c in call_log.history(path, "AAA")] == ["2026-12-22", "2026-12-23"]


def test_a_valuation_snapshot_carries_both_and_a_second_run_keeps_its_own(tmp_path):
    """The call carries the fingerprints of the run that made it, and a later run under
    the same price date carries its own on the revision it writes (migration ``first_call_stands``): the
    first call's are never replaced, as the call is not."""
    path = _sotp_db(tmp_path)

    def stored(table):
        conn = db.get_connection(path)
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT equity_per_share, code_fingerprint, inputs_fingerprint,"
                f" engine_fingerprint FROM {table}")]
            return rows, fingerprint.Inputs(conn).of(conn, ticker="TST")
        finally:
            conn.close()

    assert valuation_history.record(path) == {
        "written": 1, "revised": 0, "refused": 0, "skipped": 0}
    (first,), expected = stored("valuation_snapshots")
    assert first["code_fingerprint"] == fingerprint.code()
    assert first["engine_fingerprint"] == fingerprint.engine() is not None
    assert first["inputs_fingerprint"] == expected
    _write(path, "UPDATE assumptions SET value = 1100.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    assert valuation_history.record(path, now=later)["revised"] == 1
    (still,), _ = stored("valuation_snapshots")
    assert still == first
    (second,), expected = stored("valuation_snapshot_revisions")
    assert second["equity_per_share"] != first["equity_per_share"]
    assert second["inputs_fingerprint"] == expected != first["inputs_fingerprint"]
    # The same engine made both: what moved the value was the book.
    assert second["engine_fingerprint"] == first["engine_fingerprint"]


def test_a_refusal_carries_the_engine_too(tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    path = _book(tmp_path)
    call_log.record(path, as_of="2026-09-11", tickers=["TST"],
                    fair_fn=lambda t: {"ok": False, "reason": "no value"},
                    stakes_fn=lambda t: {})
    (refusal,) = call_log.refusals(path, "2026-09-11")
    assert refusal["engine_fingerprint"] == fingerprint.engine() is not None


def test_a_book_before_the_engine_column_still_records(tmp_path, monkeypatch):
    """Migration ``engine_fingerprint`` not applied: the row is written with the fingerprints the table has."""
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    older = tmp_path / "migrations"
    older.mkdir()
    for sql in db.MIGRATIONS_DIR.glob("*.sql"):
        if sql.name != ENGINE_MIGRATION:
            shutil.copy(sql, older / sql.name)
    path = tmp_path / "old.db"
    with monkeypatch.context() as m:
        m.setattr(db, "MIGRATIONS_DIR", older)
        db.init(path)
        conn = db.get_connection(path)
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A Inc')")
        conn.commit()
        conn.close()
        out = call_log.record(path, as_of="2026-12-28", tickers=["AAA"],
                              fair_fn=lambda t: _fair(), stakes_fn=lambda t: {})
        assert (out["calls"], out["errors"]) == (1, [])
        (call,) = call_log.history(path, "AAA")
        assert "engine_fingerprint" not in call and call["code_fingerprint"] == fingerprint.code()
    db.init(path)                       # the migration arrives: the old row carries none
    (call,) = call_log.history(path, "AAA")
    assert call["engine_fingerprint"] is None


# --- what made the value a page shows ------------------------------------------------------

def test_the_page_s_stamp_is_the_one_a_row_recorded_from_the_same_book_carries(tmp_path):
    """SM-1: the page and the record are computed apart, and the page said nothing of
    what made its figure. With the same three on both, the two can be set side by side."""
    path = _sotp_db(tmp_path)
    fingerprint._BOOK_HALF.clear()
    valuation_history.record(path)
    conn = db.get_connection(path)
    try:
        row = dict(conn.execute("SELECT code_fingerprint, engine_fingerprint,"
                                " inputs_fingerprint FROM valuation_snapshots").fetchone())
    finally:
        conn.close()
    got = fingerprint.made_by(path, "TST")
    assert got == {"code": row["code_fingerprint"], "engine": row["engine_fingerprint"],
                   "inputs": row["inputs_fingerprint"]}
    # The book moves: the page's inputs move with it, and the engine does not.
    _write(path, "UPDATE assumptions SET value = 1100.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    after = fingerprint.made_by(path, "TST")
    assert after["inputs"] != got["inputs"] and after["engine"] == got["engine"]
    assert fingerprint.made_by(path, "NOPE")["inputs"] is None


def test_the_book_s_half_is_hashed_once_for_a_state_of_the_book(tmp_path, monkeypatch):
    path = _sotp_db(tmp_path)
    fingerprint._BOOK_HALF.clear()
    made = []
    real = fingerprint.Inputs

    class Counted(real):
        def __init__(self, *args, **kwargs):
            made.append(1)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(fingerprint, "Inputs", Counted)
    first = fingerprint.made_by(path, "TST")
    assert fingerprint.made_by(path, "TST") == first and len(made) == 1
    _write(path, "UPDATE assumptions SET value = 1100.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    fingerprint.made_by(path, "TST")
    assert len(made) == 2


def test_the_fair_value_route_says_what_made_its_figure(monkeypatch):
    from fastapi.testclient import TestClient

    import fair_value
    import main
    monkeypatch.setattr(fair_value, "company",
                        lambda db_path, ticker, rating_only=False: {
                            "ok": True, "ticker": ticker.upper(), "equity_per_share": 12.5})
    monkeypatch.setattr(fingerprint, "made_by", lambda db_path, ticker: {
        "code": "f1e41ee83fb8", "engine": "3f9a0c1d2b4e.77aa01bc93de",
        "inputs": f"own-{ticker}.book"})
    got = TestClient(main.app).get("/companies/tst/fair-value",
                                   headers={"x-cache-bypass": "1"}).json()
    assert got["equity_per_share"] == 12.5
    assert got["made_by"] == {"code": "f1e41ee83fb8", "engine": "3f9a0c1d2b4e.77aa01bc93de",
                              "inputs": "own-tst.book"}


# --- the committed record: export, rebuild and the call sync ---------------------------

TABLES = ["model_calls", "valuation_snapshots"]


def _old_and_new(path):
    """One day recorded before the migration and one after, in both tables."""
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A Inc')")
    conn.execute("INSERT INTO model_calls (id, as_of, ticker, fair_value, recorded_at)"
                 " VALUES (1, '2026-12-22', 'AAA', 10.0, '2026-12-22 12:00:00')")
    conn.execute("INSERT INTO model_calls (id, as_of, ticker, fair_value, recorded_at,"
                 " code_fingerprint, inputs_fingerprint)"
                 " VALUES (2, '2026-12-23', 'AAA', 11.0, '2026-12-23 12:00:00', ?, ?)",
                 tuple(PRINTS.values()))
    conn.execute("INSERT INTO valuation_snapshots (id, company_id, as_of, captured_at,"
                 " equity_per_share) VALUES (1, 1, '2026-12-22', '2026-12-22 07:00:00', 10.0)")
    conn.execute("INSERT INTO valuation_snapshots (id, company_id, as_of, captured_at,"
                 " equity_per_share, code_fingerprint, inputs_fingerprint)"
                 " VALUES (2, 1, '2026-12-23', '2026-12-23 07:00:00', 11.0, ?, ?)",
                 tuple(PRINTS.values()))
    conn.commit()
    conn.close()
    return path


def _rows(path, table):
    conn = db.get_connection(path)
    try:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
    finally:
        conn.close()


def _lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_old_and_new_rows_round_trip_through_the_export_and_the_rebuild(tmp_path):
    src = _old_and_new(tmp_path / "src.db")
    out = tmp_path / "history"
    assert history.export(src, out, tables=TABLES) == {"model_calls": 2,
                                                       "valuation_snapshots": 2}
    for table in TABLES:
        old, new = _lines(out / f"{table}.ndjson")
        assert old["code_fingerprint"] is None and old["inputs_fingerprint"] is None
        assert {k: new[k] for k in PRINTS} == PRINTS
    dest = tmp_path / "dest.db"
    history.rebuild(dest, out, tables=TABLES)
    for table in TABLES:
        assert _rows(dest, table) == _rows(src, table)
    again = tmp_path / "again"
    history.export(dest, again, tables=TABLES)
    for table in TABLES:
        assert (again / f"{table}.ndjson").read_bytes() == (out / f"{table}.ndjson").read_bytes()


def test_a_record_written_before_the_migration_loads_beside_lines_written_after(tmp_path):
    """The committed files as they will stand: the old lines carry no fingerprint key at
    all, the new ones carry both."""
    folder = tmp_path / "history"
    folder.mkdir()
    old = {"id": 1, "as_of": "2026-12-22", "ticker": "AAA", "fair_value": 10.0}
    new = {"id": 2, "as_of": "2026-12-23", "ticker": "AAA", "fair_value": 11.0, **PRINTS}
    (folder / "model_calls.ndjson").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in (old, new)))
    dest = tmp_path / "dest.db"
    assert history.rebuild(dest, folder, tables=["model_calls"]) == {"model_calls": 2}
    first, second = _rows(dest, "model_calls")
    assert first["code_fingerprint"] is None and first["inputs_fingerprint"] is None
    assert {k: second[k] for k in PRINTS} == PRINTS
    assert history.standing(dest, folder, ["model_calls"])["parted"] == {}


def _call(ident, day, prints=None):
    row = {"id": ident, "as_of": day, "ticker": "AAA", "cohort": "biotech", "price": 9.0,
           "price_date": day, "fair_value": 10.0 + ident, "source": "scheduled"}
    return {**row, **(prints or {})}


def _calls_book(path, rows):
    db.init(path)
    conn = db.get_connection(path)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(model_calls)")}
    for row in rows:
        record = {k: v for k, v in row.items() if k in columns}
        conn.execute(f"INSERT INTO model_calls ({', '.join(record)})"
                     f" VALUES ({', '.join('?' for _ in record)})", list(record.values()))
    conn.commit()
    conn.close()
    return str(path)


def _record(folder, rows):
    folder.mkdir(exist_ok=True)
    (folder / "model_calls.ndjson").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    return folder


@pytest.mark.parametrize("mine, theirs", [(PRINTS, None), (None, PRINTS), (PRINTS, OTHER)],
                         ids=["the book only", "the record only", "each its own"])
def test_a_book_and_a_record_that_differ_only_in_the_fingerprints_of_old_rows_are_not_refused(
        tmp_path, monkeypatch, mine, theirs):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    days = ("2026-12-21", "2026-12-22")
    path = _calls_book(tmp_path / "book.db", [_call(i, d, mine) for i, d in enumerate(days, 1)])
    before = _rows(path, "model_calls")
    folder = _record(tmp_path / "history", [_call(i, d, theirs) for i, d in enumerate(days, 1)]
                     + [_call(3, "2026-12-23", PRINTS)])
    out = call_sync.catch_up(path, folder)
    assert out["model_calls"] == {"appended": 1, "from": "2026-12-23", "through": "2026-12-23"}
    after = _rows(path, "model_calls")
    assert after[:2] == before                       # nothing already in the book moves
    assert {k: after[2][k] for k in PRINTS} == PRINTS
    assert history.standing(path, folder, ["model_calls"])["parted"] == {}


def test_a_book_from_before_the_migration_takes_the_records_new_days_without_them(
        tmp_path, monkeypatch):
    monkeypatch.setenv("ER_TOOL_CALL_LOG", "1")
    path = str(_before_the_migration(tmp_path, monkeypatch))
    (held,) = _rows(path, "model_calls")
    folder = _record(tmp_path / "history", [
        {k: v for k, v in held.items() if v is not None},
        {**_call(2, "2026-12-23", PRINTS), "ticker": "AAA"}])
    out = call_sync.catch_up(path, folder)
    assert out["model_calls"]["appended"] == 1 and "refused" not in out["model_calls"]
    assert [r["as_of"] for r in _rows(path, "model_calls")] == ["2026-12-22", "2026-12-23"]
