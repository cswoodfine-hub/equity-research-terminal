"""The daily pulse's files read into news, the change feed and the sector feed. The
fixture is invented test data in the file's shape (example.com links), since it covers
the cases a real briefing may or may not carry; no network."""

import datetime as dt
import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

import db
import main
import materiality
import pulse
import seed
from fetchers import news_pulse
from fetchers.news_pulse import PulseNewsFetcher

FIXTURES = Path(__file__).parent / "fixtures" / "pulse"
TODAY = dt.date(2026, 10, 30)


def _payload():
    return json.loads((FIXTURES / "2026-10-30.json").read_text())


def test_items_need_a_link_and_dates_are_checked():
    got, problems = pulse.parse(_payload(), "2026-10-30.json")
    assert [i["url"].rsplit("/", 1)[1] for i in got["items"]] == [
        "lilly-testco", "roche-regeneron", "merck-kgaa", "privateco", "vertex"]
    assert problems == ["2026-10-30.json item 4: no headline or no link"]
    by = {i["url"].rsplit("/", 1)[1]: i for i in got["items"]}
    # A source dated after the briefing is a misread date.
    assert by["privateco"]["published"] is None
    assert by["vertex"]["tier"] is None and by["vertex"]["kind"] == "other"
    # A file whose date is not its name is refused whole.
    assert pulse.parse(_payload(), "2026-10-31.json")[0] is None
    assert pulse.date_of("notes.json") is None


def _book(tmp_path):
    path = tmp_path / "p.db"
    db.init(path)
    seed.load_companies(path)
    folder = tmp_path / "pulse"
    folder.mkdir()
    shutil.copy(FIXTURES / "2026-10-30.json", folder)
    return path, folder


def _run(path, folder):
    fetcher = PulseNewsFetcher(path, folder=folder, today=TODAY)
    rows = fetcher.normalise(fetcher.fetch())
    return fetcher.upsert(rows)


def test_every_item_reaches_news_and_universe_ones_reach_the_feed(tmp_path):
    path, folder = _book(tmp_path)
    result = _run(path, folder)
    assert result.rows_fetched == 5 and result.errors == []
    assert result.notes == ["pulse: 5 new items from 1 briefings",
                            "2026-10-30.json item 4: no headline or no link"]
    conn = db.get_connection(path)
    news = {r["url"].rsplit("/", 1)[1]: r["ticker"] for r in conn.execute(
        "SELECT n.url, c.ticker FROM news n LEFT JOIN companies c ON c.id = n.company_id"
        " WHERE n.source = 'pulse'")}
    # Private rounds and companies outside the universe stay in, with no company.
    assert news == {"lilly-testco": "LLY", "roche-regeneron": "ROG", "merck-kgaa": None,
                    "privateco": None, "vertex": "VRTX"}
    # Merck KGaA is not Merck & Co: names are matched whole.
    changes = sorted((r["entity_key"].split("|")[0], r["change_type"], r["significance"])
                     for r in conn.execute("SELECT * FROM changes"))
    assert changes == [("LLY", "pulse_deal", "high"), ("REGN", "pulse_deal", "medium"),
                       ("ROG", "pulse_deal", "medium"), ("VRTX", "pulse_other", "low")]
    assert materiality.change_reason("pulse_deal") == "daily pulse (AI summary), deal"
    # The same file read again adds nothing, and still counts what it holds.
    again = _run(path, folder)
    assert again.rows_fetched == 5 and again.notes == []
    assert conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0] == 4


def test_an_old_briefing_reaches_news_but_not_the_feed(tmp_path):
    path, folder = _book(tmp_path)
    fetcher = PulseNewsFetcher(path, folder=folder, today=TODAY + dt.timedelta(days=30))
    fetcher.upsert(fetcher.normalise(fetcher.fetch()))
    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM news WHERE source = 'pulse'").fetchone()[0] == 5
    assert conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0] == 0


def test_a_pulse_with_nothing_new_is_not_quiet_but_one_that_stopped_is(tmp_path):
    """Five runs to 2026-11-27 read the pulse as quiet while it arrived every weekday:
    the briefings had been copied and read already, and the count was of writes. The
    count is of the items in recent briefings, so a stopped pulse still reads as quiet."""
    path, folder = _book(tmp_path)
    _run(path, folder)
    for days, held in ((0, 5), (news_pulse.RECENT_DAYS, 5), (news_pulse.RECENT_DAYS + 1, 0)):
        fetcher = PulseNewsFetcher(path, folder=folder, today=TODAY + dt.timedelta(days=days))
        assert fetcher.upsert(fetcher.normalise(fetcher.fetch())).rows_fetched == held


def test_a_changed_file_is_read_again_and_updates_its_items(tmp_path):
    path, folder = _book(tmp_path)
    _run(path, folder)
    payload = _payload()
    payload["items"][0]["tier"] = 2
    (folder / "2026-10-30.json").write_text(json.dumps(payload))
    again = _run(path, folder)                              # updated, not new
    assert again.rows_fetched == 5
    assert again.notes == ["pulse: 0 new items from 1 briefings",
                           "2026-10-30.json item 4: no headline or no link"]
    conn = db.get_connection(path)
    assert conn.execute("SELECT tier FROM pulse_items WHERE url LIKE '%lilly-testco'"
                        ).fetchone()[0] == 2


def test_the_sector_feed_and_both_companies_of_a_deal(tmp_path, monkeypatch):
    path, folder = _book(tmp_path)
    _run(path, folder)
    monkeypatch.setattr(db, "DB_PATH", path)
    client = TestClient(main.app)
    got = client.get("/pulse?days=100000").json()
    assert got["label"] == "Daily pulse (AI summary)"
    assert got["reads"][0]["read"].startswith("A test briefing")
    assert [i["tier"] for i in got["items"]] == [1, 2, 2, 3, None]
    assert got["items"][1]["tickers"] == ["ROG", "REGN"]
    assert got["items"][3]["companies"] == ["Privateco"]
    # Regeneron is the second company of a deal stored under Roche, and still sees it.
    regn = client.get("/companies/REGN/news").json()["news"]
    assert [n["url"] for n in regn if n["source"] == "pulse"] == [
        "https://news.example.com/roche-regeneron"]
    rog = client.get("/companies/ROG/news").json()["news"]
    assert sum(n["url"].endswith("roche-regeneron") for n in rog) == 1


def test_what_changed_prints_the_item_as_written_and_dated_by_its_article(tmp_path,
                                                                          monkeypatch):
    path, folder = _book(tmp_path)
    _run(path, folder)
    monkeypatch.setattr(db, "DB_PATH", path)
    feed = TestClient(main.app).get("/changes").json()
    lilly = next(i for i in feed if i.get("change_type") == "pulse_deal"
                 and i["ticker"] == "LLY")
    assert lilly["headline"] == "LLY Lilly agrees to buy Testco Bio for $2.1bn"
    assert lilly["reason"] == "daily pulse (AI summary), deal"
    assert lilly["date"].startswith("2026-10-29")
    regn = next(i for i in feed if i.get("change_type") == "pulse_deal"
                and i["ticker"] == "REGN")
    assert regn["date"].startswith("2026-10-29")


def test_the_panel_names_its_source_and_folds_older_briefings():
    import ast
    import html
    import re
    import sys
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "frontend"))
    app = root / "frontend" / "streamlit_app.py"
    tree = ast.parse(app.read_text(), feature_version=(3, 9))
    keep = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name in ("_pulse_html", "html_escape"))
            or (isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == "_PULSE_TIERS" for t in n.targets))]
    space = {"html": html, "re": re}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(app), "exec"), space)
    got = {"reads": [{"pulse_date": "2026-10-30", "read": "Risk-on & <busy>."}],
           "items": [
               {"pulse_date": "2026-10-30", "tier": 1, "kind": "deal",
                "headline": "Lilly agrees to buy Testco", "detail": "$1.5bn upfront",
                "url": "https://news.example.com/a", "tickers": ["LLY"],
                "companies": ["Eli Lilly", "Testco"]},
               {"pulse_date": "2026-10-30", "tier": 3, "kind": "financing",
                "headline": "Privateco raises $120m", "detail": None,
                "url": "https://news.example.com/b", "tickers": [],
                "companies": ["Privateco"]},
               {"pulse_date": "2026-10-29", "tier": 2, "kind": "other",
                "headline": "Older item", "url": "https://news.example.com/c",
                "tickers": [], "companies": []}]}
    markup = space["_pulse_html"](got)
    assert "Risk-on &amp; &lt;busy&gt;." in markup
    assert 'href="https://news.example.com/a"' in markup and ">T1<" in markup
    # A private round with no covered company still shows, under its own name.
    assert "Privateco raises $120m" in markup and ">Privateco · financing<" in markup
    # The older briefing is folded.
    assert '<details class="pt-more"><summary>2026-10-29 · 1 item<' in markup
    assert space["_pulse_html"]({"items": []}) == ""


def _git(cwd, *args):
    import subprocess
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_a_clone_with_no_folder_copies_the_briefings_from_the_branch(tmp_path, monkeypatch):
    """A clone of main has no data/pulse: the files live only on the pulse branch, so a
    refresh on the analyst's machine read nothing. With no folder the fetcher copies them
    from the branch first, and a file already copied is left as it is."""
    import shutil as _sh
    if not _sh.which("git"):
        import pytest
        pytest.skip("git not installed")
    from fetchers import news_pulse
    origin, work, clone = tmp_path / "origin.git", tmp_path / "work", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    _git(tmp_path, "init", "-q", str(work))
    _git(work, "checkout", "-q", "-b", news_pulse.BRANCH)
    (work / "data" / "pulse").mkdir(parents=True)
    _sh.copy(FIXTURES / "2026-10-30.json", work / "data" / "pulse")
    (work / "data" / "pulse" / "README.md").write_text("not a briefing")
    _git(work, "add", ".")
    _git(work, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "p")
    _git(work, "push", "-q", str(origin), news_pulse.BRANCH)
    _git(tmp_path, "clone", "-q", str(origin), str(clone))

    monkeypatch.setenv("ER_PULSE_FROM_BRANCH", "1")
    dest = tmp_path / "cache" / "pulse"
    assert news_pulse.from_branch(dest, repo=clone) == []
    assert sorted(p.name for p in dest.iterdir()) == ["2026-10-30.json"]
    assert (dest / "2026-10-30.json").read_bytes() == \
        (FIXTURES / "2026-10-30.json").read_bytes()
    # The fetch leaves FETCH_HEAD alone: in the app's checkout it runs at every start,
    # beside whoever else is fetching there (the travel push read it until 2026-12-27).
    assert not (clone / ".git" / "FETCH_HEAD").exists()

    # Read through the fetcher as a refresh would: no folder given, none in the repo.
    path, _ = _book(tmp_path)
    monkeypatch.delenv("ER_PULSE_DIR", raising=False)
    monkeypatch.setattr(news_pulse, "DEFAULT_DIR", tmp_path / "absent")
    monkeypatch.setattr(news_pulse, "BRANCH_DIR", dest)
    monkeypatch.setattr(news_pulse, "REPO_DIR", clone)
    fetcher = PulseNewsFetcher(path, today=TODAY)
    result = fetcher.upsert(fetcher.normalise(fetcher.fetch()))
    assert result.rows_fetched == 5

    # A briefing committed since is read by the next fetch, from the branch's own ref.
    _sh.copy(FIXTURES / "2026-10-30.json", work / "data" / "pulse" / "2026-10-31.json")
    _git(work, "add", ".")
    _git(work, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "q")
    _git(work, "push", "-q", str(origin), news_pulse.BRANCH)
    assert news_pulse.from_branch(dest, repo=clone) == []
    assert sorted(p.name for p in dest.iterdir()) == ["2026-10-30.json", "2026-10-31.json"]
    assert not (clone / ".git" / "FETCH_HEAD").exists()


def test_a_branch_that_cannot_be_reached_is_a_note_not_a_failure(tmp_path, monkeypatch):
    """No remote, no network, no git: the copy already there is read and the run says
    why nothing new came, in a note rather than an error."""
    from fetchers import news_pulse
    monkeypatch.setenv("ER_PULSE_FROM_BRANCH", "1")

    def no_git(*a, **k):
        raise FileNotFoundError("git")

    problems = news_pulse.from_branch(tmp_path / "dest", repo=tmp_path, run=no_git)
    assert len(problems) == 1 and "could not copy" in problems[0]

    class Failed:
        returncode, stdout, stderr = 1, "", "fatal: no remote"

    problems = news_pulse.from_branch(tmp_path / "dest", repo=tmp_path,
                                      run=lambda *a, **k: Failed())
    assert "could not fetch" in problems[0] and "no origin/" in problems[1]


def test_the_suite_never_fetches_the_branch(monkeypatch):
    from fetchers import news_pulse
    called = []
    assert news_pulse.from_branch(run=lambda *a, **k: called.append(a)) == []
    assert called == []
