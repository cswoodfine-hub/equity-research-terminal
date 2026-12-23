"""The dates ahead of a company that no catalyst row holds, for the watch list.

``event_calendar`` joins these to the readouts, FDA dates, panels, exclusivity losses and
the cash-out day it already holds. Each is a date the book has on file somewhere else, or a
filing deadline that follows from a rule:

- **Partner readouts** (``partner_links``): a study registered under one covered company
  whose result matters to another. Bristol Myers Squibb shares milvexian with Johnson &
  Johnson, the studies are J&J's, and its own calendar never named LIBREXIA-AF. Display
  only: no share, economics or odds moves.
- **Deals** (``deals``): the end date or expected closing in the two pending registers, and
  a closing the watcher found.
- **Officers** (``officers``): the day an appointment or departure takes effect, where the
  filing states one after the word "effective".
- **Holders** (``holders_due``): the Form 13F deadline, 45 days after the quarter ends, or
  the next business day.
- **Results days** (``results_days``): the day the company's own release gives, else the one
  Nasdaq's page does, which says where it is projected.
- **Conferences** (``conferences``): a release that the company presents at a meeting
  whose dates are in the register below.
- **Policy** (``policy``): comment deadlines and effective dates of the Federal Register
  documents already on file.
- **Events with no feed** (``no_feed``): ``data/watch_events.csv``, each row with its
  source, the day it was checked and the day it is to be checked again by.

Nothing here is estimated and nothing is fetched. A deal that states no closing date has a
row with no date, never a guessed one.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import json
import pathlib
import re

import db
import readout_dates

DATA_DIR = db.BACKEND_DIR.parent / "data"
PARTNERS = DATA_DIR / "event_partners.csv"
NO_FEED = DATA_DIR / "watch_events.csv"

DATA, MANAGEMENT, OWNERSHIP, DEALS = ("Data", "Management", "Ownership",
                                      "Deals and policy")
SIGNALS = (DATA, MANAGEMENT, OWNERSHIP, DEALS)
# How firm a date is, in the words every page prints.
FIRM_DAY, COMPANY_PERIOD, REGISTRY, RULE, PROJECTED, PATENT, STATED = (
    "firm day", "company period", "registry estimate", "rule", "projected",
    "patent or exclusivity", "stated")
FIRMNESS = (FIRM_DAY, COMPANY_PERIOD, REGISTRY, RULE, PROJECTED, PATENT, STATED)

_DAY = r"([A-Z][a-z]+ \d{1,2}, ?20\d{2})"
_EFFECTIVE = re.compile(r"\beffective(?: as of| on| from)?,? " + _DAY, re.I)
_END_DATE = re.compile(r"\b(Outside|End) date (20\d{2}-\d{2}-\d{2})", re.I)
# A renewal of a form an agency already collects carries a real comment deadline and
# nothing to watch for.
_ROUTINE_NOTICE = re.compile(r"^agency information collection", re.I)
_ROLE = {"Chief executive": "chief executive", "Chief financial": "chief financial officer",
         "Chief medical": "chief medical officer", "Chief scientific": "chief scientific officer",
         "Chief operating": "chief operating officer", "Chief legal": "chief legal officer",
         "Chief commercial": "chief commercial officer", "President": "president"}


def _read(path, default) -> list[dict]:
    source = pathlib.Path(path) if path else default
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        return [{k: (v or "").strip() for k, v in row.items() if k}
                for row in csv.DictReader(line for line in handle
                                          if not line.lstrip().startswith("#"))]


def _row(signal, kind, what, date=None, firm=None, **more) -> dict:
    window = more.pop("window", None) or ([date, date] if date else None)
    return {"signal": signal, "kind": kind, "what": what, "date": date, "firm": firm,
            "window": window, "status": "ahead", **more}


# --- partners --------------------------------------------------------------------------
def partner_links(conn, path=None) -> list[dict]:
    """[{ticker, owner, asset, source}]: ``ticker`` watches ``owner``'s ``asset``. The
    register, then the partners the assumptions already name."""
    links = [{"ticker": r["ticker"].upper(), "owner": r["owner"].upper(),
              "asset": r["asset"], "source": r.get("source") or None}
             for r in _read(path, PARTNERS) if r.get("ticker") and r.get("owner")]
    for r in conn.execute(
            """SELECT DISTINCT UPPER(s.text_value) AS partner, co.ticker AS owner,
                      COALESCE(a.brand_name, a.generic_name) AS asset
                 FROM assumptions s JOIN assets a ON a.id = s.asset_id
                 JOIN companies co ON co.id = a.owner_company_id
                WHERE s.key = 'partner_ticker' AND s.text_value IS NOT NULL
                  AND UPPER(s.text_value) IN (SELECT ticker FROM companies)"""):
        link = {"ticker": r["partner"], "owner": r["owner"], "asset": r["asset"],
                "source": None}
        if not any((x["ticker"], x["owner"], x["asset"].lower())
                   == (link["ticker"], link["owner"], link["asset"].lower()) for x in links):
            links.append(link)
    return links


# --- deals -----------------------------------------------------------------------------
def deals(ticker: str | None = None, pending=None, takeovers=None) -> list[dict]:
    """One row a deal agreed and not completed, for the acquirer or the target. The date
    is the merger agreement's end date or the closing the company expects; a deal whose
    source states neither has no date and says so."""
    if pending is None:
        import pending_acquisitions
        pending = pending_acquisitions.rows()
    if takeovers is None:
        import pending_takeovers
        takeovers = pending_takeovers.rows()
    want = (ticker or "").upper()
    out, seen = [], set()
    for r in pending:
        key = (r["acquirer"].upper(), r["target"])
        if key in seen or (want and key[0] != want):
            continue
        seen.add(key)
        end = _END_DATE.search(r.get("basis") or "")
        link = re.search(r"https?://[^\s;)]+", r.get("basis") or "")
        cik = r.get("target_cik")
        accession = re.search(r"\b(\d{10})-(\d{2})-(\d{6})\b", r.get("basis") or "")
        url = link.group(0) if link else (
            f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{''.join(accession.groups())}"
            if cik and accession else None)
        out.append(_row(
            DEALS, "deal", f"Purchase of {r['target']}", end.group(2) if end else None,
            FIRM_DAY if end else None, ticker=key[0], source_url=url,
            why=(f"agreed {r['announced']}, {r['terms']}. "
                 + ("The date is when either side can walk away, not the expected closing."
                    if end else "No closing date is stated."))))
    for r in takeovers:
        if want and r["target"] != want:
            continue
        got = readout_dates.parse_period(re.sub(r"^in (the )?", "", r.get("expected_close") or ""))
        win = readout_dates.window(*got) if got else None
        out.append(_row(
            DEALS, "deal", f"{r['acquirer']}'s purchase of {r['target']} closes",
            got[0] if got else None, COMPANY_PERIOD if got else None, ticker=r["target"],
            window=list(win) if win else None, label=r.get("expected_close") or None,
            source_url=(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={r['target']}"
                        "&type=8-K"),
            why=f"agreed {r['announced']}, {r['terms']}"))
    return out


# --- officers --------------------------------------------------------------------------
def officers(conn, today: dt.date, ticker: str | None = None) -> list[dict]:
    """Appointments and departures whose filing states a day still ahead. One row a
    company, day and role."""
    out, seen = [], set()
    sql = """SELECT co.ticker, l.role, l.kind, l.evidence, l.url, l.filed_date
               FROM leadership_changes l JOIN companies co ON co.id = l.company_id
              WHERE l.evidence IS NOT NULL AND l.filed_date >= ?"""
    args = [(today - dt.timedelta(days=365)).isoformat()]
    if ticker:
        sql += " AND co.ticker = ?"
        args.append(ticker.upper())
    for r in conn.execute(sql + " ORDER BY l.filed_date DESC, l.id", args):
        text = " ".join(html.unescape(r["evidence"]).split())
        found = _EFFECTIVE.search(text)
        if not found:
            continue
        try:
            day = dt.datetime.strptime(found.group(1).replace(",", ", ").replace("  ", " "),
                                       "%B %d, %Y").date()
        except ValueError:
            continue
        role = _ROLE.get(r["role"], (r["role"] or "officer").lower())
        key = (r["ticker"], day, role)
        if day < today or key in seen:
            continue
        seen.add(key)
        verb = {"departure": "steps down", "appointment": "takes up the post"}.get(
            r["kind"], "changes")
        out.append(_row(MANAGEMENT, "officer", f"{role[0].upper()}{role[1:]} {verb}",
                        day.isoformat(), FIRM_DAY, ticker=r["ticker"], why=text[:260],
                        source_url=r["url"]))
    return out


# --- results days and conferences --------------------------------------------------------
PRESS = ("press_ir", "press_page")
ANNOUNCED_DAYS = 120
_TITLE_DAY = re.compile(r"\b((?:January|February|March|April|May|June|July|August|September"
                        r"|October|November|December) \d{1,2})(?:st|nd|rd|th)?(?:, ?(20\d{2}))?\b",
                        re.I)
_RESULTS = re.compile(r"\b(?:to|will) (?:report|announce|release|host|issue|hold|webcast)\b"
                      r".*\b(?:results|earnings)\b", re.I)
_MEETING = ("what", "date", "window", "firm", "source_url")
_FINANCIAL = re.compile(r"\b(?:quarter|full[- ]year|year-end|financial|earnings)\b", re.I)
_PERIOD = re.compile(r"\b(first|second|third|fourth)[- ]quarter(?: and (?:full[- ]year|year-end))?"
                     r"(?: (?:of )?(20\d{2}))?", re.I)
_PRESENTS = re.compile(r"\b(?:to|will) (?:present|webcast|participate)\b|\bpresentation at\b", re.I)


def _title_day(title: str, said_on: str) -> dt.date | None:
    """The day a headline names. A day with no year is the first one on or after the
    release; two days in one headline name no single day."""
    found = _TITLE_DAY.findall(title or "")
    if len(found) != 1:
        return None
    words, year = found[0]
    said = dt.date.fromisoformat(said_on[:10])
    for y in ([int(year)] if year else [said.year, said.year + 1]):
        try:
            day = dt.datetime.strptime(f"{words} {y}", "%B %d %Y").date()
        except ValueError:
            return None
        if day >= said:
            return day
    return None


def _releases(conn, today: dt.date, like: tuple) -> list:
    clause = " OR ".join("n.title LIKE ?" for _ in like)
    return conn.execute(
        f"""SELECT co.ticker, n.title, n.url, n.published_at FROM news n
              JOIN companies co ON co.id = n.company_id
             WHERE n.source IN (?, ?) AND n.published_at >= ? AND ({clause})
             ORDER BY n.published_at DESC""",
        (*PRESS, (today - dt.timedelta(days=ANNOUNCED_DAYS)).isoformat(), *like)).fetchall()


def results_days(conn, today: dt.date) -> list[dict]:
    """The next results day of each company: its release's where a headline gives the day,
    else Nasdaq's page, last read."""
    out: dict = {}
    for r in _releases(conn, today, ("%results%", "%earnings%")):
        # "To announce clinical results from HALITE-1" is a readout, not a results day.
        if r["ticker"] in out or not _RESULTS.search(r["title"]) \
                or not _FINANCIAL.search(r["title"]):
            continue
        day = _title_day(r["title"], r["published_at"])
        if day is None or day < today:
            continue
        period = _PERIOD.search(r["title"])
        what = (f"{period.group(1).capitalize()} quarter "
                f"{period.group(2) or ''}".strip() + " results" if period else "Results")
        out[r["ticker"]] = _row(MANAGEMENT, "results", what, day.isoformat(), FIRM_DAY,
                                ticker=r["ticker"], source_url=r["url"], why=r["title"])
    for r in conn.execute(
            """SELECT co.ticker, d.results_date, d.projected, d.said,
                      COALESCE(co.us_adr_ticker, co.ticker) AS symbol
                 FROM results_dates d JOIN companies co ON co.id = d.company_id
                WHERE d.id = (SELECT id FROM results_dates x WHERE x.company_id = d.company_id
                               ORDER BY x.last_seen DESC, x.id DESC LIMIT 1)
                  AND d.results_date >= ?""", (today.isoformat(),)):
        out.setdefault(r["ticker"], _row(
            MANAGEMENT, "results", "Results", r["results_date"],
            PROJECTED if r["projected"] else STATED, ticker=r["ticker"], why=r["said"],
            source_url=f"https://www.nasdaq.com/market-activity/stocks/{r['symbol'].lower()}/earnings"))
    return list(out.values())


def conferences(conn, today: dt.date, register: list[dict]) -> list[dict]:
    """Companies whose release says they present at a conference the register dates. The
    day is the headline's where it gives one, else the meeting's days. A company with a row
    of its own in the register keeps that one."""
    meetings = [r for r in register if r["kind"] == "conference" and not r["ticker"]
                and r["date"] and r.get("match") and r["window"][1] >= today.isoformat()]
    own = {(r["ticker"], r.get("match")) for r in register if r["ticker"]}
    out, seen = [], set()
    for m in meetings:
        # The year keeps last January's release off this one's meeting.
        since = (dt.date.fromisoformat(m["window"][0]) - dt.timedelta(days=60)).isoformat()
        for r in _releases(conn, today, (f"%{m['match']}%",)):
            key = (r["ticker"], m["match"])
            if key in seen or key in own or r["published_at"] < since \
                    or not _PRESENTS.search(r["title"]):
                continue
            seen.add(key)
            day = _title_day(r["title"], r["published_at"])
            window = [day.isoformat()] * 2 if day else m["window"]
            out.append(_row(MANAGEMENT, "conference", f"Presents at {m['what']}", window[0],
                            FIRM_DAY if day else STATED, ticker=r["ticker"], window=window,
                            why=r["title"], source_url=r["url"], match=m["match"],
                            meeting={k: m[k] for k in _MEETING}))
    return out


# --- holders ---------------------------------------------------------------------------
def _nth_monday(year: int, month: int, n: int) -> dt.date:
    first = dt.date(year, month, 1)
    return first + dt.timedelta(days=(7 - first.weekday()) % 7 + 7 * (n - 1))


def _business_day(day: dt.date) -> dt.date:
    """The day, or the next one the SEC accepts filings on. Of the federal holidays only
    Presidents' Day can meet a 13F deadline (mid-February, May, August and November:
    Veterans Day, 11 November, falls before the fourteenth)."""
    while day.weekday() >= 5 or day == _nth_monday(day.year, 2, 3):
        day += dt.timedelta(days=1)
    return day


def holders_due(today: dt.date) -> dict:
    """The next Form 13F deadline: 45 days after the quarter ends (Rule 13f-1), and where
    that is not a business day the next one (Rule 0-3)."""
    ends = [dt.date(y, m, d) for y in (today.year - 1, today.year)
            for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    due, end = min((_business_day(e + dt.timedelta(days=45)), e) for e in ends
                   if _business_day(e + dt.timedelta(days=45)) >= today)
    quarter = f"Q{(end.month + 2) // 3} {end.year}"
    return _row(OWNERSHIP, "13F", f"{quarter} institutional holdings due (Form 13F)",
                due.isoformat(), RULE, ticker=None, scope="all",
                why="who built or cut a position in the quarter; long positions of managers "
                    "over the reporting threshold only",
                source_url="https://www.sec.gov/rules-regulations/staff-guidance/"
                           "division-investment-management-frequently-asked-questions/"
                           "frequently-asked-questions-about-form-13f")


# --- policy ----------------------------------------------------------------------------
def policy(conn, today: dt.date) -> list[dict]:
    out = []
    for r in conn.execute(
            """SELECT title, effective_on, comments_close_on, url FROM policy_items
                WHERE effective_on >= ? OR comments_close_on >= ?""",
            (today.isoformat(),) * 2):
        if _ROUTINE_NOTICE.search(r["title"] or ""):
            continue
        for day, verb in ((r["comments_close_on"], "Comments close"),
                          (r["effective_on"], "Takes effect")):
            if day and day >= today.isoformat():
                out.append(_row(DEALS, "policy", f"{verb}: {r['title']}", day, FIRM_DAY,
                                ticker=None, scope="all", source_url=r["url"]))
    return out


# --- events with no feed ---------------------------------------------------------------
def same_event(a: dict, b: dict) -> bool:
    return all((a.get(k) or "").strip().lower() == (b.get(k) or "").strip().lower()
               for k in ("ticker", "what"))


def latest(rows: list) -> list:
    """One row an event: the last written, since the register is only added to."""
    out: dict = {}
    for r in rows:
        key = ((r.get("ticker") or "").strip().lower(), (r.get("what") or "").strip().lower())
        out.pop(key, None)
        out[key] = r
    return list(out.values())


def _stands(conn) -> set:
    """The rows a person has marked as standing on the review list (watch_events.py)."""
    out = set()
    if conn is None:
        return out
    for r in conn.execute(
            """SELECT e.row_json FROM company_events e
                 JOIN input_changes c ON c.event_id = e.event_key
                 JOIN reviews v ON v.item_key = 'change:' || c.change_key
                WHERE e.kind = 'watch_event' AND v.verdict = 'stands'"""):
        row = json.loads(r[0])
        out.add(tuple(row.get(k) or "" for k in ("ticker", "what", "date", "outcome")))
    return out


def no_feed(today: dt.date, path=None, conn=None) -> list[dict]:
    """The register's rows, the last one written for each event. ``unchecked_since`` is set
    on a row nobody has checked by its review day, so a stale row never reads as a current
    one. A row without a source or a checked day is not shown."""
    out, read = [], _stands(conn)
    for r in latest(_read(path, NO_FEED)):
        if not (r.get("what") and r.get("source_url") and r.get("checked_on")
                and r.get("signal") in SIGNALS):
            continue
        width = r.get("width") or "day"
        win = ([r["date"], r["end"]] if r.get("date") and r.get("end") else
               readout_dates.window(r["date"], width)
               if r.get("date") and width in readout_dates.WIDTH_MONTHS else None)
        row = _row(r["signal"], r.get("kind") or "event", r["what"], r.get("date") or None,
                   r.get("firm") if r.get("firm") in FIRMNESS else STATED,
                   ticker=(r.get("ticker") or "").upper() or None,
                   window=list(win) if win else None, label=r.get("label") or None,
                   why=r.get("why") or None, source_url=r["source_url"],
                   checked_on=r["checked_on"], unreviewed=r.get("reviewed") == "no" and tuple(
                       r.get(k) or "" for k in ("ticker", "what", "date", "outcome"))
                   not in read,
                   match=r.get("match") or None)
        if not row["ticker"]:
            row["scope"] = "all"
        if r.get("outcome"):
            row.update(status="landed", outcome=r["outcome"],
                       landed_on=r.get("happened_on") or r.get("date") or None)
        if (r.get("review_by") or "9999") < today.isoformat():
            row["unchecked_since"] = r["checked_on"]
        out.append(row)
    meetings = {r["match"]: {k: r[k] for k in _MEETING} for r in out
                if r["kind"] == "conference" and r["match"] and not r["ticker"]}
    for row in out:
        if row["ticker"] and row["match"] in meetings:
            row["meeting"] = meetings[row["match"]]
    return out
