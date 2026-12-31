"""FDA announcement feeds: the layer around approvals and label changes.

One universe fetcher pulls the FDA press-release, drug, and MedWatch safety RSS
feeds, matches each item to a company by name or brand, and stores it in the news
table. It catches the announcement an approval or a supplement corroborates, and it
reaches the CBER products drugsfda cannot: a gene-therapy approval shows up here as a
press release even though it never appears in drugsfda.

EMA's CHMP opinions and first EU authorisations are read from its own feeds by
``news_ema.py`` (2026-12-09); an EU extension of indication is still left to the EPAR
data.

From 2026-12-10 fda.gov has answered the scheduled run's requests for these feeds at
once and with nothing a feed parses, while the Mac reads them: every run's read of the
three took under 1.2 s, against 1.1 s to 2.3 s for three feeds downloaded and parsed
before, and the same runs got HTTP 404 from fda.gov for the paragraph IV list and, from
2026-12-13, the Orange Book; one news pass, at 01:48Z on 2026-12-26, was answered. Each
feed's failure used to be passed over, so 17 runs to 2026-12-26 stored nothing and
recorded a live read of nothing. So each feed's answer is kept (``feeds`` in the
snapshot), and the Mac carries the feeds as it carries the Orange Book: what it reads
from each is kept beside the watch's log where the items changed (``keep``), travels in
the folder its decisions go up in (``one_writer.carry_fda_feeds``), and where fda.gov
refuses the run a feed, the run reads the Mac's copy of it and says so in its notes
with the copy's own date. A run that reads no feed and has no copy records an error
that names each feed and its answer. Do not vary headers to get past the refusal.
"""

from __future__ import annotations

import json
import sqlite3
import urllib.error

import conditional
import db
import events
import rssfeed
from fetchers.base import BaseFetcher, RefreshResult, _is_transient
import contact

SOURCE = "regulatory_news"
ENTITY_KEY = "fda"
TTL_SECONDS = 12 * 60 * 60
_USER_AGENT = contact.user_agent()
_TIMEOUT_S = 30

FEEDS = {
    "fda_press": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/"
                 "press-releases/rss.xml",
    "fda_drugs": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/"
                 "drugs/rss.xml",
    "fda_safety": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/"
                  "medwatch/rss.xml",
}


class FeedsUnread(Exception):
    """No feed answered with a feed and no copy of the Mac's stood in for one. The
    message names each feed and what fda.gov answered it."""


def _answer(exc: BaseException) -> tuple:
    """(status, words) for a request that failed: the HTTP status where fda.gov answered,
    in urllib's own words ("HTTP Error 404: Not Found"), or None and what failed."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code, str(exc)[:200]
    return None, f"{type(exc).__name__}: {exc}"[:200]


def _said(record: dict) -> str:
    """A feed's answer for a note: what fda.gov answered, or that it did not."""
    if record.get("status") == 200:
        return f"fda.gov answered with a page that is not a feed ({record['error']})"
    if record.get("status") is not None:
        return f"fda.gov answered '{record['error']}'"
    return f"fda.gov did not answer ('{record['error']}')"


# --- the Mac's copy of each feed -------------------------------------------------------

def copy_path():
    """Where this Mac keeps what it last read from each feed: beside the watch's log, as
    it keeps the Orange Book file (one_writer.carry_orange_book). None on the runner and
    where the log is off (the suite)."""
    import one_writer
    import watch_files
    if one_writer.on_runner():
        return None
    return watch_files.side_file(one_writer.FDA_FEEDS)


def _load(path) -> dict:
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def _same_items(items: list, body: str) -> bool:
    """Whether ``body`` holds these items, in any order."""
    def key(found):
        return {(i["url"], i["title"], i.get("published")) for i in found}
    return key(items) == key(rssfeed.parse_feed(body or ""))


def keep(source: str, url: str, text: str, items: list, path=None,
         now: str | None = None) -> bool:
    """Keep ``text``, a feed fda.gov answered this Mac with, as the Mac's copy of
    ``source``, where its items differ from the copy on hand. Whether the copy changed.

    The copy is written only when the items change, so its date is when the Mac read
    them and the folder that travels changes only when FDA's feed does. Read twice on
    2026-12-26, eight minutes apart, the press and drugs feeds came back byte for byte the
    same under new ETags and Last-Modified dates, and MedWatch with its 20 items in
    another order (items of one day carry one time). Soft: a failure to write keeps the
    last copy."""
    path = path if path is not None else copy_path()
    if path is None:
        return False
    held = _load(path) if path.exists() else {}
    was = held.get(source)
    if isinstance(was, dict) and was.get("url") == url and _same_items(items, was.get("body")):
        return False
    held[source] = {"url": url, "read_at": now or events.now(), "items": len(items),
                    "body": text}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(held, sort_keys=True), encoding="utf-8")
        part.replace(path)
    except OSError:
        return False
    return True


def macs_copy(folder=None) -> dict:
    """The Mac's copy of each feed, from the folder its decisions travel in
    (``one_writer.mac_dir``, the runner's ER_MAC_EDITS_DIR), or {} where there is none."""
    import one_writer
    folder = folder if folder is not None else one_writer.mac_dir()
    if folder is None:
        return {}
    return _load(folder / one_writer.FDA_FEEDS)


def _copy_date(read_at) -> str:
    """'2026-12-26 08:16 UTC' from the copy's stamp, or the stamp as written."""
    text = str(read_at or "")
    if len(text) >= 16 and text[10] == "T":
        return f"{text[:10]} {text[11:16]} UTC"
    return text or "on a date it does not give"


class NewsFdaFetcher(BaseFetcher):
    source = SOURCE
    ttl_seconds = TTL_SECONDS

    def __init__(self, db_path=None):
        super().__init__(db_path)
        # Each feed's answer this fetch ({"fda_press": {"status": 404, ...}}) and the
        # notes the run reports, set by ``fetch``.
        self._feeds: dict = {}
        self._notes: list = []

    @property
    def entity_key(self) -> str:
        return ENTITY_KEY

    def _token_map(self, conn) -> dict:
        companies = conn.execute(
            "SELECT id, ticker, name FROM companies").fetchall()
        brands = {}
        for row in conn.execute(
            "SELECT owner_company_id AS cid, brand_name FROM assets"
            " WHERE brand_name IS NOT NULL"):
            brands.setdefault(row["cid"], []).append(row["brand_name"])
        return {c["id"]: rssfeed.company_tokens(c["name"], c["ticker"],
                                                brands.get(c["id"], []))
                for c in companies}

    def fetch(self) -> list[dict]:
        """Each feed's items, from fda.gov or, where it refuses this run a feed, from the
        Mac's copy. One dead feed never fails the run; every feed dead with nothing to
        stand in for any raises ``FeedsUnread``, so the run records an error that names
        them rather than a live read of nothing."""
        self._feeds, self._notes = {}, []
        out, failed, copy, folder = [], [], None, None
        for source, url in FEEDS.items():
            try:
                # Handed validators by the watch, an unchanged feed answers 304
                # (conditional.py) and adds nothing.
                body = conditional.get(url, {"User-Agent": _USER_AGENT}, _TIMEOUT_S,
                                       conditional.of(self))
            except Exception as exc:                                # noqa: BLE001
                status, error = _answer(exc)
                failed.append(exc)
            else:
                if body is None:
                    self._feeds[source] = {"status": 304, "items": 0}
                    continue
                xml_text = body.decode("utf-8", "replace")
                items = rssfeed.parse_feed(xml_text)
                if items or rssfeed.is_feed(xml_text):
                    self._feeds[source] = {"status": 200, "items": len(items)}
                    out.extend({**item, "feed": source} for item in items)
                    keep(source, url, xml_text, items)
                    continue
                # A refusal can come as a page with a 200: it parses to no items, as an
                # empty feed would, and was read as one.
                status, error = 200, f"{len(body)} bytes"
            if copy is None:
                import one_writer
                folder = one_writer.mac_dir()
                copy = macs_copy(folder) if folder is not None else {}
            out.extend(self._stand_in(source, status, error, copy.get(source),
                                      folder is not None))
        if self._feeds and all(f.get("error") and "copy" not in f
                               for f in self._feeds.values()):
            said = "; ".join(f"{s}: {_said(f)}" for s, f in self._feeds.items())
            if folder is not None:
                said += "; the Mac's folder held no copy of them"
            # Tried again only where every failure was the network's, as base.py does.
            cause = failed[-1] if (len(failed) == len(self._feeds)
                                   and all(_is_transient(e) for e in failed)) else None
            raise FeedsUnread(said) from cause
        return out

    def _stand_in(self, source: str, status, error: str, held,
                  has_folder: bool) -> list[dict]:
        """The Mac's copy of ``source``, read where fda.gov did not give this run the
        feed, and the note that says so; or the note that nothing stood in."""
        record = {"status": status, "error": error, "items": 0}
        self._feeds[source] = record
        items = (rssfeed.parse_feed(held.get("body") or "")
                 if isinstance(held, dict) else [])
        if not items:
            held_none = (", and the Mac's folder held no copy of the feed" if has_folder
                         else "")
            self._notes.append(f"{source}: {_said(record)}{held_none}, so nothing was "
                               "read from it")
            return []
        record.update(items=len(items), copy=held.get("read_at"))
        newest = max((i["published"] for i in items if i.get("published")), default=None)
        count = f"{len(items)} item{'' if len(items) == 1 else 's'}"
        self._notes.append(
            f"{source}: {_said(record)}, so the Mac's copy of the feed, read "
            f"{_copy_date(held.get('read_at'))}, was read ({count}"
            + (f", the newest dated {newest})" if newest else ")"))
        return [{**item, "feed": source} for item in items]

    def normalise(self, raw) -> list[dict]:
        conn = db.get_connection(self.db_path)
        try:
            token_map = self._token_map(conn)
        finally:
            conn.close()
        rows = []
        for item in raw:
            company_id = rssfeed.match_company(
                f"{item['title']} {item.get('summary', '')}", token_map)
            rows.append({**item, "company_id": company_id})
        return rows

    def snapshot(self, rows: list[dict]) -> None:
        """Items and matches, and each feed's answer: ``live`` where fda.gov gave this
        run any feed, ``copy`` where every item came from the Mac's copy."""
        matched = sum(1 for r in rows if r["company_id"] is not None)
        feeds = getattr(self, "_feeds", None) or {}
        live = not feeds or any(not f.get("error") for f in feeds.values())
        payload = {"items": len(rows), "matched": matched,
                   "fetch_kind": "live" if live else "copy"}
        if feeds:
            payload["feeds"] = feeds
        self._write_snapshot(payload)

    def _snapshot_cache(self) -> None:
        # After a fetch that read no feed (run() marks it an error), what each answered.
        feeds = getattr(self, "_feeds", None) or {}
        self._write_snapshot({"fetch_kind": "cache", **({"feeds": feeds} if feeds else {})})

    def _write_snapshot(self, payload: dict) -> None:
        conn = db.get_connection(self.db_path)
        try:
            conn.execute(
                "INSERT INTO snapshots (source, entity_type, entity_key, payload,"
                " refresh_run_id) VALUES (?, 'feed', ?, ?, ?)",
                (self.source, ENTITY_KEY, json.dumps(payload), self.refresh_run_id))
            conn.commit()
        finally:
            conn.close()

    def upsert(self, rows: list[dict]) -> RefreshResult:
        conn = db.get_connection(self.db_path)
        written = 0
        try:
            for row in rows:
                # The url is unique, so re-fetching the same item is a no-op and the
                # news table never carries a duplicate.
                changed = conn.execute(
                    """
                    INSERT INTO news (company_id, source, title, url, published_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(url) DO NOTHING
                    """,
                    (row["company_id"], row["feed"], row["title"], row["url"],
                     row["published"])).rowcount
                written += changed
                if changed:
                    events.observe(conn, kind="release", source=row["feed"], url=row["url"],
                                   title=row["title"], published_at=row["published"],
                                   seen_by=events.seen_by())
            conn.commit()
        finally:
            conn.close()
        return RefreshResult(self.source, written,
                             notes=list(getattr(self, "_notes", None) or []))


def _regulator_sources() -> tuple:
    """The ``news.source`` each regulator's feed writes: FDA's three and EMA's."""
    from fetchers.news_ema import SOURCE as EMA
    return tuple(FEEDS) + (EMA,)


def carry_feeds(local, new) -> int:
    """Copy into ``new`` the regulators' feed items ``local`` holds and ``new`` lacks, by
    address, before the morning swap (``local_edits.carry``). Returns the rows added.

    The watch asks the book's ``news`` table whether an item is new (``watch._unseen``),
    and the published book did not hold what this Mac's watch had read from FDA: the
    scheduled run's own read of FDA's feeds stored no item on any of its 17 runs from
    2026-12-10 (``fetch`` passed over a feed that did not answer, and fda.gov refuses the
    runner its feeds; the run now reads the Mac's copy, see the module's docstring). The
    sightings crossed the swap (``events.merge``) and the
    rows did not, so the first pass after each of the nine swaps from 2026-12-21 to
    2026-12-25 found 29 FDA items new that this Mac had read days before, wrote them again
    and ran every reader: on 2026-12-25, passes of 714 s and 686 s, the second reading
    readout timing's 40 documents again.

    A row goes across as the watch wrote it, since these feeds write the news row and its
    sighting and nothing else (``upsert`` here and in ``news_ema``). A company's release is
    not carried: its write path also files the change and any dated catalyst
    (``press_releases.record``), which only the watch's own write puts on the new book.
    Where both books hold an address the new book's row stands, and the company is found
    by ticker, since each book numbers its own. Soft: a failure keeps what was added.

    It sits here, not in watch.py, because the carry is imported where the valuation is
    and the watch imports the refresh (tests/test_payer_access.py)."""
    sources = _regulator_sources()
    marks = ",".join("?" * len(sources))
    added = 0
    try:
        shared = ({r[1] for r in local.execute("PRAGMA table_info(news)")}
                  & {r[1] for r in new.execute("PRAGMA table_info(news)")})
        columns = [c for c in ("source", "title", "url", "published_at", "fetched_at",
                               "published_ts") if c in shared]
        if "url" not in columns or "company_id" not in shared:
            return 0
        tickers = {r[0]: r[1] for r in local.execute("SELECT id, ticker FROM companies")}
        ids = {r[1]: r[0] for r in new.execute("SELECT id, ticker FROM companies")}
        rows = [tuple(r) for r in local.execute(
            f"SELECT company_id, {', '.join(columns)} FROM news"
            f" WHERE source IN ({marks}) AND url IS NOT NULL ORDER BY id", sources)]
        for row in rows:
            added += new.execute(
                f"INSERT OR IGNORE INTO news (company_id, {', '.join(columns)})"
                f" VALUES (?{', ?' * len(columns)})",
                (ids.get(tickers.get(row[0])), *row[1:])).rowcount
    except sqlite3.Error:
        return added
    return added
