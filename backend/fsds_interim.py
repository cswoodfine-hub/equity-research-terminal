"""Interim reports the SEC's company-facts API does not carry, read from its data sets.

A foreign filer reports its half year and its quarters on Form 6-K, with the statements
tagged in XBRL. The company-facts API carried those facts for every year to 2025 and has
carried none since: asked on 2026-12-27, AstraZeneca's cash concept answers with three
6-K facts for each year from 2018 to 2025 and none for 2026, though its half-year report
of 2026-07-27 is tagged like the ones before it. So a book fed from that API alone valued
AstraZeneca, Novartis and Sanofi on their 31 December 2025 balance sheets a year later,
and argenx and Legend on rows a person read off each report (audit BS-3 and FR-2 of the
2026-12-26 review: nine companies, a third of the book's equity, on balance sheets older
than reports they had filed).

The SEC Financial Statement Data Sets still hold every one of those reports, and the
refresh already caches them (fetchers/product_revenue_sec.py). ``store`` turns each
filer's facts in them into the shape the API gives and runs the parser the API's answer
goes through (companyfacts.parse_statements), so a line read here is read by the same
rules as every other: the same debt ladder, the same cash lines, the same dividends and
share counts, and the income lines a company's trailing twelve months are built from. Only
the periods of the 6-K reports themselves are written, and never over a row the API
supplied.

The data sets come a quarter in arrears (a report filed in July is in the file published
in October), so this closes the gap to months, not days. Reading a 6-K's own XBRL on the
day it is filed is the next step and is not built.

    backend/.venv/bin/python backend/fsds_interim.py            # what it would write
"""

from __future__ import annotations

import collections
import csv
import io
import pathlib
import re
import zipfile

import companyfacts
import statements

CACHE_DIR = pathlib.Path(__file__).resolve().parent / "cache"
SOURCE = "sec_fsds"
# The report the API stopped carrying. Annual reports and a US filer's 10-Q still reach
# it, so they are read here only as the history a 6-K's lines are parsed beside.
INTERIM_FORMS = ("6-K",)
HISTORY_FORMS = ("20-F", "10-K", "10-Q", "6-K")
# The data sets name a taxonomy by its release ("ifrs/2025"); the API by its prefix.
_TAXONOMY = {"ifrs": "ifrs-full", "us-gaap": "us-gaap", "dei": "dei"}
# A source this never writes over: the API's own rows. Company facts win wherever they
# exist, as they do over a row a person read (balance_updates.py).
_KEEP = "edgar_companyfacts"
_CURRENCY = re.compile(r"^[A-Z]{3}$")
# What is written: the balance sheet, the two flows the step from enterprise value to a share
# reads at the balance sheet's date (the dividends paid by it, the diluted count of the
# period ending on it), and the income statement lines a company's trailing twelve months
# are built from (cost_structure.trailing). With them a half-year filer's twelve months run
# to its June report, as a 10-Q filer's run to its latest quarter: until 2026-12-27 they
# stopped at the year before, though the year's first half was filed. The year-one check
# reads the same revenue rows (forecast_view._year_one).
BRIDGE_FLOWS = ("DividendsPaid", "WeightedAverageDilutedShares")
INCOME_FLOWS = ("Revenues", "CostOfRevenue", "ResearchAndDevelopmentExpense",
                "ResearchLessExpensedIprd", "SellingGeneralAndAdministrative",
                "OperatingIncomeLoss", "NetIncomeLoss")


def _iso(day: str) -> str:
    return f"{day[:4]}-{day[4:6]}-{day[6:8]}"


def _start(end: str, quarters: int) -> str:
    """The first day of a span of whole quarters ending on ``end`` (yyyymmdd). The data
    sets round a period's end to its month end and give its length in quarters."""
    year, month = int(end[:4]), int(end[4:6])
    month -= 3 * quarters - 1
    while month < 1:
        month += 12
        year -= 1
    return f"{year:04d}-{month:02d}-01"


def facts_by_cik(ciks, cache_dir: pathlib.Path = CACHE_DIR) -> dict:
    """{cik: {"facts": company-facts shaped payload, "interim": [{adsh, period, filed}]}}
    for every CIK with an interim report in the cached data sets.

    The payload holds the facts with no dimension of every periodic report of the filer
    in those files, the interim ones and the annual one beside them, each entry carrying
    the form and filing date the parser sorts restatements by. A tag of the filer's own
    making has no place in either taxonomy and is left out, as the API leaves it out.
    """
    want = set()
    for cik in ciks:
        try:
            want.add(str(int(cik)))
        except (TypeError, ValueError):
            continue
    out: dict = {}
    for path in sorted(cache_dir.glob("fsds_*.zip")):
        try:
            archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile):
            continue
        with archive:
            with archive.open("sub.txt") as handle:
                subs = {r["adsh"]: r for r in csv.DictReader(
                    io.TextIOWrapper(handle, "latin-1"), delimiter="\t")
                    if r.get("cik") in want and r.get("form") in HISTORY_FORMS}
            if not subs:
                continue
            stream = io.TextIOWrapper(archive.open("num.txt"), "latin-1")
            header = next(stream).rstrip("\n").split("\t")
            at = {name: header.index(name) for name in
                  ("adsh", "tag", "version", "ddate", "qtrs", "uom", "coreg", "value")
                  if name in header}
            # Newer files call the dimension column "segments".
            seg = header.index("segments") if "segments" in header else None
            for line in stream:
                adsh = line[:line.find("\t")]
                sub = subs.get(adsh)
                if sub is None:
                    continue
                parts = line.rstrip("\n").split("\t")
                if seg is not None and seg < len(parts) and parts[seg].strip():
                    continue
                if parts[at["coreg"]].strip() or not parts[at["value"]]:
                    continue
                taxonomy = _TAXONOMY.get(parts[at["version"]].split("/")[0])
                if taxonomy is None:
                    continue
                try:
                    value = float(parts[at["value"]])
                    quarters = int(parts[at["qtrs"]])
                except ValueError:
                    continue
                end = parts[at["ddate"]]
                entry = {"end": _iso(end), "val": value, "form": sub["form"],
                         "filed": _iso(sub.get("filed") or ""), "accn": adsh}
                if quarters:
                    entry["start"] = _start(end, quarters)
                held = out.setdefault(sub["cik"], {"facts": {}, "interim": {}})
                (held["facts"].setdefault(taxonomy, {})
                 .setdefault(parts[at["tag"]], {"units": {}})["units"]
                 .setdefault(parts[at["uom"]], []).append(entry))
            for adsh, sub in subs.items():
                if sub["form"] in INTERIM_FORMS and sub["cik"] in out:
                    out[sub["cik"]]["interim"][adsh] = {
                        "adsh": adsh, "period": _iso(sub.get("period") or ""),
                        "filed": _iso(sub.get("filed") or "")}
    return {cik: {"facts": _one_currency(held["facts"]),
                  "interim": sorted(held["interim"].values(), key=lambda f: f["filed"])}
            for cik, held in out.items() if held["interim"]}


def _one_currency(facts: dict) -> dict:
    """The facts with money in the filer's reporting currency only.

    A filer tags a few amounts in a second currency with no dimension to set them apart:
    argenx tags its cash at 30 June 2026 as $3,584mm and as EUR 188mm, the part it holds in
    euros. The API's answer carries the same pair, and the parser, which keys a line by its
    date, kept whichever it read last: argenx's cash came out as 188 euros. The reporting
    currency is the one its total assets are tagged in; amounts in any other currency are
    left out. Units that are not a currency (shares, a ratio, a figure a share) are kept.
    """
    counts = collections.Counter()
    for concepts in facts.values():
        for unit, entries in ((concepts.get("Assets") or {}).get("units") or {}).items():
            if _CURRENCY.match(unit):
                counts[unit] += len(entries)
    if not counts:
        for concepts in facts.values():
            for concept in concepts.values():
                for unit, entries in (concept.get("units") or {}).items():
                    if _CURRENCY.match(unit):
                        counts[unit] += len(entries)
    if not counts:
        return facts
    main = counts.most_common(1)[0][0]
    return {taxonomy: {name: {"units": {unit: entries
                                        for unit, entries in concept["units"].items()
                                        if unit == main or not _CURRENCY.match(unit)}}
                       for name, concept in concepts.items()}
            for taxonomy, concepts in facts.items()}


def rows_for(found: dict, after: str | None = None) -> list[dict]:
    """The ``financials`` rows one filer's interim reports give: every line the parser
    resolves, at the balance sheet dates of the interim reports and for the spans that
    end on them, each with the accession of the report it is read from. Only reports whose
    balance sheet is dated after ``after`` where it is given: the gap the API left, never a
    period it already carries. Pure."""
    parsed = companyfacts.parse_statements({"facts": found["facts"]})
    by_period = {f["period"]: f["adsh"] for f in found["interim"]
                 if not after or f["period"] > after}
    rows = []
    for row in companyfacts.financial_rows(parsed):
        if (row["period_type"] != statements.INSTANT
                and row["metric"] not in BRIDGE_FLOWS + INCOME_FLOWS):
            continue
        if row["metric"] == "SharesOutstanding":
            continue                  # the cover count is an annual report's, never a 6-K's
        adsh = by_period.get(row["period_end"])
        if adsh is None:
            continue
        rows.append({**row, "accession": adsh})
    return rows


def store(conn, cache_dir: pathlib.Path = CACHE_DIR) -> dict:
    """Write every filer's interim lines to ``financials``. Returns {written, kept,
    differs, filers}.

    A row the API supplied is never written over (``kept``). A row a person read off the
    same report gives way to the filer's own tagged figure, as it does to the API's, and
    ``differs`` names each one whose value was not the same, since one of the two is then
    a misreading and somebody should look.
    """
    companies = {str(int(r["cik"])): r for r in conn.execute(
        "SELECT id, ticker, cik FROM companies WHERE cik IS NOT NULL AND cik != ''")}
    written = kept = 0
    differs, filers = [], []
    for cik, found in sorted(facts_by_cik(list(companies), cache_dir).items()):
        company = companies[cik]
        # The newest balance sheet the API gave this filer: only the reports after it are
        # the gap. A filer the API still serves (a 10-Q filer that once filed a 6-K) has
        # nothing after it, and its old 6-Ks are not written beside the API's rows.
        newest = conn.execute(
            """SELECT MAX(period_end) FROM financials WHERE company_id = ?
                AND period_type = 'instant' AND source = ?""",
            (company["id"], _KEEP)).fetchone()[0]
        rows = rows_for(found, after=newest)
        if rows:
            filers.append(company["ticker"])
        for row in rows:
            held = conn.execute(
                """SELECT value, source FROM financials WHERE company_id = ? AND metric = ?
                    AND period_end = ? AND period_type = ?""",
                (company["id"], row["metric"], row["period_end"],
                 row["period_type"])).fetchone()
            if held is not None and held["source"] == _KEEP:
                kept += 1
                continue
            if (held is not None and held["source"] != SOURCE
                    and held["value"] is not None and row["value"] is not None
                    and abs(held["value"] - row["value"])
                    > max(abs(held["value"]), abs(row["value"])) * 0.001):
                differs.append({"ticker": company["ticker"], "metric": row["metric"],
                                "period_end": row["period_end"], "was": held["value"],
                                "was_source": held["source"], "filed": row["value"]})
            conn.execute(
                """INSERT INTO financials
                       (company_id, period_end, period_type, metric, value, unit,
                        fiscal_year, fiscal_period, source, accession)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(company_id, metric, period_end, period_type) DO UPDATE SET
                       value = excluded.value, unit = excluded.unit,
                       fiscal_year = excluded.fiscal_year,
                       fiscal_period = excluded.fiscal_period, source = excluded.source,
                       accession = excluded.accession""",
                (company["id"], row["period_end"], row["period_type"], row["metric"],
                 row["value"], row["unit"], row["fiscal_year"], row["fiscal_period"],
                 SOURCE, row["accession"]))
            written += 1
    conn.commit()
    return {"written": written, "kept": kept, "differs": differs, "filers": filers}


def newest_sheet(conn, cache_dir: pathlib.Path = CACHE_DIR) -> dict:  # noqa: D401
    """{ticker: the newest interim balance sheet date in the cached data sets}: what the
    balance-sheet-age check sets a company's balance sheet against."""
    companies = {str(int(r["cik"])): r["ticker"] for r in conn.execute(
        "SELECT ticker, cik FROM companies WHERE cik IS NOT NULL AND cik != ''")}
    return {companies[cik]: max(f["period"] for f in found["interim"])
            for cik, found in facts_by_cik(list(companies), cache_dir).items()}


if __name__ == "__main__":
    import db
    connection = db.get_connection()
    try:
        for cik_, found_ in sorted(facts_by_cik(
                [r["cik"] for r in connection.execute(
                    "SELECT cik FROM companies WHERE cik IS NOT NULL AND cik != ''")]).items()):
            lines = rows_for(found_, after="2025-12-31")
            print(cik_, [f["period"] for f in found_["interim"]], len(lines), "rows")
    finally:
        connection.close()
