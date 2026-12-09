"""EDGAR's latest-filings feed as a one-minute tripwire for the watch.

Stage 3 of docs/plans/2026-12-08-backend-for-news-pipeline.md. The watch asked each of
73 filing lists once an hour, so a filing waited up to an hour to be seen, and the
published book saw one a median 8.9 hours after the SEC accepted it. EDGAR publishes
every accepted filing on one Atom feed, a few minutes behind acceptance by the SEC's own
account: two requests (8-K and 6-K, 100 entries each) cover the whole market. Asked each
minute in the hours filings arrive, a covered company's filing names that company, and
only that company's filing list and readers are run (``watch.run(only=...)``).

The feed is a lead, never a record: the filing is still read from the company's own
submissions list by the filing fetcher, which keeps the acceptance time to the second.
Read with the declared SEC User-Agent, at two requests a minute, far inside the ten a
second EDGAR allows. Verified against the live feed on 2026-12-08: the CIK is in the
entry's title, the accession in its id, the items in its summary.
"""
from __future__ import annotations

import datetime as dt
import re
import urllib.request
import xml.etree.ElementTree as ET

FEED = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form}"
        "&company=&dateb=&owner=include&count=100&output=atom")
FORMS = ("8-K", "6-K")
_NS = {"a": "http://www.w3.org/2005/Atom"}
_CIK = re.compile(r"\((\d{10})\)")
_ACC = re.compile(r"accession-number=(\d{10}-\d{2}-\d{6})")
_ITEM = re.compile(r"Item (\d+\.\d+)")
# Weekdays, 06:00 to 22:00 New York: when EDGAR accepts filings.
OPEN_ET = (6, 22)
DEALS = "__deals__"           # a pending target's filing: the deal watcher reads it


def parse(xml: str) -> list[dict]:
    """[{cik, accession, form, updated, items, company}] from one feed answer."""
    out = []
    root = ET.fromstring(xml)
    for entry in root.findall("a:entry", _NS):
        title = entry.findtext("a:title", "", _NS)
        ident = entry.findtext("a:id", "", _NS)
        cik, acc = _CIK.search(title), _ACC.search(ident)
        if not cik or not acc:
            continue
        cat = entry.find("a:category", _NS)
        out.append({"cik": int(cik.group(1)), "accession": acc.group(1),
                    "form": cat.get("term") if cat is not None else title.split(" - ")[0],
                    "updated": entry.findtext("a:updated", "", _NS),
                    "items": _ITEM.findall(entry.findtext("a:summary", "", _NS)),
                    "company": title.split(" - ", 1)[-1].rsplit(" (", 2)[0]})
    return out


def fetch(get=None) -> list[dict]:
    """Both feeds, newest first. ``get`` takes a url and returns text (tests)."""
    if get is None:
        import contact

        def get(url):
            req = urllib.request.Request(url, headers={"User-Agent": contact.user_agent()})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode("iso-8859-1")
    out = []
    for form in FORMS:
        out.extend(parse(get(FEED.format(form=form))))
    return out


def watched(conn) -> dict:
    """{cik: ticker} for every covered SEC filer and every pending deal's target."""
    out = {int(r["cik"]): r["ticker"] for r in conn.execute(
        "SELECT ticker, cik FROM companies WHERE is_sec_filer = 1 AND cik IS NOT NULL")}
    try:
        import pending_acquisitions
        for row in pending_acquisitions.rows():
            if row.get("target_cik"):
                # A target's 8-K (an Item 2.01 closing) is the deal watcher's to read.
                out.setdefault(int(row["target_cik"]), DEALS)
    except Exception:                                            # noqa: BLE001
        pass
    return out


def tripped(conn, entries: list) -> dict:
    """{ticker: [accessions]} for covered filers with a filing the book does not hold."""
    cover = watched(conn)
    hits: dict = {}
    for e in entries:
        ticker = cover.get(e["cik"])
        if not ticker:
            continue
        held = conn.execute("SELECT 1 FROM filings WHERE accession = ?",
                            (e["accession"],)).fetchone()
        if not held:
            hits.setdefault(ticker, []).append(e["accession"])
    return hits


def is_open(now: dt.datetime | None = None) -> bool:
    """Whether EDGAR is accepting filings: weekdays 06:00 to 22:00 New York time."""
    from zoneinfo import ZoneInfo
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return now.weekday() < 5 and OPEN_ET[0] <= now.hour < OPEN_ET[1]
