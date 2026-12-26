"""FDA announcement feeds: the layer around approvals and label changes.

One universe fetcher pulls the FDA press-release, drug, and MedWatch safety RSS
feeds, matches each item to a company by name or brand, and stores it in the news
table. It catches the announcement an approval or a supplement corroborates, and it
reaches the CBER products drugsfda cannot: a gene-therapy approval shows up here as a
press release even though it never appears in drugsfda.

EMA's CHMP opinions and first EU authorisations are read from its own feeds by
``news_ema.py`` (2026-12-09); an EU extension of indication is still left to the EPAR
data.
"""

from __future__ import annotations

import json
import sqlite3

import conditional
import db
import events
import rssfeed
from fetchers.base import BaseFetcher, RefreshResult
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


class NewsFdaFetcher(BaseFetcher):
    source = SOURCE
    ttl_seconds = TTL_SECONDS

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
        out = []
        for source, url in FEEDS.items():
            try:
                # Handed validators by the watch, an unchanged feed answers 304
                # (conditional.py) and adds nothing.
                body = conditional.get(url, {"User-Agent": _USER_AGENT}, _TIMEOUT_S,
                                       conditional.of(self))
                if body is None:
                    continue
                xml_text = body.decode("utf-8", "replace")
                for item in rssfeed.parse_feed(xml_text):
                    out.append({**item, "feed": source})
            except Exception:
                continue                       # one dead feed never fails the run
        return out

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
        matched = sum(1 for r in rows if r["company_id"] is not None)
        self._write_snapshot({"items": len(rows), "matched": matched,
                              "fetch_kind": "live"})

    def _snapshot_cache(self) -> None:
        self._write_snapshot({"fetch_kind": "cache"})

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
        return RefreshResult(self.source, written)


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
    2026-12-10 (``fetch`` passes over a feed that does not answer, and fda.gov refuses the
    runner's other requests). The sightings crossed the swap (``events.merge``) and the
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
