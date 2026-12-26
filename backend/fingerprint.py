"""What made each recorded value: the code that ran, and the inputs it read (audit R12).

The track record is scored against what the model said on each day, and the audit of
2026-12-18 found it said it with a different program nearly every day: 70 code versions
in 69 days (W7-03). The version on each call was the commit alone (``call_log.
code_version``), which cannot see an uncommitted edit, and the analyst's terminal runs
them: on 2026-12-23 the live checkout held three, one of them in ``backend/``. So two
fingerprints now sit beside each day's value, in ``model_calls`` and in
``valuation_snapshots`` (migration 136), and a later reader can say which values one
program made from one set of inputs.

The code fingerprint (``code``) is the commit, and where the tree has uncommitted changes
to what the engine runs or reads, a hash of those changes: ``f1e41ee83fb8`` for a clean
checkout, ``f1e41ee83fb8+3f9a0c1d2b4e5f60`` for the same commit with edits. The scope is
``backend/`` and ``data/``, less ``backend/tests``, ``data/history`` (the record the
calls are written to, exported after them) and ``data/random_audits.csv`` (the random
audit register, a record no value reads). A change is a tracked file modified or
deleted, or a file git does not track and does not ignore, and the hash is taken over
each such path and its content in the working tree, so two runs on one commit with
different edits differ, the same edits staged or not do not, and git's diff settings
play no part. None where git cannot answer, which is the honest value for code nobody
can identify.

Read once a process, at the first call, and a refresh makes that call before it writes
anything (``refresh.run_refresh_all``): the code is the checkout as the run found it. A
run writes into ``data/`` itself. ``one_writer.apply`` appends the Mac's register rows
to ``data/readout_timing.csv`` and the company registers, the company reader appends its
own, and the scheduled run commits neither. Read at the recording instead, as it was
until 2026-12-24, two such rows made all 76 values of that day's run
``28d0099a06be+b9c0ea48fdaf24fa`` on a clean checkout of ``28d0099a``. A register row is
an input, and the inputs fingerprint hashes every file under ``data/`` again with each
recording. The API restarts on any edit under ``backend/``. ``report`` names, for the
run's health summary, the paths that made the stamp dirty and the paths the checkout
has changed since it was taken (``run_health.with_code``), names only.

The inputs fingerprint (``Inputs``) is two hashes joined by a dot, ``own.book``:

- ``book`` is everything the call reads, whole: every row and column of the 42 tables
  ``fair_value.company`` read when it valued all 76 companies on the 2026-12-23 book,
  with the two the Medicare negotiated price added on 2026-12-24 (``drug_demand``,
  ``negotiated_prices``; roadmap R8) (``BOOK_TABLES``), and every file under ``data/``
  but the history, the compressed book and the random audit register. The value reads
  across companies (competitors that share an indication, the
  pool of filers behind the launch line, the patent and approval registers), so no list
  of one company's rows could vouch for it. It is the same for every company in one
  recording and changes with any of it, the prices included, so every trading day.
- ``own`` is this company's own rows: in each of the 27 tables the sum of the parts
  reads that carry its id, its ticker or one of its assets' (``OWN``), the columns it
  reads, less a trial's fetch date, which dates the read and moves every day. It leaves
  out the market (prices, rates, exchange rates) and the registers, so it changes only
  when something about the company itself does: a filing, an edit, a readout, a registry
  update. It adds nothing to ``book``, which already holds these rows; it says which
  side of the dot moved.

Two calls with the same inputs fingerprint were computed from the same rows and files.
Left out, and so able to move a value under one fingerprint: the day itself, which the
engine reads (launch timing, the odds, the patent and competitor reads) and the row
records (``as_of`` on a call, ``captured_at`` on a snapshot); the code, which is the
other fingerprint; the environment the process runs in, its
variables and its Python and library versions; and every table the call does not read,
the record tables among them. ``check`` values companies and makes their calls with every
read watched, and names any table the fingerprint does not cover, or any column of an
own table the value reads that ``own`` leaves out; run it in a fresh process after a
change to what the engine reads.

A fingerprint that cannot be computed is left null and the call is recorded without it:
the value is the record, the fingerprint only says what made it.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import os
import sqlite3
import subprocess
from pathlib import Path
from typing import NamedTuple

import db

REPO = db.BACKEND_DIR.parent
DATA_DIR = REPO / "data"

# The columns migration 136 adds to model_calls and valuation_snapshots.
COLUMNS = ("code_fingerprint", "inputs_fingerprint")

# --- the code ------------------------------------------------------------------------
# What the engine runs and reads out of the checkout, and what inside that is not its.
CODE_SCOPE = ("backend", "data")
# The random audit register is a record like the history: nothing valued reads it, and a
# mark of done left uncommitted on the Mac would otherwise stamp every value made there as
# made by an edited checkout (random_audit.py).
CODE_LEFT_OUT = ("backend/tests", "data/history", "data/random_audits.csv")
# Git's repository variables. A hook started from a linked worktree exports GIT_DIR, and
# every `git -C <path>` would then answer for that repository rather than this one.
_GIT_LOCATION = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                 "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE", "GIT_PREFIX")


def _git(root, *args) -> bytes | None:
    """Git's output for ``root``, or None where git is missing or refuses. Never takes a
    lock: the API runs this beside the analyst's own git commands in the same checkout."""
    env = {k: v for k, v in os.environ.items() if k not in _GIT_LOCATION}
    try:
        out = subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args],
                             capture_output=True, timeout=60, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def _file_sha(path: Path) -> bytes:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.digest()


def _content(path: Path) -> bytes:
    """A changed path as the working tree holds it. Raises OSError where it cannot be
    read, so the caller says it does not know rather than hashing a guess."""
    if path.is_symlink():
        return b"link:" + os.fsencode(os.readlink(path))
    if path.is_file():
        return b"file:" + _file_sha(path)
    if path.is_dir():
        return b"directory"            # a repository nested inside, which git lists whole
    return b"absent"                   # deleted from the working tree


class Tree(NamedTuple):
    """A checkout at one moment: its commit, to 12 characters, and each changed path in
    the scope as git lists it, with what the working tree holds there (``_content``)."""
    commit: str
    changed: dict

    @property
    def code(self) -> str:
        """The code fingerprint: the commit, then ``+`` and a hash of every changed path
        and its content where there are any."""
        if not self.changed:
            return self.commit
        h = hashlib.sha256()
        for rel in sorted(self.changed):
            h.update(rel + b"\0" + self.changed[rel] + b"\n")
        return f"{self.commit}+{h.hexdigest()[:16]}"

    @property
    def paths(self) -> list:
        """The changed paths, names only."""
        return [os.fsdecode(rel) for rel in sorted(self.changed)]


def tree_of(root) -> Tree | None:
    """The checkout at ``root`` now, or None where git cannot answer or a changed path
    cannot be read: the caller says it does not know rather than hashing a guess."""
    top = _git(root, "rev-parse", "--show-toplevel")
    head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if not top or not head:
        return None
    top_dir = Path(os.fsdecode(top.strip()))
    listed = _git(top_dir, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                  "--no-renames", "--", *CODE_SCOPE,
                  *(f":(exclude){path}" for path in CODE_LEFT_OUT))
    if listed is None:
        return None
    # Each entry is two status letters, a space and the path; -z leaves paths unquoted
    # and --no-renames gives a rename as its two halves.
    changed = sorted({entry[3:] for entry in listed.split(b"\0") if len(entry) > 3})
    try:
        held = {rel: _content(top_dir / os.fsdecode(rel)) for rel in changed}
    except OSError:
        return None
    return Tree(head.decode().strip()[:12], held)


def code_of(root) -> str | None:
    """The code fingerprint of the checkout at ``root``, computed now."""
    tree = tree_of(root)
    return tree.code if tree is not None else None


@functools.lru_cache(maxsize=1)
def at_start() -> Tree | None:
    """The checkout this module runs from, as the process first read it. A refresh reads
    it before it writes anything (``refresh.run_refresh_all``)."""
    return tree_of(db.BACKEND_DIR)


def code() -> str | None:
    """The code fingerprint of the checkout this module runs from, once a process
    (``at_start``)."""
    tree = at_start()
    return tree.code if tree is not None else None


# Paths a report's line names before it counts the rest; its lists hold every one.
NAMED = 10


def _named(paths: list) -> str:
    if not paths:
        return "none"
    more = len(paths) - NAMED
    return ", ".join(paths[:NAMED]) + (f" and {more} more" if more > 0 else "")


def report() -> dict:
    """The code a run's values carry, for the run's health summary
    (``run_health.with_code``): the fingerprint, the paths that made it dirty
    (``dirty``), and the paths in the scope the checkout has changed since it was taken
    (``changed_since``), with the fingerprint it reads now. Names only, never contents.

    A clean scheduled run reads ``dirty`` empty. ``changed_since`` names what the run,
    or anything beside it, wrote into the checkout after the stamp: on the runner, the
    registers its readers appended to, which its history commit leaves behind."""
    first = at_start()
    if first is None:
        return {"fingerprint": None, "dirty": None, "changed_since": None, "now": None,
                "line": "not known: git did not answer, or a changed file could not "
                        "be read"}
    now = tree_of(db.BACKEND_DIR)
    since = None
    if now is not None:
        since = [os.fsdecode(rel) for rel in sorted(set(first.changed) | set(now.changed))
                 if first.changed.get(rel) != now.changed.get(rel)]
    line = (f"{first.code}, "
            + (f"dirty at the start: {_named(first.paths)}" if first.changed
               else "clean at the start")
            + "; changed in the checkout since: "
            + (_named(since) if since is not None else "not known"))
    if now is not None and now.commit != first.commit:
        line += f"; the checkout is now at {now.commit}"
    return {"fingerprint": first.code, "dirty": first.paths, "changed_since": since,
            "now": now.code if now is not None else None, "line": line}


# --- the inputs ----------------------------------------------------------------------
# Every table fair_value.company read, lenses and rating included, valuing all 76
# companies on the 2026-12-23 book (an authorizer on every connection), and the CMS
# spending and negotiated-price tables the base case reads from 2026-12-24 (R8). Hashed
# whole. Both are registers, nobody's own rows, so neither is in OWN.
BOOK_TABLES = (
    "adr_ratios", "approvals", "asset_aliases", "asset_indications", "asset_revenue",
    "asset_revenue_regions", "assets", "assumptions", "benchmark_prices", "biologic_loe",
    "biosimilar_licences", "catalyst_resolutions", "catalysts", "changes", "companies",
    "company_lines", "company_themes", "completed_trials", "consensus_estimates",
    "deal_closings", "drug_demand", "eu_medicines", "exclusivities", "financials",
    "financings", "fx_rates", "indication_groups", "indications", "jp_approvals", "labels",
    "market_rates", "ndc_products", "negotiated_prices", "orange_book_listings",
    "other_claims", "paragraph_iv_list", "patent_term_extensions", "prices",
    "regulatory_events", "retired_programmes", "trial_readouts", "trials",
    # The book's own date, its newest refresh: the time to a readout and the launch floor
    # are read from it, never the clock (assumptions.book_as_of; R7).
    "refresh_runs",
)

# Under data/ and not an input: the record the calls are written to, the compressed copy
# of the book the deployed app reads, whose rows are the tables above, and the random
# audit register, which no value reads (random_audit.py).
FILES_LEFT_OUT = ("history", "er_tool.db.gz", "random_audits.csv")

# A company's own rows, table by table: the column that makes a row the company's, what
# that column holds (its id, its ticker, one of its assets' ids or one of their
# catalysts' ids), and the columns the sum of the parts reads (forecast_view.
# company_verdict, traced on the same book). consensus_estimates is read only by the
# lenses, and the market and the registers are nobody's own, so they are in ``book``.
OWN = {
    "companies": ("id", "company", ("id", "name", "reporting_currency", "ticker")),
    "assets": ("owner_company_id", "company", (
        "brand_name", "generic_name", "id", "internal_code", "is_marketed", "modality",
        "molecule_id", "owner_company_id")),
    "adr_ratios": ("ticker", "ticker", ("ordinary_per_adr", "ticker")),
    "deal_closings": ("ticker", "ticker", (
        "accession", "closed_on", "found_at", "items", "target", "target_cik", "ticker")),
    "company_lines": ("company_id", "company", (
        "company_id", "evidence", "evidence_reviewed", "key", "line", "note", "scenario",
        "source", "text_value", "unit", "value")),
    "company_themes": ("company_id", "company", ("company_id", "theme")),
    "financials": ("company_id", "company", (
        "company_id", "fiscal_period", "fiscal_year", "metric", "period_end",
        "period_type", "unit", "value")),
    "financings": ("company_id", "company", (
        "amount_usd", "closed_month", "company_id", "evidence", "filed_date", "form_type",
        "kind")),
    "ndc_products": ("company_id", "company", ("brand_name", "company_id",
                                               "first_marketed")),
    "other_claims": ("company_id", "company", (
        "as_of", "basis", "company_id", "item", "label", "note", "sign", "source", "unit",
        "value")),
    "trial_readouts": ("company_id", "company", (
        "accession", "company_id", "drug", "event_date", "outcome", "phase", "quote")),
    "approvals": ("asset_id", "asset", (
        "application_number", "approval_date", "asset_id", "marketing_status", "region")),
    "asset_aliases": ("asset_id", "asset", ("asset_id", "internal_code")),
    "asset_indications": ("asset_id", "asset", (
        "asset_id", "id", "indication_id", "is_lead", "phase")),
    "asset_revenue": ("asset_id", "asset", (
        "asset_id", "fiscal_year", "period", "source", "unit", "value")),
    "asset_revenue_regions": ("asset_id", "asset", (
        "asset_id", "fiscal_year", "is_curated", "member", "note", "region", "source",
        "unit", "value")),
    "assumptions": ("asset_id", "asset", (
        "as_of", "asset_id", "evidence", "evidence_reviewed", "id", "indication_id", "key",
        "note", "region", "scenario", "source", "text_value", "unit", "updated_at",
        "value", "year")),
    "biologic_loe": ("asset_id", "asset", (
        "asset_id", "basis", "disclosed_year", "floor_year", "loe_date")),
    "catalysts": ("asset_id", "asset", (
        "asset_id", "asset_indication_id", "catalyst_type", "description",
        "expected_date", "guided_confidence", "guided_date", "guided_note",
        "guided_source_url", "id", "is_curated", "nct_id", "resolved_event_date",
        "source_url", "status", "title", "updated_at")),
    "catalyst_resolutions": ("catalyst_id", "catalyst", (
        "basis", "catalyst_id", "id", "outcome", "source")),
    "completed_trials": ("asset_id", "asset", ("asset_id", "nct_id")),
    "exclusivities": ("asset_id", "asset", (
        "asset_id", "expiry_date", "identifier", "patent_kind", "protection_type")),
    "labels": ("asset_id", "asset", ("asset_id", "effective_time", "indications_text")),
    "orange_book_listings": ("asset_id", "asset", (
        "approval_date", "asset_id", "live_rows", "route")),
    "regulatory_events": ("asset_id", "asset", (
        "asset_id", "event_date", "indication", "kind")),
    "retired_programmes": ("asset_id", "asset", ("asset_id", "basis", "stopped_on")),
    # fetched_at is read too, for the "stale" flag on the launch timing's evidence and
    # for no figure. It moves on every refresh, so ``own`` leaves it to ``book``.
    "trials": ("asset_id", "asset", (
        "asset_id", "conditions", "design", "enrollment", "id", "lead_sponsor",
        "mesh_terms", "nct_id", "overall_status", "phase", "primary_completion_date",
        "primary_completion_type", "primary_outcome", "title")),
}
# Read by the sum of the parts and left out of ``own`` on purpose, each with its reason
# above. ``check`` does not report these.
OWN_LEFT_OUT = {("trials", "fetched_at")}


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _columns(conn, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({_ident(table)})")]


def _hash_rows(h, cur, table: str, columns: list[str], where: str = "",
               args: tuple = ()) -> None:
    """Every selected row, in an order set by the content alone, so a book that holds the
    same rows in another physical order hashes the same."""
    h.update(table.encode() + b"\0" + ",".join(columns).encode() + b"\n")
    if not columns:
        return
    order = ", ".join(str(i + 1) for i in range(len(columns)))
    cur.execute(f"SELECT {', '.join(map(_ident, columns))} FROM {_ident(table)}{where}"
                f" ORDER BY {order}", args)
    for row in cur:
        h.update(repr(row).encode("utf-8", "backslashreplace") + b"\n")


def book_digest(conn) -> str:
    """Every row and column of every table in BOOK_TABLES, as this book holds them."""
    h = hashlib.sha256()
    cur = conn.cursor()
    cur.row_factory = None
    for table in sorted(BOOK_TABLES):
        columns = _columns(conn, table)
        if not columns:
            h.update(table.encode() + b"\0absent\n")
            continue
        _hash_rows(h, cur, table, columns)
    return h.hexdigest()


def files_digest(data_dir=None) -> str:
    """Every file under ``data/`` but FILES_LEFT_OUT and dot files (.DS_Store), by path
    and content."""
    root = Path(data_dir) if data_dir is not None else DATA_DIR
    h = hashlib.sha256()
    found = []
    for folder, dirs, files in os.walk(root):
        rel = Path(folder).relative_to(root)
        dirs[:] = [d for d in dirs if not d.startswith(".")
                   and not (rel == Path(".") and d in FILES_LEFT_OUT)]
        for name in files:
            if name.startswith(".") or (rel == Path(".") and name in FILES_LEFT_OUT):
                continue
            found.append((rel / name).as_posix())
    for rel in sorted(found):
        h.update(rel.encode("utf-8", "surrogateescape") + b"\0"
                 + _file_sha(root / rel) + b"\n")
    return h.hexdigest()


def own_digest(conn, company_id: int, ticker: str) -> str:
    """This company's rows in the OWN tables, in the columns OWN names."""
    cur = conn.cursor()
    cur.row_factory = None
    assets = [r[0] for r in cur.execute(
        "SELECT id FROM assets WHERE owner_company_id = ? ORDER BY id", (company_id,))]
    catalysts = []
    if assets:
        marks = ", ".join("?" for _ in assets)
        catalysts = [r[0] for r in cur.execute(
            f"SELECT id FROM catalysts WHERE asset_id IN ({marks}) ORDER BY id", assets)]
    keys = {"company": [company_id], "ticker": [ticker], "asset": assets,
            "catalyst": catalysts}
    h = hashlib.sha256()
    for table in sorted(OWN):
        column, kind, wanted = OWN[table]
        held = set(_columns(conn, table))
        if column not in held:
            h.update(table.encode() + b"\0absent\n")
            continue
        ids = keys[kind]
        columns = [c for c in wanted if c in held]
        if not ids:
            h.update(table.encode() + b"\0" + ",".join(columns).encode() + b"\n")
            continue
        marks = ", ".join("?" for _ in ids)
        _hash_rows(h, cur, table, columns, f" WHERE {_ident(column)} IN ({marks})",
                   tuple(ids))
    return h.hexdigest()


class Inputs:
    """The inputs fingerprints of one recording: ``book`` read once, ``own`` per company.

    One recording values every company on one book, so the half they share is hashed
    once, before the first: about a second and a half for the 2026-12-23 book. Nothing
    the call log or the valuation snapshots write is in it, so the book it describes
    stands for the whole recording, unless another process writes to the book meanwhile
    (the Mac's watch), which this does not see."""

    def __init__(self, conn, data_dir=None):
        self.book = hashlib.sha256(
            (book_digest(conn) + files_digest(data_dir)).encode()).hexdigest()[:16]

    def of(self, conn, ticker: str | None = None,
           company_id: int | None = None) -> str | None:
        """``own.book`` for one company, by ticker or id; None for one the book lacks."""
        if company_id is None or ticker is None:
            row = conn.execute(
                "SELECT id, ticker FROM companies WHERE id = ? OR ticker = ?",
                (company_id, (ticker or "").upper())).fetchone()
            if row is None:
                return None
            company_id, ticker = row[0], row[1]
        return f"{own_digest(conn, company_id, ticker)[:16]}.{self.book}"


class Stamp:
    """Both fingerprints for the rows one recording writes to ``table``, as columns.

    Empty for a table without them (a book migration 136 has not reached), so a writer
    can add the result to its row unconditionally. A fingerprint that fails is null,
    never a stand-in, and the reason is in ``errors``."""

    def __init__(self, conn, table: str, data_dir=None):
        self.columns: list[str] = []
        self.code = None
        self.inputs = None
        self.errors: list[str] = []
        try:
            held = set(_columns(conn, table))
        except sqlite3.Error as exc:
            self.errors.append(f"fingerprints: {table} not read: {exc}")
            return
        self.columns = [c for c in COLUMNS if c in held]
        if not self.columns:
            return
        try:
            self.code = code()
        except Exception as exc:                              # noqa: BLE001
            self.errors.append(f"code fingerprint: {type(exc).__name__}: {exc}")
        try:
            self.inputs = Inputs(conn, data_dir)
        except Exception as exc:                              # noqa: BLE001
            self.errors.append(f"inputs fingerprint: {type(exc).__name__}: {exc}")

    def of(self, conn, ticker: str | None = None, company_id: int | None = None) -> dict:
        if not self.columns:
            return {}
        inputs = None
        if self.inputs is not None:
            try:
                inputs = self.inputs.of(conn, ticker=ticker, company_id=company_id)
            except Exception as exc:                          # noqa: BLE001
                self.errors.append(f"{ticker or company_id}: inputs fingerprint: "
                                   f"{type(exc).__name__}: {exc}")
        got = {"code_fingerprint": self.code, "inputs_fingerprint": inputs}
        return {c: got[c] for c in self.columns}


# --- keeping the lists honest ----------------------------------------------------------
@contextlib.contextmanager
def watching():
    """Every (table, column) read through a connection opened inside the block, from
    SQLite's authorizer: {table: {column, ...}}."""
    reads: dict = {}
    real = sqlite3.connect

    def authorizer(action, table, column, _schema, _trigger):
        if action == sqlite3.SQLITE_READ and table:
            reads.setdefault(table, set()).add(column or "")
        return sqlite3.SQLITE_OK

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        conn.set_authorizer(authorizer)
        return conn

    sqlite3.connect = connect
    try:
        yield reads
    finally:
        sqlite3.connect = real


def uncovered(value_reads: dict, call_reads: dict | None = None,
              tables_in_book=None) -> dict:
    """What the reads touched that the fingerprint does not cover: any table outside
    BOOK_TABLES, and any column of an OWN table the value (the sum of the parts) read
    outside its list and outside OWN_LEFT_OUT. ``call_reads`` are the rest of the call's
    (its lenses and rating), held to the tables only. ``tables_in_book`` limits the
    tables to real ones, since SQLite reports its own (sqlite_master) and table-valued
    functions as reads too."""
    read = set(value_reads) | set(call_reads or {})
    tables = sorted(t for t in read if t not in BOOK_TABLES and not t.startswith("sqlite_")
                    and (tables_in_book is None or t in tables_in_book))
    columns = {}
    for table, cols in value_reads.items():
        if table in OWN:
            extra = sorted(c for c in cols if c and c not in OWN[table][2]
                           and (table, c) not in OWN_LEFT_OUT)
            if extra:
                columns[table] = extra
    return {"tables": tables, "columns": columns}


def check(db_path=None, tickers=None) -> dict:
    """Value each company with every read watched, then make its call (lenses and rating)
    the same way, and say what the fingerprint missed. Run it in a fresh process: a read a
    cache answers is not seen, which is also why the value goes first."""
    import fair_value
    import forecast_view
    conn = db.get_connection(db_path)
    try:
        names = tickers or [r[0] for r in conn.execute(
            "SELECT ticker FROM companies ORDER BY ticker")]
        real_tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        conn.close()
    errors = []
    with watching() as value_reads:
        for ticker in names:
            try:
                forecast_view.company_verdict(db_path, ticker)
            except Exception as exc:                          # noqa: BLE001
                errors.append(f"{ticker}: {type(exc).__name__}: {exc}")
    with watching() as call_reads:
        for ticker in names:
            try:
                fair_value.company(db_path, ticker)
            except Exception as exc:                          # noqa: BLE001
                errors.append(f"{ticker} call: {type(exc).__name__}: {exc}")
    return {"companies": len(names), **uncovered(value_reads, call_reads, real_tables),
            "errors": errors}


if __name__ == "__main__":
    import json
    import sys

    args = sys.argv[1:]
    if args[:1] == ["check"]:
        print(json.dumps(check(tickers=[t.upper() for t in args[1:]] or None), indent=2))
    else:
        out = {"code": code()}
        if args:
            conn = db.get_connection()
            try:
                inputs = Inputs(conn)
                out["inputs"] = {t.upper(): inputs.of(conn, ticker=t.upper()) for t in args}
            finally:
                conn.close()
        print(json.dumps(out, indent=2))
