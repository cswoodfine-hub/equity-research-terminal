"""Serve a read from the last time it was computed, until what it was computed from changes.

The app's heaviest reads recompute the whole book. ``/companies/{t}/fair-value`` values
every modelled company to read its peers' multiples and took 47 seconds cold on the
2026-09-25 book; ``/productivity/scorecard``, ``/breakpoints``, ``/screen`` and the verdict
take two to five more. The Streamlit page renders every tab on every rerun and holds a
response for thirty seconds, so any click after half a minute paid all of it again.

A read here depends on three things only: the database, the curated files under ``data/``
and the date. So a response is kept against a stamp of exactly those, and served again for
as long as the stamp is unchanged, which makes a hit exact rather than merely recent. The
stamp is the database file and its write-ahead log's modification times, the newest
modification time under ``data/`` (less ``STAMP_LEFT_OUT``, files no read is made from),
and today's date.

When the stamp moves, company and theme reads recompute before serving so related
figures cannot silently mix old cached values with current ones. Broad universe reads
retain background revalidation to avoid rebuilding the entire coverage set on a click. A write through the API clears everything instead: an
analyst who saves an assumption reads the new forecast on the very next call, never the
one from before the edit. A read that writes (a note generated on request) is never
cached, and nor are the health and freshness checks, which exist to be live.

The responses are kept on disk as well (``backend/cache/responses-*.db``, one file per
book), so a restarted API serves the page at once rather than recomputing the book for
minutes. A response read back from disk is served as stale and recomputed: the code
that computed it may have changed since, which no stamp can see. The one exception is a
file ``warm_cache.py`` wrote, which records the database, commit and day it was computed
from; where all three match, its responses are current (``saved_for_here``). Off with the rest, or alone
with ``ER_TOOL_RESPONSE_CACHE_DISK=0``.

Off when ``ER_TOOL_RESPONSE_CACHE=0``, which the test suite sets, since tests rewrite
modules and databases between calls in ways no stamp can see. Not ``ER_TOOL_CACHE``:
that names the directory the SEC revenue fetcher downloads into.
"""

from __future__ import annotations

import asyncio
import weakref
import hashlib
import os
import queue
import sqlite3
import threading
import time
import datetime as dt
import urllib.request
import zlib
from collections import OrderedDict

from starlette.responses import Response

import db

DATA_DIR = db.BACKEND_DIR.parent / "data"
BYPASS = "x-cache-bypass"
# A route sets this on a body it knows to be incomplete (built before the reads it embeds
# were warm), so the body is served once and never stored as a hit.
SKIP = "x-cache-skip"
# Reads that must be live, or that write. Matched as prefixes or substrings of the path.
NEVER_PATHS = ("/health", "/runs/latest", "/as-of", "/book/revision", "/news/value",
               # Assembled from other cached reads as they warm; caching it would
               # freeze the tiles at whatever was computed first.
               "/book/data",
               # The user's own account: always live, never on disk.
               "/portfolio/",
               # The thesis log is marked against today's prices and read straight after
               # a write to it.
               "/theses",
               # Whether the Ask box has a model to answer on depends on the environment,
               # not the book.
               "/ask",
               # The watch's status is the timer's own state, in this process.
               "/watch",
               # The Trading tab's saved boards are read straight after a write to them.
               "/desk/",
               # The Strategy lab's drafts and tries are files beside the book that no
               # stamp covers, and a test is a measurement, not a read to hold.
               "/lab/",
               # The Footprint registers sit outside data/, so no stamp covers them, and
               # a read of them takes milliseconds.
               "/sites/")
# The positioning read is short interest and an options chain, which move with the market
# and not with the book, so no stamp of the book can say when it is out of date.
# The live price read is Yahoo's bars as they stand this minute. It keeps its own hold
# of about a minute (prices_live.py), and stored here it would be served for as long as
# the book did not change, which is the opposite of what it is for.
# The footprint read is left out for the same reason as /sites/ above.
NEVER_SUFFIXES = ("/note", "/intraday", "/tearsheet", "/positioning", "/prices/live",
                  "/footprint", "/catalysts/tab")
# Writes that change nothing a cached read is computed from. A thesis is appended to a
# ledger beside the book (thesis_log.py); clearing every valuation for it would cost
# minutes of recomputation to protect reads it cannot have changed.
QUIET_WRITES = ("/theses",
                # A question put to the Ask box reads the book and changes nothing in it.
                "/ask",
                # A watch pass run by hand. Most find nothing and write nothing, and one
                # that does write moves the database's own stamp, which is what every
                # cached read is held against. Clearing here as well would empty the
                # cache for a look that found the book as it was.
                "/watch",
                # A saved board is the reader's arrangement of panels, in a file beside
                # the book (desk_layout.py). It changes no figure any read is made from.
                "/desk/",
                # A test in the Strategy lab appends a try to ledger/ and a draft is saved
                # to backend/cache; neither changes a figure. A registration writes
                # data/signals.csv, which moves the data stamp of itself.
                "/lab/test", "/lab/drafts")
MAX_ENTRIES = 3000
# A stale entry is recomputed at most this often, so a writer that commits every few
# seconds cannot keep the book recomputing in a loop.
REVALIDATE_FLOOR_S = 60.0
# The data directory holds several hundred files; its newest mtime is re-read at most this
# often rather than on every request.
DATA_STAMP_TTL_S = 2.0
# Files at the top of data/ that no cached read is computed from, so a write to one moves
# no stamp. The random audit register is read only by /book/data, which is never cached,
# and marking an audit done would otherwise revalue all 76 companies (random_audit.py).
STAMP_LEFT_OUT = ("random_audits.csv",)

# Where the responses are kept between processes. Outside data/, whose newest file is part
# of the stamp, and ignored by git.
DISK_DIR = db.BACKEND_DIR / "cache"

_lock = threading.Lock()
_entries: "OrderedDict[str, dict]" = OrderedDict()
_inflight: set[str] = set()
_data_stamp: list = [0.0, None]
_disk_queue: "queue.Queue" = queue.Queue()
_disk_state = {"loaded": False, "writer": False}


def enabled() -> bool:
    return os.getenv("ER_TOOL_RESPONSE_CACHE", "1") != "0"


def disk_enabled() -> bool:
    return enabled() and os.getenv("ER_TOOL_RESPONSE_CACHE_DISK", "1") != "0"


def requires_current(path: str) -> bool:
    """Never silently serve an old valuation or company fact beside a newer one."""
    return path.startswith("/companies/") or path.startswith("/themes")


def cacheable(path: str, query: str) -> bool:
    if any(path.startswith(p) for p in NEVER_PATHS):
        return False
    if any(path.endswith(s) for s in NEVER_SUFFIXES):
        return False
    return "refresh=" not in query


def _mtime(path) -> int:
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


def _newest_data_file() -> int:
    now = time.monotonic()
    if _data_stamp[1] is not None and now - _data_stamp[0] < DATA_STAMP_TTL_S:
        return _data_stamp[1]
    newest = 0
    for root, _dirs, files in os.walk(DATA_DIR):
        top = root == os.fspath(DATA_DIR)          # os.walk yields its own top unchanged
        for name in files:
            if top and name in STAMP_LEFT_OUT:
                continue
            newest = max(newest, _mtime(os.path.join(root, name)))
    _data_stamp[0], _data_stamp[1] = now, newest
    return newest


def _wal_mtime(path) -> int:
    """The write-ahead log's modification time, or 0 while it holds nothing. SQLite
    creates the log empty the first time a process opens the database, which is not a
    write: counting it moved the stamp under every entry loaded before that moment."""
    try:
        info = os.stat(path)
    except OSError:
        return 0
    return info.st_mtime_ns if info.st_size else 0


def stamp() -> tuple:
    """What every cached read was computed from, as cheaply comparable values. The book
    is read through its links (db.version), so the log is the one SQLite writes and a
    swap of the book under the link is a new stamp."""
    database, main, wal = db.version(db.DB_PATH)
    return (database, main, wal, _newest_data_file(), dt.date.today().isoformat())


# --- saved for another machine ---------------------------------------------------------
# A file of responses written by ``warm_cache.py`` says what it was computed from: the
# database's bytes, the code's commit and the day. A process whose own database, code and
# day are those same three is serving the exact reads the file holds, so the file's
# entries are current there, company reads included. Anything else, including a file
# from an earlier process on this machine, which carries no such record, is loaded as
# stale, as it always was.
SAVED_FOR = "saved_for"


def book_sha(path) -> str | None:
    """The database's bytes, hashed. About a second for the published book."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def code_commit() -> str | None:
    """The commit the running code was checked out at, or None where it cannot be told.

    Asked of git, never read from GITHUB_SHA: that is the commit a workflow run was
    triggered on, and the refresh checks out the branch as it stands when the job starts,
    which can be later. ER_CODE_COMMIT overrides both, for a host with no git."""
    stated = os.getenv("ER_CODE_COMMIT")
    if stated:
        return stated.strip()
    import subprocess
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(DATA_DIR.parent),
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def saved_for_here(conn) -> bool:
    """Whether a file of responses was computed from this database, code and day."""
    try:
        row = conn.execute(f"SELECT book_sha, code_commit, day FROM {SAVED_FOR}").fetchone()
    except sqlite3.Error:
        return False
    if not row or not all(row):
        return False
    book, commit, day = row
    return (day == dt.date.today().isoformat() and commit == code_commit()
            and book == book_sha(str(db.DB_PATH)))


def clear() -> None:
    with _lock:
        _entries.clear()
    _disk_send(("clear",))


def _store(key: str, entry: dict) -> None:
    with _lock:
        _entries[key] = entry
        _entries.move_to_end(key)
        while len(_entries) > MAX_ENTRIES:
            _entries.popitem(last=False)
    _disk_send(("put", key, entry["body"], entry["media_type"]))


# --- the copy on disk -----------------------------------------------------------------
def _disk_path():
    tag = hashlib.sha1(str(db.DB_PATH).encode("utf-8")).hexdigest()[:12]
    return DISK_DIR / f"responses-{tag}.db"


def _disk_connect() -> sqlite3.Connection:
    path = _disk_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.execute("CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, body BLOB NOT"
                 " NULL, media_type TEXT, stored REAL NOT NULL)")
    return conn


def load_from_disk() -> None:
    """Once per process, before the first read is served: the responses the last process
    stored, each with no stamp, so it is served at once as stale and recomputed."""
    with _lock:
        if _disk_state["loaded"]:
            return
        _disk_state["loaded"] = True
    if not disk_enabled():
        return
    try:
        conn = _disk_connect()
        try:
            rows = conn.execute("SELECT key, body, media_type FROM responses ORDER BY stored"
                                " DESC LIMIT ?", (MAX_ENTRIES,)).fetchall()
            here = saved_for_here(conn)
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return
    # Current only when the file was computed from this very database, code and day.
    loaded_stamp = stamp() if here else None
    with _lock:
        for key, body, media_type in reversed(rows):
            if key in _entries:
                continue
            try:
                raw = zlib.decompress(body)
            except zlib.error:
                continue
            _entries[key] = {"stamp": loaded_stamp, "body": raw, "checked": 0.0,
                             "media_type": media_type or "application/json"}


def _disk_send(op: tuple) -> None:
    """Hand a write to the one writer thread, so a request never waits on the disk."""
    if not disk_enabled():
        return
    with _lock:
        if not _disk_state["writer"]:
            _disk_state["writer"] = True
            threading.Thread(target=_disk_writer, name="response-cache disk",
                             daemon=True).start()
    _disk_queue.put(op)


def _disk_writer() -> None:
    while True:
        batch = [_disk_queue.get()]
        while True:
            try:
                batch.append(_disk_queue.get_nowait())
            except queue.Empty:
                break
        try:
            conn = _disk_connect()
            try:
                with conn:
                    for op in batch:
                        if op[0] == "clear":
                            conn.execute("DELETE FROM responses")
                        else:
                            conn.execute("INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?)",
                                         (op[1], zlib.compress(op[2], 1), op[3], time.time()))
                    conn.execute("DELETE FROM responses WHERE key NOT IN (SELECT key FROM"
                                 " responses ORDER BY stored DESC LIMIT ?)", (MAX_ENTRIES,))
            finally:
                conn.close()
        except Exception:          # a failed write loses only the copy, never a response
            pass
        finally:
            for _ in batch:
                _disk_queue.task_done()


def flush() -> None:
    """Wait until every write handed to the disk has landed (tests, shutdown)."""
    if _disk_state["writer"]:
        _disk_queue.join()


def current_company_body(target: str) -> bytes | None:
    """Embedded UI only. Reuse immutable current JSON without a loopback request.

    Misses, writes, live endpoints and stale entries stay on the HTTP path.
    """
    path, _, query = target.partition("?")
    if not enabled() or not path.startswith("/companies/") or not cacheable(path, query):
        return None
    current = stamp()
    with _lock:
        entry = _entries.get(f"{path}?{query}")
        if entry is not None and entry["stamp"] == current:
            return entry["body"]
    return None


def cached_json(path: str, query: str = ""):
    """The last response stored for a read, parsed, or None. Stale entries count: this is
    for a view that assembles many companies' reads at once (the indication landscape)
    and would otherwise recompute every one of them cold, which is what the page itself
    would be served anyway."""
    import json
    load_from_disk()
    with _lock:
        entry = _entries.get(f"{path}?{query}")
    if entry is None:
        return None
    try:
        return json.loads(entry["body"])
    except (TypeError, ValueError):
        return None


def _serve(entry: dict, state: str) -> Response:
    return Response(content=entry["body"], status_code=200, media_type=entry["media_type"],
                    headers={"x-cache": state})


def _fetch(url: str) -> None:
    """Recompute one read by asking the API for it with the cache bypassed."""
    request = urllib.request.Request(url, headers={BYPASS: "1"})
    with urllib.request.urlopen(request, timeout=600) as resp:
        resp.read()


# Stale reads are recomputed one at a time, oldest request first. A thread each starved the
# API after a restart: one change of company served 56 stale reads, set 56 recomputes
# running at once, and the next stale read, which needs no computing at all, took 34
# seconds to come back (2026-10-07).
_revalidate_queue: "queue.Queue" = queue.Queue()
_revalidator = {"started": False}


def _revalidate(url: str, key: str) -> None:
    with _lock:
        entry = _entries.get(key)
        if key in _inflight or (entry and time.monotonic() - entry["checked"]
                                < REVALIDATE_FLOOR_S):
            return
        _inflight.add(key)
        if entry:
            entry["checked"] = time.monotonic()
        if not _revalidator["started"]:
            _revalidator["started"] = True
            threading.Thread(target=_revalidate_worker, name="response-cache revalidate",
                             daemon=True).start()
    _revalidate_queue.put((url, key))


def _revalidate_worker() -> None:
    while True:
        url, key = _revalidate_queue.get()
        try:
            _fetch(url)
        except Exception:          # a failed recompute leaves the last good response
            pass
        finally:
            with _lock:
                _inflight.discard(key)
            _revalidate_queue.task_done()


# Concurrent misses for a company must not independently rebuild the same model.
# Weak values disappear once the last waiter leaves. Each event loop owns its locks.
_pending = weakref.WeakValueDictionary()


async def handle(request, call_next):
    """The middleware body: serve, store, or clear, then hand on."""
    if not enabled():
        return await call_next(request)
    if request.method != "GET":
        response = await call_next(request)
        if not any(request.url.path.startswith(p) for p in QUIET_WRITES):
            clear()
        return response
    path, query = request.url.path, request.url.query
    if not cacheable(path, query):
        return await call_next(request)
    load_from_disk()
    key = f"{path}?{query}"
    bypass = request.headers.get(BYPASS) == "1"
    if requires_current(path):
        lock_key = (asyncio.get_running_loop(), key)
        lock = _pending.setdefault(lock_key, asyncio.Lock())
        async with lock:
            return await _read(request, call_next, key, path, bypass)
    return await _read(request, call_next, key, path, bypass)


async def _read(request, call_next, key, path, bypass):
    current = stamp()
    if not bypass:
        with _lock:
            entry = _entries.get(key)
        if entry is not None:
            if entry["stamp"] == current:
                return _serve(entry, "hit")
            if not requires_current(path):
                _revalidate(str(request.url), key)
                return _serve(entry, "stale")
    response = await call_next(request)
    # Checked before the body is read: an incomplete body is handed on untouched.
    if response.headers.get(SKIP) == "1":
        return response
    if response.status_code != 200 or not (response.media_type or response.headers.get(
            "content-type", "")).startswith("application/json"):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    # The stamp read before computing, so a write that lands mid-computation leaves this
    # entry stale rather than passing it off as current.
    _store(key, {"stamp": current, "body": body, "checked": time.monotonic(),
                 "media_type": response.headers.get("content-type", "application/json")})
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    headers["x-cache"] = "miss"
    return Response(content=body, status_code=200, headers=headers)


# --- warming ------------------------------------------------------------------------
# The reads a company page makes that cost more than a moment, in the form the page asks
# for them, so a warmed entry is the one the page hits.
GLOBAL_READS = ("/screen", "/productivity/scorecard", "/pipeline", "/price-grid?days=90",
                "/indications", "/areas",
                # The Strategy page's first paint and its lab (backend/strategy.py).
                "/strategy?horizon=day", "/strategy?horizon=swing",
                "/strategy?horizon=growth", "/strategy/lab")
# The last one embeds the company's verdict through ``cached_json`` (comps_context), so it
# stays last: each company's verdict is warm before its context is built.
COMPANY_READS = ("/companies/{t}/forecast-verdict", "/companies/{t}/fair-value",
                 "/companies/{t}/fair-value?rating_only=true", "/companies/{t}/forecast-board",
                 "/companies/{t}/breakpoints", "/companies/{t}/forecast",
                 # Before the context, which reads the stakes from here rather than
                 # pricing every big pharma gate again.
                 "/companies/{t}/catalysts/stakes",
                 # What a change of company asks for on first paint; each was a fifth of
                 # a second to most of one cold (2026-10-07).
                 "/companies/{t}/catalysts/view", "/companies/{t}/street",
                 "/companies/{t}/prices", "/changes?ticker={t}",
                 # Key insights reads the cost to each next gate; about 2 s cold.
                 "/companies/{t}/development",
                 "/companies/{t}/comps-context")
# Global reads that embed the company reads above through ``cached_json``, so they are
# warmed after every one of them. Warmed first, they would be built from missing entries.
LATE_GLOBAL_READS = ("/comps/valuation",
                     # The Trading tab's first paint: the funnel reads every company's
                     # value, and the closes sit beside the comps figures.
                     "/trading/opportunities", "/trading/universe", "/trading/record")


# The Universe tab's read, for every company in its cohort. It embeds each company's value
# and the comps valuation through ``cached_json``, so it is warmed after both. The cohort is
# the companies the read itself names, taken from the first company's.
UNIVERSE_READ = "/universe/command?ticker={t}&part=all"


def _universe_reads(base: str, first: str) -> list:
    import json
    request = urllib.request.Request(base + UNIVERSE_READ.format(t=first),
                                     headers={BYPASS: "1"})
    with urllib.request.urlopen(request, timeout=600) as resp:
        cohort = sorted((json.loads(resp.read()).get("companies") or {}).keys())
    return [base + UNIVERSE_READ.format(t=t) for t in cohort if t != first]


def _area_reads() -> list:
    """Every disease area's page, which reads each company's verdict and stakes through
    ``cached_json`` and so is warmed after them, like the late global reads."""
    import disease_areas
    return [f"/areas/{disease_areas.slug(a)}" for a in disease_areas.area_names()]
WARM_EVERY_S = 30.0
_warm_started = threading.Event()


def _tickers() -> list[str]:
    conn = db.get_connection()
    try:
        # Modelled companies first: they are the ones whose reads are slow.
        return [r[0] for r in conn.execute(
            """SELECT c.ticker FROM companies c
                ORDER BY NOT EXISTS (SELECT 1 FROM assets a JOIN assumptions s
                                       ON s.asset_id = a.id
                                      WHERE a.owner_company_id = c.id), c.ticker""")]
    finally:
        conn.close()


_warm_mark = {"since": None}


def _first(tickers: list) -> list:
    """The tickers touched since the last warm began, and their reach, in the book."""
    since = _warm_mark.get("since")
    if not since:
        return []
    import affected
    try:
        conn = db.get_connection()
    except Exception:                                            # noqa: BLE001
        return []
    try:
        got = affected.reach(conn, affected.touched(conn, since.replace("T", " ").rstrip("Z"))
                             | affected.touched(conn, since))
    finally:
        conn.close()
    known = set(tickers)
    return [t for t in got if t in known]


def warm_once(base: str) -> dict:
    """One pass over the slow reads, in the order their embeddings need. Returns
    {"reads", "failed"}. Used by the loop below and by ``warm_cache.py``, which saves the
    result for a container that starts cold."""
    done = {"reads": 0, "failed": 0}

    def fetch(url):
        try:
            _fetch(url)
            done["reads"] += 1
        except Exception:
            done["failed"] += 1
        time.sleep(0.05)          # let a reader's request in between

    tickers = _tickers()
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    first = _first(tickers)
    _warm_mark["since"] = started
    # The companies the last change touched, and those it moves through the model,
    # before anything else (affected.py), so a landed readout reaches the board first.
    urls = [base + p.format(t=t) for t in first for p in COMPANY_READS]
    urls += [base + p for p in GLOBAL_READS]
    for ticker in [t for t in tickers if t not in first]:
        urls += [base + p.format(t=ticker) for p in COMPANY_READS]
    urls += [base + p for p in LATE_GLOBAL_READS]
    urls += [base + p for p in _area_reads()]
    for url in urls:
        fetch(url)
    try:
        for url in _universe_reads(base, tickers[0]) if tickers else []:
            fetch(url)
    except Exception:
        done["failed"] += 1
    return done


def warm_forever(base: str) -> None:
    """Compute the slow reads ahead of the page, and again whenever the stamp moves."""
    warmed = None
    while True:
        current = stamp()
        if current != warmed:
            try:
                warm_once(base)
                warmed = current
            except Exception:
                pass
        time.sleep(WARM_EVERY_S)


def start_warming(base: str) -> None:
    """Once per process, from the first request, which is the first moment the API knows
    its own address."""
    if os.getenv("RAILWAY_SERVICE_ID") and os.getenv("ER_TOOL_WARM_ALL") != "1":
        # On small hosted instances reserve the CPU for the selected company.
        return
    if not enabled() or _warm_started.is_set():
        return
    _warm_started.set()
    threading.Thread(target=warm_forever, args=(base.rstrip("/"),),
                     name="response-cache warm", daemon=True).start()


# On Railway, use the same loopback requests and per-key locks as the UI.
# No bypass header: a foreground reader can join a calculation already in flight.
REPORT_PATHS = ("forecast-verdict", "fair-value?rating_only=true", "forecast",
                "forecast-board", "breakpoints", "prices", "exclusivities",
                "programmes", "development", "comps-context", "acquisitions", "news")
_focus = None


def prefer_report(ticker):
    global _focus
    _focus = ticker


def report_ready(ticker, paths=REPORT_PATHS):
    version = stamp()
    with _lock:
        for suffix in paths:
            path, _, query = suffix.partition("?")
            key = f"/companies/{ticker}/{path}?{query}"
            if _entries.get(key, {}).get("stamp") != version:
                return False
    return True


def warm_reports(base, ready):
    """Prime the default page before traffic, then one company at a time.
    Repeat on book changes, including day rollover. No browser session required.
    """
    import urllib.parse
    def prime(paths):
        for path in paths:
            if stamp() != version:
                return
            try:
                _fetch(base + path)
            except Exception as exc:
                print(f"Could not prepare {path}: {type(exc).__name__}", flush=True)

    warmed = None
    while True:
        try:
            version = stamp()
            if version != warmed:
                pending = _tickers()
                for name in ("AZN", "LLY"):
                    if name in pending:
                        pending.remove(name)
                        pending.insert(0, name)
                companies = pending.copy()
                while pending and stamp() == version:
                    focus = _focus
                    ticker = focus if focus in pending else pending[0]
                    pending.remove(ticker)
                    start = time.monotonic()
                    failed = []
                    for suffix in REPORT_PATHS:
                        if stamp() != version:
                            break
                        if report_ready(ticker, (suffix,)):
                            continue
                        try:
                            url = base + "/companies/" + urllib.parse.quote(ticker, safe="") + "/" + suffix
                            with urllib.request.urlopen(url, timeout=180) as response:
                                response.read()
                        except Exception as exc:
                            failed.append((suffix, type(exc).__name__))
                        time.sleep(0.05)
                    if stamp() != version:
                        break
                    print(f"Reports {ticker}: ready={report_ready(ticker)} "
                          f"in {time.monotonic()-start:.1f}s failures={failed}", flush=True)
                    if ticker == "LLY":
                        # The first page needs the picker, the cohort and the
                        # Universe overview. Incomplete reads still honour SKIP.
                        prime(("/companies", "/changes?ticker=LLY", "/comps/valuation",
                               UNIVERSE_READ.format(t="LLY")))
                        if stamp() == version:
                            print("Default overview requests finished", flush=True)
                    ready.set()
                if stamp() == version:
                    # Full peer lenses are used by Comps, not the two report
                    # panels. Defer their cross-company work to the end.
                    prime(f"/companies/{urllib.parse.quote(t, safe='')}/fair-value"
                          for t in companies)
                    prime(("/comps/valuation", UNIVERSE_READ.format(t="LLY")))
                    warmed = version
                ready.set()
        except Exception as exc:
            print(f"Report precompute: {type(exc).__name__}", flush=True)
            ready.set()
        time.sleep(WARM_EVERY_S)
