"""Entry point for running the terminal as one process, for Streamlit Cloud.

Locally the app is two processes: uvicorn serving the API and streamlit serving the UI,
which talks to it over HTTP. A Streamlit Cloud container runs one command, so this
starts the API inside the same process, on a thread, and then hands over to the app
unchanged. Nothing in the API or the UI knows the difference.

The data is the harder half. A fresh container has no database, and the committed
history is deliberately only the part no source can hand back: snapshots, detected
changes, catalysts and notes. Prices, financials, assets and trials are left out of it
because they are re-fetchable, which is true and also means a container rebuilt from
history alone shows an empty universe.

So the database is looked for in three places, in order of how recent each is, and the
app says which one it got. Nothing is fabricated to fill a gap: an empty universe reads
as an empty universe.
"""

from __future__ import annotations

import gzip
import json
import os
import pathlib
import shutil
import sys
import threading
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
for path in (BACKEND, FRONTEND):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import streamlit as st  # noqa: E402  after sys.path, so backend imports resolve

def setting(name: str, default: str = "") -> str:
    """A value from Streamlit's secrets, or the environment, or the default.

    Secrets first, because that is where a deployed app is configured, and reading
    only the environment would leave the app silently falling back to the committed
    history with no sign of why.
    """
    try:
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:              # no secrets file at all, which is the local case
        pass
    return (os.getenv(name) or default).strip()


def _note_provider() -> str:
    """Which model the note would use, named from the same check the generator makes."""
    try:
        sys.path.insert(0, str(BACKEND))
        import llm
        return llm.provider() or ""
    except Exception:
        return ""


def export_secrets() -> list:
    """Copy every secret into the environment, and say which ones arrived.

    The app and the API read their configuration with os.getenv, which is right for a
    process started from a shell and blind to Streamlit's own secrets store. The note
    generator asks for GEMINI_API_KEY that way, so without this it reports no key and
    falls back to the rules layer while the key sits in the app's settings.
    """
    exported = []
    try:
        for key in st.secrets:
            value = st.secrets[key]
            if isinstance(value, (str, int, float)) and str(value).strip():
                os.environ.setdefault(key, str(value).strip())
                exported.append(key)
    except Exception as exc:
        # Not silent. An unreadable secrets store and an empty one produce the same
        # app, and the difference is the whole answer when a key that is definitely
        # set appears not to be.
        return [f"unreadable: {type(exc).__name__}"]
    return exported


SECRETS = export_secrets()
API_PORT = int(setting("ER_API_PORT", "8000"))
API_BASE = f"http://127.0.0.1:{API_PORT}"
# Where the daily refresh publishes its database. Set ER_DB_REPO to "owner/repo" and
# the app resolves the tag each time it starts, which it has to: uploading an asset
# gives it a new id, so a URL captured once points at yesterday's file by tomorrow.
# ER_DB_URL is the escape hatch for a plain public URL.
DB_REPO = setting("ER_DB_REPO")
DB_TAG = setting("ER_DB_TAG", "data-latest")
DB_URL = setting("ER_DB_URL")
STARTUP_TIMEOUT_S = 45


def _shipped_stamp(target: pathlib.Path) -> str:
    """When the shipped database was last refreshed, read from its own run ledger, so
    the sidebar says how old the data is rather than only where it came from."""
    import sqlite3
    try:
        conn = sqlite3.connect(str(target))
        row = conn.execute(
            "SELECT finished_at FROM refresh_runs WHERE status IN ('complete','partial')"
            "  ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        return f", refreshed {row[0]} UTC" if row and row[0] else ""
    except Exception:
        return ""


DB_ASSET = "er_tool.db.gz"
# The responses the refresh computed after publishing the database (backend/warm_cache.py).
RESPONSES_ASSET = "responses.db.gz"


def _resolve_release_asset(repo: str, tag: str, token: str, name: str = DB_ASSET) -> str:
    """The API URL of one asset of the published release, looked up by tag and name.

    An asset keeps its name and loses its id every time it is replaced, so the id is
    resolved on each start rather than configured once. The API URL is used, not the
    browser one, because a private repository only serves the former to a token. The
    release carries the database and the saved responses, both gzipped, so an asset is
    picked by its name: taking the first .gz could hand the responses over as the book.
    """
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
        headers={"User-Agent": "NovatalisTerminal/0.1",
                 "Accept": "application/vnd.github+json"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.load(response)
    for asset in release.get("assets", []):
        if asset.get("name") == name:
            return asset["url"]
    raise RuntimeError(f"release {tag} in {repo} publishes no {name}")


def _download_database(url: str, target: pathlib.Path) -> str:
    """Fetch a gzipped database published by the refresh, or say why it could not."""
    _download_sqlite(url, target)
    return (f"the published refresh, {target.stat().st_size / 1e6:.0f} MB"
            f"{_shipped_stamp(target)}")


def _download_sqlite(url: str, target: pathlib.Path) -> None:
    """Fetch a gzipped SQLite file from a release asset to ``target``, whole or not at all.

    The release asset's API URL answers with the asset's JSON description unless the
    request asks for the file, token or no token. Asking only when a token was set meant
    a public repository wrote that description over the database.
    """
    request = urllib.request.Request(url, headers={
        "User-Agent": "NovatalisTerminal/0.1", "Accept": "application/octet-stream"})
    token = setting("ER_DB_TOKEN")
    if token:                      # a private repo's release asset needs one
        request.add_header("Authorization", f"Bearer {token}")
    # Streamed to disk and decompressed from there, so a 545 MB database never sits in
    # memory twice over on a container with a hard memory limit.
    staging = target.with_suffix(".download")
    with urllib.request.urlopen(request, timeout=300) as response, \
            open(staging, "wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
    with open(staging, "rb") as handle:
        magic = handle.read(2)
    unpacked = target.with_suffix(".unpacked")
    # The release asset is gzipped whatever its URL ends in, so the magic number
    # decides rather than the path.
    if magic == b"\x1f\x8b":
        with gzip.open(staging, "rb") as src, open(unpacked, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
        staging.unlink()
    else:
        staging.replace(unpacked)
    with open(unpacked, "rb") as handle:
        if handle.read(16) != b"SQLite format 3\x00":
            unpacked.unlink()
            raise RuntimeError("the published file is not a SQLite database")
    unpacked.replace(target)


def _fetch_saved_responses(token: str) -> str:
    """Put the refresh's saved responses where the response cache looks for them, so the
    first page is served at once rather than after the whole book is recomputed. Each
    response is served as stale and recomputed behind it (backend/response_cache.py).
    Returns a clause for the provenance line; a failure costs only speed."""
    import response_cache
    try:
        url = _resolve_release_asset(DB_REPO, DB_TAG, token, RESPONSES_ASSET)
        target = response_cache._disk_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        _download_sqlite(url, target)
        return ", with the refresh's saved responses"
    except Exception as exc:
        return f", without saved responses ({exc}), so the first pages compute"


@st.cache_resource(show_spinner="Preparing the database")
def prepare_database() -> str:
    """Put a database in place and report, in one sentence, where it came from."""
    import db
    import history
    import seed

    target = pathlib.Path(db.DB_PATH)

    # A database committed to the repository. Streamlit clones the repo into the
    # container, so this needs no token, no release and no network: the file is
    # already on disk beside the code.
    #
    # It is preferred over whatever the container happens to be holding, because a
    # redeploy can reuse a filesystem: keeping the older copy meant shipping new data
    # and seeing yesterday's, with nothing on screen to say why.
    # The published refresh first, when the deployment names one. The database committed
    # to the repository is always present, so checking it first meant a configured
    # ER_DB_REPO was never read: the app showed the committed copy, months older than
    # the release, with the secret listed in the sidebar as if it were in use.
    if DB_REPO or DB_URL:
        try:
            token = setting("ER_DB_TOKEN")
            url = (_resolve_release_asset(DB_REPO, DB_TAG, token) if DB_REPO
                   else DB_URL)
            fetched = _download_database(url, target)
            return fetched + (_fetch_saved_responses(token) if DB_REPO else "")
        except Exception as exc:      # a bad tag or token must not take the app down
            st.warning(f"Could not fetch the published database, so the committed copy "
                       f"is shown instead: {exc}")

    shipped = ROOT / "data" / "er_tool.db.gz"
    if shipped.exists() and (not target.exists()
                             or shipped.stat().st_mtime > target.stat().st_mtime):
        db.init(str(target))
        target.write_bytes(gzip.decompress(shipped.read_bytes()))
        return f"the database shipped with the app{_shipped_stamp(target)}"

    if target.exists() and target.stat().st_size > 1_000_000:
        return f"the database already in this container{_shipped_stamp(target)}"

    # Whatever is on file. The history holds the change feed and the notes; the
    # current-state tables stay empty until a refresh runs, and the app says so
    # rather than implying the universe is empty.
    db.init(str(target))
    seed.load_companies(str(target))
    loaded = history.rebuild(str(target))
    rows = sum(loaded.values()) if isinstance(loaded, dict) else 0
    return (f"rebuilt from the committed history, {rows:,} rows. Prices, financials and "
            "trials are not in that export, so press Refresh to fetch them.")


@st.cache_resource(show_spinner="Starting the API")
def start_api() -> str:
    """Run uvicorn on a thread and wait until it answers, so the first page load does
    not race the server it is about to call."""
    import uvicorn

    import main

    server = uvicorn.Server(uvicorn.Config(
        main.app, host="127.0.0.1", port=API_PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()

    deadline = time.time() + STARTUP_TIMEOUT_S
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{API_BASE}/health", timeout=2):
                return API_BASE
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"the API did not answer on {API_BASE} within "
                       f"{STARTUP_TIMEOUT_S} seconds")


@st.cache_resource(show_spinner=False)
def _frontend_code(path, modified):
    # Cache only code. Every run gets a fresh namespace for this session.
    return compile(path.read_bytes(), str(path), "exec")


def _render(catalogue=None):
    import response_cache
    path = FRONTEND / "streamlit_app.py"
    namespace = {"__name__": "__main__", "__file__": str(path),
                 "_terminal_cache": (API_BASE, response_cache),
                 "_landing_catalogue": catalogue}
    exec(_frontend_code(path, path.stat().st_mtime_ns), namespace)


def _hosted_start():
    """Run once in the service process, before Streamlit creates any sessions."""
    import response_cache
    from streamlit.web import cli
    response_cache.hosted_provenance = prepare_database()
    print("Hosted database: " + response_cache.hosted_provenance, flush=True)
    os.environ["ER_API_BASE"] = start_api()
    if response_cache.enabled() and os.getenv("ER_TOOL_WARM_ALL") != "1":
        ready = threading.Event()
        threading.Thread(target=response_cache.warm_reports, args=(API_BASE, ready),
                         name="hosted-reports", daemon=True).start()
        # A slow model should never prevent the rest of the app coming online.
        ready.wait(100)
    if (ROOT / "desk" / "out" / "index.html").is_file():
        import uvicorn
        from desk_routes import routes
        sys.argv = [str(ROOT / "streamlit_cloud_app.py")]
        application = st.App(str(ROOT / "streamlit_cloud_app.py"), routes=routes(ROOT, API_BASE))
        uvicorn.run(application, host="0.0.0.0", port=int(os.getenv("PORT", "8501")),
                    log_level="warning")
        return
    sys.argv = ["streamlit", "run", str(ROOT / "streamlit_cloud_app.py"),
                "--server.address=0.0.0.0", "--server.port=" + os.getenv("PORT", "8501"),
                "--server.headless=true"]
    cli.main()


if __name__ == "__main__" and sys.argv[1:] == ["--hosted"]:
    _hosted_start()
    raise SystemExit


# The picker uses constants and needs neither a downloaded book nor a live API.
if (not st.query_params.get("ticker") and not st.query_params.get("engine")
        and not st.session_state.get("engine")):
    import engines
    _render(engines.catalogue())
    st.stop()

import response_cache
provenance = getattr(response_cache, "hosted_provenance", None)
if provenance is None:
    provenance = prepare_database()
    os.environ["ER_API_BASE"] = start_api()
_render()
st.sidebar.caption(f"Data: {provenance}")
# Always said, never implied. A missing key is a fact about the deployment and the
# only place it can be seen is here.
st.sidebar.caption("Secrets: " + (", ".join(sorted(SECRETS)) if SECRETS
                                  else "none configured for this app"))
st.sidebar.caption("Note generator: " + (_note_provider() or "rules only, no model key"))
