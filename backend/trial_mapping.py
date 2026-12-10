"""Map trials to the asset they study, by intervention name.

The unit of analysis is the asset, so a trial that is not bound to one cannot appear in a
product's profile or count toward its pipeline. ClinicalTrials.gov names the study drug
in free text and the registry, the Orange Book and the SEC each spell it differently, so
the match is on a normalised name against every name an asset is known by: brand, generic
and internal code.

Three rules keep it honest.

The match is scoped to the trial's sponsor. A generic name is not unique across the
universe, and without the sponsor constraint a Novartis study of a shared molecule would
bind to a Pfizer asset. Only the sponsor's own assets are candidates.

Longer names win. "Insulin" is a substring of most of a diabetes portfolio, so a short
name that merely appears inside an intervention string is a weak signal; the longest
asset name that matches is the specific one and takes the trial.

A curated override always wins. ``trial_asset_map`` is the analyst's answer for the
studies the string match cannot reach, and this never overwrites it.

A trial that matches nothing is left unmapped rather than guessed at, and the counts
returned say how many, so the gap stays visible rather than reading as full coverage.
"""

from __future__ import annotations

import csv
import json
import pathlib
import re

import assets_util
import db

# A name shorter than this is too generic to match as a substring of a longer
# intervention string ("HIV", "ASA"). It still matches when the whole name is equal.
MIN_SUBSTRING_LEN = 5

# The Orange Book names a drug by its salt or hydrate ("Orforglipron Calcium"), the
# registry by the base molecule ("Orforglipron"). Stripping a trailing salt gives the
# asset a second name to be known by, which is what binds those two spellings. Only a
# trailing token is stripped, so a molecule whose own name ends in one of these words is
# untouched, and the full name is always kept as well.
SALT_SUFFIXES = {
    "calcium", "sodium", "potassium", "magnesium", "hydrochloride", "hcl",
    "sulfate", "sulphate", "tartrate", "bitartrate", "maleate", "mesylate",
    "besylate", "acetate", "phosphate", "citrate", "fumarate", "succinate",
    "erbumine", "dihydrate", "monohydrate", "hydrate", "bromide", "chloride",
    "nitrate", "oxalate", "lactate", "gluconate", "carbonate", "malate",
}


# Interventions that name no compound: the control arm, the background regimen, the
# delivery vehicle. These are study design, not a drug programme. Placebo is matched
# anywhere in the name, not only at the front: "Oral Lenacapavir Placebo" is the control
# arm of a study, not a second compound alongside the drug it is matched against.
NOT_A_COMPOUND = re.compile(
    r"\bplacebo\b|\bsham\b|\bvehicle\b"
    r"|^(saline|comparator|control|standard of care|soc"
    r"|rescue medication|rescue medications|best supportive care"
    r"|normal saline|dextrose|water|diluent|no intervention|observation)\b"
    # A numbered dose regimen is the study's own labelling of its arms, not a compound:
    # "Tozorakimab Dose Regimen 1" and "Tozorakimab Dose Regimen 2" are one programme.
    r"|\bdose (regimen|level|cohort|escalation)\b"
    # A drug class names a choice of drugs, not one. Ultragenyx's Cosmic study gave
    # setrusumab against "Bisphosphonate", the investigator's pick of the class, and the
    # UX111 follow-up study lists only "Adjuvant Immunomodulatory (IM) Therapy", the
    # steroid and immunosuppressant cover given with a gene therapy: each became a
    # programme of its own. Anchored at both ends, so a molecule named with its class
    # still reads as the molecule.
    r"|^(?:(?:adjuvant|prophylactic|optimi[sz]ed|background|concomitant|oral)\s+)*"
    r"(?:bisphosphonates?|corticosteroids?|glucocorticoids?|immunomodulatory"
    r"|immunosuppressi(?:ve|on)|immunosuppressants?)"
    r"(?:\s+im)?(?:\s+(?:therapy|therapies|treatment|regimen|agents?))?$"
    )

# Words that make a name a regimen rather than a molecule. Tested against the canonical
# key, not the raw name, because normalising drops the "+" that joins them: "Durvalumab +
# Chemotherapy" arrives here as "durvalumab chemotherapy". The molecule in such a name
# already has a row of its own, and taking the whole string made a second programme out
# of the protocol's shorthand for what it was given alongside.
REGIMEN_WORDS = re.compile(
    r"\b(chemotherapy|chemo|chemoradiation|radiotherapy|soc|rchop|chop|"
    r"carboplatin|cisplatin|paclitaxel|docetaxel|pemetrexed|rituximab|"
    r"lenalidomide|dexamethasone|bortezomib|fulvestrant)\b")

# Route, formulation and strength words. The registry names the same molecule a dozen
# ways, once per arm: "Oral Lenacapavir", "Lenacapavir Injection", "Subcutaneous (SC)
# Lenacapavir (LEN)". Left alone, each spelling became its own programme, so one Gilead
# compound read as ten. Stripping these collapses the arms back to the molecule.
FORM_WORDS = {
    "oral", "orally", "injection", "injectable", "injections", "tablet", "tablets",
    "capsule", "capsules", "infusion", "iv", "intravenous", "intravenously",
    # Delivery devices, which name how a dose is given rather than what is in it.
    "mdi", "dpi", "hfo", "aerosphere", "autoinjector", "pen", "vial", "syringe",
    "prefilled", "implant", "odt", "nebulized", "nebulised",
    "subcutaneous", "subcutaneously", "sc", "im", "intramuscular", "solution",
    "suspension", "cream", "gel", "patch", "inhaled", "inhalation", "topical",
    "ophthalmic", "spray", "powder", "sachet", "syrup", "drops", "prefilled",
    "syringe", "autoinjector", "pen", "fdc", "sublingual", "buccal", "nasal",
    "extended", "release", "immediate", "delayed", "modified", "coated",
    "dose", "doses", "low", "high", "medium", "adult", "adults", "paediatric",
    "pediatric", "strength", "arm", "group", "cohort", "regimen", "therapy",
    "treatment", "combination", "monotherapy", "single", "multiple", "ascending",
    # The words a protocol adds to say how a compound is being given rather than what
    # it is: "Asciminib single agent" and "Asciminib Adult formulation" are Scemblix,
    # and each was standing in the pipeline as a programme of its own.
    "agent", "agents", "formulation", "formulations", "substance", "alone",
    "escalation", "expansion", "titration", "maintenance", "induction", "comparator",
    "reference", "control", "standard", "care", "matching", "matched",
    "drug", "drugs",
}
UNIT_WORDS = {"mg", "mcg", "ug", "g", "ml", "l", "iu", "u", "kg", "mg/kg", "percent"}

# A name that reads as a study's arm rather than a compound: a dose with its unit, a
# route, a tracer label, or the words a protocol labels its arms with. The derivation
# keeps the shortest spelling a study used, and where every spelling is an arm label the
# programme itself takes the label's name: "120 mg LY2784544", "Amezosvatein Antigen Low
# Dose Arm B", "[14C]-LY4515100 IV" and "LY3016859 ISA" all stood in Lilly's pipeline as
# programmes. A therapeutic radionuclide is the drug and is not a tracer: [Lu-177]-PNT2002
# and [Ac-225]-PSMA-62 read as compounds.
_ARM_DOSE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|\u00b5g|\u03bcg|g|ml|iu|%)(?:\s*/\s*(?:kg|m2|ml|day))?\b",
    re.I)
_ARM_ROUTE = re.compile(
    r"(?<![\w-])(?:iv|sc|im|po|per os|intravenous(?:ly)?|subcutaneous(?:ly)?|"
    r"intramuscular(?:ly)?|intravitreal|intrathecal|oral solution|oral suspension|"
    r"infusion)(?![\w-])", re.I)
_ARM_TRACER = re.compile(r"\[?\s*(?:14c|\u00b9\u2074c|c-14|carbon-14|3h|tritium)\s*\]?", re.I)
_ARM_WORDS = re.compile(
    r"\b(?:arm [a-z0-9]|cohort [a-z0-9]|cohorts? \d|part [a-z0-9]\b|isa|dose [a-z0-9]\b|"
    r"low dose|high dose|medium dose|mid dose|single dose|multiple dose|approved dose|"
    r"dosing|titration|escalation|test product|stage \d|phase \d dose|sad|mad|via)\b",
    re.I)


def reads_as_arm(name: str) -> list[str]:
    """Why a name reads as a study's arm rather than a compound: any of "dose", "route",
    "tracer" and "arm", or an empty list where it reads as a compound."""
    text = name or ""
    why = []
    if _ARM_DOSE.search(text):
        why.append("dose")
    if _ARM_ROUTE.search(text):
        why.append("route")
    if _ARM_TRACER.search(text):
        why.append("tracer")
    if _ARM_WORDS.search(text):
        why.append("arm")
    return why


def arm_named_assets(conn, ticker: str | None = None) -> list[dict]:
    """{ticker, asset_id, name, reads_as} for every unmarketed asset whose name reads as
    an arm: the queue data/programme_names.csv is fed from."""
    query = """SELECT a.id, c.ticker,
                      COALESCE(a.generic_name, a.brand_name, a.internal_code) AS name
                 FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE COALESCE(a.is_marketed, 0) = 0
                  AND NOT EXISTS (SELECT 1 FROM approvals x WHERE x.asset_id = a.id)"""
    params: list = []
    if ticker:
        query += " AND c.ticker = ?"
        params.append(ticker.upper())
    out = []
    for row in conn.execute(query + " ORDER BY c.ticker, a.id", params):
        why = reads_as_arm(row["name"])
        if why:
            out.append({"ticker": row["ticker"], "asset_id": row["id"],
                        "name": row["name"], "reads_as": why})
    return out


def normalise(text: str) -> str:
    """A name reduced for matching: lowercase, punctuation to spaces, collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


def strip_salt(norm: str) -> str:
    """A normalised name without a trailing salt or hydrate token, or unchanged."""
    parts = norm.split()
    if len(parts) > 1 and parts[-1] in SALT_SUFFIXES:
        return " ".join(parts[:-1])
    return norm


def canonical(raw: str) -> str:
    """A drug name reduced to the molecule it names, or empty when it names none.

    Parentheticals go first, since they hold the study's own abbreviation, "(LEN)" or
    "(SG)", which differs per protocol. Then the biologic suffix, the salt, and every
    route, formulation and strength word, which describe how a compound is given rather
    than which compound it is. What survives is the thing being developed, so every arm
    of every study collapses onto one programme instead of one each.
    """
    text = re.sub(r"\([^)]*\)", " ", raw or "")          # study abbreviations
    text = re.sub(r"-[a-z]{4}\b", " ", text, flags=re.IGNORECASE)   # biologic suffix
    # A dose is a number with a unit on it, and only that pair is dropped. A bare number
    # is usually half a compound's name, so removing every digit turned LOXO-435 into
    # "loxo" and BAY 3547922 into "bay", collapsing a company's whole numbered series
    # into one programme.
    # A strength written as a ratio names a fixed-dose combination's arm rather than a
    # molecule: "BGF MDI 320/14.4/9.6 ug" is one inhaler at one strength, not a compound
    # called BGF MDI 320. The ratio goes before the dose, since it carries the unit.
    text = re.sub(r"\b\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)+\s*"
                  r"(?:mg|mcg|ug|\u00b5g|\u03bcg|g|ml|l|iu|kg|%)?\b", " ", text,
                  flags=re.IGNORECASE)
    # The micro sign and the Greek mu are both used for micrograms and neither was in
    # this list, so "Glycopyrronium bromide 25ug" lost its dose and "25 \u03bcg" kept it.
    text = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|\u00b5g|\u03bcg|g|ml|l|iu|kg|%)\b",
                  " ", text, flags=re.IGNORECASE)
    words = [w for w in normalise(text).split()
             if w not in FORM_WORDS and w not in UNIT_WORDS]
    # A trailing single letter labels a variant, not a molecule: "Evolocumab Drug
    # Substance A". Only ever trailing, and only when a name survives without it, so
    # a compound actually called by one letter is untouched.
    while len(words) > 1 and len(words[-1]) == 1:
        words.pop()
    return strip_salt(" ".join(words))


def aliases(raw: str) -> set[str]:
    """Every normalised spelling a drug name should be recognised by.

    Three sources spell the same molecule three ways. The registry writes the base
    molecule, "Donanemab". The FDA appends a four-letter suffix to a biologic's generic
    name, "donanemab-azbt". The Orange Book names the salt, "Orforglipron Calcium".
    Reducing all of them to a common set is what stops an approved product being read as
    a second, unapproved programme of the same name.
    """
    text = (raw or "").strip()
    if not text:
        return set()
    # The suffix is exactly four letters after a hyphen, so this cannot eat a real word.
    base = re.sub(r"-[a-z]{4}$", "", text, flags=re.IGNORECASE)
    out = set()
    for candidate in (text, base):
        norm = normalise(candidate)
        if norm:
            out.add(norm)
            out.add(strip_salt(norm))
    out.add(canonical(text))
    return {a for a in out if a}


def _one_ingredient_of_a_combination(row) -> bool:
    """Whether a combination product's generic name names only one of its ingredients.

    140 combinations carry one ingredient as their generic name: Invokamet is
    "Canagliflozin", Janumet "Metformin Hydrochloride", Orkambi "Ivacaftor". Answering to
    that name, a combination took the single drug's studies: on 2026-10-09 a canagliflozin
    and phentermine obesity study (NCT02243202) was re-read onto Invokamet, which is
    canagliflozin with metformin, and canagliflozin left the obesity landscape. A
    combination answers to its brand, its code, or a name that names every ingredient.
    """
    try:
        ingredients = json.loads(row["active_ingredients"] or "[]")
    except (TypeError, ValueError):
        return False
    if not isinstance(ingredients, list) or len(ingredients) < 2:
        return False
    generic = set(canonical(row["generic_name"] or "").split())
    return not all((canonical(i).split() or [""])[0] in generic for i in ingredients)


def _combination_names(row) -> list[str]:
    """The names a combination answers to in place of one ingredient's: every ingredient
    together, in the label's order and, for a pair, the other way round, so a study of
    "Sacubitril/Valsartan" or "metformin + sitagliptin" still finds the combination, and
    finds it before the single drug, whose name is shorter."""
    ingredients = [(canonical(i).split() or [""])[0]
                   for i in json.loads(row["active_ingredients"] or "[]")]
    ingredients = [i for i in ingredients if i]
    out = [" ".join(ingredients)]
    if len(ingredients) == 2:
        out.append(" ".join(reversed(ingredients)))
    return out


def _asset_names(conn, company_id: int) -> list[tuple[str, int]]:
    """(normalised name, asset_id) for every name one company's assets are known by,
    longest first so the most specific match is tried before a shorter, vaguer one."""
    rows = conn.execute(
        "SELECT id, brand_name, generic_name, internal_code, active_ingredients FROM assets"
        "  WHERE owner_company_id = ?", (company_id,)).fetchall()
    seen: set[tuple[str, int]] = set()
    names: list[tuple[str, int]] = []
    for row in rows:
        for field in ("brand_name", "generic_name", "internal_code"):
            values = [row[field]]
            if field == "generic_name" and _one_ingredient_of_a_combination(row):
                values = _combination_names(row)
            for value in values:
                for candidate in aliases(value):
                    key = (candidate, row["id"])
                    if key not in seen:
                        seen.add(key)
                        names.append(key)
    # Names the product answers to that appear nowhere on its own row: the development
    # name it was trialled under, whether the filings gave it up or an analyst wrote it
    # down. Casgevy is the case that needs the second kind, since its studies are filed
    # under CTX001 and nothing on record joins that to the brand.
    for row in conn.execute(
            "SELECT al.internal_code, al.asset_id FROM asset_aliases al"
            "  JOIN assets a ON a.id = al.asset_id"
            " WHERE a.owner_company_id = ?", (company_id,)):
        for candidate in aliases(row[0]):
            key = (candidate, row[1])
            if key not in seen:
                seen.add(key)
                names.append(key)
    # Where two of a company's rows answer to the same name, they are the same molecule
    # under two brands: Ozempic and Wegovy are both semaglutide. The molecule's holder
    # takes it, so the study lands on the row the drug has been known by longest instead
    # of on whichever was fetched first. The siblings reach it through molecule_id.
    holders = {r[0] for r in conn.execute(
        "SELECT id FROM assets WHERE molecule_id = id")}
    best: dict = {}
    for name, asset_id in names:
        current = best.get(name)
        if current is None or (asset_id in holders and current not in holders) \
                or (asset_id < current and (current not in holders
                                            or asset_id in holders)):
            best[name] = asset_id
    names = sorted(best.items(), key=lambda n: len(n[0]), reverse=True)
    return names


def match_intervention(intervention_norm: str, names: list[tuple[str, int]]) -> int | None:
    """The asset an intervention names, or None.

    An exact match wins outright. Otherwise the longest asset name that appears in the
    intervention as a whole word takes it, so "Tirzepatide 5 mg" and "LY3437943 injection"
    both bind while "insulin" does not sweep up a whole portfolio. Pure, so the rule is
    testable without a database.
    """
    if not intervention_norm:
        return None
    for norm, asset_id in names:
        if norm == intervention_norm:
            return asset_id
    for norm, asset_id in names:
        if len(norm) < MIN_SUBSTRING_LEN:
            continue
        if re.search(rf"(?:^|\s){re.escape(norm)}(?:\s|$)", intervention_norm):
            return asset_id
    return None


# Names no rule can reject, because each is a real substance: another company's medicine
# as a comparator, conditioning chemotherapy, a challenge agent, a propellant, a follow-up
# study. Kept by hand with a cited reason, per sponsor, since the same name can be a
# programme at one company and a comparator at another.
NOT_A_PROGRAMME_CSV = (pathlib.Path(__file__).resolve().parent.parent
                       / "data" / "not_a_programme.csv")


def curated_not_programmes(conn, path=None) -> set[tuple[int, str]]:
    """(company id, canonical key) for every name ``data/not_a_programme.csv`` lists."""
    source = pathlib.Path(path) if path else NOT_A_PROGRAMME_CSV
    if not source.exists():
        return set()
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(
            line for line in handle if not line.lstrip().startswith("#")))
    companies = {r["ticker"]: r["id"] for r in conn.execute(
        "SELECT ticker, id FROM companies")}
    out = set()
    for row in rows:
        company_id = companies.get((row.get("ticker") or "").strip().upper())
        key = canonical(row.get("name") or "")
        if company_id is not None and key:
            out.add((company_id, key))
    return out


def derive_pipeline_assets(db_path=None) -> dict:
    """Create an unmarketed asset for each compound a company is trialling but does not
    yet sell, so the pipeline is a set of programmes rather than a list of loose studies.

    The hard part is not finding names, it is not attributing someone else's drug. A
    trial names its comparator and its background regimen alongside the study drug, so
    three rules decide what counts as one company's programme, and each is answered from
    the data rather than a hand-kept list.

    A name that is study design and not a compound is dropped: placebo, saline, rescue
    medication. A name that is already a marketed product of any company in the universe
    is dropped, since it is that company's drug appearing here as a comparator, which is
    how Merck's pembrolizumab shows up in a Lilly study. A name studied by more than one
    sponsor is dropped, because a compound several rivals run trials with is a shared
    backbone like paclitaxel or prednisone, not one company's programme.

    What survives is a compound only its sponsor studies and nobody sells. It is written
    unmarketed and without a brand, because it has neither yet, and never given an
    approval or expiry it does not have.
    """
    conn = db.get_connection(db_path)
    try:
        # Every name any universe company already sells, so a comparator is recognised.
        marketed: set[str] = set()
        for row in conn.execute(
                "SELECT brand_name, generic_name, internal_code FROM assets"):
            for field in ("brand_name", "generic_name", "internal_code"):
                marketed |= aliases(row[field])
        # A development name already folded into the product it became. Without this the
        # next run derives the pipeline row again from the same intervention, and the
        # merge that recognised it is undone every refresh.
        for row in conn.execute("SELECT internal_code FROM asset_aliases"):
            marketed |= aliases(row[0])

        not_programmes = curated_not_programmes(conn)

        rows = conn.execute(
            """
            SELECT i.name, t.sponsor_company_id AS company_id, t.nct_id
              FROM trial_interventions i
              JOIN trials t ON t.nct_id = i.nct_id
             WHERE t.asset_id IS NULL AND t.sponsor_company_id IS NOT NULL
                   AND i.name IS NOT NULL AND i.name != ''
            """).fetchall()

        # Group by the molecule rather than the spelling, so every arm of every study
        # lands on one programme. The display name is the shortest spelling seen, which
        # is the one without the route and the protocol's abbreviation attached.
        groups: dict = {}
        for row in rows:
            key = canonical(row["name"])
            if (not key or NOT_A_COMPOUND.search(normalise(row["name"]))
                    or REGIMEN_WORDS.search(key)
                    or (row["company_id"], key) in not_programmes):
                continue                       # study design, not a compound
            entry = groups.setdefault(key, {"names": set(), "sponsors": set(),
                                            "trials": set()})
            entry["names"].add(row["name"])
            entry["sponsors"].add(row["company_id"])
            entry["trials"].add(row["nct_id"])

        created = 0
        arm_names: list = []
        for key, entry in groups.items():
            if key in marketed or any(aliases(n) & marketed for n in entry["names"]):
                continue                       # someone's marketed drug, so a comparator
            if len(entry["sponsors"]) > 1:
                continue                       # a shared backbone, not one programme
            # The shortest spelling that reads as a compound; where every spelling reads
            # as an arm, the shortest of those, and the row is reported so a person can
            # name the programme (data/programme_names.csv).
            display = min(entry["names"],
                          key=lambda n: (bool(reads_as_arm(n)), len(n), n))
            conn.execute(
                "INSERT INTO assets (owner_company_id, generic_name, is_marketed)"
                "  VALUES (?, ?, 0)", (next(iter(entry["sponsors"])), display))
            created += 1
            if reads_as_arm(display):
                arm_names.append(display)
            marketed.add(key)                  # so a later spelling does not duplicate it
        conn.commit()
    finally:
        conn.close()
    return {"created": created, "arm_names": arm_names}


def prune_orphan_pipeline_assets(db_path=None) -> dict:
    """Delete derived pipeline assets that ended up with no trial bound to them.

    A name can produce an asset and then lose its own trials to a longer, more specific
    match, which left most of the derived rows attached to nothing. They are invisible in
    the pipeline view, which joins through trials, but they are still wrong: they inflate
    any count taken from the assets table. Only unmarketed rows carrying no approval, no
    exclusivity, no revenue and no trial are removed, so nothing an analyst or a source
    put there can be caught by this.
    """
    conn = db.get_connection(db_path)
    try:
        # Nothing may point at a row before it is removed. The tables that could are
        # read from the schema, so a table added later is respected without an edit.
        # Every column that points at a row, including the assets table's own
        # molecule_id: a row named as the head of a molecule cannot be deleted out from
        # under the rows naming it, which is the foreign key that stopped the daily
        # refresh for five days one function over.
        guards = "".join(
            f"\n               AND NOT EXISTS (SELECT 1 FROM {table} x"
            f" WHERE x.{column} = assets.id"
            + (" AND x.id <> assets.id" if table == "assets" else "") + ")"
            for table, column in assets_util.referring_columns(conn))
        cur = conn.execute(
            f"DELETE FROM assets WHERE is_marketed = 0{guards}")
        conn.commit()
        return {"pruned": cur.rowcount}
    finally:
        conn.close()


TRIAL_ASSET_CSV = (pathlib.Path(__file__).resolve().parent.parent
                   / "data" / "trial_asset_map.csv")


PROGRAMME_SPLITS_CSV = (pathlib.Path(__file__).resolve().parent.parent
                        / "data" / "programme_splits.csv")


def _pinned_to(ticker: str, name: str, pins=None) -> list:
    """The studies data/trial_asset_map.csv pins to this company's asset of this name."""
    source = pathlib.Path(pins) if pins else TRIAL_ASSET_CSV
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        return [(r.get("nct_id") or "").strip() for r in csv.DictReader(
                    line for line in handle if not line.lstrip().startswith("#"))
                if (r.get("ticker") or "").strip().upper() == ticker
                and (r.get("asset") or "").strip().lower() == name.lower()]


def create_split_programmes(conn, path=None, pins=None) -> int:
    """Make the programmes ``data/programme_splits.csv`` names, unmarketed, where the
    company holds no asset of that name. The derivation makes a row per study's
    intervention name and the merge folds rows sharing a code, so two programmes the
    filings keep apart can arrive as one row, and a pin in trial_asset_map.csv cannot
    move a study onto an asset that does not exist. Returns the rows created."""
    source = pathlib.Path(path) if path else PROGRAMME_SPLITS_CSV
    if not source.exists():
        return 0
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(
            line for line in handle if not line.lstrip().startswith("#")))
    made = 0
    for row in rows:
        ticker = (row.get("ticker") or "").strip().upper()
        name = (row.get("asset") or "").strip()
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()
        if company is None or not name:
            continue
        held = conn.execute(
            """SELECT 1 FROM assets WHERE owner_company_id = ?
                 AND ? IN (LOWER(TRIM(COALESCE(brand_name, ''))),
                           LOWER(TRIM(COALESCE(generic_name, ''))),
                           LOWER(TRIM(COALESCE(internal_code, ''))))""",
            (company["id"], name.lower())).fetchone()
        if held:
            continue
        # Only where a study pinned to it is in the book: a programme with nothing to
        # carry would be an empty row, and in a book without the study there is nothing
        # to split. A completed study counts: baloncibart's only study, PINNACLE, had
        # completed when its result was announced.
        if not any(conn.execute("SELECT 1 FROM trials WHERE nct_id = ? UNION ALL"
                                " SELECT 1 FROM completed_trials WHERE nct_id = ?",
                                (nct, nct)).fetchone()
                   for nct in _pinned_to(ticker, name, pins)):
            continue
        conn.execute("INSERT INTO assets (owner_company_id, generic_name, is_marketed)"
                     " VALUES (?, ?, 0)", (company["id"], name))
        made += 1
    return made


def load_overrides(conn, path=None) -> int:
    """Write ``data/trial_asset_map.csv`` into ``trial_asset_map``: a study the names cannot
    place, pinned to its asset by ticker and the asset's name, since ids are rebuilt with
    the database. A row whose asset is not on file yet is left for a later run. Returns
    the rows written."""
    source = pathlib.Path(path) if path else TRIAL_ASSET_CSV
    if not source.exists():
        return 0
    if path is None:
        create_split_programmes(conn)
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(
            line for line in handle if not line.lstrip().startswith("#")))
    written = 0
    for row in rows:
        name = (row.get("asset") or "").strip()
        asset = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND ? IN (LOWER(TRIM(COALESCE(a.brand_name, ''))),
                                             LOWER(TRIM(COALESCE(a.generic_name, ''))),
                                             LOWER(TRIM(COALESCE(a.internal_code, ''))))
                ORDER BY a.is_marketed DESC, a.id LIMIT 1""",
            ((row.get("ticker") or "").strip().upper(), name.lower())).fetchone()
        nct = (row.get("nct_id") or "").strip()
        if asset is None or not nct:
            continue
        conn.execute(
            "INSERT INTO trial_asset_map (nct_id, asset_id, note) VALUES (?, ?, ?)"
            " ON CONFLICT(nct_id) DO UPDATE SET asset_id = excluded.asset_id,"
            "   note = excluded.note",
            (nct, asset["id"], f"curated: {(row.get('note') or '').strip()}"))
        written += 1
    return written


def drugs_before_placebos(norms: list[str]) -> list[str]:
    """The intervention names to try, with any that mention a placebo tried last.

    A placebo is named after the drug it is matched against, so "Letrozole-matching
    placebo" reads to the matcher as letrozole. Where the study drug is something else
    that binds the trial to the wrong asset: NCT07085767 gives palazestrant with
    ribociclib, lists a letrozole-matching placebo among its five interventions, and
    landed on Femara rather than Kisqali. Nobody is being given letrozole in it.

    Ordering rather than filtering, because the placebo is sometimes the only name there
    is and dropping it would lose the trial. AstraZeneca's NCT06307652 writes every one
    of its three interventions as a compound, "balcinrenone/dapagliflozin 15 mg/10 mg and
    matching placebo for dapagliflozin 10 mg", which names the study drug and its placebo
    in one string. Deprioritised, that trial still matches on the same string it always
    did; filtered, it would match nothing.

    Measured before it was changed: of 3,234 mapped trials two are affected, and the
    other is the one this is for. Pure, so the rule is testable without a database.
    """
    plain = [n for n in norms if "placebo" not in (n or "")]
    return plain + [n for n in norms if "placebo" in (n or "")]


def map_trials(db_path=None) -> dict:
    """Bind every unmapped trial to an asset where its intervention names one.

    Idempotent, and safe to re-run after a refresh: a trial already mapped by the analyst
    through ``trial_asset_map`` keeps that answer, and a trial that matches nothing is
    left null. Returns the counts, including how many are still unmapped, so a caller can
    see the coverage rather than assume it.
    """
    conn = db.get_connection(db_path)
    try:
        # The curated overrides first; they outrank anything derived here.
        load_overrides(conn)
        overrides = dict(conn.execute(
            "SELECT nct_id, asset_id FROM trial_asset_map WHERE asset_id IS NOT NULL"))
        for nct_id, asset_id in overrides.items():
            conn.execute("UPDATE trials SET asset_id = ? WHERE nct_id = ?",
                         (asset_id, nct_id))

        rows = conn.execute(
            """
            SELECT t.nct_id, t.sponsor_company_id AS cid,
                   GROUP_CONCAT(i.norm, '||') AS norms
              FROM trials t
              JOIN trial_interventions i ON i.nct_id = t.nct_id
             WHERE t.sponsor_company_id IS NOT NULL
             GROUP BY t.nct_id
            """).fetchall()

        names_by_company: dict[int, list] = {}
        matched = 0
        for row in rows:
            if row["nct_id"] in overrides:
                continue                      # the analyst has already answered this one
            cid = row["cid"]
            if cid not in names_by_company:
                names_by_company[cid] = _asset_names(conn, cid)
            names = names_by_company[cid]
            asset_id = next(
                (a for a in (match_intervention(n, names)
                             for n in drugs_before_placebos(
                                 (row["norms"] or "").split("||"))) if a), None)
            if asset_id is not None:
                conn.execute("UPDATE trials SET asset_id = ? WHERE nct_id = ?",
                             (asset_id, row["nct_id"]))
                matched += 1
        conn.commit()

        # Completed studies are bound by the same rule and from the same stored names,
        # so an improvement to the cleaner reaches a product's record as well as its
        # pipeline without anything being fetched again.
        completed = conn.execute(
            """
            SELECT ct.nct_id, ct.sponsor_company_id AS cid,
                   GROUP_CONCAT(i.norm, '||') AS norms
              FROM completed_trials ct
              JOIN trial_interventions i ON i.nct_id = ct.nct_id
             WHERE ct.sponsor_company_id IS NOT NULL AND ct.asset_id IS NULL
             GROUP BY ct.nct_id
            """).fetchall()
        completed_matched = 0
        for row in completed:
            cid = row["cid"]
            if cid not in names_by_company:
                names_by_company[cid] = _asset_names(conn, cid)
            asset_id = next(
                (a for a in (match_intervention(n, names_by_company[cid])
                             for n in drugs_before_placebos(
                                 (row["norms"] or "").split("||"))) if a), None)
            if asset_id is not None:
                conn.execute("UPDATE completed_trials SET asset_id = ? WHERE nct_id = ?",
                             (asset_id, row["nct_id"]))
                completed_matched += 1
        conn.commit()

        total = conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0]
        mapped = conn.execute(
            "SELECT COUNT(*) FROM trials WHERE asset_id IS NOT NULL").fetchone()[0]
        no_interventions = conn.execute(
            "SELECT COUNT(*) FROM trials t WHERE NOT EXISTS"
            " (SELECT 1 FROM trial_interventions i WHERE i.nct_id = t.nct_id)"
        ).fetchone()[0]
    finally:
        conn.close()
    return {"matched": matched, "completed_matched": completed_matched,
            "mapped": mapped, "total": total,
            "unmapped": total - mapped, "curated": len(overrides),
            "no_interventions": no_interventions}


def prune_arms(db_path=None, dry_run: bool = False) -> dict:
    """Retire asset rows that are a study's arm rather than a compound.

    The rules above decide what a name means, and they have grown as the registry showed
    what it contains. Rows created under the older, looser rules are still here: a dose
    in micrograms the unit list did not know, a fixed-dose strength written as a ratio,
    a numbered dose regimen, a molecule named with the chemotherapy it was given
    alongside. Each became its own programme, so AstraZeneca's pipeline counted five
    inhaler strengths as five assets.

    Only rows anchored by nothing are considered. An approval, a revenue figure, an
    assumption or an exclusivity means something outside the registry vouches for the
    asset, and none of those is overruled by a name.

    Two outcomes, and no third. Where the name now canonicalises onto another asset of
    the same company, the trials move to it and the arm goes, because they are one
    programme spelled twice. Where it canonicalises onto nothing, the arm goes and its
    trials keep their own records and lose the mapping, which is what this module already
    does with a trial mapped to the wrong row.
    """
    import db as db_module

    conn = db_module.get_connection(db_path)
    merged = retired = 0
    moved_trials = 0
    detail = []
    try:
        loose = conn.execute(
            """
            SELECT a.id, a.owner_company_id, a.brand_name, a.generic_name,
                   a.internal_code,
                   COALESCE(a.brand_name, a.generic_name, a.internal_code) AS name
              FROM assets a
             WHERE NOT EXISTS (SELECT 1 FROM approvals x WHERE x.asset_id = a.id)
               AND NOT EXISTS (SELECT 1 FROM asset_revenue x WHERE x.asset_id = a.id)
               AND NOT EXISTS (SELECT 1 FROM assumptions x WHERE x.asset_id = a.id)
               AND NOT EXISTS (SELECT 1 FROM exclusivities x WHERE x.asset_id = a.id)
            """).fetchall()
        # Every asset's canonical key, so an arm can find the programme it belongs to.
        keys = {}
        for row in conn.execute(
                "SELECT id, owner_company_id, brand_name, generic_name, internal_code"
                "  FROM assets"):
            for spelling in (row["brand_name"], row["generic_name"],
                             row["internal_code"]):
                key = canonical(spelling or "")
                if key:
                    keys.setdefault((row["owner_company_id"], key), row["id"])

        not_programmes = curated_not_programmes(conn)
        for row in loose:
            name = row["name"] or ""
            key = canonical(name)
            # A curated name is removed outright and never folded into a sibling: its
            # trials are some other drug's studies, and the next mapping finds that drug.
            listed = any((row["owner_company_id"], canonical(spelling)) in not_programmes
                         for spelling in (row["brand_name"], row["generic_name"],
                                          row["internal_code"]) if spelling)
            rejected = (listed or not key or NOT_A_COMPOUND.search(normalise(name))
                        or REGIMEN_WORDS.search(key))
            target = (keys.get((row["owner_company_id"], key))
                      if key and not listed else None)
            if target == row["id"]:
                target = None
            if not rejected and target is None:
                continue                       # a compound this module still recognises
            if target is not None:
                n = conn.execute(
                    "UPDATE trials SET asset_id = ? WHERE asset_id = ?",
                    (target, row["id"])).rowcount
                moved_trials += n
                merged += 1
                detail.append((name, "merged", n))
            else:
                retired += 1
                detail.append((name, "retired", 0))
            for table, nullable in _arm_tables(conn):
                if nullable:
                    conn.execute(
                        f"UPDATE {table} SET asset_id = NULL WHERE asset_id = ?",
                        (row["id"],))
                else:
                    conn.execute(f"DELETE FROM {table} WHERE asset_id = ?", (row["id"],))
            conn.execute("DELETE FROM assets WHERE id = ?", (row["id"],))
        if dry_run:
            conn.rollback()
        else:
            conn.commit()
    finally:
        conn.close()
    return {"merged": merged, "retired": retired, "trials_moved": moved_trials,
            "detail": detail}


def _arm_tables(conn) -> list:
    """(table, whether asset_id may be null) for every table keyed on an asset."""
    out = []
    for name in [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")]:
        if not any(fk[2] == "assets" and fk[3] == "asset_id"
                   for fk in conn.execute(f'PRAGMA foreign_key_list("{name}")')):
            continue
        nullable = not any(c[1] == "asset_id" and c[3]
                           for c in conn.execute(f'PRAGMA table_info("{name}")'))
        out.append((name, nullable))
    return out
