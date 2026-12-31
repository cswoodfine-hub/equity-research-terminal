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
(``catalyst_outcomes._named_results``). This is the check behind it: four lists the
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
- **Results a filing states, still pending** (2026-12-26). A study whose result the
  company's own 10-Q or 10-K says it announced, held by the book as a pending readout
  with nothing on the record (``filed_results.py``). A lead, like the pulse's.

Reads; never writes, and never fetches: an announcement's text is read only where the
resolver has already cached it.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re

import catalyst_outcomes as C
import company_names

RESULT_DAYS = 30
LEAD_DAYS = 14
CONFIRM_DAYS = 3
QUIET_DAYS = 45
LEAD_KINDS = ("readout", "approval", "rejection")
# A drug stopped, paused or put on hold reaches the pulse under whatever kind its writer
# chose: GSK's pause of mocertatug rezetecan (2026-12-21) was "regulatory", Cabaletta's
# "other". GSK said it on no page the book reads, so the pulse was the only word of it.
# These are read from the headline and listed as "stop".
STOPPED = re.compile(r"\b(?:discontinu\w+|paus(?:es|ed|ing)|halt(?:s|ed|ing)|suspend(?:s|ed|ing)"
                     r"|terminat(?:es|ed|ing)|stop(?:s|ped)|clinical hold)\b", re.I)
# The kinds a stop is read as (regulatory_events.STOPS, less a hold lifted).
STOPS = ("clinical_hold", "programme_ended", "trial_paused", "manufacturing_problem")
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
    if url and conn.execute(
            "SELECT 1 FROM catalyst_resolutions WHERE outcome IN ('met', 'missed')"
            " AND evidence LIKE ? LIMIT 1", (f"%{url}%",)).fetchone():
        return True
    return _on_record(conn, r)


# --- a later telling of results already on the record (2026-12-11) ------------------
#
# A release that approves a drug, or presents a result at a congress, restates results
# announced months before: GSK's approval of Hibsago in China (2026-11-26) restated B-Well
# 1 and 2 of January, AstraZeneca's CHMP opinion for Baxfendy (2026-11-16) restated BaxHTN
# and Bax24 of 2025 and named three studies still running, and Ionis's full FUSION data
# (2026-12-09) restated the topline of September, which the book had closed by hand. Each
# was listed as a result that closed nothing. The study's own resolution, dated by its first
# announcement, is what cites such a release; the results below are what a person read
# where the calendar holds no readout to close.

SETTLED = pathlib.Path(__file__).resolve().parent.parent / "data" / "settled_results.csv"
SETTLES = ("no_result", "told_before", "not_gated")


def settled_rows(path: pathlib.Path | None = None) -> list[dict]:
    """data/settled_results.csv: what a person read a result's release to settle for each
    study it names, where no resolution can say it. ``study`` is the registry number or
    the name the check lists, blank for the release as a whole; ``settles`` is
    ``no_result`` (named without a result of it), ``told_before`` (a result announced
    first on ``event_date``, quoted from that announcement) or ``not_gated`` (a result of
    a study the calendar's rules do not gate, quoted from the release)."""
    path = path or SETTLED
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return [{k: (v or "").strip() for k, v in row.items()} for row in
                csv.DictReader(line for line in handle if not line.startswith("#"))]


def _hand_results(path=None) -> dict:
    """{nct_id: (event_date, outcome)} of the results entered by hand
    (data/announced_readouts.csv), whether or not the calendar holds a readout for the
    study."""
    import announced_readouts
    try:
        return {row["nct_id"]: (row["event_date"], row["outcome"])
                for row in announced_readouts.rows(path)
                if not announced_readouts.problem(row)}
    except FileNotFoundError:
        return {}


def _closed_by(conn, nct: str) -> list:
    """[(outcome, event_date)] of the standing met or missed resolutions of a study's
    readouts."""
    return [(row["outcome"], row["event_date"]) for row in conn.execute(
        f"""SELECT res.outcome, res.event_date FROM catalyst_resolutions res
              JOIN catalysts k ON k.id = res.catalyst_id
             WHERE k.catalyst_type = 'data readout'
               AND (k.description = ? OR k.source_url = ?)
               AND res.outcome IN ('met', 'missed') AND {C.standing('res')}""",
        (nct, "https://clinicaltrials.gov/study/" + nct))]


def study_on_record(conn, nct: str | None, by: str, outcome: str | None = None,
                    hand: dict | None = None) -> bool:
    """Whether a study's result was on the record by the day ``by``: a standing met or
    missed resolution of its readout, or a result entered by hand, dated no later.
    ``outcome`` (met or missed), where given, must be the one on record."""
    if not nct:
        return False
    latest = _shift(by, APPLIED_DAYS)
    for got, day in _closed_by(conn, nct):
        if day and day <= latest and (outcome is None or got == outcome):
            return True
    hand = _hand_results() if hand is None else hand
    day, got = hand.get(nct) or (None, None)
    return bool(day) and day <= latest and (outcome is None or got == outcome)


def _on_record(conn, r, settled: list | None = None, hand: dict | None = None) -> bool:
    """Whether every study the result's release names is accounted for: its result on
    the record by the release's day, or a person's reading of the release on the
    settled register. A release a person settled as a whole counts too."""
    settled = settled_rows() if settled is None else settled
    url = r["source_url"] or ""
    mine = [s for s in settled if url and s["release_url"] == url
            and s["settles"] in SETTLES]
    if any(not s["study"] for s in mine):
        return True
    text = C.announcement_text(conn, dict(r), fetch=False)
    phase = int(r["phase"]) if r["phase"] is not None else None
    named = C.studies_named(conn, r["company_id"], text, r["drug"] or "", phase)
    if not named:
        return False
    hand = _hand_results() if hand is None else hand
    read = {s["study"].upper() for s in mine}
    # One study named: its outcome must be the result's, or the release is about
    # something else.
    outcome = (({"positive": "met", "negative": "missed"}.get(r["outcome"]))
               if len(named) == 1 else None)
    for n in named:
        labels = {(n.get("nct_id") or "").upper(), (n.get("acronym") or "").upper()} - {""}
        if labels & read:
            continue
        if study_on_record(conn, n.get("nct_id"), r["event_date"], outcome, hand):
            continue
        return False
    return True


def _why(conn, r) -> str:
    """Why a result closed nothing, as far as the book can say without a fetch."""
    text = C.announcement_text(conn, dict(r), fetch=False)
    phase = int(r["phase"]) if r["phase"] is not None else None
    named = C.studies_named(conn, r["company_id"], text, r["drug"] or "", phase)
    labels = [n["acronym"] or n["nct_id"] for n in named]
    if len(named) > 1:
        import study_outcomes
        per = study_outcomes.rows_for(conn, r["accession"])
        if per:
            # Read study by study: say what each came to, so the reason a gate stayed
            # open is the study's own, not the release's.
            each = [f"{p['study']} " + (p["outcome"] if p["status"] == "stated" else
                                        p["status"].replace("_", " "))
                    + (f" ({p['reason']})" if p["status"] == "held" and p.get("reason")
                       else "")
                    for p in per.values()]
            return (f"names {len(named)} studies of the drug, read study by study: "
                    + "; ".join(each[:6]))
        return (f"names {len(named)} studies of the drug ({', '.join(labels[:5])}), and the "
                "per-study read has not run on it; read it and close each by hand")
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


LEADS_SETTLED = pathlib.Path(__file__).resolve().parent.parent / "data" / "pulse_leads_settled.csv"


def dismissed_leads(path: pathlib.Path | None = None) -> list[dict]:
    """data/pulse_leads_settled.csv: pulse items a person read and found not to be a
    result (a share move, a commentary), each with why. Keyed by the item's link."""
    path = path or LEADS_SETTLED
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return [{k: (v or "").strip() for k, v in row.items()} for row in
                csv.DictReader(line for line in handle if not line.startswith("#"))]


def _named_in(name: str, text: str) -> bool:
    import re
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", text))


def _carried(conn, r, held, lo: str, hi: str, hand: dict) -> bool:
    """Whether the company's own sources carried the lead after all (2026-12-11):

    - a release or filing of its own within CONFIRM_DAYS whose headline names a drug the
      lead's headline names. The check asked only for a result the reader labelled, and
      a release read as no result (Voyager's VY7523 stop, a Phase 1 and so outside the
      reader; Incyte's povorcitinib, read as none) or not read at all (Arrowhead's
      ARO-ALK7) left the lead standing though the company had said it;
    - or the headline names a study whose result was on the record already: a congress
      abstract of a topline announced months before (ASH's late-breaking abstracts of
      MagnetisMM-32, CELESTIMO and HIBISCUS on 2026-12-07) is a lead the company's own
      release answered first."""
    head = (r["headline"] or "").lower()
    names = {n for _i, ns in held for n in ns if len(n) >= 5 and _named_in(n, head)}
    if names:
        marks = ",".join("?" * len(COMPANY_SOURCES))
        for n in conn.execute(
                f"""SELECT title FROM news WHERE company_id = ? AND source IN ({marks})
                      AND substr(published_at, 1, 10) BETWEEN ? AND ?""",
                (r["company_id"], *COMPANY_SOURCES, lo, hi)):
            title = (n["title"] or "").lower()
            if any(_named_in(name, title) for name in names):
                return True
    for s in C.studies_named(conn, r["company_id"], r["headline"] or ""):
        if study_on_record(conn, s.get("nct_id"), hi, None, hand):
            return True
    return False


def _lead_kind(kind: str | None, headline: str | None) -> str | None:
    """What a pulse item is as a lead: its own kind, "stop" where the headline says a drug
    stopped, or None."""
    if kind in LEAD_KINDS:
        return kind
    return "stop" if STOPPED.search(headline or "") else None


def unconfirmed(conn, today: dt.date) -> list[dict]:
    """Pulse results about a covered company that none of its own sources carried."""
    since = (today - dt.timedelta(days=LEAD_DAYS)).isoformat()
    out = []
    hand = _hand_results()
    dismissed = {row["url"] for row in dismissed_leads() if row.get("url")}
    for r in conn.execute(
            """SELECT p.id, p.kind, p.headline, p.url,
                       COALESCE(p.published_at, p.pulse_date) AS day,
                       c.id AS company_id, c.ticker, c.name
                  FROM pulse_items p
                  JOIN pulse_item_companies pc ON pc.item_id = p.id
                  JOIN companies c ON c.id = pc.company_id
                 WHERE p.pulse_date >= ?
                 ORDER BY day DESC""", (since,)):
        kind = _lead_kind(r["kind"], r["headline"])
        if kind is None or not _led_by(r["headline"], r["ticker"], r["name"]):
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
        if kind == "stop":
            # Any headline of the company's with "FDA" in it does not confirm a stop. A stop
            # the book has read does, whatever its release calls the drug.
            found = conn.execute(
                f"""SELECT 1 FROM regulatory_events WHERE company_id = ? AND event_date
                     BETWEEN ? AND ? AND kind IN ({",".join("?" * len(STOPS))})""",
                (r["company_id"], lo, hi, *STOPS)).fetchone() is not None
        elif not found and kind != "readout":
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
        if not found:
            found = _carried(conn, r, held, lo, hi, hand)
        if found or (r["url"] or "") in dismissed:
            continue
        out.append({"ticker": r["ticker"], "name": kind,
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


def filed(conn) -> dict:
    """Results a company's own 10-Q or 10-K says it announced, whose readout the book
    still holds pending (filed_results.py, 2026-12-26): AbbVie's AFFIRM and CERVINO sat
    pending for months while its 10-Qs said both were positive. A lead, like the pulse's:
    it closes nothing. Soft, so a fault in it leaves the other lists standing."""
    import filed_results
    try:
        return {"items": filed_results.leads(conn), "error": None}
    except Exception as exc:                                      # noqa: BLE001
        return {"items": [], "error": str(exc)}


def build(conn, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    in_fact: list = []
    quiet, companies = quiet_feeds(conn, today, settled=in_fact)
    return {"unapplied": unapplied(conn, today), "unconfirmed": unconfirmed(conn, today),
            "quiet": quiet, "quiet_in_fact": in_fact, "companies": companies,
            "filed": filed(conn)}
