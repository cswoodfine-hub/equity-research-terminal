#!/usr/bin/python3
"""Bring this Mac's book up to the one the scheduled run published.

The scheduled refresh restores yesterday's published database, refreshes every source
and publishes the result as a release asset (data-latest, er_tool.db.gz). Nothing on
this Mac ever downloaded it, so the local book drifted from the published one by every
day the Mac did not refresh itself: on 2026-12-04 it had no pulse after the 2nd, none
of the Nuvalent or Kite studies, and a local run stuck as "running" since the 1st.

    sync_book.py            download and swap in the published book if it is newer
    sync_book.py --wait     first wait for today's run of --kind to finish (up to six
                            hours, for the launchd job that starts the run at 06:00)
    sync_book.py --kind pulse --wait    the same after the 10:00 pulse pass
    sync_book.py --if-newer the watch's half-hourly look: says nothing and records
                            nothing where no newer book is published, and waits for a
                            suite or a live update that holds the suite slot
    add --any-code to take a book whose run's code the live checkout lacks (held by
    default: the line says to fast-forward first)
    add --dry-run to check the token, the release and the guard, and change nothing
    add --no-rewarm to skip recomputing each company's value on the running API
    add --accept-published to take the published values over local hand edits the
    guard found, once the analyst has decided they should go (the log names them)

Where the book lives. A background job cannot write inside iCloud Drive, where the
repository sits, so the database is kept in ~/Library/Application Support/NovatalisLens/
book/ as dated files, with current.db a symlink to the one in use. backend/er_tool.db
is a symlink to current.db, made once by hand (``--adopt``). A sync writes a new dated
file and points current.db at it in one rename, so the API's next connection opens the
new book and a request already running finishes on the old one. SQLite follows the
links and keeps each file's write-ahead log beside the file itself. The two newest
dated files are kept and older ones deleted.

What it will not overwrite. An assumption edited by hand in the terminal is written to
the local book and reaches the published one only once it is in a seed file or the
history the workflow commits. Before a swap the local book's hand edits (any reason but
a seed load) are looked for in the downloaded one by asset, key and time; if any is
missing, those edits and every readout resolution on this Mac are first written onto the
downloaded book (``_carry``, through ``backend/local_edits.py carry``), still logged as
hand edits, so the Mac takes the day's refresh and pulse and keeps its own work until
the published book carries it. Only if that cannot run, or leaves an edit missing, is
the swap refused, with the log naming them, so nothing typed on this Mac is lost. A seed
load made here (a live update loads a pull request's seeds by hand) is carried too where
the new book reads the row differently and last wrote it before this Mac did
(``local_edits.seed_loads``); it is not guarded, since the seed files carry it.

Standard library only, the system Python, and the token trigger_refresh.py reads from
the login keychain (it needs read access to the repository's contents for the
release). Nothing prints the token.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import trigger_refresh as T  # noqa: E402

APP_DIR = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens"
BOOK_DIR = APP_DIR / "book"
CURRENT = BOOK_DIR / "current.db"
STATE = BOOK_DIR / "sync.json"
TAG, ASSET = "data-latest", "er_tool.db.gz"
KEEP = 2
WAIT_S, POLL_S = 6 * 3600, 600
# The live checkout's HEAD, which the watch writes outside iCloud Drive (backend/watch.py):
# the 06:00 and 10:00 jobs may not read inside it, so they cannot ask git themselves.
LIVE_HEAD = APP_DIR / "live_head.json"
SYNC_LOCK = BOOK_DIR / "sync.lock"
SUITE_LOCK = APP_DIR / "locks" / "suite.lock"
# Paths in backend/ and data/ a published book's run may have that this checkout lacks
# without the two meaning different things: the run commits the day's history after it.
CODE_PATHS = ("backend/", "data/")
NOT_CODE = ("data/history/",)
HELD = 8                        # the exit status of a book held for its code
HELD_STATE = BOOK_DIR / "sync_held.json"   # the book last held, and the head it was held on
SEEDED = ("initial_seed", "seed_correction", "seed_retraction")


def _backend() -> pathlib.Path:
    """The repository's backend. Beside this file when run from deploy/; the copy launchd
    runs from APP_DIR reads the path install_trigger.sh wrote there."""
    here = pathlib.Path(__file__).resolve().parent.parent / "backend"
    if here.is_dir():
        return here
    try:
        return pathlib.Path((APP_DIR / "repo_path").read_text().strip()) / "backend"
    except OSError:
        return here


BACKEND = _backend()
VENV_PYTHON = BACKEND / ".venv" / "bin" / "python"


class _NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    """GitHub answers an asset download with a redirect to signed storage, which refuses
    a request that also carries the token. The token is dropped on the redirect."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.remove_header("Authorization")
        return new


def _release(token: str) -> dict | None:
    status, body = T.request("GET", f"/repos/{T.REPO}/releases/tags/{TAG}", token)
    if status != 200 or not isinstance(body, dict):
        return None
    return next((a for a in body.get("assets") or [] if a.get("name") == ASSET), None)


def _download(asset: dict, token: str, dest: pathlib.Path) -> None:
    """Stream the asset and decompress it to ``dest``."""
    req = urllib.request.Request(
        asset["url"], headers={"Accept": "application/octet-stream",
                               "Authorization": f"Bearer {token}",
                               "User-Agent": "novatalis-lens-sync"})
    opener = urllib.request.build_opener(_NoAuthRedirect)
    gz = dest.with_suffix(".gz.part")
    with opener.open(req, timeout=120) as resp, gz.open("wb") as out:
        shutil.copyfileobj(resp, out, 1 << 20)
    with gzip.open(gz, "rb") as src, dest.open("wb") as out:
        shutil.copyfileobj(src, out, 1 << 20)
    gz.unlink()


def _checks(path: pathlib.Path) -> str | None:
    """Why the downloaded book cannot be used, or None."""
    try:
        conn = sqlite3.connect(str(pathlib.Path(path).resolve()))
        try:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                return "the file fails SQLite's quick_check"
            companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
            if companies < 50:
                return f"it holds {companies} companies"
            conn.execute("SELECT 1 FROM assumptions LIMIT 1")
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return f"it cannot be read ({exc})"
    return None


def _hand_edits(path) -> set:
    """(asset, key, changed_at) of every assumption edit not made by a seed load."""
    conn = sqlite3.connect(str(pathlib.Path(path).resolve()))
    try:
        marks = ",".join("?" * len(SEEDED))
        return {(r[0], r[1], r[2]) for r in conn.execute(
            f"SELECT COALESCE(asset_name, asset_id), key, changed_at FROM assumption_edits"
            f" WHERE COALESCE(reason, '') NOT IN ({marks})", SEEDED)}
    finally:
        conn.close()


def _values(path, pairs: set) -> dict:
    """{(asset, key): sorted current rows} for ``pairs``, read from the assumptions table:
    what a hand edit left behind, whatever log row recorded it."""
    conn = sqlite3.connect(str(pathlib.Path(path).resolve()))
    try:
        out = {}
        for asset, key in pairs:
            rows = conn.execute(
                """SELECT COALESCE(i.name, ''), a.region, a.scenario, COALESCE(a.year, ''),
                          a.value, COALESCE(a.text_value, '')
                     FROM assumptions a JOIN assets x ON x.id = a.asset_id
                     LEFT JOIN indications i ON i.id = a.indication_id
                    WHERE (x.brand_name = ? OR x.generic_name = ? OR CAST(x.id AS TEXT) = ?)
                      AND a.key = ?""", (asset, asset, str(asset), key)).fetchall()
            out[(asset, key)] = sorted((r[0], r[1], r[2], r[3],
                                        None if r[4] is None else round(r[4], 9), r[5])
                                       for r in rows)
        return out
    finally:
        conn.close()


def _unpublished(local, new) -> list:
    """The local hand edits whose result the new book does not hold: an edit logged here
    and not there, where the field it changed now reads differently in the two books.
    The scheduled run applies the same corrections from the seed files at its own time,
    so a log row it lacks is not, by itself, work that would be lost."""
    if local is None or not pathlib.Path(local).exists():
        return []
    logged = sorted(_hand_edits(local) - _hand_edits(new))
    pairs = {(a, k) for a, k, _t in logged}
    here, there = _values(local, pairs), _values(new, pairs)
    return [(a, k, t) for a, k, t in logged if here.get((a, k)) != there.get((a, k))]


def _ask_api(body: dict, log, timeout: int = 1800) -> dict | None:
    """The carry on the running API, or None where it did not answer or refused."""
    req = urllib.request.Request(f"{API}/book/carry", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "novatalis-lens-sync"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            got = json.loads(resp.read())
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log(f"the API did not carry the Mac's edits ({exc}); trying the backend's interpreter")
        return None
    return got if isinstance(got, dict) else None


def _carry_here(local, part, pairs: list, log, python=None) -> dict | None:
    python = python or VENV_PYTHON
    if not pathlib.Path(python).exists():
        log(f"no backend interpreter at {python}; the Mac's edits cannot be carried")
        return None
    try:
        done = subprocess.run(
            [str(python), str(BACKEND / "local_edits.py"), "carry", str(local), str(part),
             json.dumps(pairs), str(BOOK_DIR / "carry")],
            cwd=str(BACKEND), capture_output=True, text=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"carrying the Mac's edits failed ({exc}); the guard decides")
        return None
    if done.returncode != 0:
        tail = (done.stderr or "").strip().splitlines()[-1:] or ["no message"]
        log(f"carrying the Mac's edits failed ({tail[0]}); the guard decides")
        return None
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {}


def _carry(local, part, missing: list, log, python=None, ask=None) -> dict | None:
    """Write this Mac's unpublished hand edits and its readout resolutions, and what it
    has read (readout timing, its model reads), onto the downloaded book, so the swap
    keeps them instead of being refused for them or dropping them: on
    2026-12-08 two edits waiting on a pull request held the terminal on the 7th's book
    through a refresh and a pulse. The writing is ``local_edits.carry``, run under the
    backend's own interpreter, since this script has the standard library only. None
    where it could not run, and the guard then refuses as before.

    The running API is asked first (``ask``, POST /book/carry): the launchd job this runs
    under may not read inside iCloud Drive, where the backend and its interpreter sit, so
    on 2026-12-09 the interpreter route failed both syncs with "Operation not permitted"
    and the guard refused the day's books. The API runs under the app's login job, which
    may. The interpreter is the fallback, for a sync run by hand with the API down."""
    pairs = sorted({(a, k) for a, k, _t in missing})
    got = (ask or _ask_api)({"local": str(local), "new": str(part), "pairs": pairs}, log)
    if got is None:
        got = _carry_here(local, part, pairs, log, python)
    if got is None:
        return None
    edits, res = got.get("edits") or {}, got.get("resolutions") or {}
    line = (f"carried onto the published book: {edits.get('written', 0)} hand edit(s) written,"
            f" {edits.get('same', 0)} already there; {res.get('closed', 0)} readout(s) closed,"
            f" {res.get('reopened', 0)} reopened; "
            f"{(got.get('events') or {}).get('merged', 0)} news event(s) kept by first sight")
    # What the Mac read (readout_timing.carry, read_log.carry), where the API's code says.
    timing = got.get("timing")
    if isinstance(timing, dict):
        line += (f"; {timing.get('docs', 0)} document(s) already read for readout timing and"
                 f" {timing.get('statements', 0)} statement(s) kept,"
                 f" {timing.get('guided', 0)} readout(s) dated from the Mac's register")
    if "model_reads" in got:
        line += f"; {got.get('model_reads') or 0} model read(s) kept"
    # The regulators' feed items the watch read (news_fda.carry_feeds), where the API's code says.
    if "feeds" in got:
        line += f"; {got.get('feeds') or 0} item(s) from FDA's and EMA's feeds kept"
    # And the seed loads made here, a live update's, that the new book does not hold
    # (local_edits.seed_loads): said only where one was kept.
    if (got.get("seeds") or {}).get("written"):
        line += f"; {got['seeds']['written']} seed load(s) made here kept"
    log(line)
    return got


API = "http://127.0.0.1:8000"


def _get(url: str, timeout: int = 900) -> bytes:
    req = urllib.request.Request(url, headers={"x-cache-bypass": "1",
                                               "User-Agent": "novatalis-lens-sync"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _rewarm(book: pathlib.Path, log, fetch=None) -> int | None:
    """Recompute each company's fair value on the running API after a swap.

    The Universe tab assembles its rankings from each company's last stored fair value,
    stale or not, so as not to value the whole book on a click. After a swap that is the
    old book's: on 2026-12-08 the terminal read "last refresh 2026-12-08" over a board
    and ranking still closing on the 4th until every company had been opened. Asking each
    read past the cache stores the new book's answer. Nothing where the API is not up: it
    computes afresh on its first reads anyway. Returns how many were recomputed."""
    fetch = fetch or _get
    try:
        fetch(f"{API}/health", timeout=5)
    except (urllib.error.URLError, OSError, ValueError):
        log("the API did not answer, so no value was recomputed; each company recomputes "
            "on its first read, and the Universe shows the old book's values until then")
        return None
    conn = sqlite3.connect(str(pathlib.Path(book).resolve()))
    try:
        tickers = [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    finally:
        conn.close()
    done, failed = 0, []
    for ticker in tickers:
        try:
            fetch(f"{API}/companies/{urllib.parse.quote(ticker)}/fair-value")
            done += 1
        except (urllib.error.URLError, OSError, ValueError):
            failed.append(ticker)
    log(f"recomputed {done} of {len(tickers)} companies' values on the running API"
        + (f"; failed: {', '.join(failed[:8])}" if failed else ""))
    return done


def _point(target: pathlib.Path) -> None:
    """current.db -> target, in one rename."""
    tmp = BOOK_DIR / "current.db.next"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(target.name)
    os.replace(tmp, CURRENT)


def _prune() -> list:
    books = sorted(BOOK_DIR.glob("er_tool-*.db"))
    live = CURRENT.resolve() if CURRENT.exists() else None
    gone = []
    for old in books[:-KEEP]:
        if old.resolve() == live:
            continue
        for extra in (old, old.with_name(old.name + "-wal"), old.with_name(old.name + "-shm")):
            if extra.exists():
                extra.unlink()
        gone.append(old.name)
    return gone


def _state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _wait_for_run(kind: str, token: str, log, now) -> bool:
    """Wait until today's run of ``kind`` has published a book. True where the release
    holds one published since today's run began and newer than the book held here.

    The swap needs the book, not the whole workflow. Until 2026-12-27 this waited for
    the run to finish in success, and so for steps after the publish that say nothing
    about the book: the deployed app's saved reads (up to an hour), the history commit,
    a freshness check. That day run #280 published at 11:40:15Z, was killed in its last
    step at 12:00Z, and the Mac kept the 26 Dec book. On an ordinary morning the swap
    waited 43 minutes after the publish for the same reason."""
    deadline = time.monotonic() + WAIT_S
    today = f"{now():%Y-%m-%d}"
    held = _state().get("asset_updated_at")
    while True:
        status, body = T.request("GET", f"/repos/{T.REPO}/actions/workflows/{T.WORKFLOW}"
                                 f"/runs?per_page=30", token)
        runs = [r for r in ((body or {}).get("workflow_runs") or []) if status == 200
                and r.get("display_title") == T.TITLES[kind]
                and str(r.get("created_at") or "")[:10] == today]
        if runs:
            began = min(str(r.get("created_at") or "") for r in runs)
            stamp = str((_release(token) or {}).get("updated_at") or "")
            if stamp and stamp >= began and stamp != held:
                return True
            if all(r.get("status") == "completed" for r in runs):
                ends = ", ".join(sorted({str(r.get("conclusion")) for r in runs}))
                log(f"today's {T.TITLES[kind].lower()} ended ({ends}) without publishing a "
                    "newer book; not syncing")
                return False
        if time.monotonic() > deadline:
            log(f"today's {T.TITLES[kind].lower()} published no book within "
                f"{WAIT_S // 3600} hours; not syncing")
            return False
        time.sleep(POLL_S)


def _run_code(path) -> str | None:
    """The commit the newest whole-universe refresh in a book was valued with, as its
    health records it (``fingerprint.report``, 12 characters). None where it has none."""
    conn = sqlite3.connect(str(pathlib.Path(path).resolve()))
    try:
        for (detail,) in conn.execute(
                "SELECT detail FROM refresh_runs WHERE detail IS NOT NULL ORDER BY id DESC"
                " LIMIT 40"):
            try:
                got = json.loads(detail) or {}
            except ValueError:
                continue
            if got.get("scope") == "all":
                code = ((got.get("health") or {}).get("code") or {}).get("fingerprint")
                return str(code)[:40] if code else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return None


def _live_head(path: pathlib.Path | None = None) -> str | None:
    """The live checkout's HEAD as the watch last wrote it."""
    try:
        return str(json.loads((path or LIVE_HEAD).read_text()).get("head") or "") or None
    except (OSError, ValueError):
        return None


def _code_ahead(run: str, head: str, token: str) -> list | None:
    """The files in backend/ and data/ that the run's commit changed and the live HEAD
    lacks, from GitHub's comparison of the two. None where GitHub cannot say."""
    status, body = T.request("GET", f"/repos/{T.REPO}/compare/{head}...{run}", token)
    if status != 200 or not isinstance(body, dict):
        return None
    if body.get("status") in ("identical", "behind"):
        return []
    return sorted(f["filename"] for f in body.get("files") or []
                  if str(f.get("filename") or "").startswith(CODE_PATHS)
                  and not str(f.get("filename") or "").startswith(NOT_CODE))


def _held_for_code(part, token, head_path=None, compare=None) -> str | None:
    """Why the downloaded book must wait for a fast-forward, or None.

    A book carries the seeds and the derived rows of the code its run checked out. Where
    that code has changes in backend/ or data/ the live checkout lacks, swapping it in
    puts new seeds under old code: on 2026-12-26 that state was -$11.7bn against what the
    PR intended for ten GLP-1 companies, VKTX -7.2% (accuracy swarm SM-1). So the old
    book stays, and the line says to fast-forward first. The other way round (the live
    checkout ahead, after a live update) the swap goes ahead: the code reads the files it
    has, and the carry keeps the seeds loaded here by hand (local_edits.seed_loads)."""
    run = _run_code(part)
    if not run:
        return None                     # a book with no stamp: nothing to compare, as before
    head = _live_head(head_path)
    if not head:
        return None                     # no head on file yet: the watch writes it
    if head.startswith(run) or run.startswith(head[:len(run)]):
        return None
    ahead = (compare or _code_ahead)(run, head, token)
    if ahead is None:
        return (f"the published book was valued by {run} and the live checkout is at "
                f"{head[:12]}, and GitHub could not compare them")
    if not ahead:
        return None
    shown = ", ".join(ahead[:6]) + (f" and {len(ahead) - 6} more" if len(ahead) > 6 else "")
    return (f"the published book was valued by {run}, which changed {len(ahead)} file(s) in "
            f"backend/ and data/ that the live checkout ({head[:12]}) lacks: {shown}")


def _lock(path: pathlib.Path):
    """An exclusive lock on ``path`` (flock, which /usr/bin/lockf also takes), or None
    where another process holds it."""
    import fcntl
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a")
    except OSError:
        return None
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        return None


def adopt(repo_db: pathlib.Path, log) -> int:
    """Move the repository's database out of iCloud, once: copy it into the book folder,
    point current.db at the copy and backend/er_tool.db at current.db."""
    if repo_db.is_symlink():
        log(f"{repo_db} is already a link to {os.readlink(repo_db)}")
        return 0
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(repo_db)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    target = BOOK_DIR / f"er_tool-{dt.datetime.now():%Y%m%d-%H%M%S}-local.db"
    shutil.copy2(repo_db, target)
    if (why := _checks(target)):
        target.unlink()
        log(f"the copy failed its checks: {why}")
        return 5
    _point(target)
    tmp = repo_db.with_name("er_tool.db.link")
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(CURRENT)
    os.replace(tmp, repo_db)
    log(f"moved the book to {target}; {repo_db} now links to {CURRENT}")
    return 0


WATCH_LOCK = pathlib.Path.home() / "Library" / "Logs" / "NovatalisLens" / "watch.lock"
WATCH_WAIT_S = 600
LAST = BOOK_DIR / "sync_last.json"


def _watch_lock(log, path: pathlib.Path = WATCH_LOCK, wait_s: float = WATCH_WAIT_S):
    """Hold the watch's lock while the carry reads the Mac's book and the link moves,
    so no watch pass writes into the old book between the two (backend/watch.py takes
    the same lock). Waits for a pass in flight; None where it cannot be had, and the
    swap then goes ahead as before, saying so."""
    import fcntl
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("a")
    except OSError:
        return None
    deadline = time.monotonic() + wait_s
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            if time.monotonic() > deadline:
                handle.close()
                log(f"a watch pass held its lock for {wait_s // 60:.0f} minutes; swapping "
                    "without it")
                return None
            time.sleep(2)


def record(argv: list, out=print) -> int:
    """main(), with its outcome kept in sync_last.json for Book and data: when the sync
    last ran, what it was asked to do, and the line it ended on. A sync that does not
    swap was one line in a log nobody read; on 5 to 8 December it did not swap on 6 of
    6 scheduled attempts."""
    lines: list = []

    def keep(msg):
        lines.append(msg)
        out(msg)
    code = main(argv, out=keep)
    if code == QUIET:
        return 0                        # the watch's look found nothing newer: no record
    if "--dry-run" not in argv and "--adopt" not in argv:
        try:
            BOOK_DIR.mkdir(parents=True, exist_ok=True)
            LAST.write_text(json.dumps({
                "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "kind": argv[argv.index("--kind") + 1] if "--kind" in argv else "refresh",
                "code": code, "swapped": any(" now on the book published " in f" {x}"
                                             for x in lines),
                "held": code == HELD,
                "line": lines[-1] if lines else None}))
        except OSError:
            pass
    return code


def main(argv: list, *, now=None, out=print) -> int:
    now = now or (lambda: dt.datetime.now(dt.timezone.utc))
    log = lambda msg: out(f"{now():%Y-%m-%d %H:%M:%S} UTC sync: {msg}")
    if "--adopt" in argv:
        repo = pathlib.Path(argv[argv.index("--adopt") + 1]).expanduser()
        return adopt(repo, log)
    dry = "--dry-run" in argv
    kind = argv[argv.index("--kind") + 1] if "--kind" in argv else "refresh"
    if kind not in T.TITLES:
        log(f"unknown kind {kind}")
        return 64
    token = T.token_from_keychain()
    if not token:
        log(f"no token in the login keychain under {T.SERVICE}; nothing done")
        return 2
    if not CURRENT.exists():
        log(f"{CURRENT} does not exist: run --adopt once on the repository's database")
        return 6
    if "--wait" in argv and not dry and not _wait_for_run(kind, token, log, now):
        return 0
    asset = _release(token)
    if not asset:
        log(f"no {ASSET} on the {TAG} release, or it could not be read; nothing done")
        return 3
    held = _state().get("asset_updated_at")
    if held == asset.get("updated_at"):
        if "--if-newer" in argv:
            return QUIET                # the watch's half-hourly look: nothing to say
        log(f"already on the book published {held}; nothing to do")
        return 0
    # A book held for its code is looked at again once the release or the live checkout
    # has moved, not downloaded every half hour to be held again.
    if "--if-newer" in argv and _still_held(asset):
        return QUIET
    # One sync at a time: the 06:00 and 10:00 jobs and the watch's look can meet.
    mine = None if dry else _lock(SYNC_LOCK)
    if not dry and mine is None:
        log("another sync is running; nothing done")
        return 0
    # And never across a live update, which holds the suite slot while the app restarts
    # (AUDIT-2026-12-18/STREAMS.md). The watch's look tries again in half an hour.
    slot = None if dry or "--if-newer" not in argv else _lock(SUITE_LOCK)
    if not dry and "--if-newer" in argv and slot is None:
        log(f"a newer book is published ({asset.get('updated_at')}) and the suite slot is "
            "busy (a suite or a live update); trying again later")
        mine.close()
        return 0
    try:
        return _fetch_and_swap(argv, asset, held, token, dry, log, now)
    finally:
        for handle in (slot, mine):
            if handle is not None:
                handle.close()


QUIET = 9                               # nothing newer, said to nobody (--if-newer)


def _still_held(asset: dict, path: pathlib.Path | None = None) -> bool:
    """Whether this release was held for its code against the live head as it stands."""
    try:
        got = json.loads((path or HELD_STATE).read_text())
    except (OSError, ValueError):
        return False
    return (got.get("asset_updated_at") == asset.get("updated_at")
            and got.get("head") == _live_head())


def _fetch_and_swap(argv, asset, held, token, dry, log, now) -> int:
    if dry:
        log(f"dry run: would download the book published {asset.get('updated_at')} "
            f"({asset.get('size', 0) / 1e6:,.0f} MB) over the one from {held or 'before syncing'}")
        return 0
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    stamp = str(asset.get("updated_at") or "").replace(":", "").replace("-", "")[:15]
    target = BOOK_DIR / f"er_tool-{stamp}.db"
    part = target.with_suffix(".db.part")
    try:
        _download(asset, token, part)
    except (urllib.error.URLError, OSError) as exc:
        log(f"the download failed ({exc}); the book is unchanged")
        part.unlink(missing_ok=True)
        return 4
    if (why := _checks(part)):
        part.unlink()
        log(f"the published book was not used: {why}")
        return 5
    if "--any-code" not in argv and (why := _held_for_code(part, token)):
        part.unlink()
        try:
            HELD_STATE.write_text(json.dumps({"asset_updated_at": asset.get("updated_at"),
                                              "head": _live_head(), "why": why}))
        except OSError:
            pass
        log(f"held on the book published {held or 'before syncing'}: {why}. Fast-forward the "
            "live checkout first, then sync again (--any-code takes the book as it is)")
        return HELD
    HELD_STATE.unlink(missing_ok=True)
    quiet = _watch_lock(log)
    try:
        return _swap(argv, asset, part, target, log, now)
    finally:
        if quiet is not None:
            quiet.close()


def _swap(argv, asset, part, target, log, now) -> int:
    missing = _unpublished(CURRENT.resolve(), part)
    if "--accept-published" not in argv:
        carried = _carry(CURRENT.resolve(), part, missing, log)
        if carried is not None:
            missing = _unpublished(CURRENT.resolve(), part)
    if missing and "--accept-published" in argv:
        shown = "; ".join(f"{a} {k} at {t}" for a, k, t in missing)
        log(f"--accept-published: the published values replace {len(missing)} local hand "
            f"edit(s): {shown}")
        missing = []
    if missing:
        part.unlink()
        shown = "; ".join(f"{a} {k} at {t}" for a, k, t in missing[:8])
        log(f"not swapped: {len(missing)} hand edit(s) on this Mac are not in the published "
            f"book ({shown}{'; ...' if len(missing) > 8 else ''}). Run make export-edits, commit "
            "and push data/local_edits.csv and data/local_resolutions.csv; the next refresh "
            "applies them and the sync after it goes through")
        return 7
    os.replace(part, target)
    _point(target)
    STATE.write_text(json.dumps({"asset_updated_at": asset.get("updated_at"),
                                 "file": target.name, "synced_at": f"{now():%Y-%m-%dT%H:%M:%SZ}"}))
    gone = _prune()
    log(f"now on the book published {asset.get('updated_at')} ({target.name})"
        + (f"; removed {', '.join(gone)}" if gone else ""))
    if "--no-rewarm" not in argv:
        _rewarm(target, log)
    return 0


if __name__ == "__main__":
    sys.exit(record(sys.argv[1:]))
