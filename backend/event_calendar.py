"""Every dated thing ahead of one company, in one list, in date order.

The dates live where they were found. A readout is a catalyst row, a panel vote is an
advisory committee notice, a loss of exclusivity is a patent or an exclusivity record,
and the day the cash runs out is arithmetic on the balance sheet. Each has its own view,
and a reader who wants to know what stands between today and a readout has to visit four
of them and hold the dates in their head. A raise that must happen before a result, or an
exclusivity that lapses the quarter after a successor reads out, is only visible when the
dates sit in one column.

This joins them and adds nothing. Every row keeps the date as its source states it and
says how firm that date is, in the source's own terms:

- **Catalysts**, pending and dated: readouts, PDUFA dates, regulatory decisions and
  submissions. Where the company has guided to a date of its own (``guided_date``), both
  are shown, because the registry's primary completion date and the company's "first
  half of 2027" are different claims and the gap between them is information.
- **Advisory committees** bound to the company (``adcomm_meetings``).
- **Losses of exclusivity** inside the window, at the date the valuation uses
  (``loe.loe_detail``'s ``valued_loe``), with its basis.
- **Cash out**, the day ``runway`` projects the cash is spent, for a company that burns.

- **What to watch** beside those (``watch_dates``): a partner's readout, results day, an
  officer's last day, a deal's end date, the 13F deadline, policy dates, and the events no
  feed carries.

Every row says which of four signals it is (data, management, ownership, deals and policy),
how firm its date is in the words of ``watch_dates.FIRMNESS``, and where it stands:

- ``ahead``: its date has not come.
- ``due``: its date has passed and no result is on file. A registry estimate is due once the
  primary completion it names has passed, and ``result_due_by`` says when the result is owed.
- ``reported``: the daily pulse carried a result that none of the book's own sources has
  confirmed. The pulse is a lead here, as everywhere: it never sets an outcome.
- ``landed``: settled in the last ``LANDED_DAYS`` days, with its outcome.

``events`` holds what is ahead, as it always has; ``due``, ``reported`` and ``landed`` are
lists of their own, so a page can put what has happened first. ``undated`` holds a deal
whose source states no closing date. What is not here is said in ``absent``. A row is kept
only with a date that parses to at least a month.

``for_universe`` is the same rows across every covered company, nearest first, one row an
event however many companies watch it.
"""

from __future__ import annotations

import calendar
import datetime as dt
import json
import re

import db
import readout_dates
import watch_dates as W

DEFAULT_DAYS = 365
UNIVERSE_DAYS = 30
LANDED_DAYS = 7           # how long a settled event stays on the list
LANDED_EVENT_DAYS = 45    # and how old its result may be when the book learns of it
# A readout still pending this long after its date is a question about the calendar and
# not an event to watch: the results check on Book and data holds those.
DUE_DAYS = 120
WIDE_DAYS = 93            # longer than a quarter
MAX_DAYS = 365 * 5
# A date known only to the month sorts at its first day and is marked as a month.
_PRECISION = {10: "day", 7: "month", 4: "year"}


def _sort_key(text: str) -> str:
    """An ISO day for ordering: "2027-03" sorts as the first of March, "2027" as the
    first of January."""
    text = (text or "").strip()
    if len(text) == 4:
        return text + "-01-01"
    if len(text) == 7:
        return text + "-01"
    return text[:10]


def _precision(text: str) -> str | None:
    return _PRECISION.get(len((text or "").strip()))


_FIRM_OF = {"agency": W.FIRM_DAY, "company": W.COMPANY_PERIOD, "registry": W.REGISTRY}


def _catalyst_rows(conn, company_id: int) -> list:
    return conn.execute(
        """SELECT cat.id, cat.catalyst_type, cat.expected_date, cat.date_confidence,
                  cat.title, cat.source_url, cat.is_curated, cat.asset_id,
                  cat.guided_date, cat.guided_confidence, cat.guided_source_url,
                  cat.guided_note, cat.guided_basis, cat.timing_checked_on,
                  cat.result_due_by, cat.description, a.is_marketed,
                  COALESCE(a.brand_name, a.generic_name, a.internal_code) AS asset,
                  i.name AS indication, t.acronym, t.conditions
             FROM catalysts cat
             LEFT JOIN assets a ON a.id = cat.asset_id AND a.owner_company_id = cat.company_id
             LEFT JOIN asset_indications ai ON ai.id = cat.asset_indication_id
             LEFT JOIN indications i ON i.id = ai.indication_id
             LEFT JOIN trials t ON t.nct_id = COALESCE(cat.nct_id,
                    CASE WHEN cat.source_url LIKE '%/study/NCT%'
                         THEN substr(cat.source_url, instr(cat.source_url, 'NCT'), 11) END)
            WHERE cat.company_id = ? AND cat.status = 'pending'
              AND cat.expected_date IS NOT NULL GROUP BY cat.id""", (company_id,)).fetchall()


def _catalysts(conn, company_id: int, today: str, until: str, due: bool = False,
               rows_in=None) -> list:
    """The pending catalysts in the window, or with ``due`` the ones whose every date has
    passed inside ``DUE_DAYS``."""
    rows = []
    floor = (dt.date.fromisoformat(today) - dt.timedelta(days=DUE_DAYS)).isoformat()
    for r in _catalyst_rows(conn, company_id) if rows_in is None else rows_in:
        key = _sort_key(r["expected_date"])
        guided_key = _sort_key(r["guided_date"]) if r["guided_date"] else None
        # In the window on either date: a readout the registry dates to last month and the
        # company guides to next spring is still ahead.
        claims = [k for k in (key, guided_key) if k]
        if due:
            # A month is past when it is over, not on its first day.
            last = max(_last_day(x) for x in (r["expected_date"], r["guided_date"]) if x)
            inside = [last] if floor <= last < today else []
        else:
            inside = [k for k in claims if today <= k <= until]
        when = readout_dates.basis(dict(r))
        # A company's quarter is ahead from the day it opens, not on its last day.
        if not due and not inside and when["basis"] == "company" and when["window"]:
            opens, closes = when["window"]
            if opens <= until and closes >= today:
                inside = [max(opens, today)]
        if not inside:
            continue
        rows.append({
            "date": r["expected_date"], "sort": min(inside),
            "precision": _precision(r["expected_date"]),
            "kind": r["catalyst_type"], "what": r["title"], "asset": r["asset"],
            "asset_id": r["asset_id"], "catalyst_id": r["id"],
            "firmness": r["date_confidence"],
            "guided_date": r["guided_date"], "guided_firmness": r["guided_confidence"],
            "guided_source_url": r["guided_source_url"],
            "curated": bool(r["is_curated"]), "source_url": r["source_url"],
            # What the date is: an agency's day, the company's period, or the registry's
            # window, never shown as a day (readout_dates.basis).
            "when": when,
            "signal": W.DATA, "firm": _FIRM_OF[when["basis"]], "window": when["window"],
            "label": when["label"], "status": "due" if due else "ahead",
            "result_due_by": r["result_due_by"],
            "nct_id": _nct(r["description"]) or _nct(r["source_url"]),
            "phase": _phase(r["title"]), "study": _study(r["acronym"], r["title"]),
            "indication": r["indication"] or _condition(r["conditions"]),
            "marketed": None if r["is_marketed"] is None else bool(r["is_marketed"]),
        })
    return rows


def _phase(title) -> str | None:
    found = re.match(r"(Phase [0-9/]+)\b", title or "")
    return found.group(1) if found else None


def _condition(conditions) -> str | None:
    """The first condition the registry lists for the study, as it writes it."""
    try:
        listed = json.loads(conditions or "[]")
    except ValueError:
        return None
    first = str(listed[0]) if listed else ""
    return re.split(r"[;,]", first)[0].strip() or None


def _nct(text) -> str | None:
    found = re.search(r"NCT\d{8}", text or "")
    return found.group(0) if found else None


def _last_day(text: str) -> str:
    """The last day a date can mean: a month its last day, a year its thirty-first of
    December."""
    text = (text or "").strip()
    if len(text) == 4:
        return text + "-12-31"
    if len(text) == 7:
        year, month = int(text[:4]), int(text[5:])
        return dt.date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    return text[:10]


def _landed(conn, today: dt.date) -> list:
    """What was settled in the last ``LANDED_DAYS`` days: a readout met or missed, an FDA
    decision, a deal closed. One row a catalyst, its newest standing resolution."""
    import catalyst_outcomes
    since = (today - dt.timedelta(days=LANDED_DAYS)).isoformat()
    oldest = (today - dt.timedelta(days=LANDED_EVENT_DAYS)).isoformat()
    out, seen = [], set()
    for r in conn.execute(
            """SELECT res.outcome, res.event_date, res.resolved_at, res.evidence, cat.id,
                      cat.catalyst_type, cat.title, cat.source_url, cat.asset_id,
                      cat.expected_date, cat.description, co.ticker,
                      COALESCE(a.brand_name, a.generic_name, a.internal_code) AS asset,
                      i.name AS indication, t.acronym, t.conditions
                 FROM catalyst_resolutions res JOIN catalysts cat ON cat.id = res.catalyst_id
                 JOIN companies co ON co.id = cat.company_id
                 LEFT JOIN assets a ON a.id = cat.asset_id
                 LEFT JOIN asset_indications ai ON ai.id = cat.asset_indication_id
                 LEFT JOIN indications i ON i.id = ai.indication_id
                 LEFT JOIN trials t ON cat.source_url LIKE '%/study/NCT%'
                      AND t.nct_id = substr(cat.source_url, instr(cat.source_url, 'NCT'), 11)
                WHERE res.outcome IN ('met', 'missed') AND cat.status = res.outcome
                  AND substr(res.resolved_at, 1, 10) >= ? AND res.event_date >= ? AND """
            + catalyst_outcomes.standing("res") + " ORDER BY res.id DESC", (since, oldest)):
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        link = re.search(r"https?://\S+?(?=:? |$)", r["evidence"] or "")
        fda = r["catalyst_type"] != "data readout"
        out.append({
            "signal": W.DATA, "kind": r["catalyst_type"], "what": r["title"],
            "asset": r["asset"], "asset_id": r["asset_id"], "catalyst_id": r["id"],
            "expected": r["expected_date"], "catalyst_url": r["source_url"],
            "ticker": r["ticker"], "date": r["event_date"], "firm": W.FIRM_DAY,
            "status": "landed", "landed_on": r["event_date"],
            "nct_id": _nct(r["description"]) or _nct(r["source_url"]),
            "phase": _phase(r["title"]), "study": _study(r["acronym"], r["title"]),
            "indication": r["indication"] or _condition(r["conditions"]),
            "outcome": (("approved" if fda else "met") if r["outcome"] == "met"
                        else ("not approved" if fda else "missed")),
            "source_url": link.group(0) if link else r["source_url"],
        })
    return out


def _reported(conn, today: dt.date, landed: list, links: list = ()) -> list:
    """Results the pulse carried that no source of the book's own has confirmed, one row
    a story. A story about a drug whose event has landed is left out: Praxis's rejection
    was on file, and the pulse went on writing about it."""
    import results_check
    out, seen = [], set()
    # Settled stories are matched over the pulse's own window, not the list's seven days.
    done = [((r["ticker"] or "").upper(), _words(r["asset"], r["what"]))
            for r in landed]
    for r in conn.execute(
            """SELECT co.ticker, cat.title, res.event_date,
                      COALESCE(a.brand_name, '') || ' ' || COALESCE(a.generic_name, '') AS asset
                 FROM catalyst_resolutions res JOIN catalysts cat ON cat.id = res.catalyst_id
                 JOIN companies co ON co.id = cat.company_id
                 LEFT JOIN assets a ON a.id = cat.asset_id
                WHERE res.outcome IN ('met', 'missed') AND res.event_date >= ?""",
            ((today - dt.timedelta(days=results_check.LEAD_DAYS + 7)).isoformat(),)):
        done.append((r["ticker"], _words(r["asset"], r["title"])))
    # A result recorded under the company that runs the study answers a story led by its
    # partner's name: J&J's milvexian failure, told as Bristol Myers Squibb's.
    done += [(link["ticker"], words) for t, words in list(done) for link in links
             if link["owner"] == t and words & _words(link["asset"])]
    for lead in results_check.unconfirmed(conn, today):
        day, _, headline = lead["why"].partition(": ")
        low = headline.lower()
        if any(t == lead["ticker"] and any(w in low for w in words) for t, words in done):
            continue
        key = (lead["ticker"], lead["url"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"signal": W.DATA, "kind": lead["name"], "what": headline,
                    "ticker": lead["ticker"], "date": day, "firm": W.FIRM_DAY,
                    "status": "reported", "source_url": lead["url"],
                    "why": "carried by the daily pulse (AI summary) and by none of the "
                           "book's own sources, so nothing has been changed on it"})
    return out


def _study(acronym: str | None, title: str | None) -> str | None:
    """The study's name. The registry holds an acronym of 14 characters at most, so
    LIBREXIA-STROKE is filed as LIBREXIA-STROK: the title's own spelling where it runs on."""
    if not acronym:
        return None
    whole = re.search(re.escape(acronym) + r"[A-Za-z0-9-]*", title or "", re.I)
    return whole.group(0) if whole and len(acronym) >= 14 else acronym


_COMMON = {"phase", "study", "trial", "decision", "pdufa", "treatment", "readout", "data",
           "patients", "adults", "disease", "with", "from", "therapy", "vaccine"}


def _words(*texts) -> set:
    """The drug's own names in a title or asset: words of six letters or more that are
    not trial vocabulary, read up to the first comma."""
    out = set()
    for text in texts:
        head = re.sub(r"^Phase [0-9/]+,\s*", "", text or "").split(",")[0]
        out |= {w for w in re.findall(r"[a-z][a-z0-9-]{5,}", head.lower())
                if w not in _COMMON}
    return out


def _panels(conn, company_id: int, today: str, until: str) -> list:
    return [{
        "date": r["meeting_date"], "sort": r["meeting_date"], "precision": "day",
        "kind": "advisory committee",
        "what": " ".join(x for x in (r["committee"], r["product"]) if x),
        "asset_id": r["asset_id"], "firmness": "scheduled in the Federal Register",
        "source_url": r["url"], "signal": W.DATA, "firm": W.FIRM_DAY, "status": "ahead",
        "window": [r["meeting_date"]] * 2,
    } for r in conn.execute(
        """SELECT committee, meeting_date, product, asset_id, url FROM adcomm_meetings
            WHERE company_id = ? AND meeting_date BETWEEN ? AND ?""",
        (company_id, today, until))]


def _filed_report(conn, company_id: int, forms: tuple) -> str | None:
    """The newest filed report of these forms, for a row that rests on one."""
    marks = ",".join("?" * len(forms))
    row = conn.execute(f"SELECT url FROM filings WHERE company_id = ? AND form_type IN ({marks})"
                       " AND url LIKE 'http%' ORDER BY filed_date DESC LIMIT 1",
                       (company_id, *forms)).fetchone()
    return row["url"] if row else None


def _expiry_source(basis: str | None, code: str | None, annual: str | None) -> str | None:
    """Where an expiry can be checked: the page its basis names, the filer's annual report
    where the date is the filer's, else FDA's own patent listing for the application."""
    basis = basis or ""
    link = re.search(r"\b((?:https?://)?(?:[a-z0-9-]+\.)+(?:com|org|gov)/[^\s),;]+)", basis)
    if link:
        return link.group(1) if link.group(1).startswith("http") else "https://" + link.group(1)
    if re.search(r"\b(?:10-K|20-F|annual report|finance report)\b", basis, re.I):
        return annual
    import use_codes
    app = re.fullmatch(r"(N|A)DA(\d{6})", code or "")
    if app and "patent" in basis:
        return use_codes.PAGE_URL.format(product="001", number=app.group(2), kind=app.group(1))
    return "https://purplebooksearch.fda.gov/" if (code or "").startswith("BLA") else None


def _exclusivities(db_path, ticker: str, today: str, until: str, annual=None) -> list:
    import loe
    out = []
    for r in loe.loe_detail(db_path, ticker) or []:
        day = r.get("valued_loe") or r.get("loe")
        if not day or not (today <= _sort_key(day) <= until):
            continue
        out.append({
            "date": day, "sort": _sort_key(day), "precision": _precision(day),
            "kind": "loss of exclusivity",
            "what": r.get("brand_name") or r.get("generic_name"),
            "asset": r.get("brand_name") or r.get("generic_name"),
            "asset_id": r.get("asset_id"),
            "firmness": r.get("valued_loe_basis") or r.get("loe_basis"),
            "challenged": bool(r.get("challenged")),
            "signal": W.DATA, "firm": W.PATENT, "status": "ahead", "window": [day, day],
            "why": r.get("valued_loe_basis") or r.get("loe_basis"),
            "source_url": _expiry_source(r.get("valued_loe_basis") or r.get("loe_basis"),
                                         r.get("internal_code"), annual),
        })
    return out


def _cash_out(db_path, ticker: str, today: str, until: str) -> tuple:
    """(row or None, the runway headline for context)."""
    import runway
    try:
        got = runway.for_company(db_path, ticker)
    except Exception:                      # a company with no balance sheet on file
        got = None
    if not got:
        return None, None
    context = {"runway_months": got.get("runway_months"), "cash_as_of": got.get("cash_as_of"),
               "funded_to_readout": got.get("funded_to_readout"),
               "burn_basis": got.get("burn_basis")}
    day = got.get("cash_out")
    if not day or not (today <= _sort_key(day) <= until):
        return None, context
    return ({"date": day, "sort": _sort_key(day), "precision": _precision(day),
             "kind": "cash out", "what": "cash spent at the current burn",
             "firmness": "projected from the last balance sheet and the trailing burn",
             "signal": W.DATA, "firm": W.PROJECTED, "status": "ahead", "window": [day, day]},
            context)


def _shared(conn, today: dt.date) -> dict:
    """The reads that are the same whichever company is asked for, made once: the pulse's
    unconfirmed stories alone take a second, and the universe asks for every company."""
    landed = _landed(conn, today)
    register = W.no_feed(today, conn=conn)
    links = W.partner_links(conn)
    return {"links": links, "landed": landed,
            "reported": _reported(conn, today, landed, links),
            "other": (W.deals() + W.officers(conn, today) + W.policy(conn, today)
                      + W.results_days(conn, today) + W.conferences(conn, today, register)
                      + [W.holders_due(today)] + register)}


def _other_dates(shared: dict, today: dt.date, until: str, ticker: str) -> tuple:
    """(ahead, due, landed, undated) from ``watch_dates``: the rows about the company and
    the ones that are for everybody."""
    start = today.isoformat()
    rows = [r for r in shared["other"] if r["ticker"] in (None, ticker)]
    # A company that presents at a meeting has its own row for it.
    own = {r["match"] for r in rows if r["ticker"] and r.get("match")}
    rows = [r for r in rows if r["ticker"] or r.get("match") not in own]
    ahead, due, landed, undated = [], [], [], []
    for r in rows:
        if r["status"] == "landed":
            if (r.get("landed_on") or "") >= (today - dt.timedelta(days=LANDED_DAYS)).isoformat():
                landed.append(r)
            continue
        if not r["date"]:
            undated.append(r)
            continue
        opens, closes = r["window"]
        if closes < start:
            # A meeting or a results day that has passed is over, not awaiting an answer.
            if r["kind"] not in ("conference", "results"):
                due.append({**r, "status": "due"})
        elif opens <= until:
            ahead.append({**r, "precision": _precision(r["date"]),
                          "sort": max(opens, start)})
    return ahead, due, landed, undated


def _partner_rows(conn, links: list, ticker: str, today: str, until: str) -> tuple:
    """(ahead, due) readouts of a partner's study that this company watches."""
    ahead, due = [], []
    for link in links:
        if link["ticker"] != ticker:
            continue
        owner = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                             (link["owner"],)).fetchone()
        if owner is None:
            continue
        mine = [r for r in _catalyst_rows(conn, owner["id"])
                if (r["asset"] or "").lower() == link["asset"].lower()]
        for into, late in ((ahead, False), (due, True)):
            into += [{**r, "owner": link["owner"], "partner_source": link["source"]}
                     for r in _catalysts(conn, owner["id"], today, until, late, mine)]
    return ahead, due


def _landed_for(shared: dict, ticker: str) -> list:
    """The company's own settled events, and those of a partner's asset it watches."""
    watched = {(x["owner"], x["asset"].lower()) for x in shared["links"]
               if x["ticker"] == ticker}
    return ([dict(r) for r in shared["landed"] if r["ticker"] == ticker]
            + [{**r, "owner": r["ticker"]} for r in shared["landed"]
               if (r["ticker"], (r["asset"] or "").lower()) in watched])


def _with_stakes(rows: list, ticker: str, stakes_for, close) -> bool:
    """What the book prices on each readout, onto its row: the swing a share and as a
    part of the price. Read from the cached stakes and never worked out here. False where
    that read has not been made yet, so a caller can leave the answer uncached."""
    ids = {r.get("catalyst_id") for r in rows if r.get("catalyst_id") and not r.get("owner")}
    if not ids or stakes_for is None:
        return True
    got = stakes_for(ticker)
    if got is None:
        return False
    priced = {g["id"]: g for g in got.get("priced") or []}
    for r in rows:
        gate = priced.get(r.get("catalyst_id")) if not r.get("owner") else None
        if gate and gate.get("per_share") is not None:
            r["stake"] = {"per_share": gate["per_share"], "p_gate": gate.get("p_gate"),
                          "pct_of_price": gate["per_share"] / close if close else None}
    return True


def _close(conn, company_id: int):
    row = conn.execute("SELECT close FROM prices WHERE company_id = ? AND close IS NOT NULL"
                       " ORDER BY as_of DESC LIMIT 1", (company_id,)).fetchone()
    return row["close"] if row else None


def _matched(reported: list, due: list, ahead: list) -> tuple:
    """A pulse story about a study the calendar still holds is that study's row, marked
    reported, and not a second one. Only where the headline names the drug and exactly one
    of its studies is left to it: by acronym, or the drug has one open study."""
    out = []
    for story in reported:
        low = story["what"].lower()
        mine = [r for r in due + ahead if r.get("asset") and r.get("kind") == "data readout"
                and any(w in low for w in _words(r["asset"]))]
        named = [r for r in mine if any(
            a.lower() in low for a in re.findall(r"\b[A-Z][A-Z0-9]{3,}(?:-[A-Za-z0-9]+)+\b",
                                                 r["what"] or ""))]
        hit = named[0] if len(named) == 1 else mine[0] if len(mine) == 1 else None
        out.append({**story, **({"catalyst_id": hit["catalyst_id"], "asset": hit["asset"],
                                 "nct_id": hit.get("nct_id")} if hit else {})})
    taken = {r.get("catalyst_id") for r in out if r.get("catalyst_id")}
    return (out, [r for r in due if r.get("catalyst_id") not in taken],
            [r for r in ahead if r.get("catalyst_id") not in taken])


def for_company(db_path=None, ticker: str = "", days: int = DEFAULT_DAYS,
                today=None, stakes_for=None, shared: dict | None = None) -> dict | None:
    """The dated events of one company: ahead, soonest first, then due, reported and
    landed. None for an unknown ticker. ``stakes_for(ticker)`` is the cached stakes read."""
    ticker = (ticker or "").strip().upper()
    today = today or dt.date.today()
    days = max(1, min(int(days or DEFAULT_DAYS), MAX_DAYS))
    start, until = today.isoformat(), (today + dt.timedelta(days=days)).isoformat()
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id, name FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()
        if company is None:
            return None
        catalysts = _catalyst_rows(conn, company["id"])
        shared = shared or _shared(conn, today)
        partner_ahead, partner_due = _partner_rows(conn, shared["links"], ticker, start,
                                                   until)
        rows = (_catalysts(conn, company["id"], start, until, rows_in=catalysts)
                + partner_ahead + _panels(conn, company["id"], start, until))
        other, other_due, other_landed, undated = _other_dates(shared, today, until, ticker)
        rows += other
        due = (_catalysts(conn, company["id"], start, until, True, catalysts)
               + partner_due + other_due)
        landed = _landed_for(shared, ticker) + other_landed
        # A decision entered twice is settled once: the row still open on the same source,
        # kind and date as one that has landed is the same decision.
        settled = {(r["catalyst_url"], r["kind"], r["expected"]) for r in landed
                   if r.get("expected")}
        rows = [r for r in rows if (r.get("source_url"), r["kind"], r["date"]) not in settled]
        reported, due, rows = _matched(
            [dict(r) for r in shared["reported"] if r["ticker"] == ticker], due, rows)
        close = _close(conn, company["id"])
        annual = _filed_report(conn, company["id"], ("10-K", "20-F", "40-F"))
        newest = _filed_report(conn, company["id"], ("10-Q", "10-K", "20-F"))
        last_results = conn.execute(
            "SELECT MAX(reported_on) FROM earnings_surprises WHERE company_id = ?",
            (company["id"],)).fetchone()[0]
        overdue = conn.execute(
            """SELECT COUNT(*) FROM catalysts WHERE company_id = ? AND status = 'pending'
                AND expected_date IS NOT NULL AND length(expected_date) = 10
                AND expected_date < ?""", (company["id"], start)).fetchone()[0]
    finally:
        conn.close()
    rows += _exclusivities(db_path, ticker, start, until, annual)
    cash, runway_context = _cash_out(db_path, ticker, start, until)
    if cash:
        rows.append({**cash, "source_url": newest})
    for row in rows:
        row["order"] = _order(row, today)
    rows.sort(key=lambda r: (r["order"], r["kind"]))
    complete = _with_stakes(rows + due + reported, ticker, stakes_for, close)
    for row in rows + due:
        row.pop("sort", None)
    due.sort(key=lambda r: _last_day(r["date"]), reverse=True)
    landed.sort(key=lambda r: r.get("landed_on") or "", reverse=True)
    return {
        "ticker": ticker, "name": company["name"], "from": start, "to": until,
        "events": rows, "due": due, "reported": reported, "landed": landed,
        "undated": undated, "signals": list(W.SIGNALS), "complete": complete,
        "runway": runway_context,
        "pending_past_due": overdue,
        "last_results_reported": last_results,
        "absent": [
            "A results day is the company's own where its release gave one in the headline; "
            "else it is Nasdaq's, marked projected where Nasdaq projects it.",
            "Conference slots come from a release that names the meeting. Other events with "
            "no feed are held only where someone has entered them with a source "
            "(data/watch_events.csv).",
        ],
    }


def for_universe(db_path=None, days: int = UNIVERSE_DAYS, today=None, stakes_for=None) -> dict:
    """Every covered company's rows in the next ``days``, nearest first, one row an event.

    ``events`` leaves out what would bury the rest: a registry estimate for a study the
    book prices nothing on. Those are in ``quiet``, by company, and counted. ``busiest``
    ranks the companies by the events in ``events`` that are their own."""
    today = today or dt.date.today()
    days = max(1, min(int(days or UNIVERSE_DAYS), DEFAULT_DAYS))
    conn = db.get_connection(db_path)
    try:
        companies = [dict(r) for r in conn.execute(
            "SELECT ticker, name FROM companies ORDER BY ticker")]
        shared = _shared(conn, today)
    finally:
        conn.close()
    lists = {k: {} for k in ("events", "due", "reported", "landed", "undated")}
    complete = True
    for company in companies:
        got = for_company(db_path, company["ticker"], days, today, stakes_for, shared)
        complete = complete and got["complete"]
        for name, into in lists.items():
            for r in got[name]:
                r = dict(r)
                key = (r.get("catalyst_id") or r.get("source_url"), r["kind"],
                       None if r.get("catalyst_id") else r["what"], r["date"])
                if r["kind"] == "conference" and r.get("match"):
                    # One meeting, one row, with the companies that present at it.
                    key = ("conference", r["match"])
                    r.update(r.pop("meeting", None) or {})
                row = into.setdefault(key, {**r, "tickers": []})
                if r.get("scope") == "all":
                    continue
                # The company the study is filed under first, then who else watches it.
                own = r.get("owner") or r.get("ticker") or company["ticker"]
                for t in (own, company["ticker"]):
                    if t not in row["tickers"]:
                        row["tickers"].append(t)
                if own == company["ticker"] and r["kind"] != "conference":
                    row["tickers"].remove(own)
                    row["tickers"].insert(0, own)
                if r.get("stake") and not row.get("stake"):
                    row["stake"] = r["stake"]
                if not r.get("owner"):
                    row.pop("owner", None)
    out = {k: list(v.values()) for k, v in lists.items()}
    until = (today + dt.timedelta(days=days)).isoformat()

    def quiet(r):
        return r["firm"] == W.REGISTRY and not r.get("stake")
    # Near by its own date: "2027" opens inside the next thirty days and is not near.
    ahead = sorted((r for r in out["events"] if r["order"] <= until),
                   key=lambda r: (r["order"], r["kind"], r["what"] or ""))
    loud = [r for r in ahead if not quiet(r)]
    counts: dict = {}
    for r in loud:
        for t in r["tickers"]:
            counts[t] = counts.get(t, 0) + 1
    names = {c["ticker"]: c["name"] for c in companies}
    busiest = [{"ticker": t, "name": names.get(t), "events": n, "next": next(
                    r for r in loud if t in r["tickers"])["date"]}
               for t, n in counts.items()]
    busiest.sort(key=lambda b: (-b["events"], b["next"], b["ticker"]))
    quiet_due = sum(1 for r in out["due"] if quiet(r))
    out["due"] = [r for r in out["due"] if not quiet(r)]
    out["reported"].sort(key=lambda r: r["date"], reverse=True)
    out["landed"].sort(key=lambda r: r.get("landed_on") or "", reverse=True)
    return {"from": today.isoformat(), "to": until,
            "days": days, "companies": len(companies), "events": loud,
            "quiet": [r for r in ahead if quiet(r)], "due": out["due"],
            "reported": out["reported"], "landed": out["landed"],
            "undated": out["undated"], "quiet_due": quiet_due, "busiest": busiest,
            "complete": complete}


def _order(r: dict, today: dt.date) -> str:
    """The day an event sorts at. A day, a month or a quarter sorts at its first day, or
    today once it has opened. A longer period sorts at its end: "2027" read as January put
    a result the company dates to the year ahead of an FDA decision in March."""
    if r["firm"] == W.REGISTRY:
        first = _sort_key(r["date"])
        return first if first >= today.isoformat() else today.isoformat()
    first, last = r.get("window") or [r["date"]] * 2
    return _last_day(last) if _wide(r) else max(_sort_key(first), today.isoformat())


def _wide(r: dict) -> bool:
    """A period longer than a quarter."""
    first, last = r.get("window") or [r["date"]] * 2
    return r["firm"] != W.REGISTRY and (
        dt.date.fromisoformat(_last_day(last))
        - dt.date.fromisoformat(_sort_key(first))).days > WIDE_DAYS
