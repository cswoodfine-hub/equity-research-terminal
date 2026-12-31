"""Regulatory decisions read the hour they are announced (step 3 of the news-to-valuation plan).

An approval reached the model through openFDA, a median of days after the day; a complete
response letter had no reader at all, and Capricor's and Summit's reached the book only
as releases with uninformative titles. Neither moved stated odds. Here:

- ``extract`` reads each new release or 8-K whose headline could carry a decision
  (approval, complete response, acceptance, refusal to file, clinical hold, boxed
  warning) with the reader model, in a fixed schema, and keeps a decision only where the
  drug and the quoted sentence are in the document. The asset is resolved once
  (applications.match_asset). A decision on a catalyst the book holds pending closes it
  (met for an approval or an acceptance, missed for a refusal), dated by the release,
  and the stepper, the decision rules and the sizer then move the odds and the launch
  year (asset_rules: an approval takes an unlaunched drug's odds to one, a complete
  response letter to the chance of approval after one with the launch a year later).
- ``confirm_letters`` reads FDA's own published complete response letters from openFDA
  (``/transparency/crl.json``, checked live 2026-12-08) once a day, as the regulator's
  confirmation: a letter the company did not announce is a decision of its own.
- ``pending`` hands the sizer every decision that closed no catalyst (a label
  expansion, a boxed warning, an acceptance with no gate on the calendar).

Since 2026-12-31 it also reads the news that a drug has stopped, in part or in whole: a
programme ended, a trial paused, a plant problem, a hold lifted. AstraZeneca ended
volrustomig on 2026-12-22 and the drug stood at 44% nine days later, because no headline
word let the release in and no kind described it. What each does to the odds is a rule
(``asset_rules.stops``), never the model's. A reading that is thrown away is recorded with
its reason and told to a person, and a page that came back as an error notice is read again
instead of being filed as no news.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import time
import urllib.request

import db
import events
import quote_match

LOOKBACK_DAYS = 21
MAX_PER_RUN = 30
DECISION_WORDS = re.compile(
    r"\bapprov|\bcomplete response\b|\bCRL\b|\baccept|\bPDUFA\b|\brefus(?:e|al) to file\b"
    r"|\bclinical hold\b|\bboxed warning\b|\bauthori[sz]ation\b|\bCHMP\b|\bpositive opinion\b"
    r"|\bpriority review\b|\bBLA\b|\bNDA\b|\bsNDA\b|\bsBLA\b|\bRegulation FD\b|\bOther events\b", re.I)
# A drug that has stopped, in part or in whole, and the headlines that say so mildly:
# "Update on volrustomig clinical development programme". From October to December 2026
# these words let in 12 more of 1,191 headlines, Merck's "Update on BELLWAVE Clinical
# Development Program Evaluating Nemtabrutinib" among them.
STOP_WORDS = re.compile(
    r"\bdiscontinu|\bterminat|\bpaus(?:e|es|ed|ing)\b|\bhalt(?:s|ed|ing)?\b|\bsuspen[ds]"
    r"|\bstop(?:s|ped|ping)?\b|\bhold (?:is |was )?(?:lifted|removed)\b|\blift(?:s|ed)?\b"
    r"|\b(?:clinical )?development programme?\b|\bupdates? on\b|\bclinical update\b"
    r"|\bprovides? (?:an? )?(?:\w+ ){0,3}update\b|\benrol(?:l)?ment\b"
    r"|\bform 483\b|\bwarning letter\b|\bimport alert\b|\bofficial action\b"
    r"|\bmanufacturing (?:issue|problem|deficienc|update)", re.I)
# A quarter's results recount decisions already read, so an update in one is not news.
_RECOUNT = re.compile(r"\bfinancial results\b|\bresults of operations\b|\bconference call\b"
                      r"|\bmaterial agreement\b", re.I)


def could_carry(title: str | None) -> bool:
    """Whether a headline could carry a decision or a stop, so its release is read."""
    title = title or ""
    return bool(DECISION_WORDS.search(title)
                or (STOP_WORDS.search(title) and not _RECOUNT.search(title)))


KINDS = ("approval", "crl", "filing_accepted", "refuse_to_file", "clinical_hold",
         "hold_lifted", "programme_ended", "trial_paused", "manufacturing_problem",
         "boxed_warning", "label_expansion", "review_extended", "positive_opinion", "none")
# The kinds a rule steps or a person decides (asset_rules.stops); the model sizes none.
STOPS = ("clinical_hold", "hold_lifted", "programme_ended", "trial_paused",
         "manufacturing_problem")
# The kinds that lower a drug's odds by rule are read a second time by a different model,
# and a rule writes only where the two agree on the kind, the drug and the scope.
READ_TWICE = ("programme_ended", "clinical_hold")
SCOPES = ("drug", "part", "not stated")
# Raised when the kinds, the prompt or the checks change, so that a "none" from an older
# reader is read once more while its news is inside the look-back.
READER = 2
# What each decision is for the sizer, and how it closes a gate on the calendar.
SIZER_KIND = {"approval": "approval", "label_expansion": "approval", "crl": "crl",
              "refuse_to_file": "crl", "filing_accepted": "filing_accepted",
              # A clinical hold went to the model as "safety" until 2026-12-31. How a hold
              # is counted is the analyst's decision of 2026-12-30 (asset_rules.HOLD).
              "boxed_warning": "safety",
              "review_extended": "delay",
              # A CHMP positive opinion: a step toward approval, closing no gate (the
              # book holds no EU decision gate). Read from releases here and from EMA's
              # own feed by ema_events.py (step 9).
              "positive_opinion": "positive_opinion"}
CLOSES = {"approval": ("met", ("PDUFA", "regulatory decision")),
          "crl": ("missed", ("PDUFA", "regulatory decision")),
          "refuse_to_file": ("missed", ("regulatory submission",)),
          "filing_accepted": ("met", ("regulatory submission",))}
WINDOW_BEFORE, WINDOW_AFTER = 120, 60

SYSTEM = """You read a company's press release or SEC filing and say whether it announces \
a regulatory decision on one of its drugs. Return JSON only, in the schema.
kind is one of: approval (a regulator approved or authorised the drug, for a new drug or a \
new indication), crl (a complete response letter: the regulator did not approve), \
filing_accepted (the regulator accepted a marketing application for review, often with a \
target action or PDUFA date), refuse_to_file, clinical_hold (a regulator stopped a trial), \
hold_lifted (a regulator removed a clinical hold), \
programme_ended (the company has stopped developing the drug, or one use or study of it, for good), \
trial_paused (the company or a monitoring board has stopped enrolment or dosing for now, and \
no regulator ordered it), \
manufacturing_problem (a regulator's inspection or the company found a problem at a plant that \
makes the drug which the text says stands in the way of its approval or supply), \
boxed_warning (a new boxed warning), label_expansion (an approved label gained a population), \
review_extended (the regulator extended its review: the target action or PDUFA date moved \
later; give the new date as decision_date), \
positive_opinion (the EMA's CHMP adopted a positive opinion recommending approval in the EU; \
the European Commission has not yet decided), \
none (anything else, including a decision expected in future or a submission made).
drug is the product as the text writes it. indication as the text writes it, or null. \
decision_date is the target action date for an acceptance or the new one for an extended \
review, as YYYY-MM-DD, else null. \
scope answers how much of the drug a stop covers, for clinical_hold, hold_lifted, \
programme_ended and trial_paused: drug where the text says every trial or the whole \
development of the drug is covered, part where it is one trial, one use, one dose or one \
country, not stated otherwise and for every other kind. \
quote is one sentence copied verbatim from the text that states the decision. \
Only the company's own decision counts; a competitor's decision mentioned in passing is none."""

SCHEMA = {"type": "object", "properties": {
    "kind": {"type": "string", "enum": list(KINDS)},
    "drug": {"type": ["string", "null"]}, "indication": {"type": ["string", "null"]},
    "decision_date": {"type": ["string", "null"]},
    "scope": {"type": "string", "enum": list(SCOPES)},
    "quote": {"type": ["string", "null"]}},
    "required": ["kind", "drug", "indication", "decision_date", "scope", "quote"],
    "additionalProperties": False}

CRL_URL = "https://api.fda.gov/transparency/crl.json?limit=100&sort=letter_date:desc"


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def candidates(conn, since: str) -> list:
    return [dict(r) for r in conn.execute(
        """SELECT n.id, n.company_id, n.source, n.title, n.url, n.published_at, c.ticker
             FROM news n JOIN companies c ON c.id = n.company_id
            WHERE n.published_at >= ? AND n.url IS NOT NULL
              AND n.source IN ('edgar_8k', 'press_ir', 'press_page', 'fda_press', 'fda_drugs')
            ORDER BY n.published_at""", (since,))
        if could_carry(r["title"])]


def _text(conn, row: dict) -> str | None:
    """The document's text with its HTML character codes decoded: a 6-K's text came
    with "&#xA0;" and "&#x2019;" in it, so a sentence the model quoted correctly was
    not found in it word for word and GSK's China approval read as no decision."""
    import html
    got = _raw_text(conn, row)
    return html.unescape(got) if got else got


def _raw_text(conn, row: dict) -> str | None:
    key = events.event_id(url=row["url"])
    try:
        kept = conn.execute("SELECT text FROM documents WHERE event_id = ? ORDER BY fetched_at"
                            " DESC LIMIT 1", (key,)).fetchone()
        if kept and not quote_match.unreadable(kept[0]):
            return kept[0]
    except sqlite3.Error:
        pass
    import pdufa
    import press_readouts
    import trial_readouts
    if row["source"] == "edgar_8k":
        text, _from = trial_readouts.readout_text({"url": row["url"], "form_type": "8-K"},
                                                  trial_readouts._get)
        return text[:pdufa._MAX_CHARS]
    return press_readouts._get(row["url"])[:pdufa._MAX_CHARS]


def refused(reply: dict | None, document: str) -> str | None:
    """Why a reading is not kept, or None where it is. ``document`` is the headline and
    the text: a decision the headline states is stated."""
    if not reply or reply.get("kind") not in KINDS:
        return "the reply is not in the schema"
    if reply["kind"] == "none":
        return None
    drug, quote = (reply.get("drug") or "").strip(), (reply.get("quote") or "").strip()
    if not drug:
        return "no drug is named"
    if not quote_match.names(document, drug):
        return f"the document does not name {drug!r}"
    if len(_norm(quote)) < quote_match.MIN_QUOTE:
        return "the quote is too short to be evidence"
    if not quote_match.states(document, quote):
        return "the quoted sentence is not in the document"
    return None


def validate(reply: dict, document: str) -> dict | None:
    if not reply or reply.get("kind") in (None, "none") or refused(reply, document):
        return None
    day = reply.get("decision_date")
    if day and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(day)):
        day = None
    scope = reply.get("scope")
    return {"kind": reply["kind"], "drug": reply["drug"].strip(),
            "indication": reply.get("indication"), "decision_date": day,
            "scope": scope if scope in ("drug", "part") else None,
            "quote": reply["quote"].strip()}


def _same_drug(a: str, b: str) -> bool:
    """Whether two reads name one drug: a name of one is a name of the other."""
    one, two = (["".join(n) for n in quote_match.names_of(d)] for d in (a, b))
    return bool(set(one) & set(two))


DECISION_HEADLINE = re.compile(
    r"\bapprov(?:ed|al|es)\b|\bcomplete response\b|\baccept(?:ed|s|ance)\b|\bPDUFA\b"
    r"|\bclinical hold\b|\bauthori[sz]ed\b|\bpositive opinion\b"
    r"|\bdiscontinu|\bterminat|\bpaus(?:e|es|ed|ing)\b|\bsuspen[ds]"
    r"|\bdevelopment programme?\b", re.I)


def _ask_again(system, user, schema):
    import llm
    return llm.judge(system, user, schema, llm.SIZER_CHECK_MODEL)


def duplicate_of(conn, ev: dict) -> str | None:
    """The event key of the same decision read already from another document: same
    company, kind and asset, within a week."""
    if not ev.get("asset_id"):
        return None
    day = dt.date.fromisoformat(str(ev["event_date"])[:10])
    got = conn.execute(
        """SELECT event_key FROM regulatory_events
            WHERE ticker = ? AND kind = ? AND asset_id = ? AND event_key != ?
              AND event_date BETWEEN ? AND ? ORDER BY event_date LIMIT 1""",
        (ev["ticker"], ev["kind"], ev["asset_id"], ev["event_key"],
         (day - dt.timedelta(days=7)).isoformat(),
         (day + dt.timedelta(days=7)).isoformat())).fetchone()
    return got[0] if got else None


def move_gate(conn, ev: dict) -> int | None:
    """An extended review moves the one pending decision gate of the asset in the
    window to the new target date. Vertex's povetacicept went from 30 November 2026 to
    no later than 28 February 2027 (release of 25 November) and the reader read it as no
    decision at all. Returns the gate moved; nothing is closed."""
    if ev.get("kind") != "review_extended" or not ev.get("asset_id") or not ev.get("decision_date"):
        return None
    day = dt.date.fromisoformat(str(ev["event_date"])[:10])
    lo = (day - dt.timedelta(days=WINDOW_AFTER)).isoformat()
    hi = (day + dt.timedelta(days=WINDOW_BEFORE)).isoformat()
    gates = conn.execute(
        """SELECT id, COALESCE(guided_date, expected_date) AS due FROM catalysts
            WHERE asset_id = ? AND catalyst_type IN ('PDUFA', 'regulatory decision')
              AND COALESCE(status, 'pending') = 'pending'
              AND COALESCE(guided_date, expected_date) BETWEEN ? AND ?""",
        (ev["asset_id"], lo, hi)).fetchall()
    if len(gates) != 1 or str(gates[0]["due"]) >= ev["decision_date"]:
        return None
    conn.execute("""UPDATE catalysts SET guided_date = ?, guided_confidence = 'confirmed',
                           guided_source_url = ?, guided_note = ?, updated_at = ?
                     WHERE id = ?""",
                 (ev["decision_date"], ev.get("url"),
                  f"review extended (regulatory {ev['event_key']}): {ev['quote'][:240]}",
                  dt.date.today().isoformat(), gates[0]["id"]))
    return gates[0]["id"]


def close_gate(conn, ev: dict) -> int | None:
    """Close the catalyst the decision answers, where the book holds one pending for the
    asset with its date in the window. Returns its id."""
    rule = CLOSES.get(ev["kind"])
    if not rule or not ev.get("asset_id") or not ev.get("event_date"):
        return None
    import catalyst_outcomes
    outcome, types = rule
    day = dt.date.fromisoformat(str(ev["event_date"])[:10])
    lo = (day - dt.timedelta(days=WINDOW_AFTER)).isoformat()
    hi = (day + dt.timedelta(days=WINDOW_BEFORE)).isoformat()
    marks = ",".join("?" * len(types))
    gates = conn.execute(
        f"""SELECT id FROM catalysts WHERE asset_id = ? AND catalyst_type IN ({marks})
             AND COALESCE(status, 'pending') IN ('pending', 'unknown')
             AND COALESCE(guided_date, expected_date) BETWEEN ? AND ?
           ORDER BY ABS(julianday(COALESCE(guided_date, expected_date)) - julianday(?))""",
        (ev["asset_id"], *types, lo, hi, day.isoformat())).fetchall()
    if len(gates) != 1:
        return None                  # none, or several: a person decides which
    cid = gates[0][0]
    evidence = f"regulatory {ev['event_key']}: {ev['quote'][:240]}"
    basis = (f"FDA's own record shows the decision ({ev['kind']}, Drugs@FDA); the company "
             "did not announce it" if ev.get("source") == "drugsfda" else
             f"the company announced the decision ({ev['kind']}); read the hour it was published")
    if catalyst_outcomes._record(conn, cid, outcome, "regulatory_events", evidence, basis,
                                 ev["event_date"], dt.date.today()):
        catalyst_outcomes.cite_event(conn, cid, outcome, evidence, ev["event_key"])
        catalyst_outcomes._close(conn, cid, outcome, ev["event_date"], dt.date.today())
        return cid
    return None


def _store(conn, ev: dict) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO regulatory_events (event_key, source, company_id, ticker,
               asset_id, asset_match, kind, drug, indication, event_date, decision_date, quote,
               url, application, catalyst_id, scope, agreed, dropped, reader, read_at)
           VALUES (:event_key, :source, :company_id, :ticker, :asset_id, :asset_match, :kind,
                   :drug, :indication, :event_date, :decision_date, :quote, :url, :application,
                   :catalyst_id, :scope, :agreed, :dropped, :reader, :read_at)""",
        {"application": None, "catalyst_id": None, "asset_id": None, "asset_match": None,
         "indication": None, "decision_date": None, "quote": None, "url": None,
         "drug": None, "scope": None, "agreed": None, "dropped": None, "reader": READER,
         **ev, "read_at": events.now()})


def match_in_words(conn, company_id: int, drug: str, document: str) -> tuple:
    """(asset_id, why) where the release, or a filing of the company's, introduces the drug
    as a name the book holds: "rese-cel (formerly CABA-201)". On 2026-12-31 the book knew
    118 drugs it values only by a code, and a release that uses the drug's own name reached
    none of them. Exactly one asset, in the company's own words, or nothing."""
    import programme_alias
    names = [" ".join(p) for p in quote_match.names_of(drug)
             if len(" ".join(p)) >= programme_alias.MIN_NAME]
    spelled = {n for n in re.split(r"\s*[()\[\],;]\s*", drug)
               if len(n) >= programme_alias.MIN_NAME}
    held = conn.execute("SELECT id, generic_name, brand_name, internal_code FROM assets"
                        " WHERE owner_company_id = ?", (company_id,)).fetchall()

    def introduced(text):
        found = set()
        low = (text or "").lower()
        for a in held:
            for code in {a["generic_name"], a["brand_name"], a["internal_code"]} - {None, ""}:
                if code.lower() in low and any(programme_alias.alias_hits(text, n, code)
                                               for n in spelled | set(names)):
                    found.add(a["id"])
        return found
    found, where = introduced(document), "the release"
    if not found:
        where = "the company's filings"
        for (text,) in conn.execute("SELECT text FROM filing_sections WHERE company_id = ?"
                                    " AND text IS NOT NULL", (company_id,)):
            if any(n.lower() in text.lower() for n in spelled):
                found |= introduced(text)
    if len(found) != 1:
        return None, None
    return found.pop(), f"matched on the name {where} introduces it by"


def held_elsewhere(conn, company_id: int, drug: str, document: str) -> dict | None:
    """{asset_id, ticker, name}: the one drug of another covered company that this company's
    release names, where the release names that company too. A partner announces a decision
    on a drug the book holds, and values, under the other: Merck and Gilead both announced
    the acceptance of islatravir/lenacapavir on 2026-12-14 and it is Gilead's row. Whole
    names only, so a combination never reaches one of its parts."""
    import applications as apps
    wanted = {n for piece in re.split(r"[()\[\]]", drug or "")
              for n in (apps._norm(piece), apps._core(piece)) if len(n) >= 5}
    said, hits = set(quote_match.words(document)), []
    for a in conn.execute(
            """SELECT a.id, a.generic_name, a.brand_name, a.internal_code, c.ticker,
                      c.name AS company
                 FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE a.owner_company_id != ?""", (company_id,)):
        called = [n for n in (a["brand_name"], a["generic_name"], a["internal_code"]) if n]
        first = (quote_match.words(a["company"]) or [""])[0]
        if first in said and wanted & {f(n) for n in called for f in (apps._norm, apps._core)}:
            hits.append({"asset_id": a["id"], "ticker": a["ticker"], "name": called[0]})
    return hits[0] if len(hits) == 1 else None


def _told_there(conn, ev: dict, there: dict) -> bool:
    """Whether the company that holds the drug has the same decision on file."""
    return bool(duplicate_of(conn, {**ev, "ticker": there["ticker"],
                                    "asset_id": there["asset_id"]}))


def rematch(conn) -> int:
    """Put each decision whose asset row is gone back on the asset its drug name reaches
    now. A row can go by a merge, by a remapping of the registry's names or by a rebuild,
    and only the first carries the event with it. Writes nothing where none is orphaned."""
    import applications
    moved = 0
    for r in conn.execute(
            """SELECT event_key, company_id, drug FROM regulatory_events
                WHERE asset_id IS NOT NULL AND drug IS NOT NULL AND company_id IS NOT NULL
                  AND asset_id NOT IN (SELECT id FROM assets)""").fetchall():
        asset_id, how = applications.match_asset(conn, r["company_id"], r["drug"])
        if asset_id is not None:
            conn.execute("UPDATE regulatory_events SET asset_id = ?, asset_match = ?"
                         " WHERE event_key = ?", (asset_id, f"{how}, after its row was replaced",
                                                  r["event_key"]))
            moved += 1
    if moved:
        conn.commit()
    return moved


def _owed(conn, row: dict) -> bool:
    """Whether a release has still to be read: never read, or read as nothing by an older
    reader."""
    got = conn.execute("SELECT kind, reader FROM regulatory_events WHERE event_key = ?",
                       (events.event_id(url=row["url"]),)).fetchone()
    return got is None or (got["kind"] == "none" and (got["reader"] or 1) < READER)


def extract(db_path=None, today=None, complete=None, text_of=None,
            limit: int = MAX_PER_RUN, ask=None) -> dict:
    """Read what is owed. ``dropped`` and ``unread`` name what a person should look at: a
    reading that was thrown away, and a page that would not open."""
    import applications
    import llm
    today = today or dt.date.today()
    # The second read is the live model's; a caller that stands in for the reader and
    # not for the second read gets none.
    ask = ask or (_ask_again if complete is None else None)
    complete = complete or llm.complete
    since = (today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    conn = db.get_connection(db_path)
    try:
        rematched = rematch(conn)
        todo = [r for r in candidates(conn, since) if _owed(conn, r)][:limit]
    finally:
        conn.close()
    got = {"read": 0, "decisions": 0, "closed": 0, "moved": 0, "errors": [],
           "dropped": [], "unread": [], "unmatched": [], "rematched": rematched}
    partners = []
    for row in todo:
        key = events.event_id(url=row["url"])
        conn = db.get_connection(db_path)
        try:
            try:
                document = (text_of or (lambda r: _text(conn, r)))(row)
            except Exception as exc:                                 # noqa: BLE001
                got["errors"].append(f"{row['ticker']} {row['url']}: {exc}"[:200])
                continue
            if not document:
                continue
            closed_page = quote_match.unreadable(document)
            title = row["title"] or ""
            if closed_page:
                # An error notice is not the release. The headline is read alone, and
                # where it says no decision the page is asked for again on a later pass.
                if not DECISION_HEADLINE.search(title):
                    got["unread"].append(f"{row['ticker']}: {title}"[:200])
                    continue
                document = "(The page would not open. Read the headline alone.)"
            evidence = f"{title}\n{document}"
            user = (f"Company: {row['ticker']}\nPublished: {row['published_at']}\n"
                    f"Headline: {title}\n\nText:\n{document}")
            try:
                reply = json.loads(complete(SYSTEM, user, 900, schema=SCHEMA))
            except Exception as exc:                                 # noqa: BLE001
                got["errors"].append(f"{row['ticker']}: model: {type(exc).__name__}: {exc}"[:200])
                continue
            why = refused(reply, evidence)
            found, first = validate(reply, evidence), True
            if found is None and ask and (why or DECISION_HEADLINE.search(title)):
                # The headline says a decision and the reader said none, or its reading
                # was thrown away: one more read by the stronger model. GSK's 6-K headed
                # "HIBSAGO APPROVED IN CHINA" was read as no decision on 2026-11-27 while
                # the same news as a release was read as an approval.
                try:
                    second = json.loads(ask(SYSTEM, user, SCHEMA))
                    found, first = validate(second, evidence), False
                    why = refused(second, evidence) or why
                except Exception as exc:                             # noqa: BLE001
                    got["errors"].append(f"{row['ticker']}: second read: {exc}"[:200])
            if found is None and closed_page:
                got["unread"].append(f"{row['ticker']}: {title}"[:200])
                continue
            if found and found["kind"] in READ_TWICE:
                # Where the first reader did not find it, the two do not agree.
                found["agreed"] = 0
                if ask and first:
                    try:
                        second = validate(json.loads(ask(SYSTEM, user, SCHEMA)), evidence)
                        found["agreed"] = int(bool(
                            second and second["kind"] == found["kind"]
                            and second["scope"] == found["scope"]
                            and _same_drug(second["drug"], found["drug"])))
                    except Exception as exc:                         # noqa: BLE001
                        # Not read twice is not agreed: the rule holds it for a person.
                        got["errors"].append(f"{row['ticker']}: second read: {exc}"[:200])
            ev = {"event_key": key, "source": "company", "company_id": row["company_id"],
                  "ticker": row["ticker"], "url": row["url"],
                  "event_date": str(row["published_at"])[:10], "kind": "none"}
            if found:
                asset_id, how = applications.match_asset(conn, row["company_id"], found["drug"])
                if asset_id is None and "ambiguous" not in how:
                    known, says = match_in_words(conn, row["company_id"], found["drug"], evidence)
                    asset_id, how = (known, says) if known else (asset_id, how)
                there = None
                if asset_id is None and "ambiguous" not in how:
                    there = held_elsewhere(conn, row["company_id"], found["drug"], evidence)
                    how = f"{there['ticker']} holds it, as {there['name']}" if there else how
                ev.update(found, asset_id=asset_id, asset_match=how)
                same = duplicate_of(conn, ev)
                if same:
                    # The same decision from another copy of the news (GSK's Jideytro
                    # acceptance came as two releases): kept, and sized once only.
                    ev.update(asset_id=None, asset_match=f"duplicate of {same}")
                elif there:
                    partners.append((ev, there))
                elif asset_id is None and found["kind"] in STOPS:
                    # A stop on a drug the book cannot place would move nothing in silence.
                    got["unmatched"].append(
                        f"{row['ticker']}: {found['kind'].replace('_', ' ')} on "
                        f"{found['drug']}: {how}"[:300])
                ev["catalyst_id"] = close_gate(conn, ev)
                got["moved"] += bool(move_gate(conn, ev))
                got["decisions"] += 1
                got["closed"] += bool(ev["catalyst_id"])
            elif why:
                ev["dropped"] = f"{reply.get('kind')} on {reply.get('drug')}: {why}"[:400]
                got["dropped"].append(f"{row['ticker']}: {title}: {ev['dropped']}"[:300])
            conn.execute("DELETE FROM regulatory_events WHERE event_key = ? AND kind = 'none'",
                         (key,))
            _store(conn, ev)
            if not closed_page:
                events.store_document(conn, document, key=key, url=row["url"])
            events.mark_read(conn, key)
            conn.commit()
            got["read"] += 1
        finally:
            conn.close()
        time.sleep(0.2)
    # Once every release is read, so that the partner's own is on file if it came too.
    conn = db.get_connection(db_path)
    try:
        for ev, there in partners:
            if not _told_there(conn, ev, there):
                got["unmatched"].append(
                    f"{ev['ticker']}: {ev['kind'].replace('_', ' ')} on {ev['drug']}: "
                    f"{ev['asset_match']}, and has no such news on file"[:300])
    finally:
        conn.close()
    return got


def confirm_letters(db_path=None, get=None) -> dict:
    """FDA's own complete response letters, matched to the book by the company's name."""
    get = get or (lambda url: json.loads(urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "Novatalis Lens research"}), timeout=60).read()))
    letters = (get(CRL_URL) or {}).get("results") or []
    conn = db.get_connection(db_path)
    got = {"letters": len(letters), "new": 0, "closed": 0}
    try:
        companies = [dict(r) for r in conn.execute("SELECT id, ticker, name FROM companies")]
        for letter in letters:
            if (letter.get("letter_type") or "").upper() != "COMPLETE RESPONSE":
                continue
            key = f"openfda-crl:{letter.get('file_name')}"
            if conn.execute("SELECT 1 FROM regulatory_events WHERE event_key = ?", (key,)).fetchone():
                continue
            who = _norm(letter.get("company_name"))
            match = next((c for c in companies if _norm(c["name"]).split(" ")[0]
                          and _norm(c["name"]).split(" ")[0] in who.split(" ")[:2]), None)
            try:
                m, d, y = str(letter.get("letter_date")).split("/")
                day = f"{y}-{m.zfill(2)}-{d.zfill(2)}"
            except ValueError:
                day = None
            app = re.sub(r"[^A-Z0-9 ]", "", str(letter.get("application_number") or "")).strip()
            asset_id = None
            if match and app:
                digits = re.sub(r"\D", "", app)
                row = conn.execute("SELECT asset_id FROM approvals WHERE REPLACE(REPLACE("
                                   "application_number, 'BLA', ''), 'NDA', '') = ? LIMIT 1",
                                   (digits,)).fetchone()
                asset_id = row[0] if row else None
            ev = {"event_key": key, "source": "openfda_crl", "kind": "crl",
                  "company_id": match["id"] if match else None,
                  "ticker": match["ticker"] if match else None, "asset_id": asset_id,
                  "event_date": day, "application": app,
                  "quote": f"FDA complete response letter {letter.get('file_name')}",
                  "url": "https://api.fda.gov/transparency/crl.json"}
            if match and asset_id:
                ev["catalyst_id"] = close_gate(conn, ev)
                got["closed"] += bool(ev["catalyst_id"])
            _store(conn, ev)
            got["new"] += 1
        conn.commit()
    finally:
        conn.close()
    return got


def pending(conn, since: str) -> list:
    """Decisions on a modelled asset that closed no catalyst, for the sizer."""
    out = []
    for r in conn.execute(
            """SELECT r.*, COALESCE(a.brand_name, a.generic_name) AS asset_name
                 FROM regulatory_events r JOIN assets a ON a.id = r.asset_id
                WHERE r.read_at >= ? AND r.catalyst_id IS NULL AND r.kind != 'none'""",
            (since,)):
        kind = SIZER_KIND.get(r["kind"])
        if not kind:
            continue
        if not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = ? AND key = 'pos'"
                            " AND scenario = 'base'", (r["asset_id"],)).fetchone():
            continue
        try:
            kept = conn.execute("SELECT text FROM documents WHERE event_id = ? LIMIT 1",
                                (r["event_key"],)).fetchone()
        except sqlite3.Error:
            kept = None
        out.append({"event_id": r["event_key"], "kind": kind, "ticker": r["ticker"],
                    "asset_id": r["asset_id"], "asset_name": r["asset_name"],
                    "catalyst_id": None, "outcome": None, "quote": r["quote"],
                    "document": kept[0] if kept else r["quote"], "event_date": r["event_date"]})
    return out
