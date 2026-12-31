"""Fold a compound into the row that turns out to be the same programme.

Two passes, because a drug can be recorded twice in two different ways.

The first is a derived compound and the marketed product it became. The pipeline derives
a compound from the drug each trial names, and the registry names drugs by ingredient;
marketed products arrive from openFDA under their brand. So one drug could sit in the
database twice, once as "Jaypirca" with an approval and once as "Pirtobrutinib" with five
trials, and the second row read as an unapproved compound in the pipeline. Across the
universe, 34 compounds were running Phase 4 studies, which only an approved product can
run.

The second is two derived rows for one programme, which the first pass cannot see. Every
match there runs through the canonical name, and canonical() strips parentheticals first,
because a study's own "(LEN)" or "(SG)" is per protocol. That is right for abbreviations
and wrong for a development code: Dyne's Phase 3 registers "zeleciment basivarsen
(DYNE-101)" and its Phase 1/2 registers "DYNE-101", the parenthetical is thrown away, the
two names no longer agree, and the pipeline showed Dyne four programmes when it has two,
each drug split across the phase it was in when each trial was written. So the second pass
matches on the development code instead, which identifies a programme exactly.

Three guards keep the code pass from merging things that are not the same drug, each one
taken from a case in the universe:

- A name carrying two different codes is a combination or a dual name, not a duplicate.
  "MET233 and MET097" is two compounds and "AZD9291 in combination with AZD6094" is a
  regimen; folding either into a single agent would attribute one drug's study to another.
- Two rows that differ by radioisotope are a diagnostic and a therapeutic, not one
  programme. Novartis develops [68Ga]Ga-DWJ155 and [177Lu]Lu-DWJ155 as separate products.
- A token that looks like a code but names a target, an isotope or a rating scale is not
  one. "KYV-101 anti-CD19 CAR-T cell therapy" carries one development code, not two.

Matching stays within one company in both passes: two firms can develop compounds with
similar names, and a merge across owners would be a fabricated relationship. The losing
row's trials move to the survivor and the empty row goes, so a merge cannot lose a study
or leave a duplicate behind.

Idempotent: a second run finds nothing to merge.
"""

from __future__ import annotations

import collections
import csv
import pathlib
import re
import sqlite3

import assets_util
import programme_alias
import db
import trial_mapping

# A development code: at least two letters, then digits, optionally hyphenated. DYNE-101,
# MK-1403, AZD6234, BNT323, LY4515100. Two letters minimum because a single one in front
# of a number is usually a fragment of something else: Rocket's RP-L201 truncates to
# "L201" and reads as a programme of its own.
_CODE = re.compile(r"\b([A-Z]{2,6}[A-Z0-9]{0,4}-?\d{2,5})\b")
_PREFIX = re.compile(r"^([A-Z]+)")

# Prefixes that make a token something other than a company's programme code. Element
# symbols, because a radioligand is written 177Lu or 68Ga and the isotope is not the drug.
_ELEMENTS = {"AC", "AT", "BI", "C", "CU", "F", "GA", "GD", "H", "HO", "I", "IN", "KR",
             "LU", "N", "O", "P", "PB", "RA", "RE", "S", "SM", "SR", "TC", "TH", "TL",
             "XE", "Y", "ZR"}
# Targets and biology, because an intervention name describes what a drug hits as well as
# what it is: "KYV-101 anti-CD19 CAR-T cell therapy" names one programme, not two. Vectors
# and cell lines sit here too: AAVrh74 is a capsid serotype and HEK-293 is what the vector
# is grown in, and neither is a compound anyone is developing.
_BIOLOGY = {"AAV", "AAVRH", "AAVANC", "ACE", "ANG", "APOE", "BCMA", "CAR", "CART", "CD", "COV",
            "COVID", "DUX", "EGFR", "FC", "FGF", "GIP", "GLP", "HBV", "HDL", "HEK", "HER",
            "HIV", "HLA", "HPV", "IGG", "IL", "KRAS", "LDL", "LNP", "LRRC", "MHC", "MMP",
            "NK", "PD", "PDL", "PEG", "PSA", "RH", "RSV", "SARS", "TCR", "TDP", "TNF",
            "VEGF"}
# Rating scales and administrative tokens, which appear in trial titles and arm labels.
_INSTRUMENTS = {"ACR", "ADAS", "ASC", "ASU", "BMI", "EASI", "ECOG", "EQ", "EU", "FDA",
                "FVC", "HBA", "ISO", "ITEM", "KCCQ", "MMSE", "NCT", "NYHA", "PART",
                "PASI", "QOL", "SEC", "SF", "US"}
# Time words, because a filing is full of dates written as one token. "mid-2027" and
# "pre-2018" have the shape of a development code and are neither.
_TIME = {"MID", "PRE", "POST", "END", "EARLY", "LATE", "FY", "CY", "YE", "THROUGH",
         "SINCE", "UNTIL", "BY"}
# Ordinary words that happen to sit in front of a number, and element names written
# out: "for-10" and "gallium-68" both have the shape of a code.
_WORDS = {"FOR", "THE", "AND", "NOT", "ALL", "ANY", "OUR", "ITS", "PER", "VIA", "TOP",
          "NEW", "TWO", "ONE", "ACTINIUM", "COPPER", "FLUORINE", "GALLIUM", "IODINE",
          "LUTETIUM", "RADIUM", "TECHNETIUM", "YTTRIUM", "ZIRCONIUM"}
_NOT_A_CODE = _ELEMENTS | _BIOLOGY | _INSTRUMENTS | _TIME | _WORDS

# A radioisotope written any of the ways the registry writes it: 177Lu, [177Lu]Lu, 68 Ga.
_ISOTOPE = re.compile(r"\[?(\d{1,3})\s?([A-Z][a-z]?)\]?")


# Rows a merge could not move because the survivor already held the same key. Reported
# by merge() so a collapse that loses something says so.
DROPPED: dict = {}


# Two rows of the same molecule where the model landed on one and the readouts on the
# other. Four were found by accident in one night, every one of them silent: alpelisib's
# economics on "Piqray Vijoice" and its three pending readouts on "Piqray"; rimegepant's
# on "Nurtec ODT / Vydura" against two readouts on "Nurtec Odt"; momelotinib marketed as
# Ojjaara with the readout on a pipeline twin; Summit's two ivonescimab rows, which left
# a whole company at nil. The merge fixes them once an alias names the pair, so what this
# finds is the ones nobody has named yet.
_MOLECULE_NOISE = re.compile(
    r"\b(injection|infusion|solution|tablets?|capsules?|oral|intravenous|subcutaneous|"
    r"inhal\w*|dose\s*\d+|\d+\s*mg|\d+\s*mcg|arm\s*\w|part\s*\w|copackaged|"
    r"autoinjector|prefilled|syringe|pen|vial|sodium|hydrochloride|hcl|dihydrochloride|"
    r"sulfate|acetate|succinate|tartrate|maleate|mesylate|citrate|phosphate|besylate|"
    r"fumarate|revenue share)\b", re.I)
_BIOSIMILAR_TAG = re.compile(r"-[a-z]{4}\b", re.I)


def molecule_key(name) -> str:
    """A name with the registry's formulation, dose and salt words stripped off."""
    text = re.sub(r"\(.*?\)", " ", (name or "").lower())
    text = _BIOSIMILAR_TAG.sub(" ", text)
    text = _MOLECULE_NOISE.sub(" ", text)
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text).split())


# A development code rather than a name: letters, a separator, then digits, which is how
# a registry row for an unnamed compound is spelled (JNJ-79635322, PF-07868489, RGX-202).
_DEV_CODE = re.compile(r"^[a-z]{2,6}[\s\-]?\d{3,}[a-z]?$", re.I)


def split_models(conn) -> list:
    """[{ticker, modelled, stranded}] where one row of a molecule carries the assumptions
    and another carries a pending readout and none.

    Matching is on ANY of an asset's names, not the first: the common case is a marketed
    row keyed on its brand beside a pipeline row keyed on the generic, which an exact
    match on one field each never joins. Containment counts too, so "Piqray" is seen
    inside "Piqray Vijoice".

    What this cannot find, and nothing in the book can. An INN beside its own development
    code shares no letters, so no name rule joins them: "Ramantamig" and "JNJ-79635322"
    are one trispecific antibody carrying 21 assumption rows each, and the registry files
    every trial under one name or the other, so they share no study either. That pair was
    found by reading J&J's filings. A sweep over the book's own data will not produce it,
    and a clean run here is not evidence that none exists.
    """
    rows = {r["id"]: r for r in conn.execute(
        """SELECT a.id, a.brand_name, a.generic_name, a.internal_code, a.owner_company_id,
                  c.ticker,
                  (SELECT COUNT(*) FROM assumptions s WHERE s.asset_id = a.id) AS rows_
             FROM assets a JOIN companies c ON c.id = a.owner_company_id""")}
    pending = collections.Counter()
    for r in conn.execute(
            """SELECT COALESCE(t.asset_id, k.asset_id) AS aid FROM catalysts k
                 LEFT JOIN trials t ON k.source_url LIKE '%' || t.nct_id || '%'
                WHERE k.status = 'pending' AND k.expected_date >= date('now')"""):
        if r["aid"]:
            pending[r["aid"]] += 1
    names = {i: {n for n in (molecule_key(r["brand_name"]),
                             molecule_key(r["generic_name"]),
                             molecule_key(r["internal_code"])) if len(n) >= 5}
             for i, r in rows.items()}
    parent = {i: i for i in rows}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_company: dict = collections.defaultdict(list)
    for i, r in rows.items():
        by_company[r["owner_company_id"]].append(i)
    for ids in by_company.values():
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                a, b = ids[x], ids[y]
                na, nb = names[a], names[b]
                if not (na and nb):
                    continue
                joined = bool(na & nb) or any(
                    f" {p} " in f" {q} " or f" {q} " in f" {p} " for p in na for q in nb)
                if joined:
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        parent[rb] = ra
    groups: dict = collections.defaultdict(list)
    for i in rows:
        groups[find(i)].append(i)
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        modelled = [m for m in members if rows[m]["rows_"] > 0]
        stranded = [m for m in members if pending[m] and not rows[m]["rows_"]]
        # A molecule modelled on two rows at once is the worse shape, since it values the
        # same patients twice: Ramantamig and JNJ-79635322 carry 21 assumption rows each.
        # It is reported only where one of the pair is a bare development code with no
        # brand, because name similarity alone cannot tell a duplicate from a brand
        # family. Ozempic and Wegovy are both semaglutide and are two products with two
        # labels and two revenue lines; so are Mounjaro and Zepbound. Flagging those was
        # 23 false positives on a book with two real duplicates in it.
        coded = [m for m in modelled
                 if not (rows[m]["brand_name"] or "").strip()
                 and _DEV_CODE.match((rows[m]["generic_name"] or "").strip())]
        if len(modelled) > 1 and coded:
            out.append({
                "ticker": rows[members[0]]["ticker"], "shape": "modelled twice",
                "modelled": [{"id": m, "name": rows[m]["brand_name"]
                              or rows[m]["generic_name"], "rows": rows[m]["rows_"],
                              "catalysts": pending[m]} for m in modelled],
                "stranded": []})
        elif modelled and stranded:
            out.append({
                "ticker": rows[members[0]]["ticker"], "shape": "readout stranded",
                "modelled": [{"id": m, "name": rows[m]["brand_name"]
                              or rows[m]["generic_name"], "rows": rows[m]["rows_"]}
                             for m in modelled],
                "stranded": [{"id": m, "name": rows[m]["brand_name"]
                              or rows[m]["generic_name"], "catalysts": pending[m]}
                             for m in stranded]})
    return out


def _canonical_names(asset) -> set:
    """Every canonical spelling a row answers to: its generic, its brand, its code."""
    names = set()
    for field in ("generic_name", "brand_name", "internal_code"):
        value = asset[field] if field in asset.keys() else None
        if not value:
            continue
        canon = trial_mapping.canonical(str(value))
        if canon and len(canon) > 2:
            names.add(canon)
    return names


def find_duplicates(conn, company_id: int) -> list[tuple]:
    """(derived_asset_id, marketed_asset_id) for every unapproved row that names the
    same drug as one of the company's marketed products."""
    marketed = conn.execute(
        "SELECT id, generic_name, brand_name, internal_code FROM assets"
        "  WHERE owner_company_id = ? AND is_marketed = 1", (company_id,)).fetchall()
    by_name: dict = {}
    for row in marketed:
        for name in _canonical_names(row):
            # A name held by two marketed rows identifies neither, so it is dropped
            # rather than merged into whichever came first.
            by_name[name] = None if name in by_name else row["id"]

    pairs = []
    derived = conn.execute(
        "SELECT id, generic_name, brand_name, internal_code FROM assets"
        "  WHERE owner_company_id = ? AND is_marketed = 0", (company_id,)).fetchall()
    for row in derived:
        targets = {by_name[n] for n in _canonical_names(row)
                   if by_name.get(n) is not None}
        if len(targets) == 1:
            pairs.append((row["id"], targets.pop()))
    return pairs


# A brand stripped to what identifies the product. The parenthetical goes because
# openFDA qualifies a brand by presentation, "Paxlovid (Copackaged)" and "Wainua
# (Autoinjector)", while a filer's revenue table prints the brand alone. Case and
# punctuation go because a filer prints KRYSTEXXA and openFDA prints Krystexxa. What
# survives is alphanumeric, so "Prevnar 13" and "Prevnar 20" stay two products.
_QUALIFIER = re.compile(r"\([^)]*\)")


def canonical_brand(name: str) -> str:
    """A brand reduced to the letters and digits that identify the product."""
    return re.sub(r"[^a-z0-9]+", "", _QUALIFIER.sub(" ", name or "").lower())


def canonical_application(code: str) -> str:
    """An application number reduced to the one the agency issued.

    Lantheus files Definity's as NDA021064 on one row and NDA21064 on the other, which is
    the same application written with and without its leading zero. Comparing the strings
    left two rows for one product.
    """
    text = re.sub(r"[^A-Z0-9]+", "", (code or "").upper())
    match = re.match(r"^([A-Z]*)0*(\d+)$", text)
    return f"{match.group(1)}{match.group(2)}" if match else text


def _applications(row) -> set:
    """Every application number behind a row, from its own code and its approvals."""
    out = {canonical_application(row["internal_code"])}
    for number in (row["application_numbers"] or "").split("|"):
        out.add(canonical_application(number))
    return {code for code in out if code}


def _is_identified(row) -> bool:
    """Whether a row carries anything behind its name."""
    return bool(row["generic_name"] or row["internal_code"] or row["approvals"])


def find_brand_duplicates(conn, company_id: int) -> list[tuple]:
    """(survivor_id, [loser_ids]) for one company's marketed rows that share a brand.

    A product reaches the database twice when two sources name it differently: openFDA
    files Pfizer's antiviral as "Paxlovid (Copackaged)" with its ingredient and its NDA,
    and the revenue table files it as "Paxlovid" with nothing. The second row then reads
    as a product with no approval on file, which is the opposite of true.

    Only an unidentified row is folded away, and only into exactly one identified row. Two
    identified rows sharing a brand are left alone: both carry an approval, and choosing
    between them would throw one away on a spelling.
    """
    rows = conn.execute(
        "SELECT id, generic_name, brand_name, internal_code,"
        "       (SELECT COUNT(*) FROM approvals ap WHERE ap.asset_id = assets.id) AS approvals,"
        "       (SELECT GROUP_CONCAT(ap.application_number, '|') FROM approvals ap"
        "         WHERE ap.asset_id = assets.id) AS application_numbers"
        "  FROM assets WHERE owner_company_id = ? AND is_marketed = 1"
        "    AND brand_name IS NOT NULL AND brand_name <> ''", (company_id,)).fetchall()
    groups: dict = {}
    for row in rows:
        brand = canonical_brand(row["brand_name"])
        if len(brand) > 2:
            groups.setdefault(brand, []).append(row)

    pairs = []
    for group in groups.values():
        identified = [r for r in group if _is_identified(r)]
        losers = [r["id"] for r in group if not _is_identified(r)]
        # Two identified rows are normally left alone, because choosing between them
        # would throw one away on a spelling. Not where they carry the same application
        # number: one brand filed under one code is one product however many rows reached
        # it, and there is no spelling to choose between. Novartis had Kesimpta twice,
        # both BLA125326, both seeded, both counted, which put $4,426mm of revenue and a
        # whole forecast into the company twice.
        if len(identified) > 1:
            # The application number, wherever the row carries it: its own code, or the
            # approval filed against it. Novartis's two Kesimpta rows name no common code
            # because one of them has none, and both carry an approval for BLA125326.
            shared = set.intersection(*(_applications(r) for r in identified))
            if shared:
                ranked = sorted(identified,
                                key=lambda r: (-r["approvals"],
                                               not bool(r["generic_name"]), r["id"]))
                identified, extra = ranked[:1], ranked[1:]
                losers += [r["id"] for r in extra]
        if len(identified) == 1 and losers:
            pairs.append((identified[0]["id"], losers))
    return pairs


# A salt or hydrate is how a molecule is formulated, not which molecule it is. Calquence
# is filed as both acalabrutinib and acalabrutinib maleate, Mekinist as trametinib and
# trametinib dimethyl sulfoxide. Stripping these lets one product's applications agree,
# while a genuinely different active does not: Emend covers aprepitant and fosaprepitant,
# which differ before any salt is removed and so are left apart.
_SALTS = (
    "dimethyl sulfoxide", "hydrochloride", "hydrobromide", "dimeglumine", "besylate",
    "tosylate", "mesylate", "maleate", "succinate", "fumarate", "hemifumarate",
    "tartrate", "citrate", "acetate", "phosphate", "diphosphate", "sulfate", "sulphate",
    "oxalate", "lactate", "gluconate", "carbonate", "bicarbonate", "nitrate", "bromide",
    "chloride", "iodide", "disodium", "sodium", "potassium", "calcium", "magnesium",
    "meglumine", "trometamol", "tromethamine", "arginine", "lysine", "choline",
    "monohydrate", "dihydrate", "trihydrate", "hydrate", "anhydrous", "pentahydrate",
    # Salts met in the universe that the common list misses. "malate" sits beside
    # "maleate" deliberately: Torecan is filed as thiethylperazine under both, and they
    # are two salts of one molecule rather than two molecules.
    "hyclate", "pamoate", "edisylate", "palmitate", "malate", "napsylate", "embonate",
    "valerate", "propionate", "dipropionate", "furoate", "xinafoate", "bitartrate",
)


def canonical_generic(name: str) -> str:
    """A generic name reduced to the molecule, with salt and hydrate words removed."""
    text = " " + re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip() + " "
    for salt in _SALTS:
        # The stereo descriptor belongs to the salt, not to the molecule. Exelixis files
        # Cabometyx's ingredient as "Cabozantinib S-Malate", and taking the salt alone
        # left "cabozantinibs", which no longer matched the "Cabozantinib" row carrying
        # the fifteen indications and the whole forecast. Only these letters, and only
        # against a salt: dropping every lone letter would make one molecule of
        # Penicillin G and Penicillin V, and of Amphotericin B and Polymyxin B.
        text = re.sub(rf" (?:[sdrl]|dl|rs) {re.escape(salt)} ", " ", text)
        text = text.replace(f" {salt} ", " ")
    return re.sub(r"[^a-z0-9]+", "", text)


def _exact_aliases(raw) -> set:
    """The spellings of a name that do not throw part of it away.

    Everything ``trial_mapping.aliases`` returns except the canonical form, which drops
    route, form and device words. Case, spacing, punctuation and a biologic's four-letter
    suffix still normalise, so "Nebulized Tyvaso" and "nebulized tyvaso" are one name and
    "Tyvaso DPI" is not.
    """
    text = (raw or "").strip()
    if not text:
        return set()
    out = trial_mapping.aliases(text)
    canon, norm = trial_mapping.canonical(text), trial_mapping.normalise(text)
    # Only drop the canonical form where it actually threw a word away. For "CTX001" it
    # is the same string as the normalised name, and subtracting it would leave nothing
    # for a curated row to match on at all.
    if canon and canon != norm:
        out = out - {canon}
    return out


def find_alias_duplicates(conn) -> list[tuple]:
    """(loser_id, survivor_id) where an asset's own name is recorded as another's alias.

    Casgevy is why this exists. Its studies are registered under CTX001, the filings bind
    the brand to "exa-cel", and nothing on record joins those two, so no derivation can
    reach it. An analyst writes one row saying CTX001 is Casgevy, and the pipeline copy
    folds into the product on the next run rather than being corrected by hand every time.
    """
    pairs = []
    for row in conn.execute(
            """SELECT al.internal_code AS name, al.asset_id AS survivor_id,
                      al.note AS note, a.owner_company_id AS company_id,
                      a.brand_name AS survivor_brand
                 FROM asset_aliases al JOIN assets a ON a.id = al.asset_id"""):
        # A hand-written alias is matched as written. trial_mapping.aliases includes the
        # canonical spelling, which strips route and device words, and that is right for
        # a development code arriving from a registry. It is wrong for a curated row: an
        # alias reading "Nebulized Tyvaso" canonicalises to "tyvaso" and so does "Tyvaso
        # DPI", which is a different NDA with its own revenue line, and one override
        # written to fold a single duplicate swallowed every formulation of the product.
        # An analyst writing the name by hand has already said which row they mean.
        exact = (row["note"] or "").startswith("curated:")
        wanted = _exact_aliases(row["name"]) if exact else trial_mapping.aliases(row["name"])
        if not wanted:
            continue
        for other in conn.execute(
                "SELECT id, brand_name, generic_name, internal_code FROM assets"
                " WHERE owner_company_id = ? AND id <> ?",
                (row["company_id"], row["survivor_id"])):
            # An absorbed alias is an application number the merge folded into one
            # product. It says which applications make up THAT product, so it may fold a
            # pen or a formulation of it, never a differently branded product that shares
            # the application. NDA213051 carries oral Ozempic and Rybelsus together: the
            # alias rightly sends oral Ozempic to Ozempic, and without this it also sent
            # Rybelsus there every night, and Rybelsus's 22,093mm DKK line with it.
            # A curated alias is an analyst's statement and is not second-guessed.
            if not exact and not assets_util.same_brand_family(row["survivor_brand"],
                                                                other["brand_name"]):
                continue
            names: set = set()
            for field in ("brand_name", "generic_name", "internal_code"):
                names |= (_exact_aliases(other[field]) if exact
                          else trial_mapping.aliases(other[field]))
            if names & wanted:
                pairs.append((other["id"], row["survivor_id"]))
    return pairs


def find_formulation_duplicates(conn, company_id: int) -> list[tuple]:
    """(survivor_id, [loser_ids]) for one product filed under several applications.

    A marketed product holds one application per formulation and strength: Zithromax is
    seven NDAs for azithromycin, Neoral six for cyclosporine. Each arrived as its own
    asset, so the universe counted one drug as seven and every revenue, exclusivity and
    indication lookup saw a fraction of it.

    The brand and the molecule both have to agree, which is what keeps this apart from the
    brand pass above. That pass refuses to choose between two identified rows, correctly,
    because a shared brand alone can hide two different drugs. Here nothing is being
    chosen: the rows are the same molecule under the same brand from the same company, and
    what differs is which application number the FDA gave the formulation.
    """
    rows = conn.execute(
        "SELECT id, brand_name, generic_name, internal_code FROM assets"
        " WHERE owner_company_id = ? AND is_marketed = 1"
        "   AND COALESCE(brand_name, '') <> '' AND COALESCE(generic_name, '') <> ''",
        (company_id,)).fetchall()
    groups: dict = {}
    for row in rows:
        brand = canonical_brand(row["brand_name"])
        generic = canonical_generic(row["generic_name"])
        if len(brand) > 2 and len(generic) > 2:
            groups.setdefault((brand, generic), []).append(row["id"])
    # The oldest row survives, so the choice is stable across runs and the id an earlier
    # refresh already wrote down keeps meaning the same product.
    return [(min(ids), sorted(ids)[1:]) for ids in groups.values() if len(ids) > 1]


def development_codes(text: str) -> set:
    """Every development code a name carries, ignoring targets, isotopes and scales."""
    out = set()
    for token in _CODE.findall((text or "").upper()):
        prefix = _PREFIX.match(token)
        if prefix and prefix.group(1) in _NOT_A_CODE:
            continue
        out.add(token)
    return out


def _isotope(text: str):
    """(mass, element) for a radiolabelled name, or None. Two rows whose isotopes differ
    are a diagnostic and a therapeutic rather than one programme."""
    match = _ISOTOPE.search(text or "")
    return (match.group(1), match.group(2).lower()) if match else None


def _blob(row) -> str:
    return " ".join(str(row[f]) for f in ("generic_name", "brand_name", "internal_code")
                    if f in row.keys() and row[f])


def find_code_duplicates(conn, company_id: int) -> list[tuple]:
    """(survivor_id, [loser_ids], code) for each group of derived rows sharing a code.

    Only rows carrying exactly one code take part, so a combination or a dual name is left
    alone. The survivor is a row whose name reads as a compound before one whose name
    reads as a study's arm (``trial_mapping.reads_as_arm``), then the row with the most
    trials, then the longer name, since a name that carries both the INN and the code
    says more than the code alone. Until 2026-11-27 the trial count came first, and
    "[14C]-LY4515100 IV", a mass-balance arm with two Phase 1s, survived over
    "LY4515100 via SAD" and took the programme's name.
    """
    groups: dict = {}
    for row in conn.execute(
            "SELECT a.id, a.generic_name, a.brand_name, a.internal_code,"
            "       (SELECT COUNT(*) FROM trials t WHERE t.asset_id = a.id) trials"
            "  FROM assets a WHERE a.owner_company_id = ? AND a.is_marketed = 0",
            (company_id,)):
        codes = development_codes(_blob(row))
        if len(codes) == 1:
            groups.setdefault(codes.pop(), []).append(row)

    out = []
    for code, rows in sorted(groups.items()):
        if len(rows) < 2:
            continue
        isotopes = {i for i in (_isotope(_blob(r)) for r in rows) if i}
        if len(isotopes) > 1:
            continue
        ranked = sorted(rows, key=lambda r: (bool(trial_mapping.reads_as_arm(
            r["generic_name"] or r["brand_name"] or "")), -r["trials"], -len(_blob(r)),
            r["id"]))
        out.append((ranked[0]["id"], [r["id"] for r in ranked[1:]], code))
    return out


def _fold_one_per_asset(conn, survivor_id: int, loser_id: int) -> None:
    """Settle the tables that hold exactly one row per asset, before the generic move.

    ``patent_challenges`` is UNIQUE(asset_id): one row saying when a generic first
    challenged the product. Two formulations of one drug are challenged separately, so a
    merge has to choose, and the generic move keeps whichever row the survivor happened to
    hold. That is not a spelling choice, it is a date: across seventeen products it put the
    first Paragraph IV later than the truth, Ozempic by two and a half years and Nexium by
    eight. The earliest is the fact, so the earliest is kept.
    """
    rows = conn.execute(
        "SELECT asset_id, first_submission FROM patent_challenges"
        "  WHERE asset_id IN (?, ?)", (survivor_id, loser_id)).fetchall()
    dates = sorted(r["first_submission"] for r in rows if r["first_submission"])
    if not dates:
        return
    holder = survivor_id if any(r["asset_id"] == survivor_id for r in rows) else loser_id
    conn.execute("UPDATE patent_challenges SET first_submission = ? WHERE asset_id = ?",
                 (dates[0], holder))


def _absorb(conn, survivor_id: int, loser_id: int) -> int:
    """Move everything keyed to the loser onto the survivor and delete the empty row."""
    # An application number is how a marketed product is looked up, so a folded row would
    # be recreated by the next openFDA or Orange Book refresh and the merge would undo
    # itself daily. The number is recorded against the survivor instead, which stops the
    # churn and keeps a fact worth having: which applications make up one product.
    code = conn.execute("SELECT internal_code FROM assets WHERE id = ?",
                        (loser_id,)).fetchone()
    if code and code[0]:
        conn.execute(
            "INSERT INTO asset_aliases (internal_code, asset_id, note)"
            " VALUES (?, ?, 'absorbed by merge') ON CONFLICT(internal_code)"
            " DO UPDATE SET asset_id = excluded.asset_id", (code[0], survivor_id))
    _fold_one_per_asset(conn, survivor_id, loser_id)
    moved = conn.execute("UPDATE trials SET asset_id = ? WHERE asset_id = ?",
                         (survivor_id, loser_id)).rowcount
    # A readout linked to one of the loser's indication pairs points at a row the loop
    # below deletes wherever the survivor holds the same pair. Osavampator and its code
    # NBI-1065845 each carried major depression with a readout on it, and the delete
    # failed the foreign key and stopped the whole merge. The readout follows to the
    # survivor's pair for the same disease, which is the same fact.
    conn.execute(
        """UPDATE catalysts SET asset_indication_id = (
               SELECT keep.id FROM asset_indications keep
                 JOIN asset_indications gone ON gone.id = catalysts.asset_indication_id
                WHERE keep.asset_id = ? AND keep.indication_id = gone.indication_id
                  AND COALESCE(keep.region, '') = COALESCE(gone.region, ''))
            WHERE asset_indication_id IN (
               SELECT gone.id FROM asset_indications gone
                 JOIN asset_indications keep ON keep.asset_id = ?
                  AND keep.indication_id = gone.indication_id
                  AND COALESCE(keep.region, '') = COALESCE(gone.region, '')
                WHERE gone.asset_id = ?)""", (survivor_id, survivor_id, loser_id))
    # Anything else keyed to the losing row follows the trials, so the delete cannot
    # orphan a mapping or break a foreign key. Where the survivor already holds the same
    # key, the move is skipped and the duplicate dropped: it is the same fact recorded
    # twice, and the copy kept is the one on the row that survives.
    for table, column in assets_util.referring_columns(conn):
        if table == "trials":
            continue                      # already moved, and counted, above
        if table == "assets":
            # The assets table points at itself: molecule grouping names the head of
            # each molecule, and a head can be the row that gets absorbed. The pointer
            # follows the merge like every other reference, but nothing is deleted
            # here, because the rows holding it are live assets that merely named the
            # loser. The loser's own row goes at the end of this function.
            conn.execute(
                f"UPDATE assets SET {column} = ? WHERE {column} = ? AND id <> ?",
                (survivor_id, loser_id, loser_id))
            continue
        conn.execute(f"UPDATE OR IGNORE {table} SET {column} = ? WHERE {column} = ?",
                     (survivor_id, loser_id))
        # Whatever would not move collided with a row the survivor already holds, so it
        # is the same fact twice and the survivor's copy is kept. Counted rather than
        # dropped in silence, because that is how a real loss would look too.
        stuck = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} = ?",
                             (loser_id,)).fetchone()[0]
        if stuck:
            DROPPED[table] = DROPPED.get(table, 0) + stuck
        conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (loser_id,))
    # The readers' tables name an asset without a foreign key, so the loop above never saw
    # them. Ianalumab's derived row was folded into Khondaya on 2026-12-18 and the approval
    # read three days before stayed on the row that was gone. The dated records
    # (gate_calls, assumption_edits) are left as they were written.
    for table in READ_TABLES:
        try:
            conn.execute(f"UPDATE {table} SET asset_id = ? WHERE asset_id = ?",
                         (survivor_id, loser_id))
        except sqlite3.OperationalError:
            continue                      # a book from before the table
    conn.execute("DELETE FROM assets WHERE id = ?", (loser_id,))
    return moved


READ_TABLES = ("regulatory_events", "trial_readouts")

PROGRAMME_NAMES = (pathlib.Path(__file__).resolve().parent.parent
                   / "data" / "programme_names.csv")


def name_programmes(conn, path=None) -> dict:
    """Give a derived programme the INN its company files it under. Returns counts.

    A derived row takes the shortest spelling a study used, and the registry often never
    uses the INN at all: Praxis files relutrigine as "1.0mg/kg/day PRAX-562" and
    "PRAX-562", ulixacaltamide as "60 mg ulixacaltamide", and misspells vormatrigine as
    "vormatrogine". A seed, a decision date and an exclusivity row all join on the name,
    so the programme answers to its INN only where a row of ``data/programme_names.csv``
    says so, each with the filing that gives the name.

    Three guards. Only an unmarketed row is renamed, since a product's name is its label's.
    The row must be the one asset of its company answering to ``name`` as its generic, its
    code or an alias, so a spelling two rows share renames neither. And where another row
    already carries the INN nothing is renamed: two rows of one molecule are a fold, which
    is data/asset_alias_map.csv's job. The old spelling is kept as a curated alias, so
    trial mapping still binds it and the derivation never makes the row again.

    Idempotent: a row already carrying its INN is left alone.
    """
    source = pathlib.Path(path) if path else PROGRAMME_NAMES
    out = {"renamed": 0, "skipped": []}
    if not source.exists():
        return out
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(
            line for line in handle if not line.lstrip().startswith("#")))
    for row in rows:
        ticker = (row.get("ticker") or "").strip().upper()
        name = (row.get("name") or "").strip()
        inn = (row.get("inn") or "").strip()
        if not (ticker and name and inn):
            continue
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()
        if company is None:
            out["skipped"].append((ticker, name, "no such company"))
            continue
        holders = [r["id"] for r in conn.execute(
            "SELECT id FROM assets WHERE owner_company_id = ?"
            "   AND LOWER(TRIM(COALESCE(generic_name, ''))) = LOWER(?)",
            (company["id"], inn))]
        hits = {r["id"]: r for r in conn.execute(
            """SELECT a.id, a.generic_name, a.is_marketed FROM assets a
                WHERE a.owner_company_id = ?
                  AND (LOWER(TRIM(COALESCE(a.generic_name, ''))) = LOWER(?)
                       OR LOWER(TRIM(COALESCE(a.internal_code, ''))) = LOWER(?)
                       OR a.id IN (SELECT asset_id FROM asset_aliases
                                    WHERE LOWER(TRIM(internal_code)) = LOWER(?)))""",
            (company["id"], name, name, name))}
        if len(hits) != 1:
            out["skipped"].append((ticker, name, f"{len(hits)} rows answer to the name"))
            continue
        asset = next(iter(hits.values()))
        if asset["is_marketed"]:
            out["skipped"].append((ticker, name, "a marketed product keeps its own name"))
            continue
        if holders == [asset["id"]]:
            continue                        # already named
        if holders:
            out["skipped"].append((ticker, name, f"another row already carries {inn}"))
            continue
        old = (asset["generic_name"] or "").strip()
        if old:
            conn.execute(
                "INSERT INTO asset_aliases (internal_code, asset_id, note) VALUES (?, ?, ?)"
                " ON CONFLICT(internal_code) DO UPDATE SET asset_id = excluded.asset_id,"
                "   note = excluded.note",
                (old, asset["id"],
                 f"curated: the registry's spelling of {inn} (data/programme_names.csv)"))
        conn.execute("UPDATE assets SET generic_name = ?, updated_at = datetime('now')"
                     " WHERE id = ?", (inn, asset["id"]))
        out["renamed"] += 1
    return out


def merge(db_path=None) -> dict:
    """Both passes: derived into marketed, then derived rows that share a code."""
    conn = db.get_connection(db_path)
    DROPPED.clear()
    merged = moved = by_code = 0
    try:
        companies = [r["id"] for r in conn.execute("SELECT id FROM companies")]
        for company_id in companies:
            for derived_id, marketed_id in find_duplicates(conn, company_id):
                moved += _absorb(conn, marketed_id, derived_id)
                merged += 1
        # After the marketed pass, so a row that belongs to an approved product is folded
        # there rather than into a sibling derived row that is about to disappear.
        for company_id in companies:
            for survivor_id, losers, code in find_code_duplicates(conn, company_id):
                for loser_id in losers:
                    moved += _absorb(conn, survivor_id, loser_id)
                    merged += 1
                    by_code += 1
                # The code identified the merge, so it is written down. Every one of these
                # rows was derived from a trial's intervention name and carries no code of
                # its own, which is what let the duplicate form in the first place.
                conn.execute(
                    "UPDATE assets SET internal_code = COALESCE(internal_code, ?),"
                    "  updated_at = datetime('now') WHERE id = ?", (code, survivor_id))
        # Last, because it folds an unidentified row into an identified one and the two
        # passes above can leave a fresh pair behind.
        by_brand = 0
        for company_id in companies:
            for survivor_id, losers in find_brand_duplicates(conn, company_id):
                for loser_id in losers:
                    moved += _absorb(conn, survivor_id, loser_id)
                    merged += 1
                    by_brand += 1
        by_alias = 0
        # A programme's INN before the hand-kept aliases, so an alias row can name the
        # programme by its INN on a database rebuilt from scratch, where the derived row
        # still carries the registry's spelling until this runs.
        named = name_programmes(conn)["renamed"]
        # The hand-kept names first, so an override applies on a database rebuilt from
        # scratch rather than only where someone remembered to write the row.
        programme_alias.load_curated(conn)
        # A row whose own name is an alias of another asset. The filing pass writes
        # those aliases, and an analyst writes the ones no filing gives up, so this is
        # also the path a curated override takes: name the programme against the product
        # and the row folds on the next run.
        for loser_id, survivor_id in find_alias_duplicates(conn):
            moved += _absorb(conn, survivor_id, loser_id)
            merged += 1
            by_alias += 1

        # A programme that turns out to be a product already sold, linked by the way the
        # company introduces it in its own filings. Before the formulation pass, so the
        # trials land on the row that pass will keep.
        for link in programme_alias.find_links(conn):
            moved += _absorb(conn, link["marketed_id"], link["programme_id"])
            # The programme name is recorded against the product, or the next refresh
            # derives the pipeline row again from the same intervention and the merge
            # undoes itself.
            conn.execute(
                "INSERT INTO asset_aliases (internal_code, asset_id, note)"
                " VALUES (?, ?, ?) ON CONFLICT(internal_code) DO UPDATE SET"
                "   asset_id = excluded.asset_id",
                (link["code"], link["marketed_id"],
                 f"development name of {link['brand']}, from the filings"))
            merged += 1
            by_alias += 1

        # One product filed under several application numbers. Last, so the passes above
        # have already settled which row is the product.
        by_formulation = 0
        for company_id in companies:
            for survivor_id, losers in find_formulation_duplicates(conn, company_id):
                for loser_id in losers:
                    moved += _absorb(conn, survivor_id, loser_id)
                    merged += 1
                    by_formulation += 1
        conn.commit()
    finally:
        conn.close()
    return {"merged": merged, "trials_moved": moved, "by_code": by_code,
            "by_brand": by_brand, "by_formulation": by_formulation,
            "by_alias": by_alias, "named": named,
            "duplicate_rows_collapsed": dict(DROPPED)}
