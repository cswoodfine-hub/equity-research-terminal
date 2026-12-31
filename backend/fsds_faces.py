"""A filed balance sheet, line by line, from the SEC Financial Statement Data Sets.

Company facts say what a filer tagged and nothing about where. The data sets carry the
presentation as well (``pre.txt``): which tags stand on the face of the balance sheet, in
the filer's order and under the filer's own caption, and ``num.txt`` keeps the facts a
filer tagged with a dimension, which company facts drop. So a face read from them is the
statement as filed, and it is what a figure the book reads from tags is checked against
(audit BS-1, 2026-12-27: total debt read $18bn short at four companies whose tags did
not mean what the ladder took them to mean).

Nothing here is in the path to a price. The archives are 60 to 130 MB each, and one
pass over each reads every filing asked for. ``faces`` does that pass; the rest is pure.

    backend/.venv/bin/python backend/fsds_faces.py debt-fixture FACTS_DIR OUT.json [DB] [CACHE_DIR]
"""

from __future__ import annotations

import collections
import csv
import datetime as dt
import io
import json
import pathlib
import re
import sys
import zipfile

CACHE_DIR = pathlib.Path(__file__).resolve().parent / "cache"
# Periodic reports that carry a balance sheet. An amendment restates the report it
# amends, so it is read where it is the newest filing for its date.
FORMS = ("10-K", "10-Q", "20-F", "6-K", "10-K/A", "10-Q/A", "20-F/A")


def _table(archive: zipfile.ZipFile, name: str):
    """(header index, line iterator) for one tab-separated member of an archive."""
    stream = io.TextIOWrapper(archive.open(name), "latin-1")
    header = next(stream).rstrip("\n").split("\t")
    return {column: at for at, column in enumerate(header)}, stream


def _cells(line: str, index: dict, columns) -> dict:
    parts = line.rstrip("\n").split("\t")
    return {c: (parts[index[c]] if c in index and index[c] < len(parts) else "")
            for c in columns}


def faces(ciks, cache_dir: pathlib.Path = CACHE_DIR, archives=None) -> dict:
    """{cik: [face, ...]} for every periodic report of the CIKs in the cached data sets,
    oldest balance sheet first.

    A face is {adsh, form, filed, period, lines}: ``period`` the balance sheet date as
    the data sets give it (rounded to the month end, so a 52-week filer's 28 June is
    2026-06-30), ``lines`` the balance sheet's presentation rows in order, each
    {tag, version, label, negating, value, unit, members}. ``value`` is the fact with no
    dimension at the balance sheet date, None where the filer tagged the line with
    dimensions alone. ``members`` is [{segments, value}] for the line's facts along one
    axis: the parts a filer splits a face line into, or the line itself where it has no
    fact without a dimension.
    """
    want = set()
    for cik in ciks:
        try:
            want.add(str(int(cik)))
        except (TypeError, ValueError):
            continue
    paths = ([pathlib.Path(p) for p in archives] if archives is not None
             else sorted(cache_dir.glob("fsds_*.zip")))
    out: dict = {}
    for path in paths:
        try:
            archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile):
            continue
        with archive:
            with archive.open("sub.txt") as handle:
                subs = {r["adsh"]: r for r in csv.DictReader(
                    io.TextIOWrapper(handle, "latin-1"), delimiter="\t")
                    if r.get("cik") in want and r.get("form") in FORMS}
            if not subs:
                continue
            index, stream = _table(archive, "pre.txt")
            rows: dict = {adsh: [] for adsh in subs}
            for line in stream:
                adsh = line[:line.find("\t")]
                if adsh not in rows:
                    continue
                row = _cells(line, index, ("report", "line", "stmt", "inpth", "tag",
                                           "version", "plabel", "negating"))
                if row["stmt"] == "BS" and row["inpth"] != "1":
                    rows[adsh].append(row)
            index, stream = _table(archive, "num.txt")
            values: dict = {adsh: {} for adsh in subs}
            for line in stream:
                adsh = line[:line.find("\t")]
                if adsh not in values:
                    continue
                row = _cells(line, index, ("tag", "version", "ddate", "qtrs", "uom",
                                           "segments", "coreg", "value"))
                if (row["qtrs"] != "0" or row["coreg"].strip() or not row["value"]
                        or row["ddate"] != subs[adsh].get("period")):
                    continue
                try:
                    value = float(row["value"])
                except ValueError:
                    continue
                values[adsh].setdefault((row["tag"], row["version"]), []).append(
                    {"segments": row["segments"].strip(), "value": value,
                     "unit": row["uom"]})
        for adsh, sub in subs.items():
            if not rows[adsh]:
                continue                      # a report with no balance sheet in it
            first = min(int(r["report"] or 0) for r in rows[adsh])
            # The filing's own currency: argenx tags its cash at 30 June 2026 as $3,584mm
            # and as EUR 188mm with no dimension between them, and the first one met is
            # not the face's figure. Money is read in the currency most of the filing's
            # facts are in.
            money = collections.Counter(
                f["unit"] for found in values[adsh].values() for f in found
                if not f["segments"] and re.fullmatch(r"[A-Z]{3}", f["unit"] or ""))
            main = money.most_common(1)[0][0] if money else None
            lines, seen = [], set()
            for row in sorted((r for r in rows[adsh] if int(r["report"] or 0) == first),
                              key=lambda r: int(r["line"] or 0)):
                key = (row["tag"], row["version"])
                if key in seen:
                    continue
                seen.add(key)
                found = values[adsh].get(key, [])
                plain_facts = [f for f in found if not f["segments"]]
                plain = next((f for f in plain_facts if f["unit"] == main),
                             plain_facts[0] if plain_facts else None)
                lines.append({
                    "tag": row["tag"], "version": row["version"], "label": row["plabel"],
                    "negating": row["negating"] == "1",
                    "value": plain["value"] if plain else None,
                    "unit": (plain or (found[0] if found else {})).get("unit"),
                    "members": [{"segments": f["segments"], "value": f["value"]}
                                for f in found if f["segments"].count("=") == 1]})
            period = sub.get("period") or ""
            out.setdefault(sub["cik"], []).append({
                "adsh": adsh, "form": sub.get("form"), "filed": sub.get("filed"),
                "period": f"{period[:4]}-{period[4:6]}-{period[6:8]}", "lines": lines})
    for found in out.values():
        found.sort(key=lambda face: (face["period"], face["filed"] or ""))
    return out


# --- which lines are borrowings ----------------------------------------------------------
# Read off the tag first, which is the filer's own statement of what the line is, and off
# the caption for a tag of the filer's own making. Kept apart from the ladder in
# companyfacts on purpose: this names what a line is on one filed face, and the ladder
# has to work out a total from tags with no face in front of it.
_BORROWING_TAG = re.compile(
    r"Debt|Borrowings|NotesPayable|ConvertibleNotes|ConvertibleLongTermNotes|SeniorNotes"
    r"|LoansPayable|LongTermLoans|CommercialPaper|LineOfCredit|LinesOfCredit|BondsIssued")
_BORROWING_LABEL = re.compile(
    r"\bdebts?\b|borrowings?|notes?,? payable|convertible (senior )?notes|senior notes"
    r"|\bterm loans?\b|\bloans?\b|commercial paper|credit facilit|\bbonds\b|overdraft"
    r"|advanced funding", re.I)
# What reads as a borrowing by one of those and is not one.
_NOT_BORROWING_TAG = re.compile(
    r"^(Assets|Liabilities|AvailableForSale|DebtSecurities|HeldToMaturity"
    r"|MarketableSecurities|PreferredStock|TemporaryEquity|EscrowDeposit)"
    r"|Receivable|InterestPayable|DeferredFinanceCosts|DebtIssuanceCosts")
_NOT_BORROWING_LABEL = re.compile(
    r"receivable|\bassets?\b|investments?|securities|marketable|interest payable"
    r"|accrued interest|preferred stock|issuance costs|escrow", re.I)
_LEASE = re.compile(r"lease", re.I)
_BORROWED = re.compile(r"debt|borrowing|loan|notes", re.I)
_DERIVATIVE = re.compile(r"derivative", re.I)
# The member a filer gives the debt inside a line it shares with something else.
_DEBT_MEMBER = re.compile(r"=(Financial)?(Debts?|Borrowings)(Member)?;?$")


def is_borrowing(line: dict) -> bool:
    """Whether a face line is money borrowed: a loan, a note, a bond, commercial paper,
    an overdraft, a drawn facility.

    A line that carries borrowings and leases together is named for what leads it.
    AbbVie's "Long-term debt and finance lease obligations" and GSK's borrowings, which
    hold its lease liabilities, are borrowings lines. BioNTech's "Lease liabilities,
    loans and borrowings" is a lease line with EUR 37mm of loans inside its EUR 267mm, and
    a lease liability on a line of its own is never a borrowing. Pure."""
    tag, label = line.get("tag") or "", line.get("label") or ""
    if _NOT_BORROWING_TAG.search(tag) or _NOT_BORROWING_LABEL.search(label):
        return False
    if not (_BORROWING_TAG.search(tag) or _BORROWING_LABEL.search(label)):
        return False
    for text in (label, tag):
        lease, borrowed = _LEASE.search(text), _BORROWED.search(text)
        if lease and (borrowed is None or lease.start() < borrowed.start()):
            return False
    return True


def amount(line: dict):
    """A face line's amount: its own fact, or its members along one axis added up where
    the filer tagged the line with a dimension alone (Ionis's convertible notes, one
    member a series). None where neither resolves. Pure."""
    if line.get("value") is not None:
        return line["value"]
    members = line.get("members") or []
    axes = {m["segments"].split("=")[0] for m in members}
    if members and len(axes) == 1:
        return sum(m["value"] for m in members)
    return None


def borrowings(face: dict) -> dict:
    """{total, lines, mixed}: the borrowings on one face, each line {tag, label, value}.

    A line whose caption says it also holds derivatives is read from the member the
    filer gives its debt: Novartis's "Financial debts and derivative financial
    instruments" is $5,602mm at 2025-12-31, of which its FinancialDebt member is
    $5,521mm. Where the filing splits no such member out, the whole line is taken and
    ``mixed`` names it, so a reader knows the total is an upper bound. Pure.
    """
    lines, mixed = [], []
    for line in face.get("lines") or []:
        if not is_borrowing(line):
            continue
        value, label = amount(line), line["label"]
        if value is None:
            continue
        if _DERIVATIVE.search(label):
            part = next((m for m in line.get("members") or []
                         if _DEBT_MEMBER.search(m["segments"])), None)
            if part is not None:
                value, label = part["value"], f"{label} (its {part['segments'].rstrip(';')})"
            else:
                mixed.append(line["tag"])
        lines.append({"tag": line["tag"], "label": label, "value": value})
    return {"total": sum(l["value"] for l in lines), "lines": lines, "mixed": mixed}


def near(day: str, days: list, within: int = 7):
    """The entry of ``days`` within a week of ``day``, or None: the data sets round a
    balance sheet date to its month end and company facts keep the day."""
    try:
        target = dt.date.fromisoformat(day)
    except (TypeError, ValueError):
        return None
    best = None
    for other in days:
        try:
            gap = abs((dt.date.fromisoformat(other) - target).days)
        except (TypeError, ValueError):
            continue
        if gap <= within and (best is None or gap < best[0]):
            best = (gap, other)
    return best[1] if best else None


# --- the fixture the debt ladder is proven on ---------------------------------------------
# Concepts kept in the fixture: every one the ladder reads or could mistake for one it
# reads, so a rule added later is tested on what the filers tag and not on a fixture cut
# to the rules of the day.
_FIXTURE_CONCEPT = re.compile(
    r"^(us-gaap|ifrs-full):.*(Debt|Borrowings|NotesPayable|ConvertibleNotes"
    r"|ConvertibleLongTermNotes|LineOfCredit|LinesOfCredit|CommercialPaper"
    r"|OtherNoncurrentFinancialLiabilities|OtherCurrentFinancialLiabilities"
    r"|DerivativeFinancialLiabilities$|LongTermLoans|LoansPayable|SeniorNotes)")
_FIXTURE_DROP = re.compile(
    r"Securities|Maturit|FairValue|Unamortized|InterestRate|Instrument|Repayments"
    r"|Proceeds|Extinguishment|Conversion|IssuanceCost|Covenant|Periodic|Weighted"
    r"|AvailableForSale|HeldToMaturity|Policy|Receivable|Percentage|Shares|Premium"
    r"|Discount|Gain|Loss|Expense|Increase|Decrease|Default|Undiscounted|Unused"
    r"|MaximumBorrowing|RemainingBorrowing|CurrentBorrowingCapacity|FacilityAmount")
FIXTURE_SINCE = "2024-06-30"


def fixture_facts(payload: dict, since: str = FIXTURE_SINCE) -> dict:
    """One filer's company facts cut to what the debt ladder is tested on: the balance
    sheet instants of every borrowing concept from ``since``, and each concept's last
    instant before it (the ladder asks when a line was last tagged). Pure."""
    import statements
    out: dict = {}
    for taxonomy, concepts in (payload.get("facts") or {}).items():
        for name, concept in concepts.items():
            full = f"{taxonomy}:{name}"
            if not _FIXTURE_CONCEPT.search(full) or _FIXTURE_DROP.search(name):
                continue
            for unit, entries in (concept.get("units") or {}).items():
                newest: dict = {}
                for e in entries:
                    if e.get("start") or e.get("form") not in statements.FORMS:
                        continue
                    held = newest.get(e["end"])
                    if held is None or e.get("filed", "") > held.get("filed", ""):
                        newest[e["end"]] = e
                kept = [e for end, e in sorted(newest.items()) if end >= since]
                before = [e for end, e in sorted(newest.items()) if end < since]
                kept = before[-1:] + kept
                if kept:
                    out.setdefault(taxonomy, {}).setdefault(name, {"units": {}})[
                        "units"][unit] = [{"end": e["end"], "val": e["val"],
                                           "form": e.get("form"),
                                           "filed": e.get("filed", "")} for e in kept]
    return out


def debt_face(face: dict) -> dict:
    """One face's borrowings as the fixture holds them: {date, form, accession, total,
    lines, mixed}."""
    got = borrowings(face)
    return {"date": face["period"], "form": face["form"], "accession": face["adsh"],
            "total": got["total"], "lines": got["lines"], "mixed": bool(got["mixed"])}


def build_debt_fixture(facts_dir, out_path, db_path=None, cache_dir: pathlib.Path = CACHE_DIR,
                       since: str = "2025-09-01") -> dict:
    """Write the fixture tests/test_debt_faces.py reads: for every SEC filer in the book
    with saved company facts, its borrowing facts and its filed faces from ``since``.

    ``facts_dir`` holds one saved company-facts response a ticker (TICKER.json), so the
    fixture is the facts of one day and the faces of the filings behind them.
    """
    import db
    conn = db.get_connection(db_path)
    try:
        companies = [dict(r) for r in conn.execute(
            "SELECT ticker, cik FROM companies WHERE cik IS NOT NULL AND cik != ''"
            " ORDER BY ticker")]
    finally:
        conn.close()
    facts_dir = pathlib.Path(facts_dir)
    by_cik = faces([c["cik"] for c in companies], cache_dir)
    filers: dict = {}
    for company in companies:
        path = facts_dir / f"{company['ticker']}.json"
        if not path.exists():
            continue
        found = [f for f in by_cik.get(str(int(company["cik"])), []) if f["period"] >= since]
        # One face a date: the newest filing for it, an amendment over what it amends.
        newest: dict = {}
        for face in found:
            newest[face["period"]] = face
        filers[company["ticker"]] = {
            "facts": fixture_facts(json.loads(path.read_text())),
            "faces": [debt_face(face) for _, face in sorted(newest.items())]}
    payload = {"note": "Built by backend/fsds_faces.py debt-fixture from saved EDGAR "
                       "company facts and the SEC Financial Statement Data Sets. "
                       "Do not edit by hand.",
               "facts_from": facts_dir.name, "faces_since": since, "filers": filers}
    pathlib.Path(out_path).write_text(json.dumps(payload, separators=(",", ":"),
                                                 sort_keys=True) + "\n")
    return {"filers": len(filers),
            "faces": sum(len(f["faces"]) for f in filers.values())}


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "debt-fixture":
        print(build_debt_fixture(
            sys.argv[2], sys.argv[3], db_path=sys.argv[4] if len(sys.argv) > 4 else None,
            cache_dir=pathlib.Path(sys.argv[5]) if len(sys.argv) > 5 else CACHE_DIR))
    else:
        print(__doc__)
