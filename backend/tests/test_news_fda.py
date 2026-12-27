"""FDA announcement feeds: parsing, conservative company matching, and the fetcher
storing matched items in the news table. No network."""

import json
import urllib.error
from pathlib import Path

import pytest

import conditional
import db
import rssfeed
import seed
from fetchers import news_fda
from fetchers.news_fda import NewsFdaFetcher

_FIX = Path(__file__).resolve().parent / "fixtures"
_PRESS = (_FIX / "fda_press.xml").read_text()


# --- parsing --------------------------------------------------------------
def test_parse_feed_reads_items_and_dates():
    items = rssfeed.parse_feed(_PRESS)
    assert len(items) == 3
    first = items[0]
    assert first["title"].startswith("FDA Approves New Eli Lilly")
    assert first["published"] == "2026-07-17"          # RFC 822 -> ISO, tz stripped
    assert first["url"].endswith("lilly-t2d")


def test_parse_feed_bad_xml_is_empty():
    assert rssfeed.parse_feed("<not xml") == []


# --- matching -------------------------------------------------------------
def test_company_tokens_drop_generic_words():
    tokens = rssfeed.company_tokens("Eli Lilly and Company", "LLY", ["Zepbound"])
    assert "LLY" in tokens and "Lilly" in tokens and "Zepbound" in tokens
    assert "Company" not in tokens and "and" not in tokens   # too generic


def test_match_is_by_word_boundary_not_substring():
    token_map = {1: ["Bayer"]}
    assert rssfeed.match_company("Bayer reports data", token_map) == 1
    assert rssfeed.match_company("the taxpayer meeting", token_map) is None


def test_match_finds_a_brand():
    token_map = {7: ["Vertex", "Casgevy"]}
    assert rssfeed.match_company("Casgevy gains an indication", token_map) == 7


def test_generic_brand_words_are_not_match_tokens():
    # The product-revenue parser turns 10-K segment rows into stray brand names.
    # A company must not bind to a press release just because it says "general".
    tokens = rssfeed.company_tokens("Johnson & Johnson", "JNJ",
                                    ["GENERAL", "Influenza", "Darzalex"])
    assert "Darzalex" in tokens                 # a real coined brand survives
    assert "GENERAL" not in tokens and "Influenza" not in tokens
    token_map = {6: tokens}
    assert rssfeed.match_company(
        "M15 General Principles for Model-Informed Drug Development", token_map) is None
    assert rssfeed.match_company("Darzalex gains an indication", token_map) == 6


def test_multi_word_brand_labels_are_dropped_not_guessed():
    # The product-revenue parser writes revenue-line labels into brand_name. There is
    # no safe way to know which word is the brand, so the whole label is dropped rather
    # than leak a common word like "Children" or "Liver" as a match token.
    tokens = rssfeed.company_tokens("Johnson & Johnson", "JNJ",
                                    ["Children'S Allegra Allergy", "Tzield"])
    assert "Tzield" in tokens                         # a lone coined brand survives
    assert not any(t in tokens for t in ("Children", "Allegra", "Allergy"))
    assert rssfeed.match_company(
        "FDA approves a therapy for young children", {6: tokens}) is None


# --- fetcher --------------------------------------------------------------
def _seed(db_file):
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    vid = conn.execute("SELECT id FROM companies WHERE ticker='VRTX'").fetchone()[0]
    conn.execute("INSERT INTO assets (owner_company_id, brand_name, is_marketed)"
                 " VALUES (?, 'Casgevy', 1)", (vid,))
    conn.commit()
    conn.close()


def test_fetcher_matches_items_to_companies_and_keeps_the_rest(tmp_path):
    db_file = tmp_path / "t.db"
    _seed(db_file)
    fetcher = NewsFdaFetcher(db_file)
    raw = [{**it, "feed": "fda_press"} for it in rssfeed.parse_feed(_PRESS)]
    rows = fetcher.normalise(raw)
    fetcher.upsert(rows)

    conn = db.get_connection(db_file)
    try:
        news = {r["url"].split("/")[-1]: r for r in conn.execute(
            "SELECT n.url, n.source, n.title, c.ticker FROM news n"
            " LEFT JOIN companies c ON c.id = n.company_id")}
    finally:
        conn.close()
    assert news["lilly-t2d"]["ticker"] == "LLY"          # matched by name
    assert news["casgevy-peds"]["ticker"] == "VRTX"      # matched by brand (a CBER product)
    assert news["registration"]["ticker"] is None        # named nobody, still kept
    assert news["lilly-t2d"]["source"] == "fda_press"


def test_upsert_is_idempotent_on_the_url(tmp_path):
    db_file = tmp_path / "t.db"
    _seed(db_file)
    fetcher = NewsFdaFetcher(db_file)
    raw = [{**it, "feed": "fda_press"} for it in rssfeed.parse_feed(_PRESS)]
    fetcher.upsert(fetcher.normalise(raw))
    fetcher.upsert(fetcher.normalise(raw))               # twice
    conn = db.get_connection(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM news").fetchone()[0] == 3
    finally:
        conn.close()


# --- what fda.gov answered, and the Mac's copy where it refuses the run ----------------
# From 2026-12-10 fda.gov answered the scheduled run's requests for the three feeds at
# once and with nothing a feed parses, and fetch passed over each failure: 17 runs to
# 2026-12-26 stored no item and snapshotted {"items": 0, "fetch_kind": "live"}.



def _feed(*items):
    """An RSS body of (title, slug, pubDate) items."""
    body = "".join(f"<item><title>{t}</title><link>https://www.fda.gov/news/{slug}</link>"
                   f"<pubDate>{d}</pubDate><description>{t}</description></item>"
                   for t, slug, d in items)
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>'
            f"<title>FDA</title>{body}</channel></rss>")


BODIES = {
    "fda_press": _feed(("FDA Approves New Eli Lilly Treatment for Adults", "press-lilly",
                        "Tue, 22 Dec 2026 12:00:00 EST")),
    "fda_drugs": _feed(("Novel Drug Approvals for 2026", "drugs-novel",
                        "Mon, 21 Dec 2026 09:00:00 EST"),
                       ("Drug Shortages Update", "drugs-shortage",
                        "Fri, 18 Dec 2026 09:00:00 EST")),
    "fda_safety": _feed(("Early Alert: a Device Correction", "safety-alert",
                         "Tue, 22 Dec 2026 00:00:00 EST")),
}
REFUSED = "HTTP Error 404: Not Found"


def _refused(name):
    return urllib.error.HTTPError(news_fda.FEEDS[name], 404, "Not Found", None, None)


def _answering(monkeypatch, answers):
    """conditional.get answering each feed's address from ``answers``, by feed: a body,
    None (a 304) or an exception raised. Returns the headers each request was sent."""
    by_url = {news_fda.FEEDS[name]: got for name, got in answers.items()}
    sent = []

    def get(url, headers, timeout, validators=None, opener=None):
        sent.append(dict(headers))
        got = by_url[url]
        if isinstance(got, BaseException):
            raise got
        return got.encode() if isinstance(got, str) else got
    monkeypatch.setattr(conditional, "get", get)
    return sent


def _snapshot(db_file):
    conn = db.get_connection(db_file)
    try:
        return json.loads(conn.execute(
            "SELECT payload FROM snapshots WHERE source = 'regulatory_news'"
            " ORDER BY id DESC LIMIT 1").fetchone()[0])
    finally:
        conn.close()


@pytest.fixture
def fda_book(tmp_path, monkeypatch):
    for name in ("ER_MAC_EDITS_DIR", "GITHUB_ACTIONS"):
        monkeypatch.delenv(name, raising=False)
    db_file = tmp_path / "t.db"
    _seed(db_file)
    return db_file


def test_a_refused_feed_is_named_in_the_snapshot_and_the_notes(fda_book, monkeypatch):
    sent = _answering(monkeypatch, {"fda_press": BODIES["fda_press"],
                                    "fda_drugs": BODIES["fda_drugs"],
                                    "fda_safety": _refused("fda_safety")})
    result = NewsFdaFetcher(fda_book).run()
    assert result.errors == [] and result.rows_fetched == 3   # one dead feed fails nothing
    snap = _snapshot(fda_book)
    assert snap["fetch_kind"] == "live" and snap["items"] == 3
    assert snap["feeds"] == {
        "fda_press": {"status": 200, "items": 1},
        "fda_drugs": {"status": 200, "items": 2},
        "fda_safety": {"status": 404, "error": REFUSED, "items": 0}}
    assert result.notes == [f"fda_safety: fda.gov answered '{REFUSED}', so nothing was "
                            "read from it"]
    # Each feed asked once, with the one header: a refusal is not worked around.
    assert sent == [{"User-Agent": news_fda._USER_AGENT}] * 3


def test_every_feed_refused_with_nothing_to_stand_in_is_an_error_naming_each(
        fda_book, monkeypatch, tmp_path):
    _answering(monkeypatch, {name: _refused(name) for name in news_fda.FEEDS})
    result = NewsFdaFetcher(fda_book).run()
    named = "; ".join(f"{name}: fda.gov answered '{REFUSED}'" for name in news_fda.FEEDS)
    assert result.errors == [f"regulatory_news: {named}"] and result.rows_fetched == 0
    snap = _snapshot(fda_book)
    assert "items" not in snap                     # not a live read of nothing
    assert snap["fetch_kind"] == "error" and snap["error"] == f"FeedsUnread: {named}"
    assert snap["feeds"]["fda_drugs"] == {"status": 404, "error": REFUSED, "items": 0}
    # On the runner, the Mac's folder holding no copy is said too.
    folder = tmp_path / "mac"
    folder.mkdir()
    monkeypatch.setenv("ER_MAC_EDITS_DIR", str(folder))
    assert NewsFdaFetcher(fda_book).run().errors == [
        f"regulatory_news: {named}; the Mac's folder held no copy of them"]


def test_a_page_sent_with_a_200_is_not_read_as_an_empty_feed(fda_book, monkeypatch):
    page = "<html><body>Access Denied</body></html>"
    _answering(monkeypatch, {name: page for name in news_fda.FEEDS})
    result = NewsFdaFetcher(fda_book).run()
    said = f"fda.gov answered with a page that is not a feed ({len(page)} bytes)"
    assert result.errors == ["regulatory_news: " + "; ".join(
        f"{name}: {said}" for name in news_fda.FEEDS)]
    # A feed with no items is a feed: read, nothing in it, no error.
    empty = '<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>'
    _answering(monkeypatch, {name: empty for name in news_fda.FEEDS})
    result = NewsFdaFetcher(fda_book).run()
    assert result.errors == [] and _snapshot(fda_book)["feeds"]["fda_press"] == {
        "status": 200, "items": 0}


def test_where_fda_refuses_the_run_the_macs_copy_stands_in_and_says_so(
        fda_book, monkeypatch, tmp_path):
    folder = tmp_path / "mac"
    folder.mkdir()
    (folder / "fda_feeds.json").write_text(json.dumps({
        name: {"url": news_fda.FEEDS[name], "read_at": "2026-12-26T08:16:02Z",
               "body": BODIES[name]} for name in news_fda.FEEDS}))
    monkeypatch.setenv("ER_MAC_EDITS_DIR", str(folder))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    _answering(monkeypatch, {"fda_press": _refused("fda_press"),
                             "fda_drugs": _refused("fda_drugs"),
                             "fda_safety": _refused("fda_safety")})
    result = NewsFdaFetcher(fda_book).run()
    assert result.errors == [] and result.rows_fetched == 4
    snap = _snapshot(fda_book)
    assert snap["fetch_kind"] == "copy" and snap["items"] == 4
    assert snap["feeds"]["fda_drugs"] == {"status": 404, "error": REFUSED, "items": 2,
                                          "copy": "2026-12-26T08:16:02Z"}
    assert result.notes[0] == (
        f"fda_press: fda.gov answered '{REFUSED}', so the Mac's copy of the feed, read "
        "2026-12-26 08:16 UTC, was read (1 item, the newest dated 2026-12-22)")
    conn = db.get_connection(fda_book)
    try:
        rows = conn.execute("SELECT n.source, n.url, c.ticker FROM news n LEFT JOIN"
                            " companies c ON c.id = n.company_id ORDER BY n.url").fetchall()
        seen = {r[0] for r in conn.execute("SELECT seen_by FROM news_events")}
    finally:
        conn.close()
    assert [(r[0], r[1].rsplit("/", 1)[-1]) for r in rows] == [
        ("fda_drugs", "drugs-novel"), ("fda_drugs", "drugs-shortage"),
        ("fda_press", "press-lilly"), ("fda_safety", "safety-alert")]
    assert rows[2][2] == "LLY" and seen == {"refresh@runner"}
    # FDA answering one feed again: that feed is read live and the copy stands in for
    # the others alone.
    fresh = _feed(("FDA Approves Another Medicine", "press-new", "Sat, 26 Dec 2026 09:00:00 EST"))
    _answering(monkeypatch, {"fda_press": fresh, "fda_drugs": _refused("fda_drugs"),
                             "fda_safety": _refused("fda_safety")})
    result = NewsFdaFetcher(fda_book).run()
    snap = _snapshot(fda_book)
    assert snap["fetch_kind"] == "live" and snap["feeds"]["fda_press"] == {
        "status": 200, "items": 1}
    assert result.rows_fetched == 1 and len(result.notes) == 2


def test_the_mac_keeps_its_copy_only_when_a_feeds_items_change(tmp_path):
    path, url = tmp_path / "fda_feeds.json", news_fda.FEEDS["fda_drugs"]
    body = BODIES["fda_drugs"]
    assert news_fda.keep("fda_drugs", url, body, rssfeed.parse_feed(body), path=path,
                         now="2026-12-22T14:10:00Z")
    # The same items in another order, as FDA serves MedWatch: the copy stands.
    swapped = _feed(("Drug Shortages Update", "drugs-shortage", "Fri, 18 Dec 2026 09:00:00 EST"),
                    ("Novel Drug Approvals for 2026", "drugs-novel", "Mon, 21 Dec 2026 09:00:00 EST"))
    assert not news_fda.keep("fda_drugs", url, swapped, rssfeed.parse_feed(swapped),
                             path=path, now="2026-12-26T08:16:02Z")
    assert json.loads(path.read_text())["fda_drugs"] == {
        "url": url, "read_at": "2026-12-22T14:10:00Z", "items": 2, "body": body}
    # A new item: the copy is the new feed, dated when it was read.
    newer = _feed(("FDA Approves Another Medicine", "drugs-new", "Sat, 26 Dec 2026 09:00:00 EST"),
                  ("Novel Drug Approvals for 2026", "drugs-novel", "Mon, 21 Dec 2026 09:00:00 EST"))
    assert news_fda.keep("fda_drugs", url, newer, rssfeed.parse_feed(newer), path=path,
                         now="2026-12-26T08:16:02Z")
    held = json.loads(path.read_text())["fda_drugs"]
    assert held["read_at"] == "2026-12-26T08:16:02Z" and held["body"] == newer


def test_the_fetcher_keeps_what_the_mac_read_beside_the_watch_log(fda_book, monkeypatch, tmp_path):
    log = tmp_path / "logs" / "watch.ndjson"
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(log))
    _answering(monkeypatch, {name: BODIES[name] for name in news_fda.FEEDS})
    NewsFdaFetcher(fda_book).fetch()
    held = json.loads((log.parent / "fda_feeds.json").read_text())
    assert {name: got["body"] for name, got in held.items()} == BODIES
    assert {got["items"] for got in held.values()} == {1, 2}
    # The runner keeps nothing: its folder is not the Mac's.
    (log.parent / "fda_feeds.json").unlink()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    NewsFdaFetcher(fda_book).fetch()
    assert not (log.parent / "fda_feeds.json").exists()


def test_a_304_from_the_watch_is_an_unchanged_feed_not_a_refusal(fda_book, monkeypatch):
    _answering(monkeypatch, {name: None for name in news_fda.FEEDS})
    f = NewsFdaFetcher(fda_book)
    assert f.fetch() == [] and f._notes == []
    assert f._feeds == {name: {"status": 304, "items": 0} for name in news_fda.FEEDS}


def test_feeds_unread_for_the_network_alone_are_tried_again(fda_book, monkeypatch):
    from fetchers.base import _is_transient
    import socket
    # The resolver giving up (base.py's case), on every feed.
    down = {name: urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "try again"))
            for name in news_fda.FEEDS}
    _answering(monkeypatch, down)
    with pytest.raises(news_fda.FeedsUnread) as got:
        NewsFdaFetcher(fda_book).fetch()
    assert _is_transient(got.value)
    assert str(got.value).startswith("fda_press: fda.gov did not answer ('URLError: <urlopen")
    _answering(monkeypatch, {name: _refused(name) for name in news_fda.FEEDS})
    with pytest.raises(news_fda.FeedsUnread) as got:
        NewsFdaFetcher(fda_book).fetch()
    assert not _is_transient(got.value)            # a refusal means the same twice
