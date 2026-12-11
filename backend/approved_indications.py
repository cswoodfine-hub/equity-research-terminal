"""Which of a product's indications its label already covers.

Separate from both callers because both need it and neither can import the other:
``assumptions.load`` tags the indications it hands the engine, and ``forecast_view``
refuses a gate on an indication already approved. The rule has to be the same in both
places or a readout could be priced as an expansion by one and dismissed by the other.

The book cannot answer this from the phase. A phase comes from the trials, trials carry
on after an approval, and an approved indication therefore sits at Phase 3 for as long
as anyone is still studying it. Omvoh's Crohn's disease readout stood as a pending
expansion while the label had read "moderately to severely active Crohn's disease in
adults" since January 2025.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import sqlite3
import re

import indication_mapping

# Indication approvals read from the regulator's own letters, one row an approval: the
# reader of the company's releases (regulatory_events) only began on 2026-11-18 and its
# rows live in one book, so an approval it never saw, or one the daily swap dropped, read
# as on the label since before the base year (approved_since).
REGISTER = pathlib.Path(__file__).resolve().parent.parent / "data" / "indication_approvals.csv"


def _register(conn, asset_id: int, path: pathlib.Path | None = None) -> list:
    """The register's approvals of one asset, as (indication, day) pairs."""
    path = path or REGISTER
    if not path.exists():
        return []
    row = conn.execute("SELECT a.brand_name, a.generic_name, co.ticker FROM assets a"
                       "  JOIN companies co ON co.id = a.owner_company_id WHERE a.id = ?",
                       (asset_id,)).fetchone()
    if row is None:
        return []
    names = {(n or "").strip().lower() for n in (row["brand_name"], row["generic_name"]) if n}
    with path.open(encoding="utf-8") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    return [(r["indication"], r["approval_date"]) for r in csv.DictReader(lines)
            if (r.get("ticker") or "").strip() == row["ticker"]
            and (r.get("brand") or "").strip().lower() in names and r.get("approval_date")]

_LABEL_DAY = "%b %d, %Y"       # the labels table writes "Oct 22, 2026"

# A label says what the product is approved for and also what it is not, and the denial
# carries the disease's own words. Saphnelo's reads "has not been evaluated in patients
# with severe active lupus nephritis", and a test over the whole text found "lupus" and
# "nephritis" in that sentence and called lupus nephritis approved, which dismissed a
# live Phase 3 expansion as deciding nothing. Sentences that deny coverage are dropped
# before the words are read. The cues are specific rather than a bare "not", because a
# real indication sentence says things like "who have not received prior therapy".
_DENIES = re.compile(
    r"limitations? of use"
    r"|ha(?:s|ve) not been (?:evaluated|established|studied)"
    r"|(?:is|are|was|were) not (?:recommended|indicated|approved)"
    r"|should not be used",
    re.I)

# A label states a setting as well as a disease, and the setting is where an expansion
# lives: Etcamah is approved in "locally advanced or metastatic breast cancer" and reads
# out in early breast cancer after adjuvant endocrine therapy. The disease is the same in
# both, so a test on the disease name alone dismissed the expansion as already approved.
# Each entry is a setting and the words a label or a study uses for it, matched against
# text whose punctuation has been flattened to spaces.
# "early" alone is three different ideas. Early breast cancer is a stage and a real
# expansion; "early symptomatic Alzheimer's disease" is the population Kisunla's label
# already starts at, and "early in hospital initiation of inclisiran" is a timing. So it
# counts only beside a word for the disease it stages. "adjuvant" is two ideas as well:
# adjuvant therapy, and the Matrix-M adjuvant in a vaccine, which is why a text naming a
# vaccine does not carry the setting at all.
_VACCINE = re.compile(r"\bvaccin", re.I)

SETTINGS = {
    "adjuvant": r"\badjuvant\b",
    "neoadjuvant": r"\bneoadjuvant\b|\bperioperative\b",
    "early stage": (r"\bearly[- ]stage\b"
                    r"|\bearly\b(?=[^.]{0,30}\b(?:cancer|carcinoma|neoplasm|tumou?r)\b)"
                    r"|\bresect"
                    r"|\bstage\s+(?:i{1,3}[ab]?\d?|[123])\b"
                    r"|\bnon[ -]metastatic\b|\blocali[sz]ed\b"),
    # Before symptoms begin, which no label reaches: Kisunla starts at mild cognitive
    # impairment, and TRAILBLAZER-ALZ 3 enrols people who have none.
    "preclinical": r"\bpreclinical\b|\bpre[- ]symptomatic\b|\basymptomatic\b",
    "first line": (r"\bfirst[ -]line\b|\b1l\b|\bpreviously untreated\b"
                   r"|\btreatment[ -]na[iï]ve\b"),
    "maintenance": r"\bmaintenance\b",
    "children": r"\bp(?:a)?ediatric\b|\bchildren\b|\badolescent",
}


# A label also says who the pivotal study enrolled, and that sentence names diseases the
# product is not approved in. Tyvaso's PH-ILD indication is followed by "The study
# establishing effectiveness predominately included patients with etiologies of
# idiopathic interstitial pneumonia (IIP) (45%) inclusive of idiopathic pulmonary
# fibrosis (IPF), combined pulmonary fibrosis and emphysema (CPFE)", and a test over the
# whole text called idiopathic pulmonary fibrosis approved, so the TETON layer, a filed
# application with a 2027-04-26 goal date, could never be priced. The studied population
# is not the indication, so its sentences are dropped with the denials.
_STUDIED = re.compile(
    r"stud(?:y|ies) establishing effectiveness"
    r"|(?:study|trial) population (?:included|consisted)"
    r"|(?:studies|trials?) (?:predominately|predominantly) (?:included|enrolled)",
    re.I)


def covered_text(label: str) -> str:
    """The label's indications with the sentences that deny coverage, or that describe
    the population studied rather than the one approved, removed."""
    if not label:
        return ""
    return " ".join(part for part in re.split(r"(?<=[.;])\s+", label)
                    if not _DENIES.search(part) and not _STUDIED.search(part))


def settings_in(text: str) -> set:
    """The settings a piece of text names, by the vocabulary above."""
    flat = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    found = {name for name, pattern in SETTINGS.items() if re.search(pattern, flat)}
    if _VACCINE.search(flat):
        found.discard("adjuvant")
    return found


def setting_gap(conn, asset_id: int, nct) -> str | None:
    """The setting a study sits in that its product's label does not state, or None.

    Asked of a study whose disease the label already covers, so the only question left
    is whether the label covers the setting too. A study that names no setting at all is
    read as covered, which keeps a post-marketing comparison in an approved use where it
    belongs: Airsupra against its own component, Breztri in COPD.
    """
    if not nct or not str(nct).startswith("NCT"):
        return None
    trial = conn.execute("SELECT title, conditions FROM trials WHERE nct_id = ?",
                         (str(nct),)).fetchone()
    if trial is None:
        return None
    study = settings_in(f"{trial['title'] or ''} {trial['conditions'] or ''}")
    if not study:
        return None
    label = settings_in(covered_text(current_label(conn, asset_id) or ""))
    missing = sorted(study - label)
    return missing[0] if missing else None


def current_label(conn, asset_id: int):
    """The newest label's indications text, or None.

    The date is parsed rather than sorted in SQL. ``effective_time`` is text in the
    file's own format, so an ORDER BY on it sorts alphabetically: August beats October
    and December beats January, which picks a label at random among a product's
    revisions. A stale label is the one case that matters, because an indication
    approved since would read as unapproved.
    """
    best, best_day = None, None
    for row in conn.execute(
            "SELECT effective_time, indications_text FROM labels"
            "  WHERE asset_id = ? AND indications_text IS NOT NULL", (asset_id,)):
        try:
            day = dt.datetime.strptime((row["effective_time"] or "").strip(),
                                       _LABEL_DAY).date()
        except (ValueError, TypeError):
            day = None
        if best is None or (day and (best_day is None or day > best_day)):
            best, best_day = row["indications_text"], day
    return best


def for_asset(conn, asset_id: int) -> set:
    """The asset_indication ids this product is already approved in.

    Two tests, both conservative, and both failing towards treating an indication as
    unapproved rather than silently removing a gate or a layer.

    Phase 4 is a post-marketing study, which is what the phase means. And an indication
    whose name sits inside what the label says it covers is approved, compared on
    ``indication_mapping.tokens``, the vocabulary the book already matches studies to
    diseases with. That comparison separates the paediatric readouts from the adult ones
    with no extra rule: "Crohn Disease" is found inside "moderately to severely active
    Crohn's disease in adults", and "Pediatric Crohn's disease", which carries a token
    the adults-only label does not, is not.
    """
    pairs = conn.execute(
        "SELECT ai.id, ai.phase, i.name FROM asset_indications ai"
        "  JOIN indications i ON i.id = ai.indication_id"
        " WHERE ai.asset_id = ?", (asset_id,)).fetchall()
    if not pairs:
        return set()
    said = set(indication_mapping.tokens(
        covered_text(current_label(conn, asset_id) or "")))
    # A carcinoma is a neoplasm. The vocabulary reads "cancer" and "tumour" as the MeSH
    # word and not "carcinoma" or "adenocarcinoma", so RASONQUE's "metastatic pancreatic
    # adenocarcinoma" did not cover Pancreatic Neoplasms, its own approved business read
    # as a layer, and with every indication a layer the risking stood aside and its lung
    # and first-line layers went into the value at full odds. Measured 2026-12-04, it is
    # the only pair in the book this changes.
    if said & {"carcinoma", "adenocarcinoma"}:
        said.add("neoplasm")
    out = set()
    covered = covered_text(current_label(conn, asset_id) or "")
    ages = paediatric_ages()
    who = conn.execute("SELECT co.ticker, a.brand_name, a.generic_name FROM assets a"
                       "  JOIN companies co ON co.id = a.owner_company_id WHERE a.id = ?",
                       (asset_id,)).fetchone()
    names = [(who[1] or "").strip().lower(), (who[2] or "").strip().lower()] if who else []
    ticker = (who[0] or "").strip().lower() if who else ""
    for pair in pairs:
        if (pair["phase"] or "") == "Phase 4":
            out.add(pair["id"])
            continue
        mine = set(indication_mapping.tokens(pair["name"] or ""))
        if not (mine and said and mine <= said):
            continue
        if mine & _PAEDIATRIC_PAIR:
            # A paediatric pairing is approved only where one sentence names its disease
            # with an age at or below the youngest the study enrols. Read as words over the
            # whole label, "pediatric" anywhere (a juvenile arthritis claim) and the disease
            # anywhere (the adult claim) called Rinvoq's paediatric ulcerative colitis, and
            # Leqvio's under-12 FH studies on a label from 12, decided (2026-12-11).
            term = (pair["name"] or "").strip().lower()
            youngest = next((ages[(ticker, n, term)] for n in names if (ticker, n, term) in ages), 17)
            if not _label_reaches(covered, mine - _PAEDIATRIC_PAIR, youngest):
                continue
        out.add(pair["id"])
    return out


# The register's word for a paediatric pairing. "Juvenile" is not one: juvenile arthritis
# is a disease's own name, and Kevzara's label approves it by weight, not age.
_PAEDIATRIC_PAIR = {"pediatric", "paediatric"}
_CHILD_WORDS = {"pediatric", "paediatric", "children", "child", "adolescents", "infants"}
_AGE = re.compile(r"(\d{1,2})\s*(?:years?|yrs?)(?:\s+of\s+age)?\s*(?:and|or)\s+(?:older|above)"
                  r"|aged\s+(\d{1,2})\s*(?:years?)?\s*(?:and|or)\s+(?:older|above)"
                  r"|(\d{1,2})\s*(?:years?|yrs?)\s+(?:of\s+age\s+)?to\s+(?:less\s+than\s+)?\d", re.I)
PAEDIATRIC = pathlib.Path(__file__).resolve().parent.parent / "data" / "paediatric_indications.csv"
_ENROLS = re.compile(r"enrols\s+(?:ages?\s+)?(\d{1,2})\s*(?:years?\s*)?(?:to|-)", re.I)


def paediatric_ages(path=None) -> dict:
    """{(ticker, asset, term), all lower case: the youngest age its study enrols}, from the
    register's basis. Keyed on the product as well as the term, because two products can
    share one: Zodasiran's paediatric HoFH study enrols from 12 and Leqvio's from 2, and on
    the term alone whichever row came last decided both."""
    source = pathlib.Path(path) if path else PAEDIATRIC
    if not source.exists():
        return {}
    out = {}
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.startswith("#")):
            found = _ENROLS.search(row.get("basis") or "")
            if found and (row.get("term") or "").strip():
                key = tuple((row.get(k) or "").strip().lower() for k in ("ticker", "asset", "term"))
                out[key] = int(found.group(1))
    return out


def _label_reaches(text: str, disease: set, youngest: int) -> bool:
    """Whether a sentence of the label names the disease with an age at or below youngest."""
    # A label lists its indications as bullets with no full stop between them, so a bullet
    # is a sentence too: Vraylar's schizophrenia bullet carried "13 years of age and
    # older" into the bipolar bullets beside it.
    # The highlights run the claims together with section markers, "... 13 years of age and
    # older (1) Acute treatment of manic ...", so a marker ends one too.
    # And a new "is/are indicated" starts a claim of its own: Xeljanz's adult UC bullet runs
    # into "XELJANZ ... are indicated for the treatment of pediatric patients 2 years ...".
    for sentence in re.split(r"(?<=[.;])\s+|\s*[\u2022\u25aa\u25cf\u00b7]\s*|\s*\(\d+(?:\.\d+)*\)\s*"
                             r"|\s+(?=(?:is|are)\s+indicated\b)", text or ""):
        words = set(indication_mapping.tokens(sentence))
        if disease and disease <= words:
            found = [next(int(g) for g in m.groups() if g) for m in _AGE.finditer(sentence)]
            if any(age <= youngest for age in found):
                return True
            # Children named with no age at all ("pediatric and adult patients", Dojolvi)
            # are every child.
            if not found and (words | {w.lower() for w in sentence.split()}) & _CHILD_WORDS:
                return True
    return False


def indication_ids(conn, asset_id: int) -> set:
    """The same answer keyed on the indication rather than on the pair, which is what
    the engine's per-indication entries carry."""
    approved = for_asset(conn, asset_id)
    if not approved:
        return set()
    marks = ",".join("?" * len(approved))
    return {r[0] for r in conn.execute(
        f"SELECT indication_id FROM asset_indications WHERE id IN ({marks})",
        tuple(sorted(approved)))}


def approved_since(conn, asset_id: int, after: str) -> dict:
    """{indication_id: day} for each indication the book recorded approved after ``after``
    (regulatory_events, the reader of the company's own releases), matched the way the
    label is: every word of the indication's name inside the approval's own words.

    A marketed product is grown from the revenue it reported in its last full year, so an
    indication approved after that year's end has none of its sales in the base. Treated
    as approved from the label alone, its layer came out the day the label caught up and
    the product lost the indication's value on its approval: Cosentyx in polymyalgia
    rheumatica, approved 2026-11-17, went from 12,914m to 12,659m. Until a full year that
    contains the approval is the base, such an indication stays a layer, at its own odds.
    """
    try:
        events = [(r["indication"], r["event_date"]) for r in conn.execute(
            """SELECT indication, event_date FROM regulatory_events
                WHERE asset_id = ? AND kind IN ('approval', 'label_expansion')
                  AND event_date > ? AND indication IS NOT NULL""",
            (asset_id, after))]
    except sqlite3.Error:                       # a book before migration 128
        events = []
    # The register names the book's own indication, so it matches that one exactly. By
    # words, a row for triple-negative breast cancer also dated the plain Breast
    # Neoplasms layer (Datroway's TROPION-Breast03) as approved (2026-12-10).
    registered = [(ind, day) for ind, day in _register(conn, asset_id)
                  if str(day)[:10] > after]
    if not events and not registered:
        return {}
    out: dict = {}
    for pair in conn.execute(
            "SELECT ai.indication_id, i.name FROM asset_indications ai"
            "  JOIN indications i ON i.id = ai.indication_id WHERE ai.asset_id = ?",
            (asset_id,)):
        for indication, event_date in registered:
            if (indication or "").strip().lower() == (pair["name"] or "").strip().lower():
                day = str(event_date)[:10]
                out[pair["indication_id"]] = min(out.get(pair["indication_id"], day), day)
        mine = set(indication_mapping.tokens(pair["name"] or ""))
        if not mine:
            continue
        for indication, event_date in events:
            said = set(indication_mapping.tokens(indication or ""))
            if said & {"carcinoma", "adenocarcinoma"}:
                said.add("neoplasm")
            if mine <= said:
                day = str(event_date)[:10]
                out[pair["indication_id"]] = min(out.get(pair["indication_id"], day), day)
    return out
