"""One outcome per study, not per release (Phase 3 item 4 of
docs/plans/2026-12-09-nothing-unaccounted.md; migration 133).

The readers (``trial_readouts``, ``press_readouts``) record one outcome a release. A
release that names several studies of its drug could therefore close none of them: the
resolver held each for a person ("the reader records one outcome a release, so a person
says which it settles"). Biogen's release carried a win and two misses; Arrowhead's
named SHASTA-3, SHASTA-4 and MUIR-3 and stated results for two; AstraZeneca's Baxfendy
opinion named five studies, two of them only in its references.

This reads such a release study by study. For each study the resolver finds named
(``catalyst_outcomes.studies_named``, the existing tie), the reader model says what the
release states about that study's own primary result and quotes the sentence; a
different model (``llm.SIZER_CHECK_MODEL``) reads the same release for that one study.
The model quotes and classifies; the code decides, study by study:

- **not_stated**: the release names the study without stating its result (background, a
  design, a plan, a reference). It closes nothing and is held for no one.
- **restated**: the sentence reports a result as already known ("published in", "as
  previously reported"), the reader's own test (``trial_readouts._RESTATED``). Not the
  event, so it closes nothing.
- **held**, with the reason: the sentence is not in the release word for word, states
  no result, does not name the study (or names it only by an acronym that spells the
  disease, as "NSCLC" does for one of Summit's studies), the two reads disagree, the
  second read failed, or the result is mixed.
- **stated**: positive or negative, the sentence in the release and naming the study,
  and the second read agreeing. Only this may close a study, and the resolver still puts
  it through the same tie a single result passes (``catalyst_outcomes.tie_hold``).

Rows go to ``readout_study_outcomes``. A release is read once: a release with rows is
not read again, and one whose model call failed has none and is read on the next pass.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re

import db
import trial_readouts

OUTCOMES = ("positive", "negative", "mixed", "not_stated")
ANALYSES = ("final", "interim", "part", "cohort", "subgroup", "unclear")
ROLES = ("primary", "secondary", "other", "unclear")
DESIGNS = ("superiority", "non_inferiority", "single_arm", "unclear")
MAX_TOKENS = 3000
QUOTE_CHARS = 600
MAX_PER_RUN = 40
DOC_CHARS = 30_000

SYSTEM = """You read a company's press release or filing that names several clinical \
studies of one drug. For each listed study, say what the text states about THAT study's \
own primary result. Return JSON only, in the schema.

For every listed study return one item:
- study_id: the id of the listed study.
- outcome: "positive" when the text states this study met its primary endpoint or showed \
a statistically significant benefit on it; "negative" when it states this study did not \
meet its primary endpoint or failed; "mixed" when it states the study met one primary \
endpoint and missed another, or met it at one dose or in one arm only; "not_stated" when \
the text names the study without stating its primary result (background, a design, a \
plan, a filing, a reference).
- quote: the one sentence that names this study and states its result, copied exactly \
from the text. Where the figures follow in later sentences, quote the sentence that \
names the study. Empty when not_stated.
- analysis: "final" for the study's primary analysis, "interim" for an interim look, \
"part" for one part of a study run in parts, "cohort" for one cohort or dose group, \
"subgroup" for a subgroup; "unclear" when the text does not say.
- endpoint_role: "primary" when the quoted result is the study's primary endpoint, \
"secondary" or "other" when it is not; "unclear" when the text does not say.
- design: "non_inferiority" when the endpoint tests non-inferiority to another drug, \
"single_arm" for a single-arm study, "superiority" otherwise when clear; "unclear" else.

Rules: a sentence that states one result for several studies together ("A and B met \
their primary endpoints") is the result of each study it names. Never give one study \
another study's result. A pooled analysis is not a study's own result. Never infer a \
result the text does not state."""

SCHEMA = {"type": "object", "properties": {
    "items": {"type": "array", "items": {
        "type": "object", "properties": {
            "study_id": {"type": "integer"},
            "outcome": {"type": "string", "enum": list(OUTCOMES)},
            "quote": {"type": "string"},
            "analysis": {"type": "string", "enum": list(ANALYSES)},
            "endpoint_role": {"type": "string", "enum": list(ROLES)},
            "design": {"type": "string", "enum": list(DESIGNS)}},
        "required": ["study_id", "outcome", "quote", "analysis", "endpoint_role", "design"],
        "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False}

CHECK = """You read a company's press release or filing and say what it states about the \
primary result of ONE named clinical study. Return JSON only, in the schema.
outcome: "positive" when the text states this study met its primary endpoint or showed a \
statistically significant benefit on it; "negative" when it states this study did not \
meet its primary endpoint or failed; "mixed" when it met one primary endpoint and missed \
another, or met it at one dose or in one arm only; "not_stated" when the text names the \
study without stating its own primary result, or reports only other studies or a pooled \
analysis.
quote: the sentence that names the study and states it, copied exactly; empty when \
not_stated."""

CHECK_SCHEMA = {"type": "object", "properties": {
    "outcome": {"type": "string", "enum": list(OUTCOMES)},
    "quote": {"type": "string"}},
    "required": ["outcome", "quote"], "additionalProperties": False}

_NCT = re.compile(r"NCT\d{8}")


# --- the studies and the text --------------------------------------------------------

def _plain(text: str) -> str:
    """Normalised words of a text with its HTML entities read: the stored filings keep
    "&#x2264;" where the model writes "≤", and a quote is compared word for word."""
    return trial_readouts._normalise(html.unescape(text or ""))


def in_text(quote: str, document: str) -> bool:
    """The whole sentence is in the document, word for word (case, spacing and
    punctuation aside). Not its first 120 characters: the end of a long sentence is
    where a result for another study would sit."""
    needle = _plain(quote)
    return len(needle) >= 25 and f" {needle} " in f" {_plain(document)} "


def descriptive(name: str, title: str | None) -> bool:
    """Whether a letters-only acronym spells initials of the study's own registry title,
    so it describes the disease rather than naming the study: one of Summit's studies is
    registered as "NSCLC" (Non-Small Cell Lung Cancer), and every lung sentence says it."""
    letters = (name or "").strip()
    if not letters or not letters.isalpha() or not letters.isupper():
        return False
    initials = "".join(w[0] for w in re.split(r"[^A-Za-z0-9]+", title or "") if w).upper()
    return letters in initials


def _numbered_together(name: str, quote: str) -> bool:
    """Whether a numbered study name is in a run of its siblings' numbers that writes the
    stem once: "REMODEL-1/-2 trials met" names REMODEL-2, "SHASTA-3 and -4" SHASTA-4.
    The stem is matched as written or in capitals, as ``_acronym_found`` matches a name."""
    m = re.match(r"^(.*?[A-Za-z])[\s-]*(\d+)$", (name or "").strip())
    if not m or len(m.group(1)) < 3:
        return False
    stem, number = m.group(1), m.group(2)
    run = re.compile(rf"(?<![A-Za-z0-9-])({re.escape(stem)})\s*-?\s*(\d+)"
                     # A later number is a sibling only behind a hyphen or a slash:
                     # "-3 and -4", "-1/-2", "-1/2"; "-3 and 4 patients" is not.
                     rf"((?:\s*(?:/\s*-?|(?:,|and|&)\s*-)\s*\d+(?![\d.%]))*)", re.I)
    for hit in run.finditer(quote or ""):
        written = hit.group(1)
        if written != stem and not re.sub(r"[^A-Za-z]", "", written).isupper():
            continue
        if number in [hit.group(2), *re.findall(r"\d+", hit.group(3))]:
            return True
    return False


def names_study(quote: str, study: dict) -> bool:
    """Whether the sentence names this study, by its NCT number or by a name the release
    uses for it that is not a description of the disease."""
    import catalyst_outcomes
    if study.get("nct_id") and study["nct_id"] in set(_NCT.findall(quote or "")):
        return True
    for name in study.get("names") or [study.get("study")]:
        if not name or descriptive(name, study.get("title")):
            continue
        if catalyst_outcomes._acronym_found(name, quote or "") \
                or _numbered_together(name, quote or ""):
            return True
    return False


def studies(conn, company_id: int, text: str, drug: str | None, phase: int | None) -> list:
    """The studies the release names, as the resolver ties them
    (``catalyst_outcomes.studies_named``), each with the names it goes by and its
    registry title for the reader."""
    import catalyst_outcomes
    import landed_readouts
    curated = landed_readouts.curated_names()
    out = []
    for n in catalyst_outcomes.studies_named(conn, company_id, text, drug, phase):
        title, acronym = None, n.get("acronym")
        if n.get("nct_id"):
            row = conn.execute(
                "SELECT title, acronym FROM trials WHERE nct_id = ? UNION ALL"
                " SELECT title, acronym FROM completed_trials WHERE nct_id = ? LIMIT 1",
                (n["nct_id"], n["nct_id"])).fetchone()
            if row:
                title = row["title"]
                acronym = row["acronym"] or acronym
        names = [x for x in [acronym, n.get("acronym"), *curated.get(n.get("nct_id"), [])]
                 if x]
        out.append({"nct_id": n.get("nct_id"), "study": n.get("acronym") or n.get("nct_id"),
                    "names": list(dict.fromkeys(names)), "title": title})
    return out


def release_text(conn, readout: dict, fetch: bool = True, get=None) -> str:
    """The release's own words: the stored body or the page, as the resolver reads it,
    without the quote the resolver puts in front."""
    import catalyst_outcomes
    text = catalyst_outcomes.announcement_text(conn, readout, fetch, get)
    quote = readout.get("quote") or ""
    if quote and text.startswith(quote + " ") and len(text) > len(quote) + 1:
        text = text[len(quote) + 1:]
    return text


# --- the reads and the checks --------------------------------------------------------

def first_read(complete, document: str, listed: list, header: str = "") -> dict:
    """{index: item} from the reader model, one item a listed study."""
    listing = "\n".join(
        f"id {i}: {s['study']}" + (f" ({s['nct_id']})" if s.get("nct_id")
                                   and s["nct_id"] != s["study"] else "")
        + (f" | registry title: {s['title']}" if s.get("title") else "")
        for i, s in enumerate(listed))
    reply = complete(SYSTEM, f"{header}STUDIES:\n{listing}\n\nTEXT:\n{document[:DOC_CHARS]}",
                     MAX_TOKENS, schema=SCHEMA)
    got = trial_readouts.parse_reply(reply) if isinstance(reply, str) else reply
    if not isinstance(got, dict):
        # Unread, not read as nothing: the release waits for the next pass.
        raise trial_readouts.Unreadable("the per-study reply would not parse")
    out = {}
    for item in (got or {}).get("items") or []:
        try:
            i = int(item.get("study_id"))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(listed) and i not in out:
            out[i] = item
    return out


def second_read(ask, document: str, study: dict, header: str = "") -> dict:
    """An independent read of the release for the one study, by a different model."""
    who = (f"Study: {study['study']}" + (f" ({study['nct_id']})" if study.get("nct_id")
                                          and study["nct_id"] != study["study"] else "")
           + (f"\nRegistry title: {study['title']}" if study.get("title") else ""))
    return json.loads(ask(CHECK, f"{header}{who}\n\nTEXT:\n{document[:DOC_CHARS]}",
                          CHECK_SCHEMA))


def _pick(value, allowed):
    v = value.strip().lower() if isinstance(value, str) else None
    return v if v in allowed and v != "unclear" else None


def check(item: dict | None, study: dict, document: str) -> dict:
    """The first read's item for one study, put to the code's tests. Returns the row
    with ``status`` (stated, not_stated, restated, held) and ``reason``; a 'stated' row
    still needs the second read to agree (``decide``)."""
    item = item or {}
    outcome = item.get("outcome") if item.get("outcome") in OUTCOMES else None
    quote = " ".join((item.get("quote") or "").split())
    row = {"nct_id": study.get("nct_id"), "study": study["study"], "outcome": outcome,
           "quote": quote or None, "analysis": _pick(item.get("analysis"), ANALYSES),
           "endpoint_role": _pick(item.get("endpoint_role"), ROLES),
           "design": _pick(item.get("design"), DESIGNS)}
    if not item:
        return {**row, "status": "held", "reason": "the reader returned nothing for this study"}
    if outcome is None:
        return {**row, "status": "held", "reason": "the reader gave no outcome it may give"}
    if outcome == "not_stated":
        return {**row, "quote": None, "status": "not_stated",
                "reason": "the release names the study and states no result for it"}
    if not quote or len(quote) > QUOTE_CHARS or not in_text(quote, document):
        return {**row, "status": "held",
                "reason": "the quoted sentence is not in the release word for word"}
    if not trial_readouts._RESULT_WORDS.search(quote):
        return {**row, "status": "held", "reason": "the quoted sentence states no result"}
    if trial_readouts._RESTATED.search(quote):
        return {**row, "status": "restated",
                "reason": "the sentence reports a result already announced"}
    if not names_study(quote, study):
        return {**row, "status": "held",
                "reason": f"the quoted sentence does not name {study['study']}"}
    return {**row, "status": "stated", "reason": None}


def decide(row: dict, second: dict | None, error: str | None = None) -> dict:
    """The second read's verdict on a row that passed or skipped the first checks."""
    if error:
        return {**row, "status": "held", "reason": f"the second read failed: {error}"}
    second = second or {}
    other = second.get("outcome") if second.get("outcome") in OUTCOMES else None
    quote2 = " ".join((second.get("quote") or "").split()) or None
    row = {**row, "second_outcome": other, "second_quote": quote2}
    if row["status"] == "not_stated":
        if other not in (None, "not_stated"):
            return {**row, "status": "held",
                    "reason": f"the reader found no result for it and the second read "
                              f"reads {other}"}
        return row
    if other != row["outcome"]:
        return {**row, "status": "held",
                "reason": f"the second read disagreed: {other or 'no reply'}"}
    if row["outcome"] == "mixed":
        return {**row, "status": "held",
                "reason": "a mixed result: a person says what it settles"}
    return row


def read(document: str, listed: list, complete, ask, header: str = "") -> list:
    """Every listed study's row for one release. Raises where the first read fails, so
    the release is read again on the next pass; a failed second read holds its study."""
    items = first_read(complete, document, listed, header)
    rows = []
    for i, study in enumerate(listed):
        row = check(items.get(i), study, document)
        if row["status"] in ("stated", "not_stated"):
            try:
                second = second_read(ask, document, study, header)
            except Exception as exc:                                 # noqa: BLE001
                row = decide(row, None, type(exc).__name__)
            else:
                row = decide(row, second)
        rows.append(row)
    return rows


# --- the book --------------------------------------------------------------------------

def store(conn, accession: str, company_id, rows: list, today: dt.date) -> None:
    for r in rows:
        conn.execute(
            """INSERT OR REPLACE INTO readout_study_outcomes
                   (accession, company_id, nct_id, study, outcome, quote, analysis,
                    endpoint_role, design, second_outcome, second_quote, status, reason,
                    read_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (accession, company_id, r.get("nct_id"), r["study"], r.get("outcome"),
             r.get("quote"), r.get("analysis"), r.get("endpoint_role"), r.get("design"),
             r.get("second_outcome"), r.get("second_quote"), r["status"], r.get("reason"),
             today.isoformat()))


def rows_for(conn, accession: str) -> dict:
    """{nct_id or study name: row} of a release read study by study; {} where it was not,
    or on a book before migration 133."""
    try:
        got = conn.execute("SELECT * FROM readout_study_outcomes WHERE accession = ?",
                           (accession,)).fetchall()
    except Exception:                                                # noqa: BLE001
        return {}
    return {(r["nct_id"] or r["study"]): dict(r) for r in got}


def pending(conn, today: dt.date, fetch: bool = True, get=None) -> list:
    """Signed results of the resolver's lookback, not yet read study by study, whose
    release names several studies of the drug: [(readout row, text, studies)]."""
    import catalyst_outcomes
    since = (today - dt.timedelta(days=catalyst_outcomes.NAMED_LOOKBACK_DAYS)).isoformat()
    out = []
    for r in [dict(x) for x in conn.execute(
            """SELECT * FROM trial_readouts
                WHERE outcome IN ('positive', 'negative') AND event_date >= ?
                  AND COALESCE(source, '') <> 'registry'
                  AND accession NOT IN (SELECT accession FROM readout_study_outcomes)
                ORDER BY event_date""", (since,))]:
        text = release_text(conn, r, fetch, get)
        phase = int(r["phase"]) if r["phase"] is not None else None
        listed = studies(conn, r["company_id"], text, r["drug"] or "", phase)
        if len(listed) > 1:
            out.append((r, text, listed))
    return out


def extract(db_path=None, today: dt.date | None = None, complete=None, ask=None,
            limit: int = MAX_PER_RUN, fetch: bool = True, get=None) -> dict:
    """The refresh's and the watch's pass: each new release that names several studies,
    read study by study and stored. Before the resolver, which reads the rows."""
    import llm
    today = today or dt.date.today()
    if complete is None and llm.reader_gap():
        return {"skipped": llm.reader_gap(), "read": 0}
    complete = complete or llm.complete
    ask = ask or (lambda system, user, schema: llm.judge(system, user, schema,
                                                         llm.SIZER_CHECK_MODEL))
    out = {"read": 0, "studies": 0, "stated": 0, "held": 0, "errors": []}
    conn = db.get_connection(db_path)
    try:
        for r, text, listed in pending(conn, today, fetch, get)[:limit]:
            header = f"Drug: {r['drug']}\nPhase: {r['phase']}\n\n"
            try:
                rows = read(text, listed, complete, ask, header)
            except Exception as exc:                                 # noqa: BLE001
                out["errors"].append(f"{r['accession']}: {type(exc).__name__}: {exc}"[:200])
                continue
            store(conn, r["accession"], r["company_id"], rows, today)
            conn.commit()
            out["read"] += 1
            out["studies"] += len(rows)
            out["stated"] += sum(x["status"] == "stated" for x in rows)
            out["held"] += sum(x["status"] == "held" for x in rows)
    finally:
        conn.close()
    return out


if __name__ == "__main__":
    import sys

    import env  # noqa: F401  the model key, from .env
    print(json.dumps(extract(limit=int(sys.argv[1]) if len(sys.argv) > 1 else MAX_PER_RUN),
                     indent=1))
