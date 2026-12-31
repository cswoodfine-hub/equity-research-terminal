"""Phase 2 and Phase 3 trial readouts, classified from the filings that announce them.

A pivotal readout is the biggest catalyst in drug development and it carries a sign: the
trial met its primary endpoint or it did not. No free source labels these, so this reads
them out of the 8-K and 6-K press releases that announce them. Foreign filers put the
release in the 6-K itself; a US 8-K attaches it as an exhibit, so when the 8-K cover
carries no result language the EX-99 exhibit is fetched instead.

The model is a reader, not a source, the same as in the PDUFA extractor. A filing counts
as a readout only when it states the result of a Phase 2 or Phase 3 trial, the drug it
names appears in the text, and the sentence the model quotes for the result appears in
the text too. Anything short of that, a trial merely starting, a submission, an approval,
a Phase 1 result, is read and recorded as no readout so it is not fetched again, but is
never turned into a signed event.

Without a model the module does nothing and says so; the backtest then has no readout
signal, which is the honest state rather than an invented one.

A result has a size as well as a sign. "Median PFS improved by 4.0 months, with a hazard
ratio of 0.70" and a trial that scraped past its endpoint are both positive, so the
reader also carries what the text states about the size: the primary endpoint, the
comparator, the hazard ratio and one sentence that gives the figure. Each is held to the
text like the result itself (``effect``), each is null where the text does not state it,
and none of them decides whether the row is a readout: one that fails its check is
dropped alone and the result stands as it would have without it.

A row that found nothing is not final. ``reread`` reads such rows a second time with
the exhibit, because the first reading followed an 8-K to its exhibit only when the
cover lacked the cheap hint and never followed a 6-K, and the resolver lets a result
found later overturn a catalyst it had closed unknown.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.request

import db
import events
import llm
import pdufa                     # reuse strip_html and the fatal-error test
import quote_match

LOOKBACK_DAYS = 950              # about 2.6 years, so measured events keep a forward window
# gemini-flash-latest thinks before it answers; at a small budget the reasoning eats it
# all and the JSON truncates, which silently loses a real readout to a "none". The budget
# is set well above the capped reasoning so the whole record comes back. The record with
# its effect fields is two sentences and a few short values, some 300 tokens at most, so
# the budget still holds it several times over.
MAX_TOKENS = 2048
THINKING_BUDGET = 256
_TIMEOUT_S = 30
MAX_PER_RUN = 400               # cap the filings read in one pass

# Only the item types a result is announced under, so earnings and governance 8-Ks are
# not fetched at all. 6-K has no item taxonomy, so all are candidates.
_EIGHTK_HINT = re.compile(r"regulation fd|other events", re.I)
# Cheap local gate before the model: the filing must read like a trial result.
HINT = re.compile(
    r"primary endpoint|top-?line|met the|did not meet|failed to meet|"
    r"statistically significant|phase 3|phase iii|phase 2|phase ii", re.I)
_RESULT_WORDS = re.compile(
    r"primary endpoint|top-?line|statistically significant|met|did not meet|failed", re.I)
# A sentence that reports a result as already known is a restatement, not the event.
# The second reading of 461 filings found two in its first eleven labels: a designation
# release "based on data from the LEAP2MONO phase 3 study", filed seven weeks after the
# result itself, and a sentence beginning "As previously reported, the study met its
# primary endpoint". A restatement carries the wrong market date and, matched on drug
# and phase, can settle a sibling catalyst the original announcement already settled.
_RESTATED = re.compile(
    r"previously (?:reported|announced|disclosed|presented|published)|as announced on|"
    r"(?:is|was|are|were) based on (?:\w+ ){0,4}?(?:data|results|findings) from|"
    # The conference and the journal: a result presented or published is one announced
    # before. Roche's sefaxersen topline of 23 September came round again on 23 October
    # as "late-breaking oral presentation data", a month later and matched to a second
    # study; AstraZeneca's "full results from the positive Phase III CROSSING trial"
    # are the full results of a readout already made.
    r"late-breaking|(?:data|results) (?:to be |were |was |being )?presented|"
    r"presentation (?:of|at)|full (?:results|data) from|published in", re.I)

# What the reader carries about the size of a result, beside its sign. All optional.
EFFECT_FIELDS = ("endpoint", "comparator", "hazard_ratio", "effect_quote")
# Where a hazard ratio is stated: "hazard ratio of 0.70", "hazard ratio (HR) 0.70",
# "HR=0.70". "HR" is matched in capitals only, and never where it is the hormone
# receptor: "HR+", "HR-positive", "HR+/HER2-".
_HR_TERM = re.compile(
    r"(?i:hazard\s+ratios?)|\bHR\b(?![+/]|-/|[\s-]*(?:positive|negative))")
# A number standing on its own: not part of a longer one, a word or a code ("NCT0123"),
# and not a percentage, which a hazard ratio never is.
_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\d%]|\.\d)")
# How far from those words the number may sit, in characters. The ratio follows the
# words ("the hazard ratio for progression or death was 0.70") and only rarely leads
# them ("a 0.70 hazard ratio"), so the reach back is short: a wide one would let "4.0
# months" in the clause before stand in for the ratio.
HR_AFTER = 80
HR_BEFORE = 12
HR_MAX = 5.0
# An endpoint or a comparator is a phrase and the effect quote is a sentence. Anything
# longer is the model handing back a paragraph.
PHRASE_CHARS = 200
EFFECT_QUOTE_CHARS = 600

SYSTEM_PROMPT = """You read a company's press release or filing and decide whether it \
announces the topline or primary-endpoint result of a Phase 2 or Phase 3 clinical trial, \
and whether the result was positive or negative.

Return JSON only, no prose:
{"found": bool, "drug": str or null, "phase": 2 or 3 or null,
 "outcome": "positive" or "negative" or null, "quote": str or null,
 "endpoint": str or null, "comparator": str or null,
 "hazard_ratio": number or null, "effect_quote": str or null,
 "study": str or null, "analysis": "final" or "interim" or "part" or "cohort" or \
"subgroup" or null, "endpoint_role": "primary" or "secondary" or "other" or null,
 "design": "superiority" or "non_inferiority" or "single_arm" or null,
 "other_results": int}

Rules, in order of importance:
1. found is true ONLY when the text reports the RESULT of a Phase 2 or Phase 3 trial: \
that it met or did not meet its primary endpoint, or showed or failed to show a \
statistically significant effect. A trial that is starting, enrolling, ongoing, \
submitted to a regulator, or approved is not a readout; return {"found": false}.
2. outcome is "positive" when the trial met its primary endpoint or showed a \
statistically significant benefit, "negative" when it did not meet the endpoint or failed.
3. phase is 2 or 3, exactly as the text states. A Phase 1 result or an unstated phase is \
not in scope; return {"found": false}.
4. drug is the product, written exactly as the text writes it.
5. quote is one sentence copied verbatim from the text that states the result.
6. endpoint is the primary endpoint the result is stated on, written exactly as the text \
writes it (for example "progression-free survival"). null when the text does not name it.
7. comparator is what the drug was compared against, written exactly as the text writes \
it (for example "placebo" or "pembrolizumab plus chemotherapy"). null when the text \
names none.
8. hazard_ratio is the hazard ratio the text states for the primary endpoint, as a \
number (for example 0.70). null when the text states none. Never work one out, and \
never take one from a secondary endpoint, a subgroup or a confidence interval.
9. effect_quote is one sentence copied verbatim from the text that states the size of \
the effect: a hazard ratio, a difference in medians, a difference in response rates, a \
p-value. null when the text gives no figure.
10. study is the trial the result is from, written exactly as the text writes it: its \
name (for example "HARMONi-3") or its registry number (NCT followed by eight digits). \
null when the text names neither.
11. analysis is "final" for the trial's primary analysis, "interim" for an interim look, \
"part" for one part of a trial run in parts (Part A, Part B), "cohort" for one cohort or \
dose group, "subgroup" for a subgroup or subpopulation. null when the text does not say.
12. endpoint_role is "primary" when the quoted result is the trial's primary endpoint, \
"secondary" for a secondary endpoint, "other" for anything else. null when unclear.
13. design is "non_inferiority" when the endpoint tests non-inferiority to another drug, \
"single_arm" for a single-arm trial, "superiority" otherwise when the text makes it \
clear. null when the text does not say.
14. other_results is how many results of OTHER trials, besides the one you report, the \
text announces. 0 when it reports one trial's result.
Rules 6 to 14 never change found, drug, phase, outcome or quote. Where the text does not \
state one of them, return null for it and do not infer it."""

_NULLABLE = lambda kind: {"type": [kind, "null"]}                      # noqa: E731
# A nullable choice is written as anyOf: the Messages API refuses an enum on a type list
# ("Enum value 'positive' does not match declared type"), which failed every call on
# 2026-12-10.
_NULLABLE_ENUM = lambda kind, values: {"anyOf": [{"type": kind, "enum": values},   # noqa: E731
                                                 {"type": "null"}]}
# The reply's shape, sent as structured output (llm.complete ``schema``): the model can
# no longer answer in a shape the parser does not read. The validator still checks every
# value against the document.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean"},
        "drug": _NULLABLE("string"), "phase": _NULLABLE("integer"),
        "outcome": _NULLABLE_ENUM("string", ["positive", "negative"]),
        "quote": _NULLABLE("string"), "endpoint": _NULLABLE("string"),
        "comparator": _NULLABLE("string"), "hazard_ratio": _NULLABLE("number"),
        "effect_quote": _NULLABLE("string"), "study": _NULLABLE("string"),
        "analysis": _NULLABLE_ENUM("string", ["final", "interim", "part", "cohort", "subgroup"]),
        "endpoint_role": _NULLABLE_ENUM("string", ["primary", "secondary", "other"]),
        "design": _NULLABLE_ENUM("string", ["superiority", "non_inferiority", "single_arm"]),
        "other_results": {"type": "integer"},
    },
    "required": ["found", "drug", "phase", "outcome", "quote", "endpoint", "comparator",
                 "hazard_ratio", "effect_quote", "study", "analysis", "endpoint_role",
                 "design", "other_results"],
    "additionalProperties": False,
}
SHAPE_FIELDS = ("study_named", "analysis", "endpoint_role", "design")


class Unreadable(ValueError):
    """The model's reply would not parse, twice. The document is left unread, not
    filed as a nil: until 2026-12-08 such a reply was stored as 'none' and never read
    again (extraction-accuracy-5)."""


def _get(url: str) -> str:
    user_agent = (os.getenv("SEC_USER_AGENT") or "").strip()
    if not user_agent:
        raise RuntimeError("SEC_USER_AGENT is not set; EDGAR blocks anonymous requests")
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as resp:
        return resp.read().decode("utf-8", "replace")


def exhibit_url(primary_url: str, get=_get) -> str | None:
    """The EX-99 press-release document in the filing's folder, or None.

    One implementation, in pdufa, because both readers face the same envelope.
    """
    return pdufa.exhibit_url(primary_url, get)


# A primary document shorter than this is an envelope: Novo Nordisk's 6-K cover runs
# 4,239 characters of address and check boxes, Sanofi's 1,229. The median stored cover
# of a row that found nothing is about 4,000 characters for a 6-K and 2,600 for an 8-K;
# the median exhibit beside it is over 12,000.
ENVELOPE_CHARS = 6_000


def readout_text(filing: dict, get=None) -> tuple[str, str]:
    """(text, read_from) for the filing: the primary document, joined to its EX-99
    exhibit wherever the primary reads as an envelope.

    The exhibit is read for either form. The release is in the exhibit for a US 8-K
    and for most foreign 6-Ks alike, and a cover that mentions "Phase 3" in its item
    description still carries no result sentence, so the test is not the cheap hint
    but whether the cover states a result at all and is long enough to be one. The
    two are joined rather than swapped so a drug named only on the cover still
    validates against the text the model read.
    """
    get = get or _get                 # resolved here so a test can stand in for EDGAR
    text = pdufa.strip_html(get(filing["url"]))
    if len(text) < ENVELOPE_CHARS or not _RESULT_WORDS.search(text):
        exhibit = exhibit_url(filing["url"], get)
        if exhibit:
            body = pdufa.strip_html(get(exhibit))
            if body.strip():
                return (text + "\n\n" + body)[:pdufa._MAX_CHARS], "primary+exhibit"
    return text[:pdufa._MAX_CHARS], "primary"


def candidates(db_path=None, lookback_days: int = LOOKBACK_DAYS, today=None) -> list[dict]:
    """Recent 8-K (Reg FD / Other events) and 6-K filings that might announce a result.

    A filing is a candidate the day it is filed. Until 2026-11-30 the query held every
    filing back two days, a rule from the reader's first build with no reason on record,
    and the watch (``watch.py``), which exists to read a result the hour it is announced,
    calls this reader: Summit's HARMONi-3 squamous result, filed at 14:13 UTC that day,
    would have waited until 2 December."""
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=lookback_days)).isoformat()
    conn = db.get_connection(db_path)
    try:
        seen = {r["accession"] for r in conn.execute(
            "SELECT accession FROM trial_readouts")}
        rows = [dict(r) for r in conn.execute(
            """
            SELECT f.accession, f.form_type, f.filed_date, f.url, f.title, f.company_id,
                   c.ticker
              FROM filings f JOIN companies c ON c.id = f.company_id
             WHERE f.form_type IN ('8-K', '6-K') AND f.filed_date >= ?
               AND f.url IS NOT NULL AND f.url <> ''
             ORDER BY f.filed_date DESC
            """,
            (cutoff,))]
    finally:
        conn.close()
    return [r for r in rows if r["accession"] not in seen
            and (r["form_type"] == "6-K" or _EIGHTK_HINT.search(r["title"] or ""))]


def parse_reply(raw: str) -> dict | None:
    return pdufa.parse_reply(raw)


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def stated_hazard_ratio(value, document: str) -> float | None:
    """The hazard ratio the model returned, where the document states that number
    beside the words "hazard ratio" or "HR"; None otherwise.

    The number has to be one (not a sentence about one), above nought and at most
    HR_MAX, and written in the document within HR_AFTER characters after those words or
    HR_BEFORE before them. Compared as numbers, so 0.7 finds "0.70". What this cannot
    tell is which number beside the words is the ratio: a bound of the confidence
    interval printed after it would pass too, which is why the prompt forbids one.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        ratio = float(value)
    except (TypeError, ValueError):
        return None
    if not 0 < ratio <= HR_MAX:
        return None
    text = document or ""
    terms = [(m.start(), m.end()) for m in _HR_TERM.finditer(text)]
    if not terms:
        return None
    for number in _NUMBER.finditer(text):
        if abs(float(number.group(0)) - ratio) > 1e-9:
            continue
        for start, end in terms:
            if 0 <= number.start() - end <= HR_AFTER or 0 <= start - number.end() <= HR_BEFORE:
                return ratio
    return None


def _stated(value, haystack: str) -> str | None:
    """A phrase the model returned, where the document carries it as whole words."""
    if not isinstance(value, str):
        return None
    phrase = " ".join(value.split())
    needle = _normalise(phrase)
    if len(needle) < 2 or len(phrase) > PHRASE_CHARS:
        return None
    return phrase if f" {needle} " in f" {haystack} " else None


def effect(reply: dict | None, document: str) -> dict:
    """What the reply says about the size of the result, each field held to the text:
    {endpoint, comparator, hazard_ratio, effect_quote}, None where the model gave
    nothing or gave something the document does not carry.

    The endpoint and the comparator must be in the document as whole words, so "OS" is
    not found in "diagnosis". The hazard ratio must stand beside its words
    (``stated_hazard_ratio``). The effect sentence must be in the document from its
    first word to its last, since its figures are the point of it and the end of a long
    sentence is where an invented one would sit, and it must carry a figure at all.
    Never raises and never fails as a whole: each field stands or falls alone.
    """
    reply = reply if isinstance(reply, dict) else {}
    haystack = _normalise(document)
    sentence = reply.get("effect_quote")
    sentence = sentence.strip() if isinstance(sentence, str) else ""
    needle = _normalise(sentence)
    kept = (len(needle) >= 25 and len(sentence) <= EFFECT_QUOTE_CHARS
            and needle in haystack and re.search(r"\d", sentence))
    return {"endpoint": _stated(reply.get("endpoint"), haystack),
            "comparator": _stated(reply.get("comparator"), haystack),
            "hazard_ratio": stated_hazard_ratio(reply.get("hazard_ratio"), document),
            "effect_quote": sentence if kept else None}


def effect_values(result: dict | None) -> tuple:
    """The effect fields of a validated result in column order, None for each one a
    result does not carry (a row that found nothing, a result built before they were)."""
    return tuple((result or {}).get(field) for field in EFFECT_FIELDS)


def validate(reply: dict | None, document: str) -> dict | None:
    """The classified readout as {drug, phase, outcome, quote} with its effect fields,
    or None on any failure of the first four.

    The phase and outcome must be in scope, and the drug and the result sentence must be
    found in the document, so a label the model produced from its own knowledge cannot
    become an event. The effect fields are checked after and apart (``effect``): one
    that fails is None and the readout is returned all the same."""
    if not reply or not reply.get("found"):
        return None
    try:
        phase = int(reply.get("phase"))
    except (ValueError, TypeError):
        return None
    outcome = (reply.get("outcome") or "").strip().lower()
    if phase not in (2, 3) or outcome not in ("positive", "negative"):
        return None
    drug = (reply.get("drug") or "").strip()
    quote = (reply.get("quote") or "").strip()
    haystack = _normalise(document)
    needle = _normalise(quote)
    # The names and the words, whatever order and marks the document writes them in
    # (quote_match.py): a drug given as "code (name)" was refused where the filing says
    # 'name ("code")'.
    if not drug or not quote_match.names(document, drug):
        return None
    if len(needle) < 25 or not _RESULT_WORDS.search(quote):
        return None
    if needle[:120] not in haystack and not quote_match.states(document, quote):
        return None
    if _RESTATED.search(quote):
        return None
    return {"drug": drug, "phase": phase, "outcome": outcome, "quote": quote,
            **effect(reply, document), **shape(reply, document)}


def shape(reply: dict | None, document: str) -> dict:
    """What kind of result it is, as the model says: the study it names (kept only where
    the document carries the name), the analysis, the endpoint's role, the design, and
    whether other trials' results share the document. Each value outside its list is
    None. Never changes whether the readout stands; the tie (ties.py) reads them."""
    reply = reply or {}
    study = (reply.get("study") or "").strip() or None
    if study and _normalise(study) not in _normalise(document):
        study = None
    def pick(key, allowed):
        v = (reply.get(key) or "").strip().lower() if isinstance(reply.get(key), str) else None
        return v if v in allowed else None
    try:
        others = max(0, int(reply.get("other_results") or 0))
    except (TypeError, ValueError):
        others = 0
    return {"study_named": study,
            "analysis": pick("analysis", ("final", "interim", "part", "cohort", "subgroup")),
            "endpoint_role": pick("endpoint_role", ("primary", "secondary", "other")),
            "design": pick("design", ("superiority", "non_inferiority", "single_arm")),
            "other_results": others}


def _classify(document: str, filing: dict, complete) -> dict | None:
    user = (f"Company: {filing['ticker']}\nFiled: {filing['filed_date']}\n\n"
            f"Filing text:\n{document[:pdufa._MAX_CHARS]}\n\n"
            "Does this announce a Phase 2 or Phase 3 trial result?")
    import read_log
    reply = parse_reply(complete(SYSTEM_PROMPT, user, MAX_TOKENS,
                                 thinking_budget=THINKING_BUDGET, schema=REPLY_SCHEMA))
    if reply is None:
        # Once more, past the reply cache; then the document waits for the next pass.
        with read_log.fresh():
            reply = parse_reply(complete(SYSTEM_PROMPT, user, MAX_TOKENS,
                                         thinking_budget=THINKING_BUDGET,
                                         schema=REPLY_SCHEMA))
        if reply is None:
            raise Unreadable(f"{filing['accession']}: the reply would not parse twice")
    return validate(reply, document)


def _store(conn, filing: dict, result: dict | None, read_from: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO trial_readouts
            (accession, company_id, drug, phase, outcome, event_date, quote, source_url,
             read_from, endpoint, comparator, hazard_ratio, effect_quote)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(accession) DO NOTHING
        """,
        (filing["accession"], filing["company_id"],
         result["drug"] if result else None, result["phase"] if result else None,
         result["outcome"] if result else "none", filing["filed_date"],
         result["quote"] if result else None, filing["url"], read_from,
         *effect_values(result)))
    store_shape(conn, filing["accession"], filing["company_id"], result)


def store_shape(conn, accession: str, company_id, result: dict | None) -> None:
    """The result's kind and its asset, resolved once here (applications.match_asset:
    own names, then aliases, ambiguity refused) instead of by substring in each
    consumer. Soft on a book before migration 126."""
    if not result:
        return
    import applications
    asset_id, how = applications.match_asset(conn, company_id, result.get("drug") or "")
    if result.get("other_results"):
        how = f"{how}; the document reports {result['other_results']} other result(s)"
    try:
        conn.execute(
            """UPDATE trial_readouts SET study_named = ?, analysis = ?, endpoint_role = ?,
                      design = ?, asset_id = ?, asset_match = ? WHERE accession = ?""",
            (*[result.get(f) for f in SHAPE_FIELDS], asset_id, how, accession))
    except Exception:                                            # noqa: BLE001
        pass


def _relabel(conn, accession: str, result: dict | None, read_from: str, today) -> None:
    """A second reading of a row that found nothing. The label is written only where
    the row still says none, so a result already on file is never overwritten, and
    the row is stamped either way so it is read again by nobody."""
    if result:
        conn.execute(
            """UPDATE trial_readouts SET drug = ?, phase = ?, outcome = ?, quote = ?,
                      endpoint = ?, comparator = ?, hazard_ratio = ?, effect_quote = ?,
                      read_from = ?, reread_at = ?
                WHERE accession = ? AND outcome = 'none'""",
            (result["drug"], result["phase"], result["outcome"], result["quote"],
             *effect_values(result), read_from, today.isoformat(), accession))
        company = conn.execute("SELECT company_id FROM trial_readouts WHERE accession = ?",
                               (accession,)).fetchone()
        store_shape(conn, accession, company[0] if company else None, result)
    else:
        conn.execute("UPDATE trial_readouts SET read_from = ?, reread_at = ?"
                     " WHERE accession = ? AND outcome = 'none'",
                     (read_from, today.isoformat(), accession))


def extract(db_path=None, limit: int = MAX_PER_RUN, today=None) -> dict:
    """Read candidate filings and record the Phase 2/3 readouts found. Idempotent: a
    filing already read is skipped, so a re-run costs only new filings."""
    if llm.provider() is None:
        return {"status": "no key", "read": 0, "positive": 0, "negative": 0,
                "detail": "No model provider configured, so no trial readouts were "
                          "classified; the backtest has no readout signal."}
    read = pos = neg = 0
    errors: list[str] = []
    for filing in candidates(db_path, today=today)[:limit]:
        try:
            document, read_from = readout_text(filing)
        except Exception as exc:
            errors.append(f"{filing['accession']}: {exc}")
            continue
        result = None
        if HINT.search(document):
            try:
                result = _classify(document, filing, llm.complete)
            except Unreadable as exc:
                errors.append(str(exc))
                continue
            except Exception as exc:
                if pdufa.is_fatal(exc):
                    errors.append(f"model: {exc}")
                    break
                continue
        conn = db.get_connection(db_path)
        try:
            _store(conn, filing, result, read_from)
            if HINT.search(document):
                # The exact text the model read, so the reading can be checked and
                # replayed after the page changes (events.store_document).
                events.store_document(conn, document,
                                      key=events.event_id(accession=filing["accession"]),
                                      url=filing.get("url"))
            conn.commit()
        finally:
            conn.close()
        read += 1
        if result and result["outcome"] == "positive":
            pos += 1
        elif result and result["outcome"] == "negative":
            neg += 1
        time.sleep(0.3)                # polite to EDGAR and under the model's rate limit
    return {"status": "ok", "read": read, "positive": pos, "negative": neg,
            "errors": errors}


def unread(db_path=None, today=None) -> list[dict]:
    """Rows that found nothing and have not been read again, those a catalyst is
    waiting on first.

    A readout catalyst closed unknown, or pending past its date, names the window in
    which its result would have been announced; a "none" filing by the same company
    inside that window is the one whose second reading can change a score, so those
    come first and the rest follow in date order. The window is the resolver's own:
    EARLY_DAYS before the catalyst's date to LATE_DAYS after it, and the import is
    local so the resolver, which imports this module, is not imported back.
    """
    import catalyst_outcomes as co
    conn = db.get_connection(db_path)
    try:
        rows = {r["accession"]: dict(r) for r in conn.execute(
            """SELECT tr.accession, tr.company_id, tr.event_date, f.form_type,
                      f.filed_date, f.url, f.title, c.ticker
                 FROM trial_readouts tr
                 JOIN filings f ON f.accession = tr.accession
                 JOIN companies c ON c.id = tr.company_id
                WHERE tr.outcome = 'none' AND tr.reread_at IS NULL
                  AND tr.read_from IS NULL""")}
        waiting: set = set()
        for cat in conn.execute(
                """SELECT company_id, expected_date FROM catalysts
                    WHERE catalyst_type = 'data readout'
                      AND status IN ('unknown', 'pending') AND expected_date IS NOT NULL
                      AND expected_date < date('now')"""):
            window = co.date_window(cat["expected_date"])
            if not window:
                continue
            lo, hi = co._shift(window[0], -co.EARLY_DAYS), co._shift(window[1], co.LATE_DAYS)
            for r in conn.execute(
                    """SELECT accession FROM trial_readouts
                        WHERE company_id = ? AND event_date BETWEEN ? AND ?""",
                    (cat["company_id"], lo, hi)):
                waiting.add(r["accession"])
    finally:
        conn.close()
    ordered = sorted(rows.values(),
                     key=lambda r: (r["accession"] not in waiting, r["event_date"] or ""))
    for r in ordered:
        r["waited_on"] = r["accession"] in waiting
    return ordered


def reread(db_path=None, limit: int = MAX_PER_RUN, today=None) -> dict:
    """Read the rows that found nothing a second time, with the exhibit.

    The first reading of 1,287 filings followed an 8-K to its EX-99 exhibit only when
    the cover lacked the cheap hint, and never followed a 6-K at all, so a quarter of
    them were read from an envelope. This reads each such row once more through
    ``readout_text`` as it now stands, and the same classifier and the same validation
    decide what it says: the drug and the result sentence must be in the text the
    model read, or the row stays none. A row read before is stamped and not read again,
    whatever was found. Rows a catalyst is waiting on come first.
    """
    today = today or dt.date.today()
    if llm.provider() is None:
        return {"status": "no key", "read": 0, "positive": 0, "negative": 0,
                "detail": "No model provider configured, so no readout rows were read "
                          "again."}
    read = pos = neg = waited = 0
    errors: list[str] = []
    for filing in unread(db_path, today=today)[:limit]:
        try:
            document, read_from = readout_text(filing)
        except Exception as exc:
            errors.append(f"{filing['accession']}: {exc}")
            continue
        result = None
        if HINT.search(document):
            try:
                result = _classify(document, filing, llm.complete)
            except Exception as exc:
                if pdufa.is_fatal(exc):
                    errors.append(f"model: {exc}")
                    break
                continue
        conn = db.get_connection(db_path)
        try:
            _relabel(conn, filing["accession"], result, read_from, today)
            conn.commit()
        finally:
            conn.close()
        read += 1
        waited += int(filing["waited_on"])
        if result and result["outcome"] == "positive":
            pos += 1
        elif result and result["outcome"] == "negative":
            neg += 1
        time.sleep(0.3)
    return {"status": "ok", "read": read, "waited_on": waited, "positive": pos,
            "negative": neg, "errors": errors}


def recent(db_path=None, ticker: str = "", today=None, within_days: int = 400,
           limit: int = 6) -> list[dict]:
    """Signed Phase 2/3 readouts for a ticker, most recent first, for the Key insights
    tab: the drug, the phase, the sign, the date and the sentence that carried it."""
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=within_days)).isoformat()
    conn = db.get_connection(db_path)
    try:
        row = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
        if not row:
            return []
        rows = conn.execute(
            """
            SELECT drug, phase, outcome, event_date, quote FROM trial_readouts
             WHERE company_id = ? AND outcome IN ('positive', 'negative')
                   AND event_date >= ?
             ORDER BY event_date DESC LIMIT ?
            """, (row["id"], cutoff, limit)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
