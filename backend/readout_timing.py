"""The company's own timing for each late-stage readout, read from what it publishes.

Phase 2, step 1 of docs/plans/2026-12-09-nothing-unaccounted.md. On 2026-12-11, 437
pending readouts fell due inside a year and 14 carried a date a company or an agency had
given. The rest sat on the registry's primary completion, which is when the last
patient's primary measure is taken, not when the result is public, and which runs a
median 46 days ahead of it. Every quarter a company's results release, its 10-Q and its
pipeline table say when most late-stage studies read out ("topline in the second half
of 2027"). This reads it.

**What the model does, and what it does not.** The reader model (Haiku, through
``llm.complete``) is handed the passages of a document that pair a study's name with a
period, and the company's pending readouts by id. It returns, per statement, the study,
the kind of event, the words that say when, and the sentence, both copied. It computes
nothing: the date is made from the company's words by rule (``readout_dates.
parse_period``), as the last day of the period with its width.

**What a statement must pass before it is written**, each failure held with its reason:

- the sentence is in the document word for word, and the period is in the sentence;
- the period parses to exactly one period, which had not ended when the document was
  written (a past period describes a result already out, or a missed date);
- the sentence names the study (registry number, acronym or a name in
  ``data/study_names.csv``), or names its drug where the company has exactly one pending
  late-stage readout of that drug;
- where it names the drug of several pending studies and the reader chose one, it names
  no other study of that drug, pending or not, and does not point back ("this study") to
  one its paragraph named;
- the event is the result (topline or results), not a cohort (named as one, or by its
  dose: "12.5 mg/kg clinical results"), part or update of the study, whether the sentence
  names the study or sits in its block. An interim analysis is held for a person; a
  congress presentation counts only on a stated day inside that congress's dates
  (``data/congress_dates.csv``);
- an independent second read, by a different model given the document and the one study,
  states the same period.

**Where it is written.** Passed statements are appended to ``data/readout_timing.csv``,
the register, with the quote, the page and the document's date. The register is the
record: ``apply_register`` puts it into whichever book runs, after the curated
catalysts and again after the readouts are derived, so a rebuilt book and the published
one both carry it, and the Mac's rows travel as the company reader's do (one_writer.py).
A study the file of curated catalysts guides keeps that hand-entered date. The newest
statement of a study wins. A row with ``basis`` "none" records a reading that found no
timing for the study, so the gate reads "no timing given, checked on" that day.

**When it runs.** Over each new filing and results release the refresh and the watch
read (only the Mac decides, as for the sizer), and as a whole pass from the command
line, which is how all 75 companies were read on 2026-12-11:

    backend/.venv/bin/python backend/readout_timing.py dryrun OUT.json [TICKER ...]
    backend/.venv/bin/python backend/readout_timing.py apply OUT.json

``dryrun`` reads and checks and writes nothing; ``apply`` backs the book up, appends the
passed rows to the register, applies it, and checks every gate it moved.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3

import db
import readout_dates

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
REGISTER = "readout_timing.csv"
CONGRESSES = "congress_dates.csv"
FIELDS = ("ticker", "nct_id", "guided_date", "width", "basis", "event", "period", "quote",
          "source_url", "source_date", "read_on", "second_read", "note")

LOOKBACK_DAYS = 200          # a results release two quarters old still states timing
HORIZON_DAYS = 550           # readouts this far ahead are asked about
MAX_DOCS_PER_RUN = 40        # a refresh or watch pass; the whole pass is the command line
EXCERPT_CHARS = 14000
SECTIONS = ("exhibit", "exhibit_2", "exhibit_3", "body", "mdna", "readout")
LATE_PHASES = ("PHASE2", "PHASE2/PHASE3", "PHASE3", "Phase 2", "Phase 2/3", "Phase 3",
               "Phase 2/Phase 3")
EVENTS = ("topline", "results", "interim", "congress", "other")
WRITABLE_EVENTS = ("topline", "results")

# A passage worth asking about pairs a period with a result.
_PERIOD = re.compile(
    r"\b20\d{2}\b|\b[12]H\s?'?\d{2}\b|\bH[12]\b|\bQ[1-4]\b|\b[1-4]Q\s?'?\d{2}\b|\bhalf\b"
    r"|\bquarter\b|\bmid-|\bmid-?year\b|\byear[- ]end\b|\bend of (?:the|this|next) year\b",
    re.I)
_RESULT = re.compile(r"top-?line|\bdata\b|read-?out|\bresults?\b|primary (?:analysis|endpoint)"
                     r"|\bpresent", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])|\n+")
_NCT = re.compile(r"NCT\d{8}")

SYSTEM = """You read a pharmaceutical company's results release, quarterly report, pipeline \
table or press release, and find what the company states about WHEN the results of its \
clinical studies will be reported. Return JSON only, in the schema.

You are given the company's pending studies, each with an id, and passages of one document.
For each statement in the passages of when a listed study's results are expected:
- catalyst_id: the id of the listed study the sentence is about. Use 0 when the sentence \
names a drug or an indication but not which of several listed studies.
- event: topline (topline or headline results), results (full, primary or final results, \
a data readout), interim (an interim analysis), congress (a presentation at a named medical \
meeting), other (anything else about timing: enrolment, a filing, an approval, a launch).
- period: the words of the sentence that state when, copied exactly \
(for example "second half of 2027", "by year-end", "1H 2027", "on December 8, 2026").
- quote: the whole sentence, copied exactly from the passage.

Only the company's own statement of a future report counts. A result already announced, \
a study that has started or completed enrolment, a regulatory filing or decision, and a \
competitor's study are not timing of a result: leave them out, or mark them other. \
Never infer a date the text does not state. No statements: {"items": []}."""

SCHEMA = {"type": "object", "properties": {
    "items": {"type": "array", "items": {
        "type": "object", "properties": {
            "catalyst_id": {"type": "integer"},
            "event": {"type": "string", "enum": list(EVENTS)},
            "period": {"type": "string"},
            "quote": {"type": "string"}},
        "required": ["catalyst_id", "event", "period", "quote"],
        "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False}

CHECK = """You read a pharmaceutical company's document and say whether it states when the \
results of ONE named clinical study will be reported. Return JSON only, in the schema.
stated: true only if the document gives a time for this study's results (topline, primary \
or full results) as the company's own expectation. False for a result already announced, \
for enrolment, a filing or an approval, or for another study.
period: the words that state when, copied exactly; empty when not stated.
quote: the sentence, copied exactly; empty when not stated."""

CHECK_SCHEMA = {"type": "object", "properties": {
    "stated": {"type": "boolean"}, "period": {"type": "string"}, "quote": {"type": "string"}},
    "required": ["stated", "period", "quote"], "additionalProperties": False}


# --- the studies and the documents --------------------------------------------------

def _late(phase) -> bool:
    p = str(phase or "").upper().replace(" ", "")
    return "PHASE3" in p or "PHASE2" in p or p in ("3", "2", "2/3")


def studies(conn, company_id: int, today: dt.date | None = None,
            horizon_days: int = HORIZON_DAYS) -> list:
    """The company's pending readouts worth a stated date: Phase 2 and 3 studies due
    within ``horizon_days`` or already past their date. Each with the names a release
    could call it by."""
    import landed_readouts
    today = today or dt.date.today()
    until = (today + dt.timedelta(days=horizon_days)).isoformat()
    curated = landed_readouts.curated_names()
    aliases: dict = {}
    for r in conn.execute("SELECT asset_id, internal_code FROM asset_aliases"
                          " ORDER BY internal_code"):
        aliases.setdefault(r[0], []).append(r[1])
    out = []
    for r in conn.execute(
            """SELECT c.id, c.description AS nct_id, c.title, c.expected_date,
                      c.guided_date, c.guided_basis, c.status,
                      COALESCE(t.phase, ct.phase) AS phase,
                      COALESCE(t.acronym, ct.acronym) AS acronym,
                      COALESCE(t.title, ct.title) AS trial_title,
                      COALESCE(t.asset_id, ct.asset_id, c.asset_id) AS asset_id,
                      a.brand_name, a.generic_name, a.internal_code
                 FROM catalysts c
                 LEFT JOIN trials t ON t.nct_id = c.description
                 LEFT JOIN completed_trials ct ON ct.nct_id = c.description
                 LEFT JOIN assets a ON a.id = COALESCE(t.asset_id, ct.asset_id, c.asset_id)
                WHERE c.company_id = ? AND c.catalyst_type = 'data readout'
                  AND COALESCE(c.status, 'pending') = 'pending'
                  AND c.description LIKE 'NCT%'
                  AND c.expected_date <= ?
                ORDER BY c.expected_date""", (company_id, until)):
        row = dict(r)
        if not _late(row["phase"]):
            continue
        row["names"] = landed_readouts.names_of(
            {"nct_id": row["nct_id"], "acronym": row["acronym"], "title": row["trial_title"]},
            curated)
        # Each name once, in the same order in every process: the brand, the generic name,
        # the code, then the aliases. The names are in both reads' prompts, and the model
        # cache (read_log) is keyed on the prompt's hash. Taken from a set, their order
        # followed the process's string hashing, so a re-read asked the model again
        # wherever a study had two names: on 2026-12-26 a rerun of the evaluation on a
        # book holding the first run's replies asked again for 21 first reads and 30
        # second reads, and three cases moved.
        row["drugs"] = [n for n in dict.fromkeys(
            (row["brand_name"], row["generic_name"], row["internal_code"],
             *aliases.get(row["asset_id"], []))) if n and len(n) >= 4]
        out.append(row)
    return out


def _doc_key(source_url: str, section: str = "") -> str:
    return hashlib.sha256(f"{source_url}|{section}".encode()).hexdigest()[:24]


def documents(conn, company_id: int, since: str, fetch=None, press: bool = True) -> list:
    """The company's documents that state timing: the results release and other 8-K and
    6-K exhibits and bodies, the 10-Q's MD&A, and the readout sections already on file,
    newest first. With ``fetch`` (a url -> text callable), its releases of the period
    whose headline reads as results, a pipeline update or an R&D day, which is where a
    company off EDGAR (Roche, Bayer) says it."""
    out = []
    marks = ",".join("?" * len(SECTIONS))
    for r in conn.execute(
            f"""SELECT s.accession, s.form_type, s.filed_date, s.section, s.text, f.url
                  FROM filing_sections s LEFT JOIN filings f ON f.accession = s.accession
                 WHERE s.company_id = ? AND s.filed_date >= ? AND s.section IN ({marks})
                 ORDER BY s.filed_date DESC, s.id DESC""", (company_id, since, *SECTIONS)):
        url = r["url"] or f"edgar:{r['accession']}"
        out.append({"key": _doc_key(url, r["section"]), "url": url, "date": r["filed_date"],
                    "kind": f"{r['form_type'] or 'filing'} {r['section']}", "text": r["text"] or ""})
    if press and fetch is not None:
        for r in conn.execute(
                """SELECT title, url, published_at FROM news WHERE company_id = ?
                     AND published_at >= ? AND url LIKE 'http%' ORDER BY published_at DESC""",
                (company_id, since)):
            if not re.search(r"results|quarter|pipeline|business update|R&D|investor|"
                             r"highlights|half[- ]year|nine months", r["title"] or "", re.I):
                continue
            out.append({"key": _doc_key(r["url"]), "url": r["url"],
                        "date": str(r["published_at"])[:10], "kind": "press release",
                        "title": r["title"], "fetch": fetch})
    return out


def _names_pattern(items: list) -> re.Pattern | None:
    names = set()
    for s in items:
        names.update(n for n in s["names"])
        names.update(s["drugs"])
        names.add(s["nct_id"])
    names = sorted((n for n in names if n and len(n) >= 4), key=len, reverse=True)
    if not names:
        return None
    return re.compile("|".join(r"(?<![\w-])" + re.escape(n) + r"(?![\w])" for n in names), re.I)


def _parts(text: str) -> list:
    """Sentences and lines, bullet glyphs and page numbers dropped: a release's bullet
    ("o", "●") sits on a line of its own between a drug and what is said of it."""
    return [p.strip() for p in _SENTENCE.split(text or "")
            if p and len(p.strip()) > 3 and re.search(r"[A-Za-z]{3}", p)]


def _quote_at(parts: list, quote: str) -> int | None:
    """Where the quote starts among the document's sentences and lines."""
    q = _norm(quote)
    for i, p in enumerate(parts):
        if q and (q in _norm(p) or _norm(p) in q and len(p) > 40):
            return i
    return None


def context_before(text: str, quote: str, n: int = 2) -> str:
    """The ``n`` sentences or lines before the quote in the document: the drug a bullet
    under it is about ("Obudanersen, ..." / "Completed enrollment in REVEAL, with data
    expected in the second half of 2027")."""
    parts = _parts(text)
    i = _quote_at(parts, quote)
    return "" if i is None else " ".join(parts[max(0, i - n):i])


BLOCK_PARTS = 40      # a study's block in a trials appendix: its heading, then its lines


def excerpts(text: str, items: list, limit: int = EXCERPT_CHARS) -> list:
    """The passages worth asking about, in document order, cut into chunks of at most
    ``limit`` characters, each chunk one question to the model. A passage pairs a period
    with a result and names a study or its drug in itself or the two lines before it,
    with the line before and after; or it is a line of a study's block in a trials
    appendix ("Data anticipated: H1 2027" under "Phase III TROPION-Lung15 NCT06417814"),
    kept with the block's heading. Empty where there is none, and the model is not asked."""
    pattern = _names_pattern(items)
    if not text or pattern is None:
        return []
    parts = _parts(text)
    # A block's heading names a study (its registry number or a name), not just a drug:
    # "Arm 1: Datroway" is a line inside a block, not the head of one.
    heads = [i for i, p in enumerate(parts)
             if any(names_study(s, p, chosen=True) for s in items)]
    keep = set()
    for i, p in enumerate(parts):
        if _PERIOD.search(p) and _RESULT.search(p) and (
                pattern.search(p) or any(pattern.search(q) for q in parts[max(0, i - 2):i])):
            keep.update({i - 2, i - 1, i, i + 1})
    for i in heads:
        end = _block_end(parts, i)
        lines = [j for j in range(i + 1, end)
                 if _PERIOD.search(parts[j]) and _RESULT.search(parts[j])]
        if lines:
            keep.update({i, *lines})
    chunks, chunk, size = [], [], 0
    for i in sorted(k for k in keep if 0 <= k < len(parts)):
        if chunk and size + len(parts[i]) > limit:
            chunks.append("\n".join(chunk))
            chunk, size = [], 0
        chunk.append(parts[i][:limit])
        size += len(parts[i]) + 1
    if chunk:
        chunks.append("\n".join(chunk))
    return chunks


def _block_end(parts: list, head: int) -> int:
    """Where the block headed at ``head`` ends: the next line naming any registry study,
    the company's or not, or BLOCK_PARTS lines on."""
    for j in range(head + 1, min(len(parts), head + 1 + BLOCK_PARTS)):
        if _NCT.search(parts[j]) and not set(_NCT.findall(parts[j])) <= set(_NCT.findall(parts[head])):
            return j
    return min(len(parts), head + 1 + BLOCK_PARTS)


def excerpt(text: str, items: list, limit: int = EXCERPT_CHARS) -> str:
    """The first chunk of ``excerpts``: the passages of a short document."""
    got = excerpts(text, items, limit)
    return got[0] if got else ""


def in_block(text: str, quote: str, study: dict, items: list) -> bool:
    """Whether the quote is a line of the block the study heads in a trials appendix, and
    the only period that block states. The same line ("Data anticipated: H2 2027") sits
    under many studies, so the study's own block is searched, not the first copy."""
    parts = _parts(text)
    q = _norm(quote)
    for j, p in enumerate(parts):
        if not names_study(study, p, chosen=True) or any(
                names_study(s, p, chosen=True) for s in items if s is not study):
            continue
        block = range(j + 1, _block_end(parts, j))
        if not any(q and q in _norm(parts[k]) for k in block):
            continue
        said = {readout_dates.parse_period(parts[k]) for k in block
                if _PERIOD.search(parts[k]) and _RESULT.search(parts[k])
                and re.search(r"anticipated|expected|planned|readout", parts[k], re.I)}
        said.discard(None)
        return len(said) <= 1
    return False


# --- the checks ------------------------------------------------------------------------

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("’", "'").replace("–", "-")
                  .replace("—", "-")).strip().lower()


def congresses(root: pathlib.Path | None = None) -> list:
    path = (root or ROOT) / CONGRESSES
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def congress_of(quote: str, day: str, root: pathlib.Path | None = None) -> dict | None:
    """The congress in the register the quote names and whose dates hold ``day``."""
    for c in congresses(root):
        if re.search(r"\b" + re.escape(c["congress"]) + r"\b", quote or "", re.I) and \
                c["start"] <= day <= c["end"]:
            return c
    return None


def _registry_name(acronym: str | None) -> re.Pattern | None:
    """The registry's acronym as a company writes it, where the registry stores it in
    another case or spacing ("advance NEXT" for ADVANCE-NEXT, "emvigorate" for
    EMVIGORATE). Five letters at least; a one-word name must be written capitalised."""
    letters = re.sub(r"[^A-Za-z]", "", acronym or "")
    if len(letters) < 5:
        return None
    words = [re.escape(w) for w in re.split(r"[\s\-]+", acronym.strip()) if w]
    return re.compile(r"(?<![\w-])" + r"[\s\-]?".join(words) + r"(?![\w])", re.I)


def names_study(study: dict, quote: str, chosen: bool = False) -> bool:
    """Whether the quote names the study: its registry number, a usable name, or, for
    the study the reader chose, the registry's acronym in the company's own case."""
    import landed_readouts
    if study["nct_id"] in quote or any(landed_readouts._pattern(n).search(quote)
                                       for n in study["names"]):
        return True
    pattern = _registry_name(study.get("acronym")) if chosen else None
    if pattern is None:
        return False
    hit = pattern.search(quote)
    return bool(hit and (" " in study["acronym"].strip() or "-" in study["acronym"]
                         or hit.group(0)[0].isupper()))


def _drug_in(study: dict, text: str) -> bool:
    return any(re.search(r"(?<![\w-])" + re.escape(d) + r"(?![\w])", text or "", re.I)
               for d in study["drugs"])


def tie(item: dict, by_id: dict, items: list, context: str = "") -> tuple:
    """(study, None) where the quote ties the statement to one study, else (None, why).

    By the study's name in the quote; failing any name or drug in the quote, by the name
    or drug in the sentence or two before it (``context``), as a bullet under a drug
    reads. A drug with several pending studies and no name is tied to the study the
    reader chose only when ``item`` says so with ``by_choice``: the second read, given
    that one study, must then state the same period."""
    quote = item.get("quote") or ""
    chosen = by_id.get(item.get("catalyst_id"))
    named = [s for s in items if names_study(s, quote, chosen=s is chosen)]
    if not named and not any(_drug_in(s, quote) for s in items) and context:
        got, why = tie({**item}, by_id, items)  # the quote alone, for its reason
        if got is not None:
            return got, why
        named = [s for s in items if names_study(s, context, chosen=s is chosen)]
        if not named:
            quote = context
    if named:
        if chosen is not None and chosen in named:
            return chosen, None
        if len(named) == 1:
            return named[0], None
        return None, "the sentence names several studies: " + ", ".join(
            s["acronym"] or s["nct_id"] for s in named)
    by_drug = [s for s in items if any(
        re.search(r"(?<![\w-])" + re.escape(d) + r"(?![\w])", quote, re.I) for d in s["drugs"])]
    phase3 = [s for s in by_drug if "3" in str(s["phase"])]
    pool = phase3 or by_drug
    if len(pool) == 1 and (chosen is None or chosen is pool[0] or item.get("catalyst_id") == 0):
        return pool[0], None
    if not by_drug:
        return None, "the sentence names no study or drug of the company's readouts"
    if chosen is not None and chosen in by_drug:
        item["by_choice"] = True
        return chosen, None
    return None, (f"the sentence names the drug and {len(pool)} pending studies of it; "
                  "it does not say which")


# A sentence that points back ("Additional data from this study ...") is about the study
# its paragraph named before it, not about one the descriptive words after it pick out.
_POINTS_BACK = re.compile(
    r"\b(?:this|that|these|those|the)\s+(?:stud(?:y|ies)|trials?)\b(?!\s+(?:of|for|in|on|to|"
    r"evaluating|investigating|assessing|testing|comparing|that|which)\b)", re.I)
_A_STUDY = re.compile(r"\bstud(?:y|ies)\b|\btrials?\b", re.I)
_BULLET = re.compile(r"^\s*(?:[•●▪◦■►➢*\-–—]|o(?=\s+[A-Z]))")
LOOK_BACK = 6         # the sentences a pointing-back sentence is followed up, inside its bullet


def company_studies(conn, company_id: int) -> list:
    """Every registry study the company has on file, pending or not: its readouts in any
    state, the registry's studies it sponsors, and those completed. The reader chooses only
    among the pending; a sentence can be about any of them."""
    out: dict = {}
    for r in conn.execute(
            """SELECT c.description AS nct_id, COALESCE(t.acronym, ct.acronym) AS acronym,
                      COALESCE(t.title, ct.title) AS title,
                      COALESCE(t.asset_id, ct.asset_id, c.asset_id) AS asset_id,
                      COALESCE(t.phase, ct.phase) AS phase
                 FROM catalysts c
                 LEFT JOIN trials t ON t.nct_id = c.description
                 LEFT JOIN completed_trials ct ON ct.nct_id = c.description
                WHERE c.company_id = ? AND c.catalyst_type = 'data readout'
                  AND c.description LIKE 'NCT%'
               UNION ALL
               SELECT nct_id, acronym, title, asset_id, phase FROM trials
                WHERE sponsor_company_id = ?
               UNION ALL
               SELECT nct_id, acronym, title, asset_id, phase FROM completed_trials
                WHERE sponsor_company_id = ?""", (company_id, company_id, company_id)):
        out.setdefault(r["nct_id"], dict(r))
    return list(out.values())


def _same_drug(study: dict, other: dict) -> bool:
    if other.get("asset_id") and other.get("asset_id") == study.get("asset_id"):
        return True
    return _drug_in(study, f"{other.get('trial_title') or ''} {other.get('title') or ''}")


def drug_studies(study: dict, items: list, others: list | None) -> list:
    """The company's other studies of the drug of ``study``, pending (``items``) or not
    (``others``, from ``company_studies``), each with the names a release could use."""
    import landed_readouts
    curated = None
    out, seen = [], {study["nct_id"]}
    for s in [*items, *(others or [])]:
        if s["nct_id"] in seen or not _same_drug(study, s):
            continue
        seen.add(s["nct_id"])
        if "names" not in s:
            curated = landed_readouts.curated_names() if curated is None else curated
            s = {**s, "drugs": study["drugs"], "names": landed_readouts.names_of(
                {"nct_id": s["nct_id"], "acronym": s.get("acronym"), "title": s.get("title")},
                curated)}
        out.append(s)
    return out


def named_elsewhere(text: str, quote: str, study: dict, items: list,
                    others: list | None) -> list:
    """The other studies of the drug a sentence the reader tied by its choice may be about:
    those it names itself, and, where it points back ("this study"), the one its paragraph
    last named. Empty where none.

    AbbVie's release of 30 October 2026 gave INTREPID's top-line, then, four sentences on,
    "Additional data from this study, including results from a 36-week blinded extension
    period, are expected next year". INTREPID had read out, so it was not among the pending
    studies the reader chose from; it chose a Phase 2 of lutikizumab in the same disease,
    and the second read, given that study, found the same period and agreed.

    A study named in the sentences before is not enough by itself: Incyte's "Topline data
    from the Phase 2 proof-of-concept trial for povorcitinib in patients with asthma are
    anticipated by year-end 2026" follows a sentence on STOP-PN1 and STOP-PN2, and is about
    the asthma study it describes."""
    siblings = drug_studies(study, items, others)
    if not siblings:
        return []
    named = [s for s in siblings if names_study(s, quote, chosen=True)]
    parts = _parts(text)
    at = _quote_at(parts, quote)
    if named or at is None or not _POINTS_BACK.search(quote) or _BULLET.match(parts[at]):
        return named
    for p in reversed(parts[max(0, at - LOOK_BACK):at]):
        here = [s for s in siblings if names_study(s, p, chosen=True)]
        if names_study(study, p, chosen=True):
            return []                   # it points back to the study chosen
        if here:
            return here
        if _A_STUDY.search(p) and not _POINTS_BACK.search(p):
            return []                   # a study introduced without a name: it may be this one
        if _BULLET.match(p):
            return []                   # the paragraph starts here
    return []


_PART_OF = re.compile(r"\bcohort\b|\bdose group\b|\bsub-?study\b|\bpart [a-d1-3]\b", re.I)
# The study's own result, though a cohort is named: "Primary efficacy readout from pivotal
# Cohort 4". Not the programme to come: PepGen's 12.5 mg/kg cohort "at which time PepGen
# plans to engage with regulators ... to discuss plans for the registrational program".
_WHOLE = re.compile(r"pivotal|primary (?:efficacy|endpoint|analysis)|registrational(?!\s+program)",
                    re.I)
_UPDATE = re.compile(r"\b(?:clinical|data) update\b", re.I)
# A result named for one dose level is one cohort's, whether or not the sentence says
# "cohort": PepGen's deck of 23 November 2026 lists "1H 2027: FREEDOM2 12.5 mg/kg clinical
# results expected", its third dose cohort, and Wave's "3-month 400 mg data" is one cohort
# of WVE-007's. A dose that only describes the study ("the RECLAIM Phase 2 trial evaluating
# the 2.4 mg dose", "Phase 3 studies ... evaluating povorcitinib (30mg)") is not the result's.
_DOSE = r"\d+(?:\.\d+)?\s?(?:mg/kg|mg|[µμ]g/kg|mcg/kg|[µμ]g|mcg)\b"
_DOSE_PART = re.compile(
    rf"{_DOSE}\s+(?:[A-Za-z-]+\s+){{0,2}}(?:results?|data|read-?outs?)\b"
    rf"|\b(?:results?|data|read-?outs?)\s+(?:from|for|of|on|in)\s+(?:the\s+)?{_DOSE}", re.I)


def quote_hold(quote: str, period: str, study: dict, block: bool = False) -> str | None:
    """Why the words do not date this study's result, where they do not: a cohort or
    part of the study (PepGen's dose cohorts of FREEDOM2-DM1), named as a cohort or by its
    dose, an update rather than the result, or a period in a clause of its own that names
    another phase or not the study
    ("Enrollment in KYSA-6 ... mid-2027; longer-term follow-up Phase 2 topline data
    expected in Q3 2026").

    A line tied by the block it sits in (``block``) is held for a cohort, an update or
    another phase as any line is. Only the clause need not name the study: the block's
    heading does ("Data anticipated: H1 2027" under "Phase III TROPION-Lung15")."""
    if _PART_OF.search(quote) and not _WHOLE.search(quote):
        return "a cohort or part of the study, not the study's result"
    if _DOSE_PART.search(quote) and not _WHOLE.search(quote):
        return "one dose level's results, a cohort of the study, not the study's result"
    if _UPDATE.search(quote) and not re.search(r"top-?line|primary", quote, re.I):
        return "an update, not the study's result"
    clauses = [c for c in re.split(r";|\s+while\s+|\s+whereas\s+", quote) if c.strip()]
    if len(clauses) > 1:
        own = next((c for c in clauses if _norm(period) in _norm(c)), None)
        if own is not None:
            phase = re.search(r"\bPhase\s*(?:[1-3]|I{1,3})\b", own, re.I)
            mine = str(study.get("phase") or "")
            if phase and not any(x in phase.group(0).upper().replace("III", "3").replace("II", "2")
                                 for x in re.findall(r"[1-3]", mine)):
                return "the period's clause is about another phase"
            if not block and not names_study(study, own, chosen=True) and not _drug_in(study, own):
                return "the period sits in a clause that does not name the study"
    return None


def check(item: dict, doc: dict, by_id: dict, items: list, today: dt.date,
          root: pathlib.Path | None = None, others: list | None = None) -> dict:
    """The statement put through every check but the second read. Returns
    {status: written|held|nil, reason, study, guided_date, width, basis}. ``others`` are
    the company's studies that are not pending (``company_studies``): a sentence tied by
    the reader's choice that names one of the drug's, or points back to one, is held."""
    out = {"status": "nil", "reason": None, "study": None, "guided_date": None,
           "width": None, "basis": None}
    event = item.get("event")
    if event == "other":
        out["reason"] = "not the timing of a result"
        return out
    quote, period = item.get("quote") or "", item.get("period") or ""
    if not quote or _norm(quote) not in _norm(doc.get("text") or ""):
        out.update(status="held", reason="the sentence is not in the document word for word")
        return out
    heading = False
    if not period or _norm(period) not in _norm(quote):
        if not period or not under_heading(doc.get("text") or "", quote, period):
            out.update(status="held", reason="the period is not in the sentence")
            return out
        heading = True
    study, why = tie(item, by_id, items, context_before(doc.get("text") or "", quote))
    chosen = by_id.get(item.get("catalyst_id"))
    if study is None and chosen is not None and not any(
            _drug_in(s, quote) or names_study(s, quote) for s in items) and \
            in_block(doc.get("text") or "", quote, chosen, items):
        study, why = chosen, None
        item["block"] = True
    if study is None:
        out.update(status="held", reason=why)
        return out
    out["study"] = study
    held_by = quote_hold(quote, period, study, block=bool(item.get("block")))
    if held_by:
        out.update(status="held", reason=held_by)
        return out
    doc_date = dt.date.fromisoformat(str(doc["date"])[:10]) if doc.get("date") else None
    parsed = readout_dates.parse_period(period, doc_date)
    if parsed is None:
        out.update(status="held", reason=f"the period {period!r} does not name one period")
        return out
    day, width = parsed
    if doc_date and day < doc_date.isoformat():
        out["reason"] = f"the period ended ({day}) before the document ({doc_date}): a result already out"
        return out
    if doc_date and int(day[:4]) > doc_date.year + 6:
        out.update(status="held", reason=f"the period {period!r} is more than six years out")
        return out
    out.update(guided_date=day, width=width, basis="company")
    # A row tied by the reader's choice, a heading or a block, that itself states more
    # than one period ("Readouts 2026 ianalumab ... 2027 abelacimab ..."), does not say
    # which is this study's.
    if heading or item.get("by_choice") or item.get("block"):
        said = {readout_dates.parse_period(m.group(0), doc_date) for m in _HEADING.finditer(quote)}
        said.discard(None)
        if len(said) > 1:
            out.update(status="held", reason="the row states several periods and does not "
                                             "name this study beside one")
            return out
    if item.get("by_choice"):
        elsewhere = named_elsewhere(doc.get("text") or "", quote, study, items, others)
        if elsewhere:
            out.update(status="held", reason=(
                "the reader chose this study, but the sentence names or points back to "
                "another study of the drug: " + ", ".join(
                    f"{s['acronym']} ({s['nct_id']})" if s.get("acronym") else s["nct_id"]
                    for s in elsewhere)))
            return out
    if event == "interim":
        out.update(status="held", reason="an interim analysis: a person decides whether it is the gate")
        return out
    if event == "congress":
        if width != "confirmed":
            out.update(status="held", reason="a congress named without a day")
            return out
        meeting = congress_of(quote, day, root)
        if meeting is None:
            out.update(status="held",
                       reason="the day is not inside the dates of a congress in data/congress_dates.csv")
            return out
        out["basis"] = "congress"
    elif width == "confirmed":
        out.update(status="held", reason="a day stated by the company for a result: a person checks it")
        return out
    out.update(status="written", heading=heading, by_choice=bool(item.get("by_choice")),
               block=bool(item.get("block")))
    return out


_HEADING = re.compile(
    r"\b(?:[12]H\s?'?\d{2}|H[12]\s?'?\d{2}|Q[1-4]\s?'?\d{2,4}|[1-4]Q\s?'?\d{2,4}"
    r"|(?:first|second) half(?: of)? 20\d{2}|20\d{2})\b", re.I)


def under_heading(text: str, quote: str, period: str, reach: int = 1500) -> bool:
    """Whether ``period`` is the heading a table row sits under: the last period written
    in the ``reach`` characters before the row. A pipeline table prints the year once
    above its rows ("2027 * Cobenfy Bipolar-I (BALSAM-1 & 2)"), so the row itself
    carries no period."""
    flat, q = _norm(text), _norm(quote)
    at = flat.find(q)
    if at < 0 or len(q) > 200:
        return False
    before = list(_HEADING.finditer(flat[max(0, at - reach):at]))
    return bool(before) and _norm(before[-1].group(0)) == _norm(period)


def second_read(ask, excerpt_text: str, study: dict, doc: dict) -> dict:
    """An independent read of the same passages for the one study, by a different model."""
    who = (f"Study: {study['nct_id']}" + (f" ({study['acronym']})" if study.get("acronym") else "")
           + f"\nTitle: {study.get('trial_title') or study.get('title')}"
           + f"\nDrug: {', '.join(study['drugs']) or 'not named'}"
           + f"\nDocument dated {doc.get('date')}.")
    return json.loads(ask(CHECK, f"{who}\n\nDOCUMENT:\n{excerpt_text}", CHECK_SCHEMA))


def agrees(first: dict, second: dict, doc_date: dt.date | None) -> bool:
    if not second.get("stated"):
        return False
    got = readout_dates.parse_period(second.get("period") or "", doc_date)
    return got is not None and got == (first["guided_date"], first["width"])


# --- the register ----------------------------------------------------------------------

def register_rows(root: pathlib.Path | None = None) -> list:
    path = (root or ROOT) / REGISTER
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def already(row: dict, root: pathlib.Path | None = None) -> bool:
    keys = ("ticker", "nct_id", "guided_date", "width", "basis", "source_url")
    return any(all((r.get(k) or "") == str(row.get(k) or "") for k in keys)
               for r in register_rows(root))


def append(row: dict, root: pathlib.Path | None = None) -> bool:
    """Add a row to the register unless it holds it. True where it was added."""
    if already(row, root):
        return False
    path = (root or ROOT) / REGISTER
    with path.open("a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n",
                       extrasaction="ignore").writerow(
            {k: ("" if row.get(k) is None else row.get(k)) for k in FIELDS})
    return True


def _curated_ncts() -> set:
    import curated_catalysts
    try:
        return {n for r in curated_catalysts.rows() for n in curated_catalysts.guided_ncts(r)}
    except FileNotFoundError:
        return set()


def effective(rows: list) -> dict:
    """{nct_id: {"dated": the newest dated row or None, "checked": the newest 'none'
    row or None}}. Newest by the document's date, then the day it was read."""
    out: dict = {}
    for r in rows:
        nct = (r.get("nct_id") or "").strip()
        if not _NCT.fullmatch(nct):
            continue
        slot = "checked" if (r.get("basis") or "") == "none" else "dated"
        if slot == "dated" and not r.get("guided_date"):
            continue
        cur = out.setdefault(nct, {"dated": None, "checked": None})[slot]
        # Newest document first; within one day's documents, the narrower period.
        narrow = -readout_dates.WIDTHS.index(r.get("width")) if r.get("width") in readout_dates.WIDTHS else -9
        rank = (r.get("source_date") or "", narrow, r.get("read_on") or "")
        if cur is None:
            out[nct][slot] = r
            continue
        cw = cur.get("width")
        cnarrow = -readout_dates.WIDTHS.index(cw) if cw in readout_dates.WIDTHS else -9
        if rank >= (cur.get("source_date") or "", cnarrow, cur.get("read_on") or ""):
            out[nct][slot] = r
    return out


def _note(r: dict) -> str:
    return (f"{r.get('period')}: \"{r.get('quote')}\" ({r.get('source_date')}; read "
            f"{r.get('read_on')}, readout_timing)")[:600]


def apply_register(conn, root: pathlib.Path | None = None, today: dt.date | None = None) -> dict:
    """Put the register into the book: the newest stated period on each study's pending
    readout, the day a reader found none, and the result window. A study the curated
    file guides keeps that date. Returns {"guided", "checked", "windows", "ncts"} where
    ncts is every study the register dates (curated_catalysts keeps them on release)."""
    today = today or dt.date.today()
    skip = _curated_ncts()
    got = {"guided": 0, "checked": 0, "windows": 0, "ncts": set()}
    for nct, slots in effective(register_rows(root)).items():
        if nct in skip:
            continue
        cats = conn.execute(
            """SELECT id, status, guided_date, guided_confidence, guided_source_url,
                      guided_note, guided_basis, timing_checked_on FROM catalysts
                WHERE catalyst_type = 'data readout' AND is_curated = 0 AND description = ?
                  AND COALESCE(status, 'pending') IN ('pending', 'unknown')""",
            (nct,)).fetchall()
        dated, checked = slots["dated"], slots["checked"]
        for cat in cats:
            if dated:
                got["ncts"].add(nct)
                want = {"guided_date": dated["guided_date"], "guided_confidence": dated["width"],
                        "guided_source_url": dated["source_url"], "guided_note": _note(dated),
                        "guided_basis": dated.get("basis") or "company"}
                moved = {k: v for k, v in want.items() if (cat[k] or None) != v}
                if (cat["status"] == "unknown" and dated["guided_date"] >= today.isoformat()):
                    moved["status"] = "pending"
                if moved:
                    sets = ", ".join(f"{k} = ?" for k in moved)
                    conn.execute(f"UPDATE catalysts SET {sets}, updated_at = datetime('now')"
                                 " WHERE id = ?", (*moved.values(), cat["id"]))
                    got["guided"] += 1
            if checked and not dated and (cat["timing_checked_on"] or "") < checked["read_on"]:
                conn.execute(
                    "UPDATE catalysts SET timing_checked_on = ?, timing_checked_note = ?"
                    " WHERE id = ?", (checked["read_on"], (checked.get("note") or "")[:600],
                                      cat["id"]))
                got["checked"] += 1
    got["windows"] = open_windows(conn, today)
    return got


def open_windows(conn, today: dt.date | None = None) -> int:
    """``result_due_by`` on each pending readout whose study has reached its primary
    completion: the registry says actual, or the study is among the completed. Taken off
    where the registry has since moved it back to an estimate. Returns rows changed."""
    changed = 0
    for r in conn.execute(
            """SELECT c.id, c.result_due_by,
                      CASE WHEN LOWER(COALESCE(t.primary_completion_type, '')) = 'actual'
                           THEN t.primary_completion_date
                           WHEN t.nct_id IS NULL THEN ct.primary_completion_date END AS done
                 FROM catalysts c
                 LEFT JOIN trials t ON t.nct_id = c.description
                 LEFT JOIN completed_trials ct ON ct.nct_id = c.description
                WHERE c.catalyst_type = 'data readout'
                  AND COALESCE(c.status, 'pending') = 'pending'
                  AND c.description LIKE 'NCT%'""").fetchall():
        want = readout_dates.result_due_by(r["done"]) if r["done"] else None
        if (r["result_due_by"] or None) != want:
            conn.execute("UPDATE catalysts SET result_due_by = ? WHERE id = ?", (want, r["id"]))
            changed += 1
    return changed


def window_companies(conn, today: dt.date | None = None) -> list:
    """Tickers with a result window open today, the soonest due first: the watch reads
    these first."""
    today = (today or dt.date.today()).isoformat()
    try:
        return [r[0] for r in conn.execute(
            """SELECT co.ticker, MIN(c.result_due_by) AS due FROM catalysts c
                 JOIN companies co ON co.id = c.company_id
                WHERE COALESCE(c.status, 'pending') = 'pending' AND c.result_due_by >= ?
                GROUP BY co.ticker ORDER BY due""", (today,))]
    except Exception:                                               # noqa: BLE001
        return []                                                   # before migration 132


# --- reading -------------------------------------------------------------------------

def _record(conn, read_key: str, ticker: str, doc: dict, item: dict, res: dict,
            second: dict | None, row: dict | None, read_at: str | None = None) -> None:
    import events
    study = res.get("study") or {}
    conn.execute(
        """INSERT OR REPLACE INTO readout_timing (read_key, ticker, catalyst_id, nct_id, doc_key,
               source_url, source_date, event, period, quote, guided_date, width, basis,
               second_period, status, reason, row_json, read_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (read_key, ticker, study.get("id") or item.get("catalyst_id"), study.get("nct_id"),
         doc["key"], doc["url"], doc.get("date"), item.get("event"), item.get("period"),
         item.get("quote"), res.get("guided_date"), res.get("width"), res.get("basis"),
         (second or {}).get("period"), res["status"], res.get("reason"),
         json.dumps(row) if row else None, read_at or events.now()))


def read_company(conn, company: dict, today: dt.date, complete, ask, fetch=None,
                 docs_limit: int | None = None, force: bool = False,
                 root: pathlib.Path | None = None, since: str | None = None,
                 docs: list | None = None) -> dict:
    """Read one company's documents not yet read. Returns {"rows": register rows that
    passed, "held": [...], "docs": n, "items": n, "studies": [nct...], "read": [docs]}.
    Writes the reads to the ledger tables, together, once every read is made; never the
    register (the caller decides)."""
    import events
    items = studies(conn, company["id"], today)
    got = {"rows": [], "held": [], "docs": 0, "items": 0,
           "studies": [s["nct_id"] for s in items], "read": [], "errors": []}
    if not items:
        return got
    by_id = {s["id"]: s for s in items}
    pending = {s["nct_id"] for s in items}
    others = [s for s in company_studies(conn, company["id"]) if s["nct_id"] not in pending]
    since = since or (today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    if docs is None:
        docs = documents(conn, company["id"], since, fetch=fetch)
    if not force:
        seen = {r[0] for r in conn.execute("SELECT doc_key FROM readout_timing_docs")}
        docs = [d for d in docs if d["key"] not in seen]
    if docs_limit is not None:
        docs = docs[:docs_limit]
    listing = "\n".join(
        f"id {s['id']}: {s['nct_id']}" + (f" {s['acronym']}" if s["acronym"] else "")
        + f" | {s['phase']} | drug: {', '.join(s['drugs']) or 'not named'}"
        + f" | {s['trial_title'] or s['title']}" for s in items)
    statements, read_docs = [], []     # the ledger rows, written after the last read
    for doc in docs:
        if doc.get("fetch"):
            try:
                doc["text"] = doc["fetch"](doc["url"]) or ""
            except Exception as exc:                                # noqa: BLE001
                got["errors"].append(f"{doc['url']}: {type(exc).__name__}: {exc}"[:200])
                continue
        n = 0
        failed = False
        for text in excerpts(doc.get("text") or "", items):
            try:
                reply = json.loads(complete(
                    SYSTEM, f"Company: {company['name']} ({company['ticker']})\n"
                    f"Document: {doc['kind']} dated {doc['date']} ({doc['url']})\n\n"
                    f"PENDING STUDIES:\n{listing}\n\nPASSAGES:\n{text}", 4000, schema=SCHEMA))
            except Exception as exc:                                # noqa: BLE001
                got["errors"].append(f"{doc['url']}: {type(exc).__name__}: {exc}"[:200])
                failed = True
                break
            doc_date = dt.date.fromisoformat(str(doc["date"])[:10]) if doc.get("date") else None
            for item in (reply or {}).get("items") or []:
                n += 1
                res = check(item, doc, by_id, items, today, root, others)
                second = None
                if res["status"] == "written":
                    try:
                        second = second_read(ask, text, res["study"], doc)
                    except Exception as exc:                        # noqa: BLE001
                        res.update(status="held",
                                   reason=f"the second read failed: {type(exc).__name__}")
                    else:
                        if not agrees(res, second, doc_date):
                            res.update(status="held", reason=(
                                "the second read disagreed: "
                                f"{second.get('period') or 'no timing stated'}"))
                row = None
                if res["status"] == "written":
                    row = {"ticker": company["ticker"], "nct_id": res["study"]["nct_id"],
                           "guided_date": res["guided_date"], "width": res["width"],
                           "basis": res["basis"], "event": item.get("event"),
                           "period": item.get("period"), "quote": item.get("quote"),
                           "source_url": doc["url"], "source_date": doc.get("date"),
                           "read_on": today.isoformat(),
                           "second_read": (second or {}).get("period"),
                           "note": (f"{doc['kind']}; catalyst {res['study']['id']}"
                                   + ("; period from the table heading above the row" if res.get("heading") else "")
                                   + ("; the drug has several studies: the reader's choice, confirmed by the second read"
                                      if res.get("by_choice") else "")
                                   + ("; the line sits in the study's block under its heading"
                                      if res.get("block") else ""))}
                    got["rows"].append(row)
                elif res["status"] == "held":
                    got["held"].append({"ticker": company["ticker"], "doc": doc["url"],
                                        "date": doc.get("date"), "item": item,
                                        "reason": res["reason"],
                                        "nct_id": (res.get("study") or {}).get("nct_id")})
                key = hashlib.sha256(f"{doc['key']}|{item.get('catalyst_id')}|"
                                     f"{item.get('quote')}".encode()).hexdigest()[:24]
                statements.append((key, company["ticker"], doc, item, res, second, row,
                                   events.now()))
        if failed:
            continue
        read_docs.append((doc["key"], company["ticker"], doc["url"], doc.get("date"),
                          doc["kind"], n, events.now()))
        got["docs"] += 1
        got["items"] += n
        got["read"].append({"url": doc["url"], "date": doc.get("date"), "kind": doc["kind"]})
    # Every fetch and model call above is made with the book free, and the company's rows
    # go in here, in one short transaction, each stamped when it was read. Written as they
    # were read, the first row took the book's write lock and held it through every later
    # read of the company: on 2026-12-25 ABBV's 27 documents held it for four and a half
    # minutes, the editor's save waited its 30 seconds and answered 500, and each model
    # call's own record (read_log) waited behind it and was dropped. The commit is where
    # it was, so a pass that dies part way through a company still marks none of it read.
    for args in statements:
        _record(conn, *args)
    conn.executemany("INSERT OR REPLACE INTO readout_timing_docs (doc_key, ticker, source_url,"
                     " source_date, kind, items, read_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     read_docs)
    conn.commit()
    return got


def checked_rows(company: dict, got: dict, items_dated: set, today: dt.date) -> list:
    """A 'none' row for each study read about in this pass and not dated: the gate then
    says no timing was given, and on which day it was checked against which documents."""
    if not got["read"]:
        return []
    newest = max((d["date"] or "") for d in got["read"])
    note = "; ".join(f"{d['kind']} {d['date']}" for d in got["read"][:8])
    return [{"ticker": company["ticker"], "nct_id": nct, "basis": "none",
             "source_url": got["read"][0]["url"], "source_date": newest,
             "read_on": today.isoformat(), "note": f"no timing stated in: {note}"[:600]}
            for nct in got["studies"] if nct not in items_dated]


def record_checked(conn, row: dict) -> None:
    """A 'none' row in the ledger as written, so it travels with the Mac's registers."""
    import events
    key = hashlib.sha256(f"none|{row['nct_id']}|{row['source_url']}|{row['read_on']}"
                         .encode()).hexdigest()[:24]
    conn.execute(
        """INSERT OR IGNORE INTO readout_timing (read_key, ticker, nct_id, source_url,
               source_date, event, status, reason, row_json, read_at)
           VALUES (?, ?, ?, ?, ?, 'none', 'written', 'no timing stated', ?, ?)""",
        (key, row["ticker"], row["nct_id"], row["source_url"], row["source_date"],
         json.dumps(row), events.now()))


def extract(db_path=None, today: dt.date | None = None, complete=None, ask=None,
            fetch=None, root: pathlib.Path | None = None, docs_limit: int = MAX_DOCS_PER_RUN,
            tickers: list | None = None) -> dict:
    """The refresh's and the watch's pass: each company's new documents, read, checked
    and second-read, the passed statements appended to the register and the register
    put into the book. On the scheduled runner it reads nothing: the Mac decides, and
    its rows travel (one_writer.py)."""
    import llm
    import one_writer
    import press_readouts
    today = today or dt.date.today()
    if one_writer.on_runner():
        conn = db.get_connection(db_path)
        try:
            got = apply_register(conn, root, today)
            conn.commit()
        finally:
            conn.close()
        return {"skipped": "the scheduled run reads no timing; it applies the register",
                "guided": got["guided"], "windows": got["windows"]}
    if llm.reader_gap() and complete is None:
        return {"skipped": llm.reader_gap()}
    complete = complete or llm.complete
    ask = ask or (lambda system, user, schema: llm.judge(system, user, schema,
                                                         llm.SIZER_CHECK_MODEL))
    fetch = fetch if fetch is not None else press_readouts._get
    out = {"docs": 0, "items": 0, "written": 0, "held": 0, "errors": []}
    conn = db.get_connection(db_path)
    try:
        companies = [dict(r) for r in conn.execute(
            "SELECT id, ticker, name FROM companies ORDER BY ticker")]
        for company in companies:
            if tickers and company["ticker"] not in tickers:
                continue
            left = docs_limit - out["docs"]
            if left <= 0:
                break
            got = read_company(conn, company, today, complete, ask, fetch=fetch,
                               docs_limit=left, root=root)
            out["docs"] += got["docs"]
            out["items"] += got["items"]
            out["held"] += len(got["held"])
            out["errors"] += got["errors"]
            for row in got["rows"]:
                if append(row, root):
                    out["written"] += 1
            dated = {r["nct_id"] for r in got["rows"]}
            if any(d["kind"].endswith(("mdna", "exhibit")) for d in got["read"]):
                # A results release or a quarterly report read in full: a study it does
                # not date is recorded as checked, so the gate can say so.
                for row in checked_rows(company, got, dated, today):
                    if append(row, root):
                        record_checked(conn, row)
            # Before the next company is read: left open, these rows held the book's write
            # lock through that company's fetches and model calls.
            conn.commit()
        applied = apply_register(conn, root, today)
        conn.commit()
        out["guided"] = applied["guided"]
        out["windows"] = applied["windows"]
    finally:
        conn.close()
    return out


def coverage(conn, today: dt.date | None = None) -> dict:
    """Phase 2's measure: every Phase 3 readout due inside 12 months on a valued drug (one
    with odds, a mode or a price on file), by what dates it. {"whole", "agency",
    "company", "checked", "neither": [rows], "rows": [...]}. Done when neither is empty."""
    today = today or dt.date.today()
    until = (today + dt.timedelta(days=365)).isoformat()
    rows = [dict(r) for r in conn.execute(
        """SELECT co.ticker, c.id, c.description AS nct_id, c.title, c.catalyst_type,
                  c.expected_date, c.expected_date AS registry_date, c.date_confidence,
                  c.is_curated, c.source_url, c.guided_date, c.guided_confidence,
                  c.guided_source_url, c.guided_note, c.guided_basis,
                  c.timing_checked_on, c.result_due_by,
                  COALESCE(t.phase, ct.phase) AS phase
             FROM catalysts c JOIN companies co ON co.id = c.company_id
             LEFT JOIN trials t ON t.nct_id = c.description
             LEFT JOIN completed_trials ct ON ct.nct_id = c.description
            WHERE c.catalyst_type = 'data readout' AND COALESCE(c.status, 'pending') = 'pending'
              AND COALESCE(c.guided_date, c.expected_date) BETWEEN ? AND ?
              AND EXISTS (SELECT 1 FROM assumptions a
                           WHERE a.asset_id = COALESCE(t.asset_id, ct.asset_id, c.asset_id)
                             AND a.key IN ('pos', 'therapy_mode', 'list_price_per_patient',
                                           'net_price_per_patient'))""",
        (today.isoformat(), until))]
    rows = [r for r in rows if "3" in str(r["phase"] or "")]
    out = {"whole": len(rows), "agency": 0, "company": 0, "checked": 0, "neither": []}
    for r in rows:
        b = readout_dates.basis(r)
        if b["basis"] in ("agency", "company"):
            out[b["basis"]] += 1
        elif r.get("timing_checked_on"):
            out["checked"] += 1
        else:
            out["neither"].append({"ticker": r["ticker"], "name": r["title"],
                                   "why": f"{r['nct_id']}: registry estimate, not yet checked"})
    return out


def held(conn, since: str | None = None) -> list:
    """The statements held for a person, newest first."""
    q = "SELECT * FROM readout_timing WHERE status = 'held'"
    args: tuple = ()
    if since:
        q += " AND read_at >= ?"
        args = (since,)
    return [dict(r) for r in conn.execute(q + " ORDER BY source_date DESC", args)]


# --- across the morning swap ------------------------------------------------------------

DOC_FIELDS = ("doc_key", "ticker", "source_url", "source_date", "kind", "items", "read_at")
STATEMENT_FIELDS = ("read_key", "ticker", "catalyst_id", "nct_id", "doc_key", "source_url",
                    "source_date", "event", "period", "quote", "guided_date", "width", "basis",
                    "second_period", "status", "reason", "row_json", "read_at")


def carry(src, dst, root: pathlib.Path | None = None, today: dt.date | None = None) -> dict:
    """What the Mac read, onto the book that replaces its own at the morning swap
    (local_edits.carry): the documents read and every statement read from them, by key,
    and then the register put on the new book, as a reading pass ends.

    The published book is built by the scheduled run, which reads no timing, so it arrived
    with both tables empty. The first reading pass after each swap then read again what
    the Mac had read in the book before: on 2026-12-25, ABBV's 27 documents and ALLO's 13
    at 08:25, and the same 40 at 10:26 after the 10:10 swap, about 20 model calls each
    time; with 40 documents a pass in ticker order, every company after them waited for
    later passes. The statements are also what the hourly travel sends up
    (one_writer.registers), so a swap that emptied them sent none: the push at 08:17 on
    2026-12-26 carried no timing row. And the register reached the book only at the end
    of a reading pass, which runs only when something new arrives: none ran after the swap
    of 2026-12-26, and four dates the companies had stated were off the book.

    A row the new book holds already stays as it is. Soft: a book without the tables adds
    nothing, and a register that cannot be applied says why without undoing the rest.
    Returns the rows added ("docs", "statements") and what the register changed
    ("guided", "checked", "windows")."""
    got = {"docs": 0, "statements": 0, "guided": 0, "checked": 0, "windows": 0}
    for table, fields, name in (("readout_timing_docs", DOC_FIELDS, "docs"),
                                ("readout_timing", STATEMENT_FIELDS, "statements")):
        cols = ", ".join(fields)
        try:
            rows = [tuple(r) for r in src.execute(f"SELECT {cols} FROM {table}")]
            got[name] = dst.executemany(
                f"INSERT OR IGNORE INTO {table} ({cols}) VALUES ({', '.join('?' * len(fields))})",
                rows).rowcount if rows else 0
        except sqlite3.Error as exc:                       # a book before migration 132
            got[f"{name}_error"] = f"{type(exc).__name__}: {exc}"[:200]
    try:
        applied = apply_register(dst, root, today)
    except Exception as exc:                                        # noqa: BLE001
        got["register_error"] = f"{type(exc).__name__}: {exc}"[:200]
    else:
        got.update({k: applied[k] for k in ("guided", "checked", "windows")})
    return got


# --- the command line: the whole pass, dry run first ------------------------------------

def read_page(url: str) -> str:
    """A company page as text: a PDF through the reader service, which extracts its
    text, anything else as a release is read."""
    import press_readouts
    from fetchers import press_page
    if url.lower().split("?")[0].endswith(".pdf"):
        return press_page._read(url)
    text = press_readouts._get(url)
    # An investor host serves a deck at an address with no extension: its bytes say so.
    if text.lstrip().startswith("%PDF"):
        return press_page._read(url)
    return text


def _cli(argv: list) -> None:
    import env  # noqa: F401  the model key, from .env
    import llm
    import press_readouts
    cmd, path = argv[0], pathlib.Path(argv[1])
    tickers = (argv[2:] or None) if cmd != "pages" else None
    today = dt.date.today()
    if cmd == "dryrun":
        # Reads every document of the lookback whatever the ledger says, on a scratch copy,
        # so the live book's ledger is not touched; writes nothing to the register.
        import sqlite3
        import tempfile
        scratch = pathlib.Path(tempfile.mkdtemp()) / "book.db"
        src = sqlite3.connect(str(db.version()[0]))
        dst = sqlite3.connect(str(scratch))
        src.backup(dst)
        dst.close()
        src.close()
        conn = db.get_connection(scratch)
        report = {"read_on": today.isoformat(), "companies": {}}
        try:
            for company in [dict(r) for r in conn.execute(
                    "SELECT id, ticker, name FROM companies ORDER BY ticker")]:
                if tickers and company["ticker"] not in tickers:
                    continue
                got = read_company(conn, company, today, llm.complete,
                                   lambda s, u, sc: llm.judge(s, u, sc, llm.SIZER_CHECK_MODEL),
                                   fetch=press_readouts._get, force=True)
                dated = {r["nct_id"] for r in got["rows"]}
                report["companies"][company["ticker"]] = {
                    "rows": got["rows"], "held": got["held"], "docs": got["docs"],
                    "items": got["items"], "errors": got["errors"],
                    "checked": checked_rows(company, got, dated, today)}
                print(company["ticker"], got["docs"], "docs", len(got["rows"]), "passed",
                      len(got["held"]), "held", flush=True)
                path.write_text(json.dumps(report, indent=1, default=str))
        finally:
            conn.close()
    elif cmd == "pages":
        # Pages a person or a search found (a pipeline appendix, an R&D day deck), read
        # as the reader reads a release: [{"ticker", "url", "date", "kind"}] in argv[2].
        import sqlite3
        import tempfile
        pages = json.loads(pathlib.Path(argv[2]).read_text())
        scratch = pathlib.Path(tempfile.mkdtemp()) / "book.db"
        src = sqlite3.connect(str(db.version()[0]))
        dst = sqlite3.connect(str(scratch))
        src.backup(dst)
        dst.close()
        src.close()
        conn = db.get_connection(scratch)
        report = {"read_on": today.isoformat(), "companies": {}}
        try:
            for ticker in sorted({p["ticker"] for p in pages}):
                company = conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                                       (ticker,)).fetchone()
                if company is None:
                    continue
                company = dict(company)
                docs = [{"key": _doc_key(p["url"]), "url": p["url"], "date": p["date"],
                         "kind": p.get("kind") or "company page", "fetch": read_page}
                        for p in pages if p["ticker"] == ticker]
                got = read_company(conn, company, today, llm.complete,
                                   lambda s, u, sc: llm.judge(s, u, sc, llm.SIZER_CHECK_MODEL),
                                   force=True, docs=docs)
                report["companies"][ticker] = {"rows": got["rows"], "held": got["held"],
                                               "docs": got["docs"], "items": got["items"],
                                               "errors": got["errors"], "checked": []}
                print(ticker, got["docs"], "docs", len(got["rows"]), "passed",
                      len(got["held"]), "held", flush=True)
                path.write_text(json.dumps(report, indent=1, default=str))
        finally:
            conn.close()
    elif cmd == "apply":
        report = json.loads(path.read_text())
        added = 0
        for name, c in report["companies"].items():
            if tickers and name not in tickers:
                continue
            for row in c["rows"] + c.get("checked", []):
                added += append(row)
        print(json.dumps({"appended": added}))


if __name__ == "__main__":
    import sys
    _cli(sys.argv[1:])
