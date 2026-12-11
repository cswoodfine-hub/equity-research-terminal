"""Did each result the book heard of change something? (2026-12-04)

A result reaches the book and moves nothing in more ways than one, and each was found
only when someone read the pulse and asked why nothing happened:

- the release named a study the registry dates months away, so the resolver never
  looked (RECHARGE-2 six months early; ICONIC-CD's Phase 2 part two years early);
- the release carried more than one result and the reader recorded one (Biogen's win
  and two misses; Novartis's win and miss);
- the company's own feed did not carry it at all, and only the pulse did (J&J's
  ICONIC-CD), or the feed had been dead for years (Novartis's, last item 2021).

The resolver now closes a study a release names, whatever its date
(``catalyst_outcomes._named_results``). This is the check behind it: three lists the
book-data page shows as tiles, each amber while it holds anything, so a result that
moved nothing is named the day it happens and not found a week later.

- **Results that closed no study.** A positive or negative result read in the last
  ``RESULT_DAYS`` that no catalyst resolution cites, each with why, where the book can
  say: it names several studies of the drug, it is the Phase 2 part of a Phase 2/3
  study, the drug is not modelled, or it names no study the calendar holds.
- **Pulse results no company source confirms.** A pulse item about a readout, an
  approval or a rejection, led by a covered company's name, with no result or
  regulatory item from the company's own sources within ``CONFIRM_DAYS``. The pulse is
  never evidence (pulse.py); here it is a lead that the book's own sources missed.
- **Quiet press feeds.** A company whose newest release from its own feed is older
  than ``QUIET_DAYS``, or that has no feed.

Reads; never writes, and never fetches: an announcement's text is read only where the
resolver has already cached it.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib

import catalyst_outcomes as C
import company_names

RESULT_DAYS = 30
LEAD_DAYS = 14
CONFIRM_DAYS = 3
QUIET_DAYS = 45
LEAD_KINDS = ("readout", "approval", "rejection")
PRESS = ("press_ir", "press_page")
COMPANY_SOURCES = ("press_ir", "press_page", "edgar_8k", "fda_drugs", "fda_press",
                   "fda_safety", "ema")
# EMA's titles say "Status: Opinion" and "Status: Authorised" (fetchers/news_ema.py).
REGULATORY_WORDS = ("approv", "fda", "complete response", "crl", "authoriz", "authoris",
                    "chmp", "opinion", "rejects", "refus")


def _shift(day: str, days: int) -> str:
    return (dt.date.fromisoformat(day[:10]) + dt.timedelta(days=days)).isoformat()


APPLIED_DAYS = 7


def _drug_words(drug: str | None) -> list[str]:
    """The words a drug is named by in a headline: "Rhapsido (remibrutinib)" is
    rhapsido and remibrutinib."""
    import re
    return [w for w in re.split(r"[^a-z0-9-]+", (drug or "").lower()) if len(w) >= 4]


def _held(conn, company_id) -> list:
    """(asset id, every name it goes by), the resolver's names (aliases included)."""
    return [(a["id"], C._names(conn, a["id"])) for a in conn.execute(
        "SELECT id FROM assets WHERE owner_company_id = ?", (company_id,))]


def _applied(conn, r) -> bool:
    """Whether the result moved the calendar: a resolution cites it by its accession or
    its release's URL, or a study of the same drug was closed met or missed within
    APPLIED_DAYS of it, by another reading of the same news (the release and the 8-K
    are two results of one event) or by hand."""
    ids = [i for i, names in _held(conn, r["company_id"])
           if C._drug_matches(r["drug"], names, None)]
    if ids:
        marks = ",".join("?" * len(ids))
        if conn.execute(
                f"""SELECT 1 FROM catalyst_resolutions res
                      JOIN catalysts k ON k.id = res.catalyst_id
                     WHERE k.asset_id IN ({marks}) AND res.outcome IN ('met', 'missed')
                       AND res.event_date BETWEEN ? AND ? LIMIT 1""",
                (*ids, _shift(r["event_date"], -APPLIED_DAYS),
                 _shift(r["event_date"], APPLIED_DAYS))).fetchone():
            return True
    if conn.execute("SELECT 1 FROM catalyst_resolutions WHERE outcome IN ('met', 'missed')"
                    " AND evidence LIKE ? LIMIT 1", (f"%readout {r['accession']}:%",)).fetchone():
        return True
    url = r["source_url"] or ""
    return bool(url) and bool(conn.execute(
        "SELECT 1 FROM catalyst_resolutions WHERE outcome IN ('met', 'missed')"
        " AND evidence LIKE ? LIMIT 1", (f"%{url}%",)).fetchone())


def _why(conn, r) -> str:
    """Why a result closed nothing, as far as the book can say without a fetch."""
    text = C.announcement_text(conn, dict(r), fetch=False)
    phase = int(r["phase"]) if r["phase"] is not None else None
    named = C.studies_named(conn, r["company_id"], text, r["drug"] or "", phase)
    labels = [n["acronym"] or n["nct_id"] for n in named]
    if len(named) > 1:
        return (f"names {len(named)} studies of the drug ({', '.join(labels[:5])}), and the "
                "reader records one outcome for a release; read it and close each by hand")
    if not any(C._drug_matches(r["drug"], names, None)
               for _i, names in _held(conn, r["company_id"])):
        return (f"no asset of the company goes by \"{r['drug']}\": it is not modelled, or "
                "it is held under another name the release does not use")
    if named:
        cat = conn.execute(
            "SELECT title, status FROM catalysts WHERE description = ? AND catalyst_type ="
            " 'data readout' ORDER BY id DESC LIMIT 1", (named[0]["nct_id"],)).fetchone()
        if cat is None:
            return f"names {labels[0]}, which has no readout on the calendar"
        if C._SEAMLESS.search(cat["title"] or "") and phase == 2:
            return (f"the Phase 2 part of {labels[0]}, a Phase 2/3 study that goes on: the "
                    "odds the Phase 3 part carries are the analyst's to step")
        return f"names {labels[0]}, whose readout is {cat['status']}"
    last = conn.execute(
        "SELECT evidence FROM catalyst_resolutions WHERE evidence LIKE ? ORDER BY id DESC"
        " LIMIT 1", (f"readout {r['accession']}:%",)).fetchone()
    if last:
        return last["evidence"].split(": ", 1)[-1]
    return "names no study the calendar holds, and none was due when it was announced"


def unapplied(conn, today: dt.date) -> list[dict]:
    """The results of the last RESULT_DAYS that no catalyst resolution cites."""
    since = (today - dt.timedelta(days=RESULT_DAYS)).isoformat()
    out, seen = [], set()
    for r in conn.execute(
            """SELECT t.accession, t.company_id, t.drug, t.phase, t.outcome, t.event_date,
                      t.quote, t.source_url, t.source, c.ticker
                 FROM trial_readouts t JOIN companies c ON c.id = t.company_id
                WHERE t.outcome IN ('positive', 'negative') AND t.event_date >= ?
                ORDER BY t.event_date DESC""", (since,)):
        if _applied(conn, r):
            continue
        # The release and the 8-K that carries it are one result, read twice.
        twin = (r["company_id"], (r["drug"] or "").lower(), r["event_date"])
        if twin in seen:
            continue
        seen.add(twin)
        out.append({"ticker": r["ticker"], "name": r["drug"],
                    "why": (f"Phase {r['phase']} {r['outcome']} on {r['event_date']}: "
                            f"{_why(conn, r)}"),
                    "accession": r["accession"], "url": r["source_url"]})
    return out


def _led_by(headline: str, ticker: str, name: str) -> bool:
    """Whether the pulse item is about the company and not a read-across to it: the
    headline opens with its name or carries its ticker in brackets."""
    head = (headline or "").strip()
    if f"({ticker})" in head:
        return True
    return any(head.lower().startswith(n.lower()) for n in
               company_names.press_names(ticker, name) if n)


def unconfirmed(conn, today: dt.date) -> list[dict]:
    """Pulse results about a covered company that none of its own sources carried."""
    since = (today - dt.timedelta(days=LEAD_DAYS)).isoformat()
    marks = ",".join("?" * len(LEAD_KINDS))
    out = []
    for r in conn.execute(
            f"""SELECT p.id, p.kind, p.headline, p.url,
                       COALESCE(p.published_at, p.pulse_date) AS day,
                       c.id AS company_id, c.ticker, c.name
                  FROM pulse_items p
                  JOIN pulse_item_companies pc ON pc.item_id = p.id
                  JOIN companies c ON c.id = pc.company_id
                 WHERE p.kind IN ({marks}) AND p.pulse_date >= ?
                 ORDER BY day DESC""", (*LEAD_KINDS, since)):
        if not _led_by(r["headline"], r["ticker"], r["name"]):
            continue
        lo, hi = _shift(r["day"], -CONFIRM_DAYS), _shift(r["day"], CONFIRM_DAYS)
        head = (r["headline"] or "").lower()
        # A result of the same drug: J&J's JNJ-7528 release the day before does not
        # confirm the pulse's ICONIC-CD.
        held = _held(conn, r["company_id"])

        def names_of(drug):
            """The drug's own words and every name of the asset it is: the pulse says
            Icotyde where the release says icotrokinra."""
            words = set(_drug_words(drug))
            for _i, names in held:
                if C._drug_matches(drug, names, None):
                    words.update(w for n in names for w in _drug_words(n))
            return words
        found = any(
            any(w in head for w in names_of(t["drug"]))
            for t in conn.execute(
                """SELECT drug FROM trial_readouts WHERE company_id = ?
                      AND outcome IN ('positive', 'negative') AND event_date BETWEEN ? AND ?""",
                (r["company_id"], lo, hi)))
        if not found and r["kind"] != "readout":
            marks2 = ",".join("?" * len(COMPANY_SOURCES))
            for n in conn.execute(
                    f"""SELECT title FROM news WHERE company_id = ? AND source IN ({marks2})
                          AND substr(published_at, 1, 10) BETWEEN ? AND ?""",
                    (r["company_id"], *COMPANY_SOURCES, lo, hi)):
                if any(w in (n["title"] or "").lower() for w in REGULATORY_WORDS):
                    found = True
                    break
        if not found:
            # Or the headline names one of the drug's studies that a result read then
            # is of: Merck's TroFuse-015 is sac-TMT in the headline and sacituzumab
            # tirumotecan in the release.
            studies = C.studies_named(conn, r["company_id"], r["headline"] or "")
            found = any(
                s["asset_id"] is not None and C._drug_matches(
                    t["drug"], dict(held).get(s["asset_id"], []), None)
                for s in studies
                for t in conn.execute(
                    """SELECT drug FROM trial_readouts WHERE company_id = ?
                          AND outcome IN ('positive', 'negative') AND event_date BETWEEN ? AND ?""",
                    (r["company_id"], lo, hi)))
        if found:
            continue
        out.append({"ticker": r["ticker"], "name": r["kind"],
                    "why": f"{r['day'][:10]}: {r['headline']}", "url": r["url"]})
    return out


QUIET_REGISTER = pathlib.Path(__file__).resolve().parent.parent / "data" / "quiet_feeds.csv"


def quiet_in_fact(path: pathlib.Path | None = None) -> dict:
    """The companies a person has found quiet in fact, by ticker (data/quiet_feeds.csv).

    A feed that answers and says nothing is not always a feed to fix: Sangamo has been in
    Chapter 11 since June 2026 and has sold its programmes, and Adaptimmune sold its
    products and left the SEC in 2025. Each row names the newest release read, why the
    company issues no more, the filing that says so, and a day to look again."""
    path = path or QUIET_REGISTER
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {r["ticker"]: {k: (v or "").strip() for k, v in r.items()} for r in rows}


def _settled_quiet(row: dict | None, newest: str | None, today: dt.date) -> bool:
    """Whether a register row answers for a quiet feed: the feed has said nothing newer
    than the release the row read, and the row's day to look again has not come."""
    if not row:
        return False
    try:
        if today > dt.date.fromisoformat(row.get("review_by") or ""):
            return False
    except ValueError:
        return False
    return newest is not None and newest <= (row.get("newest_release") or "")


def quiet_feeds(conn, today: dt.date, register: dict | None = None,
                settled: list | None = None) -> tuple[list[dict], int]:
    """(companies whose own press feed has said nothing in QUIET_DAYS, companies).

    A company on the quiet register (``quiet_in_fact``) is left out while its row holds,
    and is appended to ``settled`` where one is given."""
    register = quiet_in_fact() if register is None else register
    cutoff = (today - dt.timedelta(days=QUIET_DAYS)).isoformat()
    marks = ",".join("?" * len(PRESS))
    rows = conn.execute(
        f"""SELECT c.ticker, c.ir_rss_url,
                   (SELECT MAX(substr(published_at, 1, 10)) FROM news n
                     WHERE n.company_id = c.id AND n.source IN ({marks})) AS newest
              FROM companies c ORDER BY c.ticker""", PRESS).fetchall()
    out = []
    for r in rows:
        if r["newest"] is None:
            out.append({"ticker": r["ticker"], "name": "no feed",
                        "why": ("its feed address returns nothing" if r["ir_rss_url"]
                                else "no press feed or page on file")})
        elif r["newest"] < cutoff and _settled_quiet(register.get(r["ticker"]),
                                                     r["newest"], today):
            if settled is not None:
                row = register[r["ticker"]]
                settled.append({"ticker": r["ticker"], "name": "quiet in fact",
                                "why": (f"{row.get('reason')} (newest release {r['newest']};"
                                        f" look again by {row.get('review_by')})"),
                                "url": row.get("source_url")})
        elif r["newest"] < cutoff:
            out.append({"ticker": r["ticker"], "name": "quiet",
                        "why": f"newest release {r['newest']}"})
    return out, len(rows)


def build(conn, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    in_fact: list = []
    quiet, companies = quiet_feeds(conn, today, settled=in_fact)
    return {"unapplied": unapplied(conn, today), "unconfirmed": unconfirmed(conn, today),
            "quiet": quiet, "quiet_in_fact": in_fact, "companies": companies}
