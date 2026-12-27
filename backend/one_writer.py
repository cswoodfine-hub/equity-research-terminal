"""One writer, so the two books agree (step 7 of docs/plans/2026-12-08-news-to-valuation.md).

The model need not give the same answer to the same event twice, so two books sizing it
could disagree. The Mac reads the news first and decides; its decisions travel to the
published book keyed by their content, and the scheduled run applies them rather than
deciding again. The run decides an event itself only as a backstop: when the event is more
than ``BACKSTOP_HOURS`` old and the Mac has not decided it (a day the Mac is off).

What travels, in one folder (``ER_MAC_EDITS_DIR`` on the runner, read from the
``mac-edits`` branch; this repository's data/ otherwise):
- ``local_edits.csv``, ``local_resolutions.csv``, ``local_events.ndjson``: as before
  (local_edits.py): the Mac's edits, resolutions and first sightings;
- ``local_changes.ndjson``: every automatic decision (input_changes), the nils included,
  so the run knows an event was decided and does not ask again;
- ``local_registers.ndjson``: each row the company reader wrote to a register, so the run
  can add it to its copy of the register file;
- ``local_reviews.ndjson``: each verdict a person gave on the review list (review.py), so
  the published book does not ask again for what was answered here;
- ``local_press.ndjson``, ``orange_book.zip``, ``fda_feeds.json`` and ``local_meta.json``:
  the releases the Mac read, FDA's Orange Book file, FDA's three press feeds as the Mac
  last read them (fetchers/news_fda.py), and the day of the export;
- ``assumptions/``, a folder of seed files, and ``withdrawn_models.json``: the acquired
  models written here and the ones withdrawn (acquired_models.py).

``push`` writes that folder to the ``mac-edits`` branch as one commit made without
touching the working tree, each subfolder a tree of its own, and pushes it. It runs from
the watch at most hourly, and only where the analyst has switched travel on
(``travel_on`` beside the watch log); it is off until then, because it is a standing
automatic push to GitHub. From 2026-12-21 every push failed on ``assumptions/``, which
was hashed as if it were a file, and the log line never carried git's reason: 53 lines
read "not pushed" and the branch stayed at 2026-12-18 13:13 UTC until it was found on
2026-12-24. A failed push now logs git's own words (``failure``).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import tempfile

import db
import events

BACKSTOP_HOURS = 12
BRANCH = "mac-edits"
PUSH_EVERY_S = 3600
CHANGE_FIELDS = ("change_key", "event_id", "rule_id", "rule_version", "ticker",
                 "asset_name", "catalyst_id", "key", "old_value", "new_value",
                 "effect_per_share", "status", "reason", "reverses", "created_at",
                 "decided_at", "decided_by")


def on_runner() -> bool:
    return os.getenv("GITHUB_ACTIONS") == "true"


def mac_dir() -> pathlib.Path | None:
    got = os.getenv("ER_MAC_EDITS_DIR")
    return pathlib.Path(got) if got else None


def may_decide(when: str | None, now: dt.datetime | None = None) -> bool:
    """Whether this book may decide an event first seen or published at ``when``.

    The Mac always. The scheduled run only where ER_TOOL_SIZE_ON_RUNNER is set, or as the
    backstop: the event is more than BACKSTOP_HOURS old (the Mac's decisions, applied
    before this is asked, have already marked what it decided)."""
    if not on_runner() or os.getenv("ER_TOOL_SIZE_ON_RUNNER") == "1":
        return True
    if not when:
        return False
    now = now or dt.datetime.now(dt.timezone.utc)
    text = str(when).strip().replace("Z", "+00:00")
    try:
        seen = dt.datetime.fromisoformat(text if "T" in text or " " in text
                                         else f"{text}T00:00:00+00:00")
    except ValueError:
        return False
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=dt.timezone.utc)
    return (now - seen).total_seconds() > BACKSTOP_HOURS * 3600


# --- what travels --------------------------------------------------------------------

def changes(conn) -> list:
    try:
        return [{k: r[k] for k in CHANGE_FIELDS if k in r.keys()}
                for r in conn.execute("SELECT * FROM input_changes ORDER BY created_at")]
    except Exception:                                               # noqa: BLE001
        return []


def registers(conn) -> list:
    try:
        out = [dict(r) for r in conn.execute(
            "SELECT event_key, ticker, kind, register, row_json, status FROM company_events"
            " WHERE status IN ('written', 'reversed') AND row_json IS NOT NULL")]
    except Exception:                                               # noqa: BLE001
        out = []
    # The company's readout timing (readout_timing.py), dated or checked and none found.
    try:
        out += [dict(r) for r in conn.execute(
            "SELECT read_key AS event_key, ticker, 'readout_timing' AS kind,"
            " 'readout_timing.csv' AS register, row_json, status FROM readout_timing"
            " WHERE status = 'written' AND row_json IS NOT NULL")]
    except Exception:                                               # noqa: BLE001
        pass
    return out


PRESS_DAYS = 30
FRESH_DAYS = 1

# fda.gov refuses the scheduled run's Orange Book request (HTTP 404 from 2026-12-13) and
# serves the Mac, so the Mac carries the file. It is read at most once a day into a copy
# beside the watch's log, and the travelling folder takes whatever copy is on hand: a
# failed read keeps the last good file rather than sending none.
ORANGE_BOOK = "orange_book.zip"
ORANGE_BOOK_EVERY_S = 24 * 60 * 60


def carry_orange_book(folder: pathlib.Path, cache: pathlib.Path | None = None,
                      now: float | None = None, get=None) -> bool:
    """Copy FDA's Orange Book data file into ``folder`` from the Mac's cache, reading
    fda.gov first where the cache is a day old or missing. Whether a file was carried."""
    import time
    from fetchers import exclusivity_orangebook as ob
    if cache is None:
        import watch_files
        cache = watch_files.side_file(ORANGE_BOOK)
    if cache is None:
        return False
    now = time.time() if now is None else now
    if not cache.exists() or now - cache.stat().st_mtime > ORANGE_BOOK_EVERY_S:
        try:
            data = (get or ob.download)()
            ob.archive_of(data)
            part = cache.with_name(cache.name + ".part")
            part.write_bytes(data)
            part.replace(cache)
        except Exception:                                           # noqa: BLE001
            pass
    if not cache.exists():
        return False
    (folder / ORANGE_BOOK).write_bytes(cache.read_bytes())
    return True


# fda.gov refuses the scheduled run's requests for its three press feeds too (from
# 2026-12-10; fetchers/news_fda.py), so the Mac carries what it last read from each. The
# fetcher keeps that copy beside the watch's log, rewritten only where a feed's items
# changed; the travelling folder takes it as it stands.
FDA_FEEDS = "fda_feeds.json"


def carry_fda_feeds(folder: pathlib.Path, cache: pathlib.Path | None = None) -> int:
    """Copy into ``folder`` the Mac's copy of FDA's feeds (``news_fda.keep``), each feed's
    body as fda.gov answered it and the time it was read. The number of feeds carried."""
    from fetchers import news_fda
    if cache is None:
        cache = news_fda.copy_path()
    if cache is None or not cache.exists():
        return 0
    try:
        held = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    feeds = {name: got for name, got in (held.items() if isinstance(held, dict) else ())
             if name in news_fda.FEEDS and isinstance(got, dict) and got.get("body")}
    if not feeds:
        return 0
    (folder / FDA_FEEDS).write_text(json.dumps(feeds, sort_keys=True), encoding="utf-8")
    return len(feeds)


def press(conn, days: int = PRESS_DAYS) -> list:
    """The press releases the Mac's watch read in the last ``days``, for the scheduled
    run, whose own requests most investor sites refuse (fetchers/press_ir.py)."""
    try:
        return [dict(r) for r in conn.execute(
            "SELECT c.ticker, n.title, n.url, n.published_at AS published, n.published_ts"
            "  FROM news n JOIN companies c ON c.id = n.company_id"
            " WHERE n.source = 'press_ir' AND n.url IS NOT NULL"
            "   AND n.published_at >= date('now', ?) ORDER BY n.url", (f"-{days} days",))]
    except Exception:                                               # noqa: BLE001
        return []


def fresh(folder: pathlib.Path | None = None, today: dt.date | None = None) -> bool:
    """Whether the Mac exported within FRESH_DAYS, by the stamp it writes each export."""
    folder = folder or mac_dir()
    if folder is None:
        return False
    try:
        on = dt.date.fromisoformat(json.loads((folder / "local_meta.json").read_text())
                                   ["exported_on"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    today = today or dt.datetime.now(dt.timezone.utc).date()
    return (today - on).days <= FRESH_DAYS


_PRESS: dict = {}


def press_for(ticker: str, folder: pathlib.Path | None = None,
              today: dt.date | None = None) -> list | None:
    """One company's releases from the Mac's folder, as the feed parser returns items,
    or None where there is no fresh folder to read."""
    folder = folder or mac_dir()
    if folder is None or not fresh(folder, today):
        return None
    key = str(folder)
    if key not in _PRESS:
        by: dict = {}
        for row in _lines(folder / "local_press.ndjson"):
            by.setdefault(row.get("ticker"), []).append(
                {"title": row.get("title") or "", "url": row.get("url"),
                 "published": row.get("published"), "published_ts": row.get("published_ts")})
        _PRESS.clear()
        _PRESS[key] = by
    return list(_PRESS[key].get(ticker.upper(), []))


def export(folder: pathlib.Path, db_path=None) -> dict:
    """Write everything that travels into ``folder``."""
    import local_edits
    import review
    folder.mkdir(parents=True, exist_ok=True)
    got = local_edits.export(db_path, edits_path=folder / "local_edits.csv",
                             res_path=folder / "local_resolutions.csv",
                             events_path=folder / "local_events.ndjson")
    conn = db.get_connection(db_path)
    try:
        moved, rows, marks = changes(conn), registers(conn), review.travelling(conn)
    finally:
        conn.close()
    conn = db.get_connection(db_path)
    try:
        releases = press(conn)
    finally:
        conn.close()
    import acquired_models
    models = acquired_models.export_into(folder)
    carried = False if on_runner() else carry_orange_book(folder)
    feeds = 0 if on_runner() else carry_fda_feeds(folder)
    (folder / "local_meta.json").write_text(json.dumps(
        {"exported_on": dt.datetime.now(dt.timezone.utc).date().isoformat()}) + "\n")
    for name, items in (("local_changes.ndjson", moved), ("local_registers.ndjson", rows),
                        ("local_press.ndjson", releases), ("local_reviews.ndjson", marks)):
        with (folder / name).open("w", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item, sort_keys=True, default=str) + "\n")
    return {**got, "changes": len(moved), "registers": len(rows), "press": len(releases),
            "reviews": len(marks), "models": models, "orange_book": carried,
            "fda_feeds": feeds}


def _lines(path: pathlib.Path) -> list:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def apply(conn, folder: pathlib.Path | None = None, root: pathlib.Path | None = None) -> dict:
    """Bring the Mac's decisions into this book: its decisions by content key (first one
    wins, nothing is decided twice) and its register rows, added where the register does
    not hold them, and the verdicts a person gave there. The edits, resolutions and
    sightings go through local_edits.apply."""
    import company_events
    import review
    folder = folder or mac_dir()
    if folder is None or not folder.exists():
        return {"changes": 0, "registers": 0, "skipped": "no folder of the Mac's decisions"}
    added = 0
    for row in _lines(folder / "local_changes.ndjson"):
        keys = [k for k in CHANGE_FIELDS if k in row]
        try:
            added += conn.execute(
                f"INSERT OR IGNORE INTO input_changes ({', '.join(keys)}) VALUES"
                f" ({', '.join('?' * len(keys))})", [row[k] for k in keys]).rowcount
        except Exception:                                           # noqa: BLE001
            continue
    written = 0
    root = root or company_events.ROOT
    for row in _lines(folder / "local_registers.ndjson"):
        if row.get("status") != "written" or not row.get("register"):
            continue
        entry = json.loads(row["row_json"])
        if row["register"] == "readout_timing.csv":
            import readout_timing
            written += readout_timing.append(entry, root)
            continue
        if company_events.already(row["register"], entry, root):
            continue
        company_events.append(row["register"], entry, root)
        written += 1
        try:
            conn.execute("INSERT OR IGNORE INTO company_events (event_key, ticker, kind,"
                         " register, row_json, status, read_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (row["event_key"], row["ticker"], row["kind"], row["register"],
                          row["row_json"], "written", events.now()))
        except Exception:                                           # noqa: BLE001
            pass
    marked = review.apply_travelled(conn, _lines(folder / "local_reviews.ndjson"))
    got = {"changes": added, "registers": written, "reviews": marked}
    # The acquired models the Mac wrote, as seeds, and the ones it withdrew.
    import acquired_models
    if (folder / "assumptions").exists() or (folder / "withdrawn_models.json").exists():
        got["models"] = acquired_models.apply_folder(conn, folder)
    return got


# --- the push ------------------------------------------------------------------------

def switch_path() -> pathlib.Path | None:
    import watch_files
    return watch_files.side_file("travel_on")


def travel_on() -> bool:
    path = switch_path()
    return bool(path and path.exists())


def _git(repo: pathlib.Path, *args, data: bytes | None = None) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], input=data, capture_output=True,
                          check=True).stdout.decode().strip()


def _tree(repo: pathlib.Path, folder: pathlib.Path, skipped: list, prefix: str = "") -> str | None:
    """``folder`` written to ``repo``'s objects as a tree: each file a blob, each folder a
    tree of its own entries, so the folder the run extracts is this one. A link, a pipe or
    anything else that is neither a file nor a folder is left out and named in
    ``skipped``, and a folder with nothing in it is left out, as git keeps none. None
    where nothing in ``folder`` travels."""
    entries = []
    for path in sorted(folder.iterdir()):
        if path.is_symlink():            # never followed: it could name any file on the Mac
            skipped.append(prefix + path.name)
        elif path.is_dir():
            sha = _tree(repo, path, skipped, f"{prefix}{path.name}/")
            if sha is not None:
                entries.append(f"040000 tree {sha}\t{path.name}")
        elif path.is_file():
            entries.append(f"100644 blob {_git(repo, 'hash-object', '-w', str(path))}\t{path.name}")
        else:
            skipped.append(prefix + path.name)
    if not entries:
        return None
    # NUL-terminated, so no name is read as git's quoting.
    return _git(repo, "mktree", "-z", data="".join(e + "\0" for e in entries).encode())


def _on_remote(repo: pathlib.Path, remote: str, branch: str) -> bool:
    """Whether ``remote`` has ``branch``, as the remote itself answers (``ls-remote``).
    A remote that cannot be asked raises: no answer is never read as no branch."""
    ref = f"refs/heads/{branch}"
    listed = _git(repo, "ls-remote", "--heads", remote, ref)
    return any(line.split("\t")[-1] == ref for line in listed.splitlines())


def push(repo: pathlib.Path | None = None, db_path=None, remote: str = "origin",
         branch: str = BRANCH) -> dict:
    """Write the folder that travels as one commit on ``branch`` (data/mac/...), made
    from blobs and trees rather than a checkout, so the working tree and the current
    branch are never touched, and push it. A subfolder (the acquired models'
    ``assumptions/``) is a tree inside data/mac/. Unchanged content is not pushed.
    ``skipped`` names what was neither a file nor a folder and did not travel.

    The commit's parent is the branch as the remote holds it, fetched into the branch's
    own tracking ref and read from there. Until 2026-12-27 it was read from
    ``FETCH_HEAD``, which every fetch in the checkout rewrites: on 2026-12-26 at 20:33
    UTC another fetch landed between this one and the read, the commit was built on
    main, and the push was refused as no fast-forward. A fetch that failed was also read
    as "no branch yet" and answered with a commit that had no parent. Now the remote is
    asked first (``_on_remote``); where it cannot be asked nothing is built and the hour
    is skipped. The push names the parent it expects (``--force-with-lease``), so a
    branch that moved in between is refused by the remote, never overwritten."""
    repo = repo or pathlib.Path(__file__).resolve().parent.parent
    skipped: list = []
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp)
        counts = export(folder, db_path)
        mac = _tree(repo, folder, skipped) or _git(repo, "mktree", data=b"")
    data_tree = _git(repo, "mktree", data=f"040000 tree {mac}\tmac\n".encode())
    root = _git(repo, "mktree", data=f"040000 tree {data_tree}\tdata\n".encode())
    parent = ""                          # the branch does not exist yet
    if _on_remote(repo, remote, branch):
        tracking = f"refs/remotes/{remote}/{branch}"
        _git(repo, "fetch", "--quiet", "--no-write-fetch-head", remote,
             f"+refs/heads/{branch}:{tracking}")
        parent = _git(repo, "rev-parse", "--verify", f"{tracking}^{{commit}}")
        if _git(repo, "rev-parse", f"{parent}^{{tree}}") == root:
            return {**counts, "pushed": False, "why": "unchanged", "skipped": skipped}
    commit = _git(repo, "commit-tree", root, *(["-p", parent] if parent else []), "-m",
                  f"data(mac): the Mac's decisions as of {events.now()}")
    # An empty lease means "only if the remote has no such branch".
    _git(repo, "push", "--quiet", f"--force-with-lease=refs/heads/{branch}:{parent}",
         remote, f"{commit}:refs/heads/{branch}")
    return {**counts, "pushed": True, "commit": commit, "skipped": skipped}


# The most of git's own words, or of a list of names, that one line of the watch's log carries.
LINE_CHARS = 400


def failure(exc: BaseException) -> str:
    """Why a push failed, in one line. For a git command, which one, its exit status and
    what git wrote to stderr, its lines joined; past LINE_CHARS, its start and its end,
    since a remote says why first ("remote: ...") and git says what failed last. Until
    2026-12-24 the line was the exception's own text cut at 160 characters: the command,
    cut off inside its arguments, and never git's stderr, which that text does not hold."""
    if isinstance(exc, subprocess.CalledProcessError):
        args = [str(a) for a in exc.cmd] if isinstance(exc.cmd, (list, tuple)) else str(exc.cmd).split()
        if args[:2] == ["git", "-C"]:
            args = ["git"] + args[3:]
        said = exc.stderr or b""
        said = said.decode("utf-8", "replace") if isinstance(said, bytes) else str(said)
        said = " | ".join(line.strip() for line in said.splitlines() if line.strip())
        if len(said) > LINE_CHARS:
            head = LINE_CHARS * 3 // 8
            said = f"{said[:head]} ... {said[head - LINE_CHARS:]}"
        return (f"{' '.join(args[:2])} exited {exc.returncode}: "
                f"{said or 'nothing on stderr'}")
    return f"{type(exc).__name__}: {str(exc)[:LINE_CHARS]}"


def maybe_push(state: dict, now: float, repo: pathlib.Path | None = None) -> str | None:
    """From the watch: push when travel is on, at most once in PUSH_EVERY_S. A line for
    the watch's log, or None where nothing was due."""
    if on_runner() or not travel_on():
        return None
    if now - state.get("pushed_at", 0.0) < PUSH_EVERY_S:
        return None
    state["pushed_at"] = now
    try:
        got = push(repo)
    except Exception as exc:                                        # noqa: BLE001
        return f"travel: not pushed: {failure(exc)}"
    if not got.get("pushed"):
        return None
    line = (f"travel: pushed {got['changes']} decisions, {got['edits']} edits and "
            f"{got['registers']} register rows to {BRANCH}")
    if got.get("models"):
        line += f", with {got['models']} acquired model{'s' if got['models'] != 1 else ''}"
    if got.get("skipped"):
        line += (f"; left out {len(got['skipped'])}, neither a file nor a folder: "
                 f"{', '.join(got['skipped'])[:LINE_CHARS]}")
    return line
