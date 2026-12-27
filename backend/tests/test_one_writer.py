"""One writer (one_writer.py): the Mac decides, its decisions travel by content key, and the
scheduled run decides only as the 12 hour backstop."""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess

import pytest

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


def _git_out(path, *args) -> bytes:
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True,
                          check=True).stdout


def _repo(tmp_path):
    """A repository with one commit and a bare one as its origin: never the real origin."""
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
    return repo, remote


def test_the_push_writes_one_commit_on_its_own_branch_and_touches_nothing_else(tmp_path):
    repo, remote = _repo(tmp_path)
    db_path, conn = _book(tmp_path / "book")
    first = OW.push(repo, db_path)
    assert first["pushed"] is True
    listed = _git_out(remote, "ls-tree", "-r", "--name-only", "mac-edits").decode().split()
    assert "data/mac/local_changes.ndjson" in listed and "data/mac/local_edits.csv" in listed
    # The working tree and the current branch are as they were.
    assert _git_out(repo, "status", "--porcelain").decode() == ""
    # Nothing new: nothing pushed.
    assert OW.push(repo, db_path)["pushed"] is False


def test_the_acquired_models_folder_travels_and_the_run_reads_it(tmp_path, monkeypatch):
    """From 2026-12-21 22:12 UTC, when the first acquired model was written, every push
    failed: the push handed assumptions/ to `git hash-object` as if it were a file, and
    the Mac's decisions stopped reaching the published book (53 log lines to 2026-12-24).
    A subfolder now travels as a tree; the run extracts it as the workflow does and
    applies it."""
    import acquired_models as AM
    models = tmp_path / "models"
    models.mkdir()
    seed = (f"# Rhapsido (AAA): an acquired model {AM.MARK}.\n{','.join(AM.HEADER)}\n"
            f"AAA,Rhapsido,,US,base,pos,,0.42,,,https://x.test/release,{AM.MARK}\n").encode()
    (models / "aaa_rhapsido.csv").write_bytes(seed)
    monkeypatch.setenv("ER_TOOL_MODELS_DIR", str(models))
    repo, remote = _repo(tmp_path)
    # The repository's own pre-push hook, as on the Mac, with a `make` that fails: a push
    # of data/mac alone, the subfolder included, must not start the suite.
    hooks = pathlib.Path(__file__).resolve().parents[2] / "githooks"
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(hooks)], check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "make").write_text("#!/bin/sh\necho 'the suite would have run' >&2\nexit 3\n")
    (bin_dir / "make").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    db_path, _ = _book(tmp_path / "mac")
    got = OW.push(repo, db_path)
    assert got["pushed"] is True and got["models"] == 1 and got["skipped"] == []
    listed = _git_out(remote, "ls-tree", "-r", "--name-only", "mac-edits").decode().split()
    assert "data/mac/assumptions/aaa_rhapsido.csv" in listed
    assert _git_out(remote, "show", "mac-edits:data/mac/assumptions/aaa_rhapsido.csv") == seed
    assert _git_out(remote, "cat-file", "-t", "mac-edits:data/mac/assumptions").strip() == b"tree"
    # Nothing new: nothing pushed, the subfolder hashing to the same tree.
    again = OW.push(repo, db_path)
    assert again["pushed"] is False and again["why"] == "unchanged"
    assert _git_out(remote, "rev-parse", "mac-edits") == _git_out(remote, "rev-parse", got["commit"])
    # The run's step "Fetch the Mac's decisions" (.github/workflows/refresh.yml):
    # git archive FETCH_HEAD data/mac | tar -x -C "$RUNNER_TEMP/mac" --strip-components=2
    runner = tmp_path / "runner"
    subprocess.run(["git", "init", "-q", str(runner)], check=True)
    subprocess.run(["git", "-C", str(runner), "fetch", "-q", "--depth=1", remote.as_uri(),
                    "mac-edits"], check=True)
    folder = tmp_path / "runner_temp" / "mac"
    folder.mkdir(parents=True)
    subprocess.run(["tar", "-x", "-C", str(folder), "--strip-components=2"], check=True,
                   input=_git_out(runner, "archive", "FETCH_HEAD", "data/mac"))
    assert (folder / "assumptions" / "aaa_rhapsido.csv").read_bytes() == seed
    assert (folder / "local_changes.ndjson").exists() and (folder / "local_edits.csv").exists()
    # And the run brings the model into its book, once.
    run_path, run = _book(tmp_path / "run")
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "pending_acquisitions.csv", root)
    applied = OW.apply(run, folder, root)
    assert applied["models"] == {"model_rows": 1, "withdrawn_rows": 0}
    assert run.execute("SELECT value FROM assumptions WHERE asset_id = 10 AND key = 'pos'"
                       ).fetchone()[0] == 0.42
    assert OW.apply(run, folder, root)["models"]["model_rows"] == 0


def _travelling(folder_with):
    """An export that writes ``folder_with``'s entries, numbered so each push differs."""
    calls = []

    def export(folder, db_path=None):
        calls.append(1)
        (folder / "local_meta.json").write_text(json.dumps({"export": len(calls)}))
        folder_with(folder)
        return {"changes": 3, "edits": 2, "registers": 1, "models": 1}
    return export


def test_what_is_neither_a_file_nor_a_folder_stays_behind_and_is_named(tmp_path, monkeypatch):
    (tmp_path / "private.txt").write_text("a file the travelling folder must not carry")

    def entries(folder):
        (folder / "assumptions" / "empty").mkdir(parents=True)
        (folder / "assumptions" / "aaa_x.csv").write_text("ticker\n")
        os.mkfifo(folder / "assumptions" / "pipe")
        (folder / "elsewhere").symlink_to(tmp_path / "private.txt")
    monkeypatch.setattr(OW, "export", _travelling(entries))
    repo, remote = _repo(tmp_path)
    got = OW.push(repo)
    assert got["pushed"] is True and got["skipped"] == ["assumptions/pipe", "elsewhere"]
    listed = _git_out(remote, "ls-tree", "-r", "--name-only", "mac-edits").decode().split()
    assert listed == ["data/mac/assumptions/aaa_x.csv", "data/mac/local_meta.json"]
    # The watch's line says what stayed behind.
    monkeypatch.setattr(OW, "travel_on", lambda: True)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert OW.maybe_push({}, 1e9, repo) == (
        "travel: pushed 3 decisions, 2 edits and 1 register rows to mac-edits, with 1 "
        "acquired model; left out 2, neither a file nor a folder: assumptions/pipe, elsewhere")


def test_a_failed_push_logs_gits_own_words(tmp_path, monkeypatch):
    """The 53 lines of 2026-12-21 to 2026-12-24 were the exception's text cut at 160
    characters, the command and no word from git, so the fault took a read of the code."""
    # The fault itself, as git words it.
    folder = tmp_path / "travel"
    (folder / "assumptions").mkdir(parents=True)
    repo, remote = _repo(tmp_path)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        OW._git(repo, "hash-object", "-w", str(folder / "assumptions"))
    said = OW.failure(caught.value)
    assert said.startswith("git hash-object exited 128: fatal: Unable to add ")
    assert said.endswith("assumptions to database")
    # A push the remote refuses: its words and git's reach the watch's line.
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'mac-edits is closed for the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    monkeypatch.setattr(OW, "export", _travelling(lambda folder: None))
    monkeypatch.setattr(OW, "travel_on", lambda: True)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    line = OW.maybe_push({}, 1e9, repo)
    assert line.startswith("travel: not pushed: git push exited 1: remote: mac-edits is closed")
    assert "pre-receive hook declined" in line and "failed to push some refs" in line
    # Long words keep their start and their end, and the line stays one line.
    long = subprocess.CalledProcessError(
        1, ["git", "-C", "/x", "push"],
        stderr=b"remote: the reason\n" + b"progress\n" * 200 + b"error: what failed\n")
    said = OW.failure(long)
    assert said.startswith("git push exited 1: remote: the reason")
    assert said.endswith("error: what failed") and "\n" not in said
    assert len(said) < OW.LINE_CHARS + 40


HOOKS = pathlib.Path(__file__).resolve().parents[2] / "githooks"


def _hooked(repo, tmp_path, monkeypatch):
    """The repository's own pre-push hook on ``repo``, as on the Mac, with a `make` that
    fails loudly: a test that reaches the suite fails on its words."""
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(HOOKS)], check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "make").write_text("#!/bin/sh\necho 'the suite would have run' >&2\nexit 3\n")
    (bin_dir / "make").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


def test_another_fetch_in_the_checkout_does_not_move_the_parent(tmp_path, monkeypatch):
    """2026-12-26, 20:33 UTC. The push fetched mac-edits and read its parent from
    FETCH_HEAD; another fetch in the same checkout wrote main's tip there in between. The
    commit was built on main, git refused it as no fast-forward before the hook ran, the
    hook was handed no ref, read that as "not a data/mac push" and ran the whole suite
    inside the watch for 27 minutes. mac-edits did not move for a day."""
    monkeypatch.setattr(OW, "export", _travelling(lambda folder: None))
    repo, remote = _repo(tmp_path)
    subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "HEAD:refs/heads/main"],
                   check=True)
    main = _git_out(repo, "rev-parse", "HEAD").strip()
    first = OW.push(repo)
    assert first["pushed"] is True
    _hooked(repo, tmp_path, monkeypatch)
    real = OW._git

    def racing(where, *args, **kwargs):
        out = real(where, *args, **kwargs)
        if args[0] == "fetch":           # the other fetch lands straight after this one
            subprocess.run(["git", "-C", str(where), "fetch", "-q", "origin", "main"], check=True)
        return out
    monkeypatch.setattr(OW, "_git", racing)
    second = OW.push(repo)
    # The race did happen: FETCH_HEAD names main, as it did that evening.
    assert _git_out(repo, "rev-parse", "FETCH_HEAD").strip() == main
    assert second["pushed"] is True
    assert _git_out(remote, "rev-parse", "mac-edits").strip().decode() == second["commit"]
    assert _git_out(remote, "rev-parse", "mac-edits^").strip().decode() == first["commit"]
    # The push's own fetch leaves FETCH_HEAD to others: it holds what the last one wrote.
    monkeypatch.setattr(OW, "_git", real)
    third = OW.push(repo)
    assert third["pushed"] is True
    assert _git_out(repo, "rev-parse", "FETCH_HEAD").strip() == main
    assert _git_out(remote, "rev-parse", "mac-edits^").strip().decode() == second["commit"]


def test_a_remote_that_cannot_be_asked_builds_nothing(tmp_path, monkeypatch):
    """A fetch that failed used to be read as "the branch does not exist yet", and the
    answer was a commit with no parent, pushed at a branch that had one. No answer from
    the remote is now no push: the hour is skipped and the line says why."""
    monkeypatch.setattr(OW, "export", _travelling(lambda folder: None))
    repo, remote = _repo(tmp_path)
    first = OW.push(repo)
    assert first["pushed"] is True
    real, ran = OW._git, []

    def deaf(where, *args, **kwargs):
        ran.append(args[0])
        if args[0] in ("ls-remote", "fetch"):
            raise subprocess.CalledProcessError(
                128, ["git", "-C", str(where), *args],
                stderr=b"fatal: unable to access the remote\n")
        return real(where, *args, **kwargs)
    monkeypatch.setattr(OW, "_git", deaf)
    with pytest.raises(subprocess.CalledProcessError):
        OW.push(repo)
    assert "commit-tree" not in ran and "push" not in ran
    monkeypatch.setattr(OW, "travel_on", lambda: True)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert OW.maybe_push({}, 1e9, repo) == (
        "travel: not pushed: git ls-remote exited 128: fatal: unable to access the remote")
    assert _git_out(remote, "rev-parse", "mac-edits").strip().decode() == first["commit"]
    # The remote answers again: the next push builds on what is there.
    monkeypatch.setattr(OW, "_git", real)
    again = OW.push(repo)
    assert again["pushed"] is True
    assert _git_out(remote, "rev-parse", "mac-edits^").strip().decode() == first["commit"]


def test_a_branch_that_moved_is_refused_and_the_suite_is_not_run(tmp_path, monkeypatch):
    """The push names the parent it built on. Where the branch moved after the fetch, the
    remote keeps what it has, git hands the hook no ref, and the hook runs nothing."""
    monkeypatch.setattr(OW, "export", _travelling(lambda folder: None))
    repo, remote = _repo(tmp_path)
    first = OW.push(repo)
    _hooked(repo, tmp_path, monkeypatch)
    real = OW._git

    def overtaken(where, *args, **kwargs):
        if args[0] == "push":            # another writer gets there first
            tree = _git_out(remote, "rev-parse", "mac-edits^{tree}").strip().decode()
            other = subprocess.run(
                ["git", "-C", str(remote), "-c", "user.name=t", "-c", "user.email=t@example.test",
                 "commit-tree", tree, "-p", first["commit"], "-m", "another writer"],
                capture_output=True, check=True).stdout.strip().decode()
            subprocess.run(["git", "-C", str(remote), "update-ref", "refs/heads/mac-edits",
                            other], check=True)
            overtaken.other = other
        return real(where, *args, **kwargs)
    monkeypatch.setattr(OW, "_git", overtaken)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        OW.push(repo)
    said = OW.failure(caught.value)
    assert said.startswith("git push exited 1:") and "stale info" in said
    assert "the suite would have run" not in said
    assert _git_out(remote, "rev-parse", "mac-edits").strip().decode() == overtaken.other


def test_the_hook_runs_nothing_when_git_sends_it_no_ref(tmp_path, monkeypatch):
    """git calls the hook with no line where it has refused every ref itself or the remote
    already holds them. Nothing will be sent, so there is nothing to test; any ref that
    will be sent still runs the suite."""
    repo, _ = _repo(tmp_path)
    _hooked(repo, tmp_path, monkeypatch)
    hook = str(HOOKS / "pre-push")
    none = subprocess.run([hook, "origin", "x"], cwd=repo, input=b"", capture_output=True)
    assert none.returncode == 0
    assert b"no ref to send" in none.stdout and b"would have run" not in none.stderr
    head = _git_out(repo, "rev-parse", "HEAD").strip().decode()
    line = f"refs/heads/work {head} refs/heads/work {'0' * 40}\n".encode()
    one = subprocess.run([hook, "origin", "x"], cwd=repo, input=line, capture_output=True)
    assert one.returncode == 1 and b"the suite would have run" in one.stderr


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


def test_the_macs_copy_of_fdas_feeds_travels_and_the_run_reads_it(tmp_path, monkeypatch):
    # From 2026-12-10 fda.gov refused the scheduled run its three press feeds while the
    # Mac read them, and the published book stored no FDA item for 17 runs.
    import urllib.error
    import conditional
    from fetchers import news_fda as NF
    from test_news_fda import BODIES, _answering, _refused, _seed
    for name in ("ER_MAC_EDITS_DIR", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    log = tmp_path / "logs" / "watch.ndjson"
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(log))
    # The Mac reads the feeds, keeps them, and its export carries the copy.
    _answering(monkeypatch, {name: BODIES[name] for name in NF.FEEDS})
    mac_db = tmp_path / "mac.db"
    _seed(mac_db)
    NF.NewsFdaFetcher(mac_db).fetch()
    monkeypatch.setattr(OW, "carry_orange_book", lambda folder, *a, **k: False)
    mac_path, _ = _book(tmp_path / "mac")
    folder = tmp_path / "travel"
    assert OW.export(folder, mac_path)["fda_feeds"] == 3
    assert json.loads((folder / OW.FDA_FEEDS).read_text()) == json.loads(
        (log.parent / OW.FDA_FEEDS).read_text())
    # The run, refused every feed, reads the copy that travelled.
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("ER_MAC_EDITS_DIR", str(folder))
    _answering(monkeypatch, {name: _refused(name) for name in NF.FEEDS})
    run_db = tmp_path / "run.db"
    _seed(run_db)
    result = NF.NewsFdaFetcher(run_db).run()
    assert result.errors == [] and result.rows_fetched == 4
    assert [n.split(":")[0] for n in result.notes] == list(NF.FEEDS)
    assert all("so the Mac's copy of the feed, read " in n for n in result.notes)
    # The runner's own export carries nothing of FDA's: its folder is not the Mac's.
    assert OW.export(tmp_path / "runner_travel", mac_path)["fda_feeds"] == 0


def test_only_fdas_three_feeds_with_a_body_travel(tmp_path):
    cache, folder = tmp_path / "fda_feeds.json", tmp_path / "travel"
    folder.mkdir()
    assert OW.carry_fda_feeds(folder, cache) == 0                    # nothing kept yet
    cache.write_text("not json")
    assert OW.carry_fda_feeds(folder, cache) == 0
    assert not (folder / OW.FDA_FEEDS).exists()
    cache.write_text(json.dumps({
        "fda_press": {"url": "u", "read_at": "2026-12-26T08:16:02Z", "body": "<rss/>"},
        "fda_drugs": {"url": "u", "read_at": "2026-12-26T08:16:02Z", "body": ""},
        "somewhere_else": {"url": "u", "read_at": "2026-12-26T08:16:02Z", "body": "<rss/>"}}))
    assert OW.carry_fda_feeds(folder, cache) == 1
    assert list(json.loads((folder / OW.FDA_FEEDS).read_text())) == ["fda_press"]
