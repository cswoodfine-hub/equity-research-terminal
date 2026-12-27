"""Fixtures shared across the suite."""

import os
import sqlite3

# Tests rewrite modules and databases between two reads in ways no stamp can see, so the
# API's response cache is off for the suite; its own tests switch it back on.
os.environ.setdefault("ER_TOOL_RESPONSE_CACHE", "0")
# Nor does a test that switches it on write the copy on disk, beside the app's own.
os.environ.setdefault("ER_TOOL_RESPONSE_CACHE_DISK", "0")
# Nor does a test that runs the scheduled refresh record the day's calls on the book.
os.environ.setdefault("ER_TOOL_CALL_LOG", "0")
# Nor does a test that starts the app start its timer: the watch asks every company's
# press feed and EDGAR, on a thread that would outlive the test.
os.environ.setdefault("ER_TOOL_WATCH_MINUTES", "0")
# No pass log, lock or unread mark from the suite: they live beside the real log.
os.environ.setdefault("ER_TOOL_WATCH_LOG", "")
# No reader call is written to a book or served from one under the suite.
os.environ.setdefault("ER_TOOL_MODEL_LOG", "0")
os.environ.setdefault("ER_TOOL_NOTIFY", "0")
# Nor does a test that runs the watch or the refresh ask EDGAR whether the real
# register's pending deals have closed (deal_closings.py); its own tests pass a reader.
os.environ.setdefault("ER_TOOL_DEAL_CLOSINGS", "0")
# The Mac's acquired models (acquired_models.py) live outside the repository; the suite
# reads an empty folder of its own, never the analyst's.
import tempfile as _tempfile
os.environ.setdefault("ER_TOOL_MODELS_DIR", _tempfile.mkdtemp(prefix="er_models_"))
# Nor does a test that runs the pulse fetcher without a folder fetch the pulse branch.
os.environ.setdefault("ER_PULSE_FROM_BRANCH", "0")
# A fixture universe is placed by the engine rule alone; the catalyst focus list names
# real tickers, and its own tests switch it back on.
os.environ.setdefault("ER_TOOL_BIOTECH_FOCUS", "0")
# No test reads the user's own Trading 212 account: the key is blanked before .env loads,
# and load_dotenv never overrides a variable already set.
os.environ["T212_API_KEY"] = ""
os.environ["T212_API_SECRET"] = ""
# Nor a model. env.py loads .env without overriding what is set, so blank keys here keep
# the real ones out: on 2026-12-09 test_refresh ran the company reader with the live key,
# read Merck's release with a paid call and wrote a licence row into data/deal_payments.csv.
# A test that needs a key sets its own.
for _key in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "HF_TOKEN"):
    os.environ[_key] = ""

# Nor does a test that runs git act on this repository. A pre-push hook started from a
# linked worktree exports GIT_DIR as an absolute path, and every `git -C <tmp>` a test
# runs then answers for the real repository instead of the one in its temporary folder:
# on 2026-12-01 test_pulse's `git init --bare` set core.bare on the shared config and
# every checkout read "this operation must be run in a work tree" until it was put back.
for _name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
              "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE"):
    os.environ.pop(_name, None)

# Nor does a test that runs the hook or `make verify` take, or wait for, this Mac's one
# suite slot (tools/slot): a targeted test would sit behind another session's suite for
# a quarter of an hour. The suite's slot is a folder of its own, and a test starts
# outside any hold, whatever the run that started it is inside.
os.environ["ER_LOCK_DIR"] = _tempfile.mkdtemp(prefix="er_locks_")
os.environ.pop("ER_SUITE_SLOT", None)

import pytest

import db


@pytest.fixture(autouse=True)
def _registers_in_tmp(tmp_path_factory, monkeypatch):
    """The company reader's registers, for every test, are copies in a temporary folder:
    a reader run by a test never appends to the committed files in data/."""
    import shutil

    import company_events
    folder = tmp_path_factory.mktemp("registers")
    for name in ("issued_after_balance_sheet.csv", "pending_takeovers.csv",
                 "pending_acquisitions.csv", "deal_payments.csv"):
        source = company_events.ROOT / name
        if source.exists():
            shutil.copy(source, folder / name)
    monkeypatch.setattr(company_events, "ROOT", folder)


@pytest.fixture
def book():
    """A connection to the built database, for the guards that check a curated file
    against the book itself: every disease name reaches an indication, no two assets
    disagree about a prevalence.

    Those facts live only in a database a refresh has built. A checkout that has never
    run one has no book, and opening the default path would create an empty file and
    fail on the first table, so the guard is skipped with the reason instead. The same
    convention as the UI tests that need the API up.
    """
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        built = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    except sqlite3.OperationalError:
        built = 0
    if not built:
        conn.close()
        pytest.skip(f"the database at {db.DB_PATH} has not been built")
    yield conn
    conn.close()
