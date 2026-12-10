"""The sponsor names a company acquired, so its bought pipeline reads as its own.

Lilly acquired eight companies in the first half of 2026. None of their studies appear
under Lilly in ClinicalTrials.gov, because the registry lists a study under the sponsor
who registered it and that record is updated late or never: Centessa still sponsors six
studies in its own name months after the deal closed.

The deals table already holds those names, so the trial fetches ask for them too. Only
acquisitions count. A licensing deal moves rights to one compound and leaves the trials
with the licensor, so treating a licensing counterparty as a sponsor would take another
company's pipeline and file it here.

Four guards, because a counterparty name is free text read off a headline. A name that is
one short word is refused, since "Engage" or "Firefly" as a lead sponsor matches things
that have nothing to do with the deal. A headline is believed only when it names this
company before the company bought: the news search for Structure Therapeutics returned
"BioMarin acquires Amicus Therapeutics" and "Day One Completes Acquisition of Mersana
Therapeutics", an older parser filed both as Structure's acquisitions, and every active
Amicus, Mersana and Vidya study was then fetched as Structure's pipeline. A study is only
kept when the registry's own lead sponsor begins with the name searched for, because a
company registers its studies in its own name and a name found inside another sponsor's
("University of Connecticut", "Belun Technology Company") is a coincidence. And the
studies already filed through a name these guards now refuse are moved to the company
that did buy the sponsor, or released when no company in the universe did
(``release``).

A product purchase is not an acquisition of the seller. Axsome bought Sunosi from Jazz in
2022, and the ledger row naming Jazz as the counterparty made Jazz read as a company
Axsome bought: from 2026-11-30 the fetches filed Jazz's studies and FDA applications as
Axsome's, and Rylaze, Xywav, Xyrem, Epidiolex, Ziihera, Zepzelca and Jazz's pipeline
appeared on Axsome's book. A ledger row marked ``purchase = product`` keeps its seller
out of every search, and ``release`` takes back what the seller's name brought: its
studies, and the asset rows that came only with them (``_retire_sellers_assets``).
"""

from __future__ import annotations

import datetime as dt
import json
import re

import assets_util
import company_names
import ctgov
import db
import pending_acquisitions
import acquisitions
import trial_mapping

# How far back to look. An old acquisition has had its registry records moved across, so
# asking for it costs a request and returns the acquirer's own studies twice.
WITHIN_DAYS = 1825          # five years


# Words that mark a headline rather than a company. A counterparty is read off a
# headline, and a headline runs on: "Ouro Medicines to further expand" and "Tubulis
# adding potentially best-in-class antibody-drug" both arrived as company names, and
# the first of them is malformed enough that the registry answers 400 to it.
_HEADLINE_WORDS = {
    "to", "and", "with", "for", "in", "on", "as", "by", "after", "ahead", "adding",
    "expand", "further", "strengthen", "advance", "boost", "maximize", "maximise",
    "potentially", "best", "class", "deal", "buy", "buyout", "stake", "shares",
    # "Sanofi's Deal To Buy Biotech Firm Is Just What The Doctor Ordered" (2026-11-24)
    # arrived with the counterparty "Is Just What", which named Sanofi first, carried no
    # rumour word and was three words long, so every guard passed it and the registry
    # was asked for a sponsor of that name.
    "is", "just", "what",
}
MAX_WORDS = 4          # a company name is short; a headline is not

# A word the whole industry shares. Alone it is not a company, it is the noun half of a
# thousand of them, and the registry's lead-sponsor query matches on substring: a search
# for "Therapeutics" returns MediLink, Abbisko, Juncell, Corcept, Mirati and Cullinan,
# and every one of their studies was then filed under Pfizer. That single word put 1,394
# other sponsors' trials on Pfizer's pipeline and made it read ten times any peer. A
# place name does the same for a university: "Massachusetts" finds Massachusetts General.
_INDUSTRY_WORDS = {
    "therapeutics", "pharmaceuticals", "pharmaceutical", "pharma", "biosciences",
    "bioscience", "biotechnology", "biotechnologies", "biotech", "biopharma",
    "biopharmaceuticals", "sciences", "science", "medicines", "medicine", "health",
    "healthcare", "laboratories", "labs", "oncology", "diagnostics", "genomics",
    "bio", "inc", "corp", "corporation", "ltd", "limited", "plc", "holdings", "group",
}
# "J&J to acquire Connecticut biotech" filed Connecticut as the company J&J bought, and
# the University of Connecticut's studies became six Johnson & Johnson programmes.
_PLACE_WORDS = {
    "massachusetts", "california", "texas", "boston", "cambridge", "london",
    "connecticut",
    # 'AstraZeneca buys St. Louis vaccine startup Omniose' stored the city as the company
    # bought, and every St. Louis University study came in under AstraZeneca.
    "st", "saint", "louis",
}
# A headline that reports an offer, talks or a rumour reports no deal. 'AstraZeneca said
# to offer $10B to acquire Rhythm, analysts whisper of a bidding war' was stored as an
# acquisition and put Rhythm's own trials under AstraZeneca with no agreement filed.
_RUMOUR_WORDS = {
    "said", "offer", "offers", "offered", "bid", "bids", "talks", "considering",
    "considers", "explores", "exploring", "weighs", "weighing", "whisper", "whispers",
    "rumour", "rumor", "rumoured", "rumored", "mulls", "eyes", "approach", "approached",
}
_GENERIC_ALONE = _INDUSTRY_WORDS | _PLACE_WORDS


def _plausible(name: str, generic=None) -> bool:
    """Whether a counterparty name is specific enough to search a registry with."""
    generic = _GENERIC_ALONE if generic is None else generic
    name = (name or "").strip()
    if len(name) < 8:
        return False
    words = name.split()
    if len(words) > MAX_WORDS:
        return False
    if any(w.lower().strip(",.") in _HEADLINE_WORDS for w in words):
        return False
    # A name that is only industry words names no company: "Therapeutics" on its own,
    # or "Bio Sciences". The registry matches on substring, so one of these searches
    # returns every sponsor in the field.
    bare = [w.lower().strip(",.") for w in words]
    if all(w in generic for w in bare):
        return False
    # Two words is specific enough. One word has to be long: AtaiBeckley names one
    # company and Engage names a verb.
    return len(words) >= 2 or len(name) >= 10


def own_names(conn, ticker: str) -> set:
    """What a headline or the registry calls this company: its ticker, its legal name with
    and without the suffix, its first word, its press names and its registry sponsor."""
    row = conn.execute("SELECT name, ctgov_sponsor FROM companies WHERE ticker = ?",
                       (ticker.upper(),)).fetchone()
    if row is None:
        return set()
    legal = (row["name"] or "").strip()
    names = {ticker.upper(), legal, company_names.bare(legal),
             *company_names.press_names(ticker.upper(), legal)}
    first = company_names.bare(legal).split()[0] if legal else ""
    if len(first) >= 4 and first.lower() not in _GENERIC_ALONE:
        names.add(first)
    names |= {p.strip() for p in (row["ctgov_sponsor"] or "").split("|") if p.strip()}
    return {n for n in names if n}


def _first(text: str, names) -> int | None:
    """Where the earliest of these names starts in the text, as a whole word."""
    hits = [m.start() for n in names if n
            for m in [re.search(rf"(?<![\w&-]){re.escape(n.lower())}(?![\w&-])", text)]
            if m]
    return min(hits) if hits else None


def names_acquirer(quote: str, names, counterparty: str) -> bool:
    """Whether a headline names this company before the company it bought.

    "BioMarin acquires Amicus Therapeutics" is BioMarin's deal whoever searched for it,
    "Lilly buys AtaiBeckley to challenge J&J" is not Johnson & Johnson's, and "Crystal
    Crop Protection acquires Ethoxysulfuron assets from Bayer AG" names Bayer as the
    seller. The acquirer leads an acquisition headline; a company named after the target,
    or not at all, did not buy it.
    """
    text = (quote or "").lower()
    own = _first(text, names)
    if own is None:
        return False
    party = (counterparty or "").strip()
    target = _first(text, [party, company_names.bare(party),
                           party.split()[0] if party else ""])
    return target is None or own < target


def _acquisitions(conn, ticker: str, today=None) -> list:
    today = today or dt.date.today()
    cutoff = (today - dt.timedelta(days=WITHIN_DAYS)).isoformat()
    return conn.execute(
        """
        SELECT d.counterparty, d.quote, d.accession, d.is_curated FROM deals d
          JOIN companies c ON c.id = d.company_id
         WHERE c.ticker = ? AND d.deal_type = 'acquisition'
           AND d.counterparty IS NOT NULL
           AND COALESCE(d.event_date, '') >= ?
        """, (ticker.upper(), cutoff)).fetchall()


def _trusted(row, names) -> bool:
    """A deal this company's own filing states, one the analyst entered, or a headline
    that names this company as the buyer."""
    if row["accession"] or row["is_curated"]:
        return True
    said = {w.lower().strip(",.;:'\"()") for w in (row["quote"] or "").split()}
    if said & _RUMOUR_WORDS:
        return False
    return names_acquirer(row["quote"], names, row["counterparty"])


def sellers_of(ticker: str, ledger_path=None) -> list:
    """The companies this one bought a product from and did not buy (the ledger's rows
    marked ``purchase = product``), less any it also bought outright, which a company
    row of the ledger says."""
    bought = acquisitions.targets(ticker, ledger_path)
    return [r["target"] for r in acquisitions.product_purchases(ticker, ledger_path)
            if not any(acquisitions.same_target(r["target"], b) for b in bought)]


def _is_seller(name: str, sellers) -> bool:
    return any(acquisitions.same_target(name or "", s) for s in sellers)


def _held_pending(ticker: str, pending_path=None) -> list:
    """The companies whose products the book holds in this one's name before the deal
    has closed (``data/pending_acquisitions.csv``).

    A row there is the decision already taken and written down with its filing, so it
    needs no headline to vouch for it. It still has to be a name a registry can be
    searched with, which is why the register names the target in full.

    Sanofi agreed to buy Insmed on 2026-11-23. The headline the deals table kept was a
    report from four days earlier that Sanofi was "considering a deal", which the rumour
    guard refuses, and the day's own headline parsed its counterparty as "Is Just What".
    So for three days the book showed the deal as news and held none of Insmed's
    products or studies.
    """
    return [r["target"] for r in pending_acquisitions.for_company(ticker, pending_path)
            if _plausible(r["target"])]


def for_company(db_path=None, ticker: str = "", today=None, pending_path=None,
                ledger_path=None) -> list:
    """Every company this one has acquired recently, by the name it traded under, the
    names its targets register their studies under (``ledger_path``, the acquisition
    ledger), and every company it has agreed to buy whose products the book already
    holds for it."""
    conn = db.get_connection(db_path)
    try:
        names = own_names(conn, ticker)
        rows = _acquisitions(conn, ticker, today)
    finally:
        conn.close()
    # A seller of a product is not a company this one bought, however the deals table
    # files the deal: the ledger writes the Sunosi purchase into it as a curated
    # acquisition of "Jazz Pharmaceuticals plc", and a wire may carry it as one too.
    sellers = sellers_of(ticker, ledger_path)
    found = [r["counterparty"].strip() for r in rows
             if _plausible(r["counterparty"]) and _trusted(r, names)
             and not _is_seller(r["counterparty"], sellers)]
    # The names a bought company registers its studies under where they are not its own
    # (data/acquisitions.csv): Beckley Psytech's for AtaiBeckley, Zomagen's for Ventyx.
    registered = [n for n in acquisitions.sponsor_names(ticker, ledger_path)
                  if _plausible(n)]
    # The ledger's own targets, read from the file: the deals table holds them only
    # after a refresh has loaded the ledger, which it does after the studies are fetched.
    cutoff = ((today or dt.date.today()) - dt.timedelta(days=WITHIN_DAYS)).isoformat()
    ledger = [n.strip() for n in acquisitions.targets(ticker, ledger_path, cutoff)
              if _plausible(n)]
    return sorted(dict.fromkeys(found + ledger + registered
                                + _held_pending(ticker, pending_path)))


def _searched_before(conn, ticker: str, today=None, ledger_path=None) -> list:
    """Every name a fetch may have searched for this company under the older rules: any
    acquisition counterparty, believed or not, that was not an industry word alone, and
    every seller of a product it bought, which the ledger made a search name."""
    names = {r["counterparty"].strip() for r in _acquisitions(conn, ticker, today)
             if _plausible(r["counterparty"], _INDUSTRY_WORDS)}
    # A seller is matched by its name without the suffix as well: the ledger says
    # "Jazz Pharmaceuticals plc" and the registry "Jazz Pharmaceuticals".
    for seller in sellers_of(ticker, ledger_path):
        bare = company_names.bare(seller)
        names |= {n.strip() for n in (seller, bare)
                  if len(n.strip()) >= 4
                  and not all(w.lower().strip(",.") in _GENERIC_ALONE for w in n.split())}
    return sorted(names)


def _lead_starts(lead: str, name: str) -> bool:
    lead, core = (lead or "").lower().strip(), company_names.bare(name).lower()
    if not core or not lead.startswith(core):
        return False
    rest = lead[len(core):]
    return not rest or not (rest[0].isalnum())


def sponsored_by(study: dict, names) -> str | None:
    """The searched name the registry agrees sponsored this study, or None.

    The query matches loosely, so the answer is checked against the study's own lead
    sponsor: a search for "Ajax Therapeutics" that returns a study led by someone else
    has found a coincidence, not an acquisition. The lead sponsor must begin with the
    name, since a company registers in its own name ("Centessa Pharmaceuticals (UK)
    Limited") and a name inside another sponsor's is someone else's study.
    """
    lead = (((study.get("protocolSection") or {}).get("sponsorCollaboratorsModule")
             or {}).get("leadSponsor") or {}).get("name") or ""
    for name in names:
        if _lead_starts(lead, name):
            return lead
    return None


def _own_terms(conn, ticker: str) -> list:
    row = conn.execute("SELECT ctgov_sponsor FROM companies WHERE ticker = ?",
                       (ticker,)).fetchone()
    value = (row["ctgov_sponsor"] or "").strip() if row else ""
    terms = [p.strip() for p in value.split("|") if p.strip()]
    if not terms and ctgov.SPONSOR_LEAD.get(ticker):
        terms = [ctgov.SPONSOR_LEAD[ticker]]
    return terms


def misfiled(db_path=None, today=None, ledger_path=None) -> list:
    """The studies a company holds through an acquired name the guards now refuse.

    A study is misfiled when its lead sponsor contains a name this company's fetch may
    have searched, does not begin with any name it still searches, and is not led under
    the company's own registry name. Each comes with the one other company whose
    acquisition it is, or None when no company in the universe bought that sponsor.
    """
    conn = db.get_connection(db_path)
    try:
        companies = [dict(r) for r in conn.execute(
            "SELECT id, ticker FROM companies ORDER BY ticker")]
        accepted = {c["id"]: for_company(db_path, c["ticker"], today,
                                         ledger_path=ledger_path) for c in companies}
        out = []
        for company in companies:
            before = _searched_before(conn, company["ticker"], today, ledger_path)
            if not before:
                continue
            terms = [t.lower() for t in _own_terms(conn, company["ticker"])]
            keep = accepted[company["id"]]
            for table in ("trials", "completed_trials"):
                for row in conn.execute(
                        f"SELECT nct_id, lead_sponsor, asset_id FROM {table}"
                        "  WHERE sponsor_company_id = ?", (company["id"],)):
                    lead = row["lead_sponsor"] or ""
                    low = lead.lower()
                    if not any(n.lower() in low for n in before):
                        continue
                    if any(t and t in low for t in terms):
                        continue
                    if any(_lead_starts(lead, n) for n in keep):
                        continue
                    owners = [c for c in companies if c["id"] != company["id"]
                              and any(_lead_starts(lead, n) for n in accepted[c["id"]])]
                    out.append({"table": table, "nct_id": row["nct_id"],
                                "lead_sponsor": lead, "asset_id": row["asset_id"],
                                "from_id": company["id"], "from": company["ticker"],
                                "to_id": owners[0]["id"] if len(owners) == 1 else None,
                                "to": owners[0]["ticker"] if len(owners) == 1 else None})
        return out
    finally:
        conn.close()


def release(db_path=None, today=None, ledger_path=None) -> dict:
    """Move each misfiled study to the company that bought its sponsor, or release it.

    Run after the trials are fetched and before the pipeline is derived, like the
    seller-kept programmes. A moved or released study loses its asset too, so the mapping
    that follows binds it under its rightful sponsor or not at all. Where the sponsor is
    the seller of a product this company bought, the asset rows that came with the
    seller's studies go as well (``_retire_sellers_assets``). Snapshotted first.
    Idempotent: a moved study is no longer under a name its holder refuses.
    """
    moves = misfiled(db_path, today, ledger_path)
    if not moves:
        return {"moved": 0, "released": 0, "retired": 0}
    conn = db.get_connection(db_path)
    try:
        by_company: dict[str, list] = {}
        for move in moves:
            by_company.setdefault(move["from"], []).append(
                {k: move[k] for k in ("table", "nct_id", "lead_sponsor", "asset_id", "to")})
        for ticker, rows in sorted(by_company.items()):
            conn.execute(
                "INSERT INTO snapshots (source, entity_type, entity_key, payload)"
                " VALUES ('acquired_sponsors', 'company', ?, ?)",
                (ticker, json.dumps({"misfiled": rows})))
        for move in moves:
            conn.execute(
                f"UPDATE {move['table']} SET sponsor_company_id = ?, asset_id = NULL"
                "  WHERE nct_id = ?", (move["to_id"], move["nct_id"]))
        retired = _retire_sellers_assets(conn, moves, ledger_path)
        conn.commit()
    finally:
        conn.close()
    moved = sum(1 for m in moves if m["to_id"])
    return {"moved": moved, "released": len(moves) - moved, "retired": retired}


def _bought(asset: dict, purchases: list) -> bool:
    """Whether an asset row is a product the ledger says this company bought: any of its
    names answers to a name in a product row's ``asset`` ("Sunosi (solriamfetol)",
    "balipodect (TAK-063, AXS-20)")."""
    wanted: set = set()
    for row in purchases:
        for part in re.split(r"[;,()]", row.get("asset") or ""):
            wanted |= trial_mapping.aliases(part)
    names: set = set()
    for spelling in (asset["brand_name"], asset["generic_name"], asset["internal_code"]):
        names |= trial_mapping.aliases(spelling or "")
    return bool(wanted & names)


def _nullable(conn, table: str, column: str) -> bool:
    """Whether a column takes a null: not NOT NULL and not the rowid."""
    return not any(c[1] == column and (c[3] or c[5])
                   for c in conn.execute(f'PRAGMA table_info("{table}")'))


def _referrers(conn, target: str) -> list:
    """(table, column) for every foreign key in the schema that points at ``target``."""
    out = []
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
        for fk in conn.execute(f'PRAGMA foreign_key_list("{name}")'):
            if fk[2] == target and (fk[4] or "id") == "id":
                out.append((name, fk[3]))
    return sorted(set(out))


def _retire_sellers_assets(conn, moves: list, ledger_path=None) -> int:
    """Remove the asset rows a product seller's studies brought onto the buyer's book.

    The studies are released above; an asset row cannot be, since every asset has an
    owner. An asset goes when one of its studies was led by the seller, no study the
    company still holds is bound to it, it is not the product the company bought, and
    nothing an analyst wrote rests on it (an assumption, a revenue line, a pinned
    study, a note, an override, a curated catalyst or a hand resolution). Its own
    properties go with it (approvals, labels, exclusivities, codes, indications) and the
    derived catalysts on it or on the released studies; a study that points at it keeps
    its registry record and loses the link. Every removed row is snapshotted first.

    Axsome's 17 Jazz rows (Rylaze to JZP898, 2026-12-08) are the case. A seller's
    product the company does not hold through a study (an approval found by the old
    manufacturer search alone) is not reached here and stays to be read by hand.
    """
    by_company: dict = {}
    for move in moves:
        by_company.setdefault((move["from_id"], move["from"]), []).append(move)
    retired = 0
    for (company_id, ticker), rows in by_company.items():
        purchases = acquisitions.product_purchases(ticker, ledger_path)
        sellers = sellers_of(ticker, ledger_path)
        if not sellers:
            continue
        from_seller = [m for m in rows
                       if any(_lead_starts(m["lead_sponsor"], n) for n in sellers)]
        candidates = sorted({m["asset_id"] for m in from_seller if m["asset_id"]})
        released = [m["nct_id"] for m in from_seller]
        for asset_id in candidates:
            asset = conn.execute("SELECT * FROM assets WHERE id = ? AND owner_company_id = ?",
                                 (asset_id, company_id)).fetchone()
            if asset is None or _bought(dict(asset), purchases):
                continue
            held = any(conn.execute(
                f"SELECT 1 FROM {table} WHERE asset_id = ? AND sponsor_company_id = ?",
                (asset_id, company_id)).fetchone()
                for table in ("trials", "completed_trials"))
            analysed = any(conn.execute(sql, (asset_id,)).fetchone() for sql in (
                "SELECT 1 FROM assumptions WHERE asset_id = ?",
                "SELECT 1 FROM asset_revenue WHERE asset_id = ?",
                "SELECT 1 FROM trial_asset_map WHERE asset_id = ?",
                "SELECT 1 FROM product_notes WHERE asset_id = ?",
                "SELECT 1 FROM asset_indication_overrides WHERE asset_id = ?",
                "SELECT 1 FROM catalysts WHERE asset_id = ? AND is_curated = 1",
                "SELECT 1 FROM catalysts c JOIN catalyst_resolutions r"
                "    ON r.catalyst_id = c.id"
                " WHERE c.asset_id = ? AND COALESCE(r.automated, 0) = 0"))
            if held or analysed:
                continue
            _retire(conn, dict(asset), ticker)
            retired += 1
        # The derived catalysts on a released study, whatever asset they named, unless
        # someone resolved one by hand.
        study = _catalyst_study(conn)
        derived = [r["id"] for nct in released for r in conn.execute(
            f"SELECT id FROM catalysts c WHERE {study} = ? AND company_id = ?"
            "   AND is_curated = 0 AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions r"
            "        WHERE r.catalyst_id = c.id AND COALESCE(r.automated, 0) = 0)",
            (nct, company_id))]
        if derived:
            kept: dict = {}
            _take(conn, "catalysts", "id", derived, kept)
            conn.execute(
                "INSERT INTO snapshots (source, entity_type, entity_key, payload)"
                " VALUES ('acquired_sponsors', 'company', ?, ?)",
                (ticker, json.dumps({"catalysts": kept}, default=str)))
    return retired


def _catalyst_study(conn) -> str:
    """The expression for the study a catalyst reads out. A derived catalyst's
    description opens with its NCT number; a book that has the ``nct_id`` column
    (migration 126) keeps it there as well."""
    columns = {c[1] for c in conn.execute("PRAGMA table_info(catalysts)")}
    lead = "substr(c.description, 1, 11)"
    return f"COALESCE(c.nct_id, {lead})" if "nct_id" in columns else lead


def _retire(conn, asset: dict, ticker: str) -> None:
    """Snapshot an asset and every row that points at it, then take it out."""
    payload: dict = {"asset": asset, "rows": {}}
    for table, column in assets_util.referring_columns(conn):
        if table == "assets":
            # Another row naming this one as the head of its molecule keeps its record.
            found = [dict(r) for r in conn.execute(
                "SELECT * FROM assets WHERE molecule_id = ? AND id <> ?",
                (asset["id"], asset["id"]))]
            if found:
                payload["rows"]["assets.molecule_id"] = found
                conn.execute("UPDATE assets SET molecule_id = NULL"
                             " WHERE molecule_id = ? AND id <> ?", (asset["id"], asset["id"]))
            continue
        _take(conn, table, column, [asset["id"]], payload["rows"])
    conn.execute(
        "INSERT INTO snapshots (source, entity_type, entity_key, payload)"
        " VALUES ('acquired_sponsors', 'asset', ?, ?)",
        (f"{ticker}:{asset['id']}", json.dumps(payload, default=str)))
    conn.execute("DELETE FROM assets WHERE id = ?", (asset["id"],))


_STUDIES = ("trials", "completed_trials")


def _take(conn, table: str, column: str, values: list, kept: dict) -> None:
    """Take the rows of ``table`` whose ``column`` is one of ``values`` off what they
    point at, keeping a copy of each in ``kept``. A study is a registry record mapped
    to the wrong row, so it stays and loses the link. Every other row is a property of
    what it points at (an approval, a label, a catalyst on the seller's study) and goes,
    and what points at it is taken first, so no foreign key is left dangling."""
    if not values:
        return
    marks = ", ".join("?" for _ in values)
    found = [dict(r) for r in conn.execute(
        f'SELECT * FROM "{table}" WHERE {column} IN ({marks})', values)]
    if not found:
        return
    kept.setdefault(f"{table}.{column}", []).extend(found)
    if table in _STUDIES and _nullable(conn, table, column):
        conn.execute(f'UPDATE "{table}" SET {column} = NULL WHERE {column} IN ({marks})',
                     values)
        return
    ids = [r["id"] for r in found if r.get("id") is not None]
    for child, child_column in _referrers(conn, table):
        _take(conn, child, child_column, ids, kept)
    conn.execute(f'DELETE FROM "{table}" WHERE {column} IN ({marks})', values)
