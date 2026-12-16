"""One writer (one_writer.py): the Mac decides, its decisions travel by content key, and the
scheduled run decides only as the 12 hour backstop."""
import datetime as dt
import json
import shutil
import subprocess

import company_events as CE
import one_writer as OW
from test_catalyst_outcomes import _book as _base_book


def _book(path):
    path.mkdir(parents=True, exist_ok=True)
    return _base_book(path)


NOW = dt.datetime(2026, 12, 9, 12, 0, tzinfo=dt.timezone.utc)


def test_the_mac_always_decides_and_the_run_only_as_the_backstop(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert OW.may_decide("2026-12-09T11:00:00Z", NOW)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("ER_TOOL_SIZE_ON_RUNNER", raising=False)
    assert not OW.may_decide("2026-12-09T11:00:00Z", NOW)     # an hour old: the Mac's
    assert OW.may_decide("2026-12-08T23:00:00Z", NOW)         # 13 hours: the backstop
    assert OW.may_decide("2026-12-08", NOW)                   # a date alone reads as midnight
    assert not OW.may_decide(None, NOW)
    monkeypatch.setenv("ER_TOOL_SIZE_ON_RUNNER", "1")
    assert OW.may_decide("2026-12-09T11:00:00Z", NOW)


def test_the_macs_decisions_and_register_rows_travel_by_content(tmp_path):
    mac_path, mac = _book(tmp_path / "mac")
    mac.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, key, status,"
                " reason, created_at) VALUES ('url:x|sizer:approval|AAA|asset:10|*', 'url:x',"
                " 'sizer:approval', 'AAA', '*', 'nil', 'no basis', '2026-12-09')")
    row = {"acquirer": "AAA", "asset": "", "target": "Beta Bio", "announced": "2026-12-01",
           "terms": "$1.0 billion", "basis": "x", "target_cik": ""}
    mac.execute("INSERT INTO company_events (event_key, ticker, kind, register, row_json,"
                " status, read_at) VALUES ('url:d', 'AAA', 'acquisition',"
                " 'pending_acquisitions.csv', ?, 'written', '2026-12-09')", (json.dumps(row),))
    mac.commit()
    folder = tmp_path / "travel"
    got = OW.export(folder, mac_path)
    assert got["changes"] == 1 and got["registers"] == 1
    run_path, run = _book(tmp_path / "run")
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "pending_acquisitions.csv", root)
    applied = OW.apply(run, folder, root)
    assert applied == {"changes": 1, "registers": 1, "reviews": 0}
    assert run.execute("SELECT status FROM input_changes").fetchone()[0] == "nil"
    assert "Beta Bio" in (root / "pending_acquisitions.csv").read_text()
    # Applied twice, nothing doubles: the first answer wins.
    assert OW.apply(run, folder, root) == {"changes": 0, "registers": 0, "reviews": 0}


def test_a_verdict_on_the_review_list_survives_the_swap(tmp_path):
    """Each book numbers its own resolutions, so a mark on one travels as the item it names:
    found 2026-12-10, when every verdict given on the Mac would have gone at 06:00."""
    import review
    from test_catalyst_outcomes import _catalyst
    mac_path, mac = _book(tmp_path / "mac")
    _catalyst(mac, 5, "data readout", "2026-11-30", "Phase 3 ALPHA readout")
    for conn in (mac,):
        conn.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, key, status,"
                     " reason, created_at) VALUES ('k1', 'e1', 'rule:revenue_rebase', 'AAA', 'revenue',"
                     " 'applied', 'x', '2026-12-09')")
        conn.execute("INSERT INTO catalyst_resolutions (id, catalyst_id, outcome, event_date,"
                     " resolved_at, source, automated) VALUES (77, 5, 'met', '2026-11-28',"
                     " '2026-11-29', 'trial_readouts', 1)")
    review.mark(mac, "change:k1", "stands", "analyst", "checked the 10-Q")
    review.mark(mac, "resolution:77", "stands", "analyst", "release names ALPHA")
    mac.commit()
    folder = tmp_path / "travel"
    assert OW.export(folder, mac_path)["reviews"] == 2
    run_path, run = _book(tmp_path / "run")
    _catalyst(run, 9, "data readout", "2026-11-30", "Phase 3 ALPHA readout")
    run.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, key, status,"
                " reason, created_at) VALUES ('k1', 'e1', 'rule:revenue_rebase', 'AAA', 'revenue', 'applied',"
                " 'x', '2026-12-09')")
    run.execute("INSERT INTO catalyst_resolutions (id, catalyst_id, outcome, event_date,"
                " resolved_at, source, automated) VALUES (3, 9, 'met', '2026-11-28',"
                " '2026-11-30', 'trial_readouts', 1)")
    run.commit()
    assert len(review.unreviewed(run, "2026-01-01")) == 2
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "pending_acquisitions.csv", root)
    assert OW.apply(run, folder, root)["reviews"] == 2
    assert review.unreviewed(run, "2026-01-01") == []
    got = run.execute("SELECT reviewed_by, note FROM reviews WHERE item_key = 'resolution:3'").fetchone()
    assert tuple(got) == ("analyst", "release names ALPHA")
    # A verdict the published book already holds is its own, and stands.
    assert OW.apply(run, folder, root)["reviews"] == 0


def test_the_push_writes_one_commit_on_its_own_branch_and_touches_nothing_else(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for k, v in (("user.email", "t@example.test"), ("user.name", "t")):
        subprocess.run(["git", "-C", str(repo), "config", k, v], check=True)
    (repo / "README").write_text("x")
    subprocess.run(["git", "-C", str(repo), "add", "README"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(remote)], check=True)
    db_path, conn = _book(tmp_path / "book")
    first = OW.push(repo, db_path)
    assert first["pushed"] is True
    listed = subprocess.run(["git", "-C", str(remote), "ls-tree", "-r", "--name-only", "mac-edits"],
                            capture_output=True, check=True).stdout.decode().split()
    assert "data/mac/local_changes.ndjson" in listed and "data/mac/local_edits.csv" in listed
    # The working tree and the current branch are as they were.
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                            capture_output=True, check=True).stdout.decode()
    assert status == ""
    # Nothing new: nothing pushed.
    assert OW.push(repo, db_path)["pushed"] is False


def test_the_macs_press_releases_travel_and_the_run_reads_them_only_while_fresh(tmp_path, monkeypatch):
    # 2026-12-09: 51 of 69 investor sites answered 403 to GitHub's servers while the
    # Mac's watch read them all. The run reads the Mac's copy, never a stale one.
    mac_path, mac = _book(tmp_path / "mac")
    cid = mac.execute("SELECT id, ticker FROM companies LIMIT 1").fetchone()
    today = dt.datetime.now(dt.timezone.utc).date()
    mac.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                " (?, 'press_ir', 'Phase 3 met its primary endpoint', 'https://x.test/1', ?)",
                (cid[0], today.isoformat()))
    mac.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                " (?, 'press_ir', 'old', 'https://x.test/0', '2020-01-01')", (cid[0],))
    mac.commit()
    folder = tmp_path / "travel"
    got = OW.export(folder, mac_path)
    assert got["press"] == 1
    items = OW.press_for(cid[1], folder, today)
    assert [i["url"] for i in items] == ["https://x.test/1"]
    assert OW.press_for("NOPE", folder, today) == []
    # Three days without an export: the run asks the sites itself.
    assert OW.press_for(cid[1], folder, today + dt.timedelta(days=3)) is None
    assert OW.press_for(cid[1], tmp_path / "none", today) is None


def test_the_press_fetcher_reads_the_macs_copy_on_the_runner_and_the_feed_on_the_mac(tmp_path, monkeypatch):
    from fetchers import press_ir as P
    run_path, run = _book(tmp_path / "run")
    t, cid = run.execute("SELECT ticker, id FROM companies LIMIT 1").fetchone()
    run.execute("UPDATE companies SET ir_rss_url = 'https://ir.test/feed' WHERE id = ?", (cid,))
    run.commit()
    mac_items = [{"title": "Phase 3 met", "url": "https://x.test/1", "published": "2026-12-09",
                  "published_ts": None}]
    monkeypatch.setattr(OW, "press_for", lambda ticker, *a, **k: mac_items)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    f = P.PressIrFetcher(t, run_path)
    raw = f.fetch()
    assert raw["mac"] == mac_items
    rows = f.normalise(raw)
    assert [r["url"] for r in rows] == ["https://x.test/1"] and rows[0]["company_id"] == cid
    monkeypatch.delenv("GITHUB_ACTIONS")
    assert P._from_the_mac(t) is None


def _orange_zip(stamp=(2026, 12, 11, 7, 41, 8)) -> bytes:
    import io
    import pathlib
    import zipfile
    fixtures = pathlib.Path(__file__).parent / "fixtures"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for member, name in (("products.txt", "orange_book_products.txt"),
                             ("patent.txt", "orange_book_patent.txt"),
                             ("exclusivity.txt", "orange_book_exclusivity.txt")):
            z.writestr(zipfile.ZipInfo(member, stamp), (fixtures / name).read_bytes())
    return buf.getvalue()


def test_the_run_reads_the_macs_orange_book_where_fda_refuses_it(tmp_path, monkeypatch):
    # 2026-12-13 to 2026-12-16: fda.gov answered the scheduled run 404 four days running
    # while the Mac read the same file, and the book's patents stopped at 2026-12-06.
    import urllib.error
    import pytest
    from fetchers import exclusivity_orangebook as OB
    refused = urllib.error.HTTPError(OB.ORANGE_BOOK_URL, 404, "Not Found", None, None)

    def no(*a, **k):
        raise refused
    monkeypatch.setattr(OB, "download", no)
    folder = tmp_path / "mac"
    folder.mkdir()
    monkeypatch.setenv("ER_MAC_EDITS_DIR", str(folder))
    f = OB.OrangeBookFetcher(str(tmp_path / "unused.db"))
    with pytest.raises(urllib.error.HTTPError):          # no copy: the refusal stands
        f.fetch()
    (folder / OW.ORANGE_BOOK).write_bytes(_orange_zip())
    raw = f.fetch()
    assert raw["patents"] and raw["products"] and raw["exclusivity"]
    assert f._notes == ["orange_book: fda.gov answered 'HTTP Error 404: Not Found', so the "
                        "Mac's copy of the Orange Book data file, dated 2026-12-11, was read"]
    # FDA answering again, the copy is not read.
    monkeypatch.setattr(OB, "download", lambda: _orange_zip((2026, 12, 18, 7, 0, 0)))
    g = OB.OrangeBookFetcher(str(tmp_path / "unused.db"))
    assert g.fetch()["patents"] and g._notes == []


def test_the_mac_carries_the_orange_book_reading_fda_at_most_daily(tmp_path):
    cache, folder = tmp_path / "orange_book.zip", tmp_path / "travel"
    folder.mkdir()
    asked = []

    def get():
        asked.append(1)
        return _orange_zip()
    assert OW.carry_orange_book(folder, cache, now=1e9, get=get) is True
    assert len(asked) == 1 and (folder / OW.ORANGE_BOOK).read_bytes() == cache.read_bytes()
    # Within the day the copy on hand travels and fda.gov is not asked.
    import os
    os.utime(cache, (1e9, 1e9))
    assert OW.carry_orange_book(folder, cache, now=1e9 + 3600, get=get) and len(asked) == 1

    # A day on, a failed read keeps the last good file; a broken answer is not kept.
    def refused():
        raise OSError("refused")
    assert OW.carry_orange_book(folder, cache, now=1e9 + 2 * 86400, get=refused)
    assert OW.carry_orange_book(folder, cache, now=1e9 + 2 * 86400, get=lambda: b"not a zip")
    assert cache.read_bytes() == _orange_zip()
    # No copy and no answer: nothing travels.
    assert OW.carry_orange_book(tmp_path / "none", tmp_path / "missing.zip", get=refused) is False
