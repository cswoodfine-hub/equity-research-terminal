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
def no_feed(today: dt.date, path=None) -> list[dict]:
    """The register's rows. ``unchecked_since`` is set on a row nobody has checked by its
    review day, so a stale row never reads as a current one. A row without a source or a
    checked day is not shown."""
    out = []
    for r in _read(path, NO_FEED):
        if not (r.get("what") and r.get("source_url") and r.get("checked_on")
                and r.get("signal") in SIGNALS):
            continue
        width = r.get("width") or "day"
        win = (readout_dates.window(r["date"], width)
               if r.get("date") and width in readout_dates.WIDTH_MONTHS else None)
        row = _row(r["signal"], r.get("kind") or "event", r["what"], r.get("date") or None,
                   r.get("firm") if r.get("firm") in FIRMNESS else STATED,
                   ticker=(r.get("ticker") or "").upper() or None,
                   window=list(win) if win else None, label=r.get("label") or None,
                   why=r.get("why") or None, source_url=r["source_url"],
                   checked_on=r["checked_on"], unreviewed=r.get("reviewed") == "no")
        if not row["ticker"]:
            row["scope"] = "all"
        if r.get("outcome"):
            row.update(status="landed", outcome=r["outcome"],
                       landed_on=r.get("happened_on") or r.get("date") or None)
        if (r.get("review_by") or "9999") < today.isoformat():
            row["unchecked_since"] = r["checked_on"]
        out.append(row)
    return out
