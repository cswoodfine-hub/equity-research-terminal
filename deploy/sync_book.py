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
    add --dry-run to check the token, the release and the guard, and change nothing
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
missing the swap is refused and the log names them, so nothing typed on this Mac is
lost. Seed loads are not guarded: they come back from the files on the next load.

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
import sys
import time
import urllib.error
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
SEEDED = ("initial_seed", "seed_correction", "seed_retraction")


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
    """Wait until today's run of ``kind`` is finished. True where it succeeded."""
    deadline = time.monotonic() + WAIT_S
    today = f"{now():%Y-%m-%d}"
    while True:
        status, body = T.request("GET", f"/repos/{T.REPO}/actions/workflows/{T.WORKFLOW}"
                                 f"/runs?per_page=30", token)
        runs = [r for r in ((body or {}).get("workflow_runs") or []) if status == 200
                and r.get("display_title") == T.TITLES[kind]
                and str(r.get("created_at") or "")[:10] == today]
        if any(r.get("status") == "completed" and r.get("conclusion") == "success" for r in runs):
            return True
        if runs and all(r.get("status") == "completed" for r in runs):
            log(f"today's {T.TITLES[kind].lower()} finished without success; not syncing")
            return False
        if time.monotonic() > deadline:
            log(f"today's {T.TITLES[kind].lower()} was not done within "
                f"{WAIT_S // 3600} hours; not syncing")
            return False
        time.sleep(POLL_S)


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
        log(f"already on the book published {held}; nothing to do")
        return 0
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
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
