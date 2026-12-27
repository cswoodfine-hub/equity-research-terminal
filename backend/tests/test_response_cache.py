"""A read served from its last computation until the book it was computed from changes."""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import db
import response_cache as RC


@pytest.fixture
def client(tmp_path, monkeypatch):
    database = tmp_path / "book.db"
    database.write_bytes(b"")
    data = tmp_path / "data"
    data.mkdir()
    (data / "seed.csv").write_text("a,b\n")
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "1")
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE_DISK", "1")
    monkeypatch.setattr(db, "DB_PATH", database)
    monkeypatch.setattr(RC, "DATA_DIR", data)
    monkeypatch.setattr(RC, "DATA_STAMP_TTL_S", 0.0)
    monkeypatch.setattr(RC, "DISK_DIR", tmp_path / "cache")
    monkeypatch.setitem(RC._disk_state, "loaded", True)
    revalidated = []
    monkeypatch.setattr(RC, "_revalidate", lambda url, key: revalidated.append(key))
    RC.clear()

    calls = {"n": 0}
    app = FastAPI()

    @app.middleware("http")
    async def cache(request, call_next):
        return await RC.handle(request, call_next)

    @app.get("/value")
    def value():
        calls["n"] += 1
        return {"n": calls["n"]}

    @app.get("/companies/LLY/note")
    def note():
        calls["n"] += 1
        return {"n": calls["n"]}

    @app.post("/edit")
    def edit():
        return {"ok": True}

    @app.post("/theses")
    def log_thesis():
        return {"ok": True}

    @app.post("/watch")
    def watch_now():
        return {"ok": True}

    @app.get("/theses")
    def theses():
        calls["n"] += 1
        return {"n": calls["n"]}

    yield TestClient(app), calls, revalidated, database, data
    RC.clear()
    RC.flush()


def _bump(path):
    stat = os.stat(path)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))


def test_a_read_is_computed_once_while_the_book_is_unchanged(client):
    c, calls, _revalidated, _db, _data = client
    first, second = c.get("/value"), c.get("/value")
    assert first.json() == second.json() == {"n": 1}
    assert calls["n"] == 1
    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("miss", "hit")


def test_a_write_to_the_database_serves_the_last_answer_and_recomputes_it(client):
    """The daily refresh writes from its own process. The page must not wait on it."""
    c, calls, revalidated, database, _data = client
    c.get("/value")
    _bump(database)
    stale = c.get("/value")
    assert stale.json() == {"n": 1} and stale.headers["x-cache"] == "stale"
    assert revalidated == ["/value?"]


def test_a_changed_curated_file_counts_as_a_change_too(client):
    c, _calls, revalidated, _db, data = client
    c.get("/value")
    _bump(data / "seed.csv")
    assert c.get("/value").headers["x-cache"] == "stale"
    assert revalidated == ["/value?"]


def test_marking_a_random_audit_done_moves_no_stamp(client):
    """The random audit register is read by /book/data alone, which is never cached, so a
    mark of done must not revalue the book (random_audit.py). A file of the same name in a
    folder under data/ is not the register and still counts."""
    c, _calls, revalidated, _db, data = client
    (data / "random_audits.csv").write_text("month,ticker,status\n2026-12,AAA,open\n")
    (data / "nested").mkdir()
    (data / "nested" / "random_audits.csv").write_text("a\n")
    c.get("/value")
    (data / "random_audits.csv").write_text("month,ticker,status\n2026-12,AAA,done\n")
    _bump(data / "random_audits.csv")
    assert c.get("/value").headers["x-cache"] == "hit"
    assert revalidated == []
    _bump(data / "nested" / "random_audits.csv")
    assert c.get("/value").headers["x-cache"] == "stale"


def test_a_write_through_the_api_clears_everything(client):
    """An analyst who saves an assumption reads the new forecast on the next call, never
    the one from before the edit."""
    c, calls, _revalidated, _db, _data = client
    c.get("/value")
    c.post("/edit")
    after = c.get("/value")
    assert after.json() == {"n": 2} and after.headers["x-cache"] == "miss"


def test_logging_a_thesis_clears_nothing(client):
    """A thesis is appended to a ledger beside the book and changes no figure the book
    computes, so the valuations computed before it are still the valuations."""
    c, calls, _revalidated, _db, _data = client
    c.get("/value")
    c.post("/theses")
    after = c.get("/value")
    assert after.json() == {"n": 1} and after.headers["x-cache"] == "hit"


def test_a_watch_run_by_hand_clears_nothing(client):
    """Most passes find the book as it was. One that writes moves the database's own
    stamp, so the cache needs no second telling."""
    c, calls, _revalidated, _db, _data = client
    c.get("/value")
    c.post("/watch")
    after = c.get("/value")
    assert after.json() == {"n": 1} and after.headers["x-cache"] == "hit"


def test_the_thesis_log_is_always_read_live(client):
    """It is marked against today's prices and read straight after a write to it."""
    c, _calls, _revalidated, _db, _data = client
    first, second = c.get("/theses"), c.get("/theses")
    assert second.json()["n"] == first.json()["n"] + 1
    assert "x-cache" not in second.headers


def test_the_bypass_header_recomputes_and_stores(client):
    c, calls, _revalidated, _db, _data = client
    c.get("/value")
    fresh = c.get("/value", headers={RC.BYPASS: "1"})
    assert fresh.json() == {"n": 2}
    assert c.get("/value").json() == {"n": 2}


def test_a_read_that_writes_or_regenerates_is_never_cached(client):
    c, calls, _revalidated, _db, _data = client
    c.get("/companies/LLY/note")
    c.get("/companies/LLY/note")
    c.get("/value?refresh=true")
    c.get("/value?refresh=true")
    assert calls["n"] == 4


def test_the_query_is_part_of_the_key(client):
    c, calls, _revalidated, _db, _data = client
    c.get("/value?days=30")
    c.get("/value?days=90")
    assert calls["n"] == 2


def test_off_when_the_environment_says_so(client, monkeypatch):
    c, calls, _revalidated, _db, _data = client
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "0")
    c.get("/value")
    c.get("/value")
    assert calls["n"] == 2


def _restart():
    """What a new API process sees: nothing in memory, the copy on disk not yet read."""
    RC.flush()
    with RC._lock:
        RC._entries.clear()
        RC._disk_state["loaded"] = False


def test_a_restarted_process_serves_the_last_answer_and_recomputes_it(client):
    test, calls, revalidated, _database, _data = client
    assert test.get("/value").json() == {"n": 1}
    _restart()
    first = test.get("/value")
    # Served from disk at once, but as stale: the code may have changed since it was stored.
    assert first.json() == {"n": 1} and first.headers["x-cache"] == "stale"
    assert calls["n"] == 1 and revalidated == ["/value?"]


def test_a_write_through_the_api_clears_the_copy_on_disk_too(client):
    test, calls, _revalidated, _database, _data = client
    test.get("/value")
    test.post("/edit")
    _restart()
    assert test.get("/value").headers["x-cache"] == "miss" and calls["n"] == 2


def test_the_copy_on_disk_is_off_when_the_environment_says_so(client, monkeypatch):
    test, calls, _revalidated, _database, _data = client
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE_DISK", "0")
    test.get("/value")
    _restart()
    assert test.get("/value").headers["x-cache"] == "miss" and calls["n"] == 2



def test_stale_reads_are_recomputed_one_at_a_time(monkeypatch):
    import threading
    import time as _time
    running, peak, done = [0], [0], []
    gate = threading.Lock()

    def fetch(url):
        with gate:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        _time.sleep(0.02)
        with gate:
            running[0] -= 1
        done.append(url)

    monkeypatch.setattr(RC, "_fetch", fetch)
    for i in range(5):
        RC._revalidate(f"http://api/r{i}", f"/r{i}?")
    RC._revalidate_queue.join()
    assert sorted(done) == [f"http://api/r{i}" for i in range(5)] and peak[0] == 1


def test_company_misses_share_work_and_refresh_after_change(monkeypatch):
    import asyncio
    import httpx
    from fastapi import FastAPI

    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "1")
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE_DISK", "0")
    revision = [1]
    monkeypatch.setattr(RC, "stamp", lambda: (revision[0],))
    monkeypatch.setattr(RC, "_entries", RC.OrderedDict())
    app = FastAPI()
    calls = []

    @app.middleware("http")
    async def cache(request, call_next):
        return await RC.handle(request, call_next)

    @app.get("/companies/{ticker}/forecast")
    async def forecast(ticker: str):
        calls.append(ticker)
        await asyncio.sleep(0.02)
        return {"revision": revision[0]}

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            path = "/companies/AZN/forecast"
            results = await asyncio.gather(*(api.get(path) for _ in range(5)))
            assert [r.json()["revision"] for r in results] == [1] * 5
            assert calls == ["AZN"]
            revision[0] += 1
            assert (await api.get(path)).json()["revision"] == 2
            assert calls == ["AZN", "AZN"]

    asyncio.run(run())


def test_hosted_warming_is_opt_in(monkeypatch):
    monkeypatch.setenv("RAILWAY_SERVICE_ID", "test")
    monkeypatch.delenv("ER_TOOL_WARM_ALL", raising=False)
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "1")
    monkeypatch.setattr(RC, "_warm_started", RC.threading.Event())
    RC.start_warming("http://localhost")
    assert not RC._warm_started.is_set()


def test_embedded_company_read_obeys_revision_and_policy(monkeypatch):
    path = "/companies/AZN/forecast"
    entry = {"body": b'{"ok":true}', "stamp": (1,)}
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "1")
    monkeypatch.setattr(RC, "stamp", lambda: (1,))
    monkeypatch.setattr(RC, "_entries", RC.OrderedDict({
        path + "?": entry, "/companies/AZN/prices/live?": entry, "/portfolio/mine?": entry}))
    assert RC.current_company_body(path) == entry["body"]
    assert RC.current_company_body(path + "?basis=other") is None
    assert RC.current_company_body("/companies/AZN/prices/live") is None
    assert RC.current_company_body("/portfolio/mine") is None
    monkeypatch.setattr(RC, "stamp", lambda: (2,))
    assert RC.current_company_body(path) is None
    monkeypatch.setenv("ER_TOOL_RESPONSE_CACHE", "0")
    monkeypatch.setattr(RC, "stamp", lambda: (1,))
    assert RC.current_company_body(path) is None


def test_report_ready_requires_exact_company_query_and_revision(client):
    _, _, _, database, _ = client
    def save(key):
        RC._store(key, {"body": b"{}", "media_type": "application/json",
                        "stamp": RC.stamp(), "checked": 0.0})

    for suffix in RC.REPORT_PATHS:
        if suffix != "fair-value?rating_only=true":
            save("/companies/LLY/" + suffix + "?")
    save("/companies/LLY/fair-value?")
    assert not RC.report_ready("LLY")
    save("/companies/LLY/fair-value?rating_only=true")
    assert RC.report_ready("LLY")
    assert not RC.report_ready("AZN")
    database.touch()
    os.utime(database, (100, 100))
    assert not RC.report_ready("LLY")
