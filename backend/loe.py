"""Loss-of-exclusivity cliff.

For each marketed asset, LOE is the latest of its patent/exclusivity expiries. The
cliff counts products losing exclusivity per year, per company. There is no free
product-level revenue, so this is a count, not a revenue-weighted cliff, and biologics
coverage is partial (Purple Book). Both facts are labelled in the UI.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re
import sqlite3

import db
import loe_link
import marketing_status

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"

# The longest a US patent can protect a product: a twenty-year term (35 U.S.C. 154)
# plus at most five years of restoration for regulatory delay (35 U.S.C. 156(g)(6)).
# The compound patent is filed before approval, so a product approved more than this
# many years ago has no compound patent left whatever the books list.
MAX_PATENT_TERM_YEARS = 25

# How long after approval the Orange Book's silence means nothing is left rather than
# nothing published yet: five years of new chemical entity exclusivity and a patent term
# that rarely runs past the product's second decade on sale.
LAPSED_AFTER_YEARS = 14

HORIZON = 10  # number of upcoming years shown as columns


# Orphan exclusivity covers one orphan indication and lapses without the product losing
# anything, so counting it as a cliff overstates the wall. It is 97 of the biologics in
# the universe, which is enough to change the shape of the chart rather than nudge it.
NOT_A_CLIFF = ("orphan exclusivity",)


# A paediatric extension is the same patent plus six months, filed as the patent number
# with "*PED" after it. It is not a patent of its own and must not be read as one.
_PED_SUFFIX = "*PED"


CURATED_COMPOUND = DATA_DIR / "compound_patent.csv"


def curated_compound(conn, path=None) -> dict:
    """{asset_id: patent identifier} for the compound patents an analyst has written down.

    The Orange Book flags several patents per product as "drug substance" and never says
    which of them claims the molecule. Farxiga carries two, Ozempic six, Trikafta twelve.
    Taking the earliest is right for Farxiga, whose 6515117 is dapagliflozin, and wrong
    for Ozempic, whose earliest expires 2026-03-20 while semaglutide's own patent runs to
    2031-12-05. Taking the latest is the reverse. It cannot be derived from the book, so
    it is written down here or it is not claimed.
    """
    source = pathlib.Path(path) if path else CURATED_COMPOUND
    if not source.exists():
        return {}
    with source.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    out = {}
    for row in csv.DictReader(rows):
        ticker = (row.get("ticker") or "").strip().upper()
        brand = (row.get("brand") or "").strip()
        patent = (row.get("patent") or "").strip()
        if not (ticker and brand and patent):
            continue
        found = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND LOWER(TRIM(COALESCE(a.brand_name, a.generic_name)))
                      = LOWER(?) LIMIT 1""", (ticker, brand)).fetchone()
        if found:
            out[found["id"]] = patent
    return out


CURATED_DISCLOSED = DATA_DIR / "disclosed_loe.csv"
CMS_DESELECTIONS = DATA_DIR / "cms_deselections.csv"


def _period_end(stated: str) -> str:
    """The last day of the period a filing states: 2030 is 2030-12-31, 2026-12 is
    2026-12-31, a full date is itself. A table that gives a year has said the patent
    runs into that year, not that it ends on the first of it.

    A year alone and a December alone are then the same day, so the record keeps the
    period as stated beside the date (``stated``) and the forecast reads the two apart
    (``forecast.record_instant``): the year at its middle, the month on its last day."""
    import calendar
    parts = stated.strip().split("-")
    if len(parts) == 1:
        return f"{parts[0]}-12-31"
    if len(parts) == 2:
        year, month = int(parts[0]), int(parts[1])
        return f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"
    return stated.strip()


def curated_disclosed(conn, path=None) -> dict:
    """{asset_id: {date, stated, basis, note}} for exclusivity a filer states in its own
    10-K and an analyst has written down. Set outright, over the books.

    ``expired`` in place of a date is a filer saying generics or biosimilars are already
    on its US market without saying since when: BMS on Sprycel, Biogen on Tecfidera. The
    date is then None, a known loss with no year, and never a year made up for it."""
    source = pathlib.Path(path) if path else CURATED_DISCLOSED
    if not source.exists():
        return {}
    with source.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    out = {}
    for row in csv.DictReader(rows):
        ticker = (row.get("ticker") or "").strip().upper()
        brand = (row.get("brand") or "").strip()
        stated = (row.get("loe") or "").strip()
        if not (ticker and brand and stated):
            continue
        found = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND LOWER(TRIM(COALESCE(a.brand_name, a.generic_name)))
                      = LOWER(?) LIMIT 1""", (ticker, brand)).fetchone()
        if found:
            expired = stated.lower() == "expired"
            out[found["id"]] = {"date": None if expired else _period_end(stated),
                                "stated": stated,
                                "basis": (row.get("basis") or "").strip(),
                                "note": (row.get("note") or "").strip()}
    return out


def cms_deselections(conn, path=None) -> dict:
    """{asset_id: {date, stated, basis, note}} for drugs CMS has removed from Medicare
    price negotiation because a generic or biosimilar is being marketed.

    CMS deselects a drug only once FDA has approved the competing product and that
    product is on sale, so the determination is a dated finding by the payer that the
    market has opened. The date taken is the month of the determination, not the removal
    date, which is administrative.
    """
    source = pathlib.Path(path) if path else CMS_DESELECTIONS
    if not source.exists():
        return {}
    with source.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    out = {}
    for row in csv.DictReader(rows):
        ticker = (row.get("ticker") or "").strip().upper()
        brand = (row.get("brand") or "").strip()
        stated = (row.get("determination") or "").strip()
        if not (ticker and brand and stated):
            continue
        found = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND LOWER(TRIM(COALESCE(a.brand_name, a.generic_name)))
                      = LOWER(?) LIMIT 1""", (ticker, brand)).fetchone()
        if found:
            out[found["id"]] = {
                "date": _period_end(stated), "stated": stated,
                "basis": "CMS deselection, generic or biosimilar marketed",
                "note": (row.get("note") or "").strip()}
    return out


def compound_expiry(rows, identifier=None, extended=None) -> tuple:
    """(date, identifier) of the patent that holds the molecule, PED included.

    The rule and its order are ``compound_source``'s; this is the date and the patent
    without the reason, for callers that only want the date.
    """
    date, patent, _ = compound_source(rows, identifier, extended)
    return date, patent


def compound_source(rows, identifier=None, extended=None) -> tuple:
    """(date, identifier, how) of the patent that sets the date, PED included.

    ``identifier`` is the curated compound patent for this asset. Given one, that patent
    sets the date, extended by its own paediatric exclusivity where the book lists one:
    Farxiga's 6515117 expires 2025-10-04 and its "*PED" row runs to 2026-04-04, and April
    2026 is when generics could come. ``how`` is "curated".

    Without one this falls back to the latest drug substance patent, ``how``
    "substance". That is often a salt or a crystal form rather than the molecule.

    ``extended`` does not change the date; see ``molecule_patent``, which reads it. It is
    accepted here so a caller passes one set of facts to both.
    """
    dated = [r for r in rows if r["expiry_date"]]
    if identifier:
        own = _own(dated, identifier)
        if own:
            return max(r["expiry_date"] for r in own), identifier, "curated"
    substance = [r for r in dated if (r["patent_kind"] or "") == "substance"]
    if not substance:
        return None, None, None
    last = max(substance, key=lambda r: r["expiry_date"])
    return last["expiry_date"], last["identifier"] or None, "substance"


def _own(dated, patent):
    return [r for r in dated if (r["identifier"] or "").split(_PED_SUFFIX)[0] == patent]


def molecule_patent(rows, extended) -> tuple:
    """(date, identifier) of the patent the USPTO extended under 35 USC 156, PED included,
    or (None, None) where the asset lists none.

    Section 156 extends one patent per product and the holder extends the one claiming
    the molecule: all five curated compound patents are the extended patent. So this
    identifies the molecule patent the Orange Book's "drug substance" flag leaves
    ambiguous. A combination lists each component's extended patent; the latest is taken,
    since a generic of the combination needs every molecule free.

    It is the **floor** of the LOE range, not the date. Measured on 122 drugs whose first
    generic launch the FDA Paragraph IV list records (work/patents/BACKTEST.md), launch
    came a median 0.3 years after the extended patent and its paediatric extension, with
    a median error of 1.6 years and 44% within a year: later patents and settlements hold
    a generic off as often as not. On Rinvoq the extended patent reads 2033 where the
    latest substance patent reads 2036, and taking the floor as the date would move value
    on a rule that is typically a year and a half out.
    """
    dated = [r for r in rows if r["expiry_date"]]
    listed = {(r["identifier"] or "").split(_PED_SUFFIX)[0] for r in dated}
    hits = sorted(p for p in listed if p in (extended or ()))
    if not hits:
        return None, None
    return max((max(r["expiry_date"] for r in _own(dated, p)), p) for p in hits)


def latest_composition_patent(rows) -> tuple:
    """(date, identifier) of the latest drug substance or drug product patent, PED
    included, or (None, None). A use-only patent is left out: a generic can carve its
    use out of the label and launch on the rest, so it does not hold the product."""
    dated = [r for r in rows if r["expiry_date"]]
    kinds = {(r["identifier"] or "").split(_PED_SUFFIX)[0]: r["patent_kind"]
             for r in dated if r["patent_kind"]}
    held = [r for r in dated
            if kinds.get((r["identifier"] or "").split(_PED_SUFFIX)[0])
            in ("substance", "product")]
    if not held:
        return None, None
    last = max(held, key=lambda r: r["expiry_date"])
    return last["expiry_date"], (last["identifier"] or "").split(_PED_SUFFIX)[0]


# Bases that are a fact or a contract, not a reading of patents: a filer's own date, a
# settlement, a generic on sale, CMS finding one marketed. They have no range.
_SETTLED = ("10-k", "20-f", "disclos", "settle", "generic marketed", "cms deselection",
            "biosimilar")


def date_range(found: dict) -> dict | None:
    """Bear, base and bull LOE dates for one ``for_assets`` result, each with its reason.

    - **bear**: the molecule patent with its paediatric extension, where it is earlier
      than the base. Measured on 122 past launches (work/patents/BACKTEST.md), 9 of the
      99 with later patents launched before it.
    - **bull**: the latest drug substance or drug product patent, where later than the
      base. 2 of the 99 launched after the last qualifying patent.

    So the range held 89% of past launches. The base stays the valuation. A date that is a
    fact or a contract (``_SETTLED``) has no range, and neither does a product with
    nothing either side of its base.
    """
    base = found.get("date") if found else None
    if not base:
        return None
    basis = (found.get("basis") or "").lower()
    if any(word in basis for word in _SETTLED) or found.get("past"):
        return {"bear": base, "base": base, "bull": base,
                "why": "the date is a fact or a contract, not a reading of patents"}
    bear, bull = base, base
    bear_why = bull_why = "the base"
    if found.get("molecule_date") and found["molecule_date"] < base:
        bear = found["molecule_date"]
        bear_why = f"molecule patent {found.get('molecule_patent')}, extended under 35 USC 156"
    if found.get("latest_patent_date") and found["latest_patent_date"] > base:
        bull = found["latest_patent_date"]
        bull_why = f"latest substance or product patent {found.get('latest_patent')}"
    return {"bear": bear, "base": base, "bull": bull,
            "bear_why": bear_why, "bull_why": bull_why}


def extended_patents(conn) -> set:
    """The patent numbers the USPTO lists a term extension certificate for. Empty on a
    database from before the source, which leaves the substance rule in force."""
    try:
        return {r[0] for r in conn.execute(
            "SELECT patent FROM patent_term_extensions WHERE kind = 'certificate'")}
    except Exception:                       # noqa: BLE001 - no table yet
        return set()


def generic_launches(conn) -> dict:
    """{asset_id: first commercial marketing date} from the FDA Paragraph IV list.

    The list records when the first Paragraph IV filer began selling its generic: a
    launch that happened, not a patent that might fall. Matched exactly on the reference
    drug's NDA number against the asset's application, earliest strength first. An
    approval alone is not taken, since a settlement can hold an approved generic off the
    market for years: Eliquis's first generic was approved in December 2019 and is not
    sold.
    """
    try:
        rows = conn.execute(
            "SELECT a.id AS asset_id, MIN(p.first_marketing) AS launched"
            "  FROM paragraph_iv_list p JOIN assets a"
            "    ON a.internal_code = p.application_number"
            " WHERE p.first_marketing IS NOT NULL GROUP BY a.id").fetchall()
    except Exception:                       # noqa: BLE001 - no table yet
        return {}
    return {r["asset_id"]: r["launched"] for r in rows}


def for_assets(conn, asset_ids=None, exclude_orphan: bool = False,
               _follow_links: bool = True) -> dict:
    """{asset_id: {date, basis, identifier, past}} on one rule, for every caller.
    ``stated`` beside a date is the period a filer or CMS gave it as ("2026-12", "2028"),
    where the date is the last day of that period and not a day anyone named.

    Computed in Python from the rows rather than as an aggregate, because the compound
    patent is a curated patent number joined to its own paediatric extension and SQL that
    expresses that in every call site is SQL that drifts between them. One query, one
    rule, and the callers that used to take MAX(expiry_date) now agree with the ones
    that did not.

    ``exclude_orphan`` leaves out orphan exclusivity, which holds one indication and not
    the molecule. The cliff chart and the valuation scaffold exclude it, because counting
    it overstates the wall; the per-asset list keeps it and names it, because an analyst
    reading one product wants to see what the date rests on.
    """
    where, params = "", []
    if asset_ids is not None:
        ids = list(asset_ids)
        if not ids:
            return {}
        where = f" WHERE asset_id IN ({', '.join('?' for _ in ids)})"
        params = ids
    grouped: dict = {}
    for row in conn.execute(
            "SELECT asset_id, identifier, expiry_date, patent_kind, protection_type"
            f"  FROM exclusivities{where}", params):
        grouped.setdefault(row["asset_id"], []).append(row)

    curated = curated_compound(conn)
    extended = extended_patents(conn)
    floors = {r["asset_id"]: r for r in conn.execute(
        "SELECT asset_id, floor_year, loe_date, basis, disclosed_year FROM biologic_loe")}

    today = dt.date.today().isoformat()
    out = {}
    # An asset can carry a statutory floor or a filer's own biosimilar date without a
    # single Purple Book row: Tepezza's 10-K says 2032 and the book lists nothing. Iterating
    # the exclusivity rows alone dropped every such asset, so the floors are folded in.
    wanted = set(grouped) | {aid for aid in floors
                             if asset_ids is None or aid in set(asset_ids)}
    for asset_id in wanted:
        rows = grouped.get(asset_id, [])
        dated = [r for r in rows if r["expiry_date"]
                 and not (exclude_orphan
                          and (r["protection_type"] or "") in NOT_A_CLIFF)]
        latest = max((r["expiry_date"] for r in dated), default=None)
        basis = next((r["protection_type"] for r in sorted(
            dated, key=lambda r: r["expiry_date"], reverse=True)), None)
        compound, identifier, how = compound_source(rows, curated.get(asset_id),
                                                    extended)
        bio = floors.get(asset_id)
        disclosed = None
        if bio and bio["disclosed_year"] and bio["loe_date"]:
            disclosed = (bio["loe_date"], bio["basis"])
        date, why = effective(latest, basis, bio["floor_year"] if bio else None,
                              compound, disclosed=disclosed)
        if why == "compound patent" and how != "curated":
            why = "drug substance patent"
        floor_date, floor_patent = molecule_patent(rows, extended)
        ceiling_date, ceiling_patent = latest_composition_patent(rows)
        out[asset_id] = {"date": date, "basis": why, "identifier": identifier,
                         "past": bool(date and date < today),
                         "molecule_patent": floor_patent, "molecule_date": floor_date,
                         "latest_patent": ceiling_patent, "latest_patent_date": ceiling_date}

    requested = set(asset_ids) if asset_ids is not None else None
    today_date = dt.date.today()

    # What the filer states in its own 10-K sets the date outright, over everything the
    # books imply, and before the inferences and links below, which only fill a gap.
    stated_by_filer = set()
    for asset_id, stated in curated_disclosed(conn).items():
        if requested is not None and asset_id not in requested:
            continue
        stated_by_filer.add(asset_id)
        out[asset_id] = {**(out.get(asset_id) or {}),
                         "date": stated["date"], "identifier": None,
                         "past": stated["date"] is None or stated["date"] < today,
                         "basis": f"{stated['basis']} ({stated['stated']})",
                         # The period as the filer gave it, so a month alone is known
                         # from a year alone once both are stored on a last day.
                         "stated": stated["stated"] if stated["date"] else None,
                         "note": stated["note"] or None}

    # CMS removing a drug from price negotiation is the payer stating that a generic or
    # biosimilar is on sale. It can only pull a date earlier: a deselection proves the
    # market opened by then, and says nothing about a product CMS never selected.
    for asset_id, found in cms_deselections(conn).items():
        if requested is not None and asset_id not in requested:
            continue
        known = out.get(asset_id) or {}
        held = known.get("date")
        if known.get("past") and held is None:
            continue                      # already a loss with no date; nothing to add
        if held and held <= found["date"]:
            continue
        out[asset_id] = {**known, "date": found["date"], "identifier": None,
                         "past": found["date"] < today, "observed": True,
                         "basis": f"{found['basis']} ({found['stated']})",
                         "stated": found["stated"],
                         "note": found["note"] or None}

    # A generic on sale is the market opened, and like a deselection it can only pull a
    # date earlier. Januvia's first generic launched 2026-05-28 under the settlements
    # Merck disclosed, where the latest substance patent read 2026-11-24. It sits beneath
    # what the filer states: Revlimid's generics launched in March 2022 under volume
    # limits BMS negotiated, and BMS's 2026-01-31, when the limits end, is the cliff. A
    # loss the filer states with no date takes the launch as its date.
    for asset_id, launched in generic_launches(conn).items():
        if requested is not None and asset_id not in requested:
            continue
        known = out.get(asset_id) or {}
        held = known.get("date")
        if asset_id in stated_by_filer and held:
            continue
        if held and held <= launched:
            continue
        out[asset_id] = {**known, "date": launched, "identifier": None,
                         "past": launched < today, "observed": True, "stated": None,
                         "basis": f"generic marketed ({launched}, FDA Paragraph IV list)"}

    # Two inferences from silence, run before links so a holder carries what they give.
    # Each establishes that exclusivity is gone and not when it went, so each records a
    # past loss with no date: printing the approval year as the cliff put Crestor's
    # generics in 2003 when they came in 2016.
    where, params = "", []
    if requested is not None:
        where = f" AND asset_id IN ({', '.join('?' for _ in requested)})"
        params = list(requested)
    try:
        listings = conn.execute(
            "SELECT asset_id, approval_date FROM orange_book_listings"
            " WHERE live_rows = 0" + where, params).fetchall()
    except Exception:          # a database from before the listings table
        listings = []
    # The book lists every unexpired patent an NDA holder has submitted, so silence on a
    # product approved long enough ago means nothing is left. On a recent approval it
    # means nothing published yet: Prezcobix's 2026 NDA lists nothing and is not generic.
    old_enough = today_date.replace(year=today_date.year - LAPSED_AFTER_YEARS).isoformat()
    for row in listings:
        known = out.get(row["asset_id"]) or {}
        if known.get("date") or known.get("past"):
            continue
        approved = row["approval_date"]      # None only for "prior to Jan 1, 1982"
        if approved and approved > old_enough:
            continue
        out[row["asset_id"]] = {
            "date": None, "identifier": None, "past": True,
            "basis": "lapsed, date not in the Orange Book: nothing live is listed on "
                     "a product approved " + (approved[:4] if approved else "before 1982")}

    cutoff = today_date.replace(year=today_date.year - MAX_PATENT_TERM_YEARS).isoformat()
    for row in conn.execute(
            "SELECT asset_id, MIN(approval_date) AS first FROM approvals"
            " WHERE approval_date IS NOT NULL" + where + " GROUP BY asset_id", params):
        if (out.get(row["asset_id"]) or {}).get("date") or row["asset_id"] in out:
            continue
        if row["first"] and row["first"] < cutoff:
            out[row["asset_id"]] = {
                "date": None, "identifier": None, "past": True,
                "basis": f"lapsed by {int(row['first'][:4]) + MAX_PATENT_TERM_YEARS} at "
                         f"the latest: approved {row['first'][:4]}, and no patent runs "
                         f"past {MAX_PATENT_TERM_YEARS} years"}

    links = loe_link.load(conn)
    if _follow_links:
        # A revenue line joined to another asset's application reads that asset's
        # resolution, curated compound patent and all. The holder is resolved with the
        # link map switched off, so a holder cannot chain to a holder or loop.
        for asset_id, link in links.items():
            if requested is not None and asset_id not in requested:
                continue
            if asset_id in out and (out[asset_id].get("date") or out[asset_id].get("past")):
                continue
            for holder in loe_link.holders(conn, link["code"], exclude=(asset_id,)):
                found = out.get(holder)
                if found is None and (requested is None or holder not in requested):
                    found = for_assets(conn, [holder], exclude_orphan=exclude_orphan,
                                       _follow_links=False).get(holder)
                if found and (found.get("date") or found.get("past")):
                    name = conn.execute(
                        "SELECT COALESCE(brand_name, generic_name) AS nm FROM assets"
                        " WHERE id = ?", (holder,)).fetchone()
                    out[asset_id] = {**found, "via": holder,
                                     "basis": f"{found['basis']} via "
                                              f"{link['application_number']}"
                                              + (f" ({name['nm']})" if name else "")}
                    break

    # A biosimilar, or an insulin deemed a BLA in 2020, is not a reference product and
    # the BPCIA twelve years do not apply to it: a line the link file marks as such, or
    # one licensed under 351(k) in the Purple Book (Biogen's Tofidence and Byooviz). A
    # date resting on that statute is dropped. Dropping it alone let the engine's default
    # put the same twelve years back, Inflectra to 2028 against biosimilars competing
    # since 2016, so where nothing else dates the line it is recorded as holding no
    # exclusivity of its own, a loss already past (R6b part 3).
    not_reference = {aid for aid, link in links.items()
                     if link.get("reference_product") is False}
    not_reference |= licensed_as_biosimilar(conn)
    for asset_id in not_reference:
        if requested is not None and asset_id not in requested:
            continue
        known = out.get(asset_id) or {}
        basis = (known.get("basis") or "").lower()
        if known.get("date") and not ("statutory floor" in basis
                                      or "reference product exclusivity" in basis):
            continue                  # a date of its own: a patent, or the filer's word
        out[asset_id] = {"date": None, "identifier": None, "past": True,
                         "basis": "not a reference product: no BPCIA exclusivity of its "
                                  "own, and nothing else dates it"}

    # A product the FDA says is not on sale here cannot lose US exclusivity, so a date
    # still ahead of it is not a cliff and must not be counted as one. Vizimpro sat in
    # the 2032 column of the chart on a patent protecting a product Pfizer stopped
    # selling in 2023.
    #
    # Only a date in the future, and only where the row earns nothing. A protection that
    # already lapsed is history and reporting it costs nothing. And revenue is the
    # evidence that something under the row is still sold: Pfizer's Vyndaqel application
    # is discontinued because Vyndamax replaced it, and the $6,380mm on the row is the
    # tafamidis family's, which the 2026 molecule patent does gate. Dropping the date
    # there would hand a real cliff back five years of annuity, so the test is the money
    # and not the status alone.
    ahead = [aid for aid, found in out.items()
             if found.get("date") and found["date"] >= today]
    statuses = marketing_status.for_assets(conn, ahead) if ahead else {}
    withdrawn = [aid for aid in ahead
                 if aid in statuses and not marketing_status.sold_in_us(statuses[aid])]
    if withdrawn:
        earning = {r["asset_id"] for r in conn.execute(
            "SELECT DISTINCT asset_id FROM asset_revenue WHERE value > 0"
            f"   AND asset_id IN ({', '.join('?' for _ in withdrawn)})", withdrawn)}
        for asset_id in withdrawn:
            if asset_id not in earning:
                del out[asset_id]
    return out


def merged_loe(loe_max, loe_basis, bio_floor_year):
    """The effective loss of exclusivity: the later of the latest patent or exclusivity on
    file and the biologic 12-year statutory floor. A biologic whose only Purple Book entry
    is a 7-year orphan exclusivity still keeps its market to the 12-year floor, so using
    the orphan date alone understates it. Returns (loe_date, basis)."""
    floor = f"{bio_floor_year}-12-31" if bio_floor_year else None
    if floor and (loe_max is None or floor > loe_max):
        return floor, "statutory floor (12y)"
    return loe_max, loe_basis


def licensed_as_biosimilar(conn) -> set:
    """The assets licensed under 351(k), read by their own application against the
    Purple Book's biosimilar list (biosimilar_licences): copies, not reference products.
    Empty on a database from before that table."""
    try:
        licences = {re.sub(r"\D", "", row[0] or "")
                    for row in conn.execute("SELECT bla_number FROM biosimilar_licences")}
    except sqlite3.OperationalError:
        return set()
    licences.discard("")
    if not licences:
        return set()
    found = {row[0] for row in conn.execute("SELECT id, internal_code FROM assets")
             if (row[1] or "").upper().startswith("BLA")
             and re.sub(r"\D", "", row[1]) in licences}
    found |= {row[0] for row in conn.execute(
                  "SELECT asset_id, application_number FROM approvals"
                  " WHERE application_number LIKE 'BLA%'")
              if re.sub(r"\D", "", row[1] or "") in licences}
    return found


def effective(loe_max, loe_basis, bio_floor_year, compound=None,
              disclosed=None):
    """The date a product loses its market, and what sets it.

    A molecule patent gates a generic outright; a method-of-use patent covers one
    indication and can be carved out of a generic's label. So where the Orange Book
    flags a drug substance patent, ``compound`` is the earliest of them with its
    paediatric extension, and that sets the date even when a use patent or a later
    substance patent runs after it. The biologic floor still applies on top.

    ``disclosed`` is the biosimilar date the filer itself states, as (date, basis), and
    it sets the date outright. Orphan exclusivity on one indication is the same kind of
    thing as a use patent: it holds that indication, not the molecule. Keytruda carries
    a 2031 orphan date on its latest indication while Merck's 10-K says biosimilar
    competition could begin in December 2028 when the compound patent expires, and the
    later of the two is the wrong one. The statutory floor still applies underneath,
    because a disclosure cannot run earlier than the law allows.
    """
    if disclosed and disclosed[0]:
        return merged_loe(disclosed[0], disclosed[1] or "10-K disclosure",
                          bio_floor_year)
    latest, basis = loe_max, loe_basis
    if compound:
        latest, basis = compound, "compound patent"
    return merged_loe(latest, basis, bio_floor_year)


def _asset_loe(conn):
    """Yield {cid, asset_id, loe, basis} for every asset with exclusivity.

    The date is the one for_assets settles: the compound patent where the book flags a
    drug substance, the filer's own biosimilar date where it states one, the statutory
    floor underneath both.

    Every date here is US FDA. The Orange Book and the Purple Book are the only free
    sources of this, and both publish the United States only, so a product whose US
    protection runs to 2035 may face a generic in Europe years earlier. Nothing in this
    app knows about that, and the UI has to say so rather than imply a worldwide date.
    """
    resolved = for_assets(conn, exclude_orphan=True)
    for row in conn.execute(
            "SELECT a.owner_company_id AS cid, a.id AS asset_id FROM assets a"
            "  JOIN exclusivities e ON e.asset_id = a.id GROUP BY a.id"):
        found = resolved.get(row["asset_id"])
        if found and found["date"]:
            yield {"cid": row["cid"], "asset_id": row["asset_id"],
                   "loe": found["date"], "basis": found["basis"]}


def build_loe(db_path=None, horizon: int = HORIZON) -> dict:
    this_year = dt.date.today().year
    years = list(range(this_year, this_year + horizon))
    conn = db.get_connection(db_path)
    try:
        companies = conn.execute(
            "SELECT id, ticker, name FROM companies ORDER BY ticker"
        ).fetchall()
        counts: dict[int, dict] = {}
        for row in _asset_loe(conn):
            loe_year = int(row["loe"][:4])
            if loe_year < this_year:  # already lost exclusivity; not part of the cliff
                continue
            bucket = loe_year if loe_year < this_year + horizon else "later"
            counts.setdefault(row["cid"], {}).setdefault(bucket, 0)
            counts[row["cid"]][bucket] += 1
    finally:
        conn.close()

    rows = []
    for company in companies:
        by_bucket = counts.get(company["id"], {})
        year_counts = {year: by_bucket.get(year, 0) for year in years}
        later = by_bucket.get("later", 0)
        rows.append(
            {
                "ticker": company["ticker"],
                "name": company["name"],
                "years": year_counts,
                "later": later,
                "total": sum(year_counts.values()) + later,
            }
        )
    return {"years": years, "later_label": f"{this_year + horizon}+", "rows": rows}


def loe_detail(db_path, ticker: str) -> list[dict] | None:
    """Upcoming-LOE assets for one company (latest expiry >= this year)."""
    this_year = dt.date.today().year
    conn = db.get_connection(db_path)
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker.upper(),)
        ).fetchone()
        if company is None:
            return None
        assets = conn.execute(
            """
            SELECT a.id AS asset_id, a.brand_name, a.generic_name, a.modality,
                   a.internal_code,
                   MAX(e.expiry_date) AS loe_max,
                   -- The earliest listed expiry too, so a small molecule can show the
                   -- range from its first patent (closer to the real cliff) to its last.
                   MIN(e.expiry_date) AS loe_earliest,
                   -- The molecule patents, which is the window that actually gates a
                   -- generic. A method-of-use patent covers one indication and can be
                   -- carved out of a generic label, so Mounjaro's use patent running to
                   -- 2041 is not when Mounjaro loses its market; its substance patents
                   -- expiring 2036 and 2039 are.
                   MAX(CASE WHEN e.patent_kind = 'substance' THEN e.expiry_date END)
                     AS substance_max,
                   MIN(CASE WHEN e.patent_kind = 'substance' THEN e.expiry_date END)
                     AS substance_earliest,
                   MAX(CASE WHEN e.patent_kind = 'use' THEN e.expiry_date END)
                     AS use_max,
                   -- What kind of protection sets the latest date. For biologics it is
                   -- usually orphan exclusivity, which covers one orphan indication and
                   -- does not gate biosimilar entry, so the basis travels with the date.
                   (SELECT x.protection_type FROM exclusivities x
                     WHERE x.asset_id = a.id
                     ORDER BY x.expiry_date DESC, x.protection_type
                     LIMIT 1) AS loe_basis,
                   -- The biologic 12-year statutory floor, when computed; merged below.
                   (SELECT b.floor_year FROM biologic_loe b WHERE b.asset_id = a.id)
                     AS bio_floor_year,
                   -- And the filer's own biosimilar date where the 10-K states one,
                   -- which sets the LOE outright rather than flooring it.
                   (SELECT b.loe_date FROM biologic_loe b WHERE b.asset_id = a.id
                     AND b.disclosed_year IS NOT NULL) AS bio_disclosed_date,
                   (SELECT b.basis FROM biologic_loe b WHERE b.asset_id = a.id
                     AND b.disclosed_year IS NOT NULL) AS bio_disclosed_basis,
                   -- A Paragraph IV certification on record is a filed challenge to the
                   -- patent that sets this date, so the expiry may not hold. The join
                   -- is on the asset; the date is the first certification, or null for
                   -- a pre-1984 reference.
                   pc.first_submission AS challenge_date,
                   (pc.asset_id IS NOT NULL) AS challenged
              FROM assets a
              JOIN exclusivities e ON e.asset_id = a.id
              LEFT JOIN patent_challenges pc ON pc.asset_id = a.id
             WHERE a.owner_company_id = ?
             GROUP BY a.id
            """,
            (company["id"],),
        ).fetchall()
    finally:
        conn.close()

    conn = db.get_connection(db_path)
    try:
        resolved = for_assets(conn, [a["asset_id"] for a in assets])
        # The valuation's date beside the view's: orphan exclusivity left out, as the
        # forecast does. The LOE cliff counts on it.
        valued = for_assets(conn, [a["asset_id"] for a in assets], exclude_orphan=True)
    finally:
        conn.close()

    out = []
    for asset in assets:
        # The molecule patent is what holds the market. Where the book flags one, it
        # sets the date and the use patents behind it are reported separately: a generic
        # can carve a method-of-use claim out of its label, so a use patent running two
        # years past the substance patent does not buy two more years of exclusivity.
        found = resolved.get(asset["asset_id"]) or {}
        loe, basis = found.get("date"), found.get("basis")
        if loe is None or int(loe[:4]) < this_year:
            continue
        item = dict(asset)
        item["loe"] = loe
        item["loe_basis"] = basis
        item["loe_year"] = int(loe[:4])
        worth = valued.get(asset["asset_id"]) or {}
        item["valued_loe"], item["valued_loe_basis"] = worth.get("date"), worth.get("basis")
        item["valued_loe_past"] = bool(worth.get("past"))
        # The window a small molecule loses protection over: first molecule patent to
        # last. Without substance flags it stays the whole listed range, which is all
        # that is known for that product.
        earliest = asset["substance_earliest"] or asset["loe_earliest"]
        item["loe_earliest_year"] = int(earliest[:4]) if earliest else None
        item["use_patent_year"] = (int(asset["use_max"][:4])
                                   if asset["use_max"] else None)
        item["substance_year"] = (int(asset["substance_max"][:4])
                                  if asset["substance_max"] else None)
        out.append(item)
    out.sort(key=lambda a: a["loe"])
    return out
