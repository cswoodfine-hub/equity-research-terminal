"""The European Medicines Agency's own feeds: CHMP opinions and EU decisions.

Step 9 of docs/plans/2026-12-08-news-to-valuation.md. A CHMP positive opinion reached the
book only where the company's own release said so, and an EU authorisation through the
weekly medicines file (``eu_medicines_ema.py``) days later. EMA publishes both on RSS,
listed at https://www.ema.europa.eu/en/news-events/rss-feeds and read live on
2026-12-09:

- ``/en/new-human-medicine-new.xml`` ("New medicines and opinions: human"): one item a
  new medicine the CHMP has given an opinion on, ``Status: Opinion`` (a positive opinion,
  pending the European Commission's decision), ``Refused`` or ``Application withdrawn``;
- ``/en/human-medicine-new.xml`` (EPARs and summaries of opinion): the same, and one item
  each time a medicine's public assessment report is published or revised. The first
  publication after the Commission's decision carries ``Date of authorisation`` and no
  ``Revision``; a revision (about nine items in ten) says nothing about which change it
  is, and is left out.

Each item's title is the record: "Human medicines European public assessment report
(EPAR): Aumseqa, Aumolertinib, Status: Opinion". Its link is the medicine's page, the
same address for the opinion and, weeks later, the authorisation, so the news row is
keyed by the page and the step (``?ema=opinion``, ``?ema=authorised``); EMA's site ignores
the query and serves the page.

The company is matched with ``rssfeed.match_company`` on the medicine's name and its
active substance alone, against each company's brands and single-word generic names.
A generic or biosimilar is named after, or shares, a substance the company already sells,
and would be credited to the originator, so an item is matched to no company where the
medicine's name carries its substance ("Ruxolitinib Zentiva") or where the substance
already has an EU authorisation under another name (``eu_medicines``). Such an item is
kept, with no company.

Requests carry the project's name and no contact address. Both feeds send an ETag and a
Last-Modified, and answer a conditional request with 304 (``conditional.py``).
"""

from __future__ import annotations

import datetime as dt
import email.utils
import json
import re
import xml.etree.ElementTree as ET

import conditional
import contact
import db
import events
import rssfeed
from fetchers.base import BaseFetcher, RefreshResult

SOURCE = "ema"
ENTITY_KEY = "ema"
TTL_SECONDS = 12 * 60 * 60
_TIMEOUT_S = 30
# The project's name, never the contact address: that goes to EDGAR alone.
HEADERS = {"User-Agent": contact.NAME,
           "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"}

FEEDS = {
    "opinions": "https://www.ema.europa.eu/en/new-human-medicine-new.xml",
    "epar": "https://www.ema.europa.eu/en/human-medicine-new.xml",
}

_TITLE = re.compile(
    r"^Human medicines European public assessment report \(EPAR\):\s*"
    r"(?P<name>[^,]+),\s*(?P<substance>.+?)"
    r"(?:,\s*Date of authorisation:\s*(?P<authorised>\d{2}/\d{2}/\d{4}))?"
    r"(?:,\s*Revision:\s*(?P<revision>\d+))?"
    r",\s*Status:\s*(?P<status>[^,]+?)\s*$")
# The step an item records, by its status. An authorised item with a revision number is
# a revised report, not a decision.
STEPS = {"opinion": "opinion", "authorised": "authorised", "refused": "refused",
         "application withdrawn": "withdrawn"}


def parse_title(title: str) -> dict | None:
    """{name, substance, authorised, revision, status, step} from an item's title, or
    None where it is not a decision this book reads."""
    m = _TITLE.match((title or "").strip())
    if not m:
        return None
    status = m.group("status").strip()
    step = STEPS.get(status.lower())
    if step is None or m.group("revision") is not None:
        return None
    authorised = None
    if m.group("authorised"):
        try:
            authorised = dt.datetime.strptime(m.group("authorised"), "%d/%m/%Y").date().isoformat()
        except ValueError:
            authorised = None
    if step == "authorised" and not authorised:
        return None
    return {"name": m.group("name").strip(), "substance": m.group("substance").strip(),
            "authorised": authorised, "status": status, "step": step}


def _date(pub: str | None) -> str | None:
    """RFC 822 with a numeric zone ("Fri, 13 Nov 2026 12:00:00 +0100"), which
    ``rssfeed._to_iso`` does not read, to an ISO date."""
    if not pub:
        return None
    try:
        return email.utils.parsedate_to_datetime(pub.strip()).date().isoformat()
    except (TypeError, ValueError):
        return None


def parse_feed(xml_text: str) -> list[dict]:
    """The decisions in one feed answer: title, url (keyed by the step), published."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        got = parse_title(title)
        if not got or not link:
            continue
        out.append({"title": title, "url": f"{link.split('?')[0]}?ema={got['step']}",
                    "published": _date(item.findtext("pubDate")), **got})
    return out


def generic_named(name: str, substance: str) -> bool:
    """Whether the medicine is named after its substance, as a generic is."""
    first = re.split(r"[\s,(]+", (substance or "").strip().lower())[0]
    return len(first) >= 4 and first in (name or "").lower()


class NewsEmaFetcher(BaseFetcher):
    source = SOURCE
    ttl_seconds = TTL_SECONDS

    @property
    def entity_key(self) -> str:
        return ENTITY_KEY

    def _token_map(self, conn) -> dict:
        """{company_id: tokens}: the name and ticker as every feed matches them, and
        each brand and single-word generic name of the company's own assets."""
        names: dict = {}
        for row in conn.execute(
                "SELECT owner_company_id AS cid, brand_name, generic_name FROM assets"
                " WHERE owner_company_id IS NOT NULL"):
            for value in (row["brand_name"], row["generic_name"]):
                if value:
                    names.setdefault(row["cid"], []).append(value)
        return {c["id"]: rssfeed.company_tokens(c["name"], c["ticker"],
                                                names.get(c["id"], []))
                for c in conn.execute("SELECT id, ticker, name FROM companies")}

    def _sold_already(self, conn, name: str, substance: str) -> bool:
        """Whether the substance has an EU authorisation under another name: the item
        is then a generic, a biosimilar or another brand, not the company's own news."""
        try:
            row = conn.execute(
                "SELECT 1 FROM eu_medicines WHERE (LOWER(inn) = ? OR LOWER(active_substance) = ?)"
                " AND LOWER(name) != ? AND authorised_on IS NOT NULL LIMIT 1",
                (substance.lower(), substance.lower(), name.lower())).fetchone()
        except Exception:                                            # noqa: BLE001
            return False
        return row is not None

    def fetch(self) -> list[dict]:
        out, seen = [], set()
        for feed, url in FEEDS.items():
            try:
                body = conditional.get(url, HEADERS, _TIMEOUT_S, conditional.of(self))
            except Exception:                                        # noqa: BLE001
                continue                       # one dead feed never fails the run
            if body is None:
                continue                       # unchanged since the last look
            for item in parse_feed(body.decode("utf-8", "replace")):
                if item["url"] not in seen:
                    seen.add(item["url"])
                    out.append({**item, "feed": feed})
        return out

    def normalise(self, raw) -> list[dict]:
        conn = db.get_connection(self.db_path)
        try:
            token_map = self._token_map(conn)
            rows = []
            for item in raw:
                company_id = None
                if not generic_named(item["name"], item["substance"]) and not self._sold_already(
                        conn, item["name"], item["substance"]):
                    company_id = rssfeed.match_company(
                        f"{item['name']}, {item['substance']}", token_map)
                rows.append({**item, "company_id": company_id})
        finally:
            conn.close()
        return rows

    def snapshot(self, rows: list[dict]) -> None:
        self._write_snapshot({"items": len(rows),
                              "matched": sum(1 for r in rows if r["company_id"] is not None),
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
                changed = conn.execute(
                    "INSERT INTO news (company_id, source, title, url, published_at)"
                    " VALUES (?, ?, ?, ?, ?) ON CONFLICT(url) DO NOTHING",
                    (row["company_id"], SOURCE, row["title"], row["url"],
                     row["published"])).rowcount
                written += changed
                if changed:
                    events.observe(conn, kind="release", source=SOURCE, url=row["url"],
                                   title=row["title"], published_at=row["published"],
                                   seen_by=events.seen_by())
            conn.commit()
        finally:
            conn.close()
        # The count is what the feeds hold, not what was new: the watch reads them every
        # few minutes, so the refresh usually finds nothing left to write, and counting
        # writes would report a working feed as gone quiet (press_ir says the same).
        return RefreshResult(self.source, len(rows),
                             notes=[f"ema: {written} new opinions and decisions"] if written else [])
