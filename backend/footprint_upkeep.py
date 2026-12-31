"""What the site records have not caught up with.

The registers in ``footprint/`` are read by hand, and ``coverage.csv`` holds the day each company
was read. This sets that day against what the book has taken in since, and says what to read next:

1. Sentences on plants, sites and staff in a quarterly or annual report, where no report of the
   year before it said the same. Headlines miss these: that FDA must pass a plant in Tainan before
   it can approve ralinepag was in a 10-Q and in nothing else the book reads.
2. The same in an 8-K or a 6-K, and the headlines that speak of a site.
3. What the registers themselves expected by now: a decision, an opening, a closure.

``upkeep.csv`` holds the other half, the registers and lists the book does not read: how often each
wants reading again, the day it last was, and how it is done.

It asks no source and writes nothing. A line here is something to read and never a fact on the map.

    python backend/footprint_upkeep.py                        what is due, for every company
    python backend/footprint_upkeep.py UTHR NVO               what to read for these
    python backend/footprint_upkeep.py --after 2026-10-01     as if every company was last read then
"""

from __future__ import annotations

import datetime as dt
import functools
import re
import sys

import db
import footprint
from footprint import day

REPORTS = ("10-Q", "10-K", "20-F")
STATEMENTS = ("8-K", "6-K")
PRESS = ("press_ir", "press_page", "pulse")     # the company's own releases, and the trade press
YEAR = 400              # days of earlier filings a sentence has to be new against
READ_EVERY = 120        # days after which a company is due whatever the book has taken in
ALIKE = 0.75            # the share of a sentence's words an earlier one held for it to be old
LONGEST = 700           # characters: longer is a table the reader ran together

# A sentence is about a plant where it names a place and what makes it a plant, or says that a site
# or its staff is changing.
PLACE = re.compile(r"\b(plants?|facilit(y|ies)|sites?|campus|building|headquarters)\b", re.I)
PLANT = re.compile(
    r"\b(manufactur\w* (plants?|sites?|facilit\w+|campus)|(plants?|facilit(y|ies)|site) in [A-Z]\w+"
    r"|FDA (inspect\w+|warning letter)|warning letter|Form 483|complete response letter"
    r"|contract manufactur\w+|CDMO|CMO|BIOSECURE|tariffs?|supply agreement|break ground"
    r"|under construction|fill[- ]finish)\b", re.I)
SITE = re.compile(
    r"\b(lease (termination|agreement) (for|with)"
    r"|new (manufacturing|headquarters|research|commercial)[^.]{0,40}"
    r"(site|facility|plant|campus|cent(er|re))"
    r"|(opened|opening|open|completed construction|broke ground|break ground|construction of|build"
    r"|building"
    r"|expan\w+|acquir\w+|sold|sale of|divest\w+|clos(ed|ing|ure))[^.]{0,80}"
    r"(manufacturing|plants?|facilit(y|ies)|campus|(R&D|research) (cent(er|re)|site))"
    r"|manufacturing (site|facility|plant|campus|network)|Form 483|warning letter|BIOSECURE)\b",
    re.I)
STAFF = re.compile(
    r"\b(reduction in (force|workforce|headcount)|workforce reduction|lay ?offs?|laid off"
    r"|(reduc|cut|eliminat)\w*[^.]{0,60}(workforce|headcount|positions|jobs|employees))\b", re.I)
# The same words about something else: a loan facility, a trial's hospitals, the accounts.
OTHER = re.compile(
    r"(credit|loan|debt|revolving|term|financing|royalty|notes?|ATM) (facilit|agreement)"
    r"|forward-looking|Private Securities|risks and uncertaint|clinical (trial )?sites?\b|website"
    r"|site of (action|injection|infection)|injection site|investigat\w+ sites?|treatment sites?"
    r"|interest rates?|borrowings?|\S@\S", re.I)         # and a release's press contacts
# A name, a date or a figure after the first word of a sentence, and the words of a company's own
# that wear a capital without naming anything.
NAMED = re.compile(r"(?<=[\w,;\u2019'\"(] )(?!(?:I|We|Our|The|Company|Item)\b)"
                   r"(?:[A-Z][\w\u2019'-]*|\S*\d\S*)")
FIGURE = re.compile(r"[($£€]*\d[\d,.]*[)%]*[,;.]?|[$£€()%\u2013\u2014-]+")
ACCOUNTS = re.compile(r"property,? plants?,? and equipment", re.I)
HEADLINE = re.compile(
    r"manufactur(ing|er|es)?\b(?!d)|\bplants?\b|\bfacilit(y|ies)\b|warning letter|form 483"
    r"|\binspection"
    r"|\bheadquarters|lay ?offs?|laid off|workforce|job cuts|cuts? \d+ jobs|\btariff|biosecure"
    r"|treatment cent(er|re)s?|\brecalls?\b|shortage|supply agreement|\bcampus\b|breaks? ground"
    r"|broke ground|inaugurat|new (u\.?s\.? )?(site|hub)\b|production (line|site|network)"
    r"|(research|innovation|r&d|science|technology|distribution|logistics)"
    r" (cent(er|re)|hub|campus)\b",
    re.I)
NOT_A_SITE = re.compile(
    r"presents? |presentation|to present|results|data |study|trial|patients", re.I)


def speaks(sentence: str) -> bool:
    """Whether a sentence is about a plant, a site or the people at one. Where many of its
    words are figures it is a table's row, run into the text beside it."""
    if not 40 < len(sentence) < LONGEST or OTHER.search(sentence):
        return False
    said = sentence.split()
    figures = sum(bool(FIGURE.fullmatch(w)) for w in said)
    if figures > 5 and figures > 0.15 * len(said):
        return False
    said = ACCOUNTS.sub("", sentence)
    return bool(PLACE.search(said) and PLANT.search(said)
                or SITE.search(said) or STAFF.search(said))


def _words(sentence: str) -> frozenset:
    return frozenset(w for w in re.findall(r"[a-z]+", sentence.lower()) if len(w) > 3)


@functools.lru_cache(maxsize=2048)
def _said(path: str, company: int, accession: str) -> tuple:
    """The sentences of one filing that speak of a plant. A filing never changes, so it is read
    once. ``path`` is the book's, which keeps two books apart."""
    conn = db.get_connection(path or None)
    try:
        out: dict = {}
        for (text,) in conn.execute(
                "SELECT text FROM filing_sections WHERE company_id = ? AND accession = ?"
                "   AND section != 'patents' ORDER BY id", (company, accession)):
            flat = re.sub(r"\s+", " ", text or "")
            for sentence in re.split(r"(?<=[.;:])\s+(?=[A-Z\u2022\u25cf])", flat):
                if speaks(sentence):
                    out.setdefault(_words(sentence), sentence.strip(" \u2022\u25cf\u200b"))
        return tuple(out.items())
    finally:
        conn.close()


def _filings(conn, company: int, forms: tuple, after: dt.date) -> list:
    """What each filing since a day says of its sites that none in the year before it said."""
    since = (after - dt.timedelta(days=YEAR)).isoformat()
    marks = ",".join("?" * len(forms))
    held = conn.execute(
        f"SELECT s.accession, s.form_type, s.filed_date, MAX(f.url) AS url"
        f"  FROM filing_sections s LEFT JOIN filings f ON f.accession = s.accession"
        f" WHERE s.company_id = ? AND s.form_type IN ({marks}) AND s.filed_date >= ?"
        f" GROUP BY s.accession, s.form_type, s.filed_date ORDER BY s.filed_date, s.accession",
        (company, *forms, since)).fetchall()
    if not any(day(r["filed_date"]) >= after for r in held):
        return []
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    seen, out = [], []
    for row in held:
        fresh = []
        for words, sentence in _said(path, company, row["accession"]):
            old = any(len(words & was) >= ALIKE * len(words) for was in seen)
            seen.append(words)
            if not old:
                fresh.append(sentence)
        # One that names a place, a medicine or a day says more than a caution that names none.
        fresh.sort(key=lambda sentence: not NAMED.search(sentence))
        if day(row["filed_date"]) >= after:
            out += [{"kind": "filing", "date": row["filed_date"], "title": row["form_type"],
                     "text": sentence, "url": row["url"] or ""} for sentence in fresh]
    return out


def _headlines(conn, company: int, after: dt.date) -> list:
    marks = ",".join("?" * len(PRESS))
    return [{"kind": "news", "date": r["published_at"][:10], "title": "News", "text": r["title"],
             "url": r["url"] or ""}
            for r in conn.execute(
                f"SELECT title, url, published_at FROM news WHERE company_id = ?"
                f"   AND source IN ({marks}) AND published_at >= ? ORDER BY published_at",
                (company, *PRESS, after.isoformat()))
            if HEADLINE.search(r["title"]) and not OTHER.search(r["title"])
            and not NOT_A_SITE.search(r["title"])]


def _expected(book: dict, ticker: str, read: dt.date, today: dt.date) -> list:
    """What the registers said would happen, where its day has come since the company was read.
    One that was late already then was looked for then."""
    def came(text: str) -> bool:
        return bool(text) and read <= day(text, end=True) < today
    out = [{"kind": "due", "date": e["date"], "title": "Decision", "url": "",
            "text": f"{e['title']}. The day has passed and no outcome is on file."}
           for e in book["events"]
           if e["ticker"] == ticker and e["kind"] == "decision" and came(e["date"])]
    return out + [{"kind": "due", "date": p["due"], "title": "Site", "url": "",
                   "text": f"{p['name']}. {p['due_text']}. The records still say "
                           f"{footprint.PROJECT_STATUS[p['status']].lower()}."}
                  for p in book["projects"] if p["ticker"] == ticker and came(p["due"])
                  and p["status"] in footprint.AHEAD + footprint.LEAVING]


def for_company(conn, ticker: str, after: str | None = None, root=None,
                today: dt.date | None = None) -> dict | None:
    """What has come in on one company's sites since its records were read, newest first, or
    None for a company that has not been researched. ``after`` stands in for that day."""
    book, today = footprint.load(root), today or dt.date.today()
    row = next((r for r in book["coverage"] if r["ticker"] == ticker), None)
    company = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
    if not company or not (row or after):
        return None
    read = after or row["researched_on"]
    # The day itself counts: a filing made hours after the records were read is one to read.
    came = (_filings(conn, company["id"], REPORTS + STATEMENTS, day(read))
            + _headlines(conn, company["id"], day(read)))
    came.sort(key=lambda i: i["date"], reverse=True)
    due = _expected(book, ticker, day(read), today)
    return {"ticker": ticker, "read": read, "items": due + came}


def _reports_since(conn) -> dict:
    """{ticker: the newest quarterly or annual report's form and day}."""
    marks = ",".join("?" * len(REPORTS))
    return {r["ticker"]: (r["form_type"], r["filed_date"]) for r in conn.execute(
        f"SELECT c.ticker, f.form_type, MAX(f.filed_date) AS filed_date"
        f"  FROM filings f JOIN companies c ON c.id = f.company_id"
        f" WHERE f.form_type IN ({marks}) GROUP BY c.ticker", REPORTS)}


def standing(conn, root=None, today: dt.date | None = None) -> dict:
    """Which companies and which outside registers are due to be read again, and why. It counts
    reports and dates and opens no filing, so a page can ask for it."""
    book, today = footprint.load(root), today or dt.date.today()
    newest = _reports_since(conn)
    read = {r["ticker"]: day(r["researched_on"]) for r in book["coverage"]}
    companies = [r["ticker"] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    due = []
    for ticker in companies:
        if ticker not in read:
            due.append({"ticker": ticker, "why": "its sites have never been read"})
            continue
        why = [i["text"] for i in _expected(book, ticker, read[ticker], today)]
        form, filed = newest.get(ticker, ("", ""))
        if filed and day(filed) > read[ticker]:
            why.insert(0, f"{form} of {filed} is newer than its records")
        if not why and (today - read[ticker]).days > READ_EVERY:
            why = ["not read again since"]
        if why:
            due.append({"ticker": ticker, "why": f"read {read[ticker]}; " + "; ".join(why)})
    lists = [{"source": r["name"], "how": r["how"],
              "why": f"read {r['done']}, wanted every {r['every_days']} days"}
             for r in book["upkeep"]
             if (today - day(r["done"])).days > int(r["every_days"])]
    return {"companies": len(companies), "due": due, "registers": len(book["upkeep"]),
            "lists": lists}


def main(argv: list) -> int:
    args, after = list(argv[1:]), None
    if "--after" in args:
        at = args.index("--after")
        after = args[at + 1]
        del args[at:at + 2]
    conn = db.get_connection()
    try:
        if not args and not after:
            got = standing(conn)
            print(f"{len(got['due'])} of {got['companies']} companies and {len(got['lists'])} of "
                  f"{got['registers']} outside registers are due to be read again")
            for row in got["due"]:
                print(f"  {row['ticker']}: {row['why']}")
            for row in got["lists"]:
                print(f"  {row['source']}: {row['why']}. {row['how']}")
            return 0
        everyone = conn.execute("SELECT ticker FROM companies ORDER BY ticker")
        for ticker in args or [r["ticker"] for r in everyone]:
            got = for_company(conn, ticker.upper(), after)
            if got is None:
                print(f"\n{ticker}: its sites have never been read")
            elif got["items"] or args:
                print(f"\n{got['ticker']}, read {got['read']}: {len(got['items'])} to look at")
            for item in (got or {}).get("items", ()):
                print(f"  {item['date']} {item['title']}: {item['text'][:400]}")
                if item["url"]:
                    print(f"    {item['url']}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
