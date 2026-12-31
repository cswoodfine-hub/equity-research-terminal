"""Where a company's medicines are made, and what rests on each place.

Display only. The Footprint tab reads this module, and nothing in it reaches a forecast, a
value, a probability or a rating. The registers sit in ``footprint/`` at the top of the
repository rather than under ``data/``: the response cache stamps every valuation against
the newest file under ``data/``, and a corrected address should not revalue 76 companies.

One row is one fact, and ``evidence.csv`` says why each row is believed. ``footprint/README.md``
describes every file. The rules that matter to a reader are held here:

1. "The only plant on file" is not "the only plant". ``sole`` is set only where a source
   says so in words, and the check refuses it without them.
2. An inspection that is not listed is not a clean record. FDA's data set leaves out
   inspections before approval, those made by states, and any whose result is not final.
3. A product's revenue is shown in full at every plant known to make it, because no filing
   splits it. So plants are never added together, and a product allowed at a plant (a US
   trade zone permission) or only planned there counts for nothing.
4. A tariff is described and never turned into a cost.

A fact is rated on who vouches for it and how lately (``rate``). Two documents that repeat
one company's statement are one source, whoever published them.

The sentence at the top of each view is written in ``footprint_words``, and the checks on
the registers are in ``footprint_check``.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re
import threading

import acquired_models
import asset_revenue
import db
import deal_closings
import engines
import footprint_chain
import footprint_peers
import footprint_trials
import footprint_views as views
import footprint_words as words
import pending_acquisitions
import productivity
import readout_dates
from footprint_places import COUNTRIES

ROOT = pathlib.Path(__file__).resolve().parent.parent
REGISTERS = ROOT / "footprint"

KEYS = {"sources": "source_id", "sites": "site_id", "roles": "role_id", "links": "link_id",
        "inspections": "inspection_id", "events": "event_id", "projects": "project_id",
        "countries": "fact_id", "tariffs": "rule_id", "agreements": "ticker",
        "counts": "count_id", "coverage": "ticker", "gaps": "gap_id",
        "by_country": "fact_id", "rules": "rule_id", "therapies": "therapy_id",
        "therapy_steps": "step_id", "channels": "channel_id", "labels": "label_id",
        "centre_lists": "list_id", "centres": "centre_id", "centre_rows": "row_id",
        "centre_stays": "stay_id", "programmes": "programme_id", "upkeep": "check_id"}

SITE_KINDS = {"manufacturing": "Manufacturing", "rnd": "R&D centre",
              "headquarters": "Headquarters", "distribution": "Release or distribution"}
ROLES = {"owned": "Owned", "leased": "Leased", "contract": "Contract", "partner": "Partner"}
STEPS = {"api": "Active ingredient", "biologic": "Biologic drug substance",
         "vector": "Vector", "cells": "Cell processing", "fill": "Filling or finishing",
         "device": "Device assembly", "pack": "Packaging", "test": "Testing",
         "release": "Batch release"}
# The steps that make the medicine. Packing, testing and signing off a batch do not, so a
# product's revenue is never put on a site for them.
MAKING = words.MAKING
STAGES = {"commercial": "On sale", "clinical": "Trials only", "planned": "Planned",
          "authorised": "Allowed, not shown to happen", "ended": "Ended",
          "unstated": "Use not confirmed"}
SITE_STATUS = {"operating": "Operating", "built": "Built, not yet approved or open",
               "construction": "Being built", "announced": "Announced",
               "closing": "Closing", "closed": "Closed or sold"}
PROJECT_STATUS = {"announced": "Announced", "construction": "Under construction",
                  "built": "Built", "approved": "Approved", "operating": "Open",
                  "closing": "Closing", "closed": "Closed", "selling": "Being sold",
                  "sold": "Sold", "paused": "Paused", "cancelled": "Cancelled"}
AHEAD = ("announced", "construction", "built", "approved")   # capacity still to come
LEAVING = ("closing", "selling")                             # and what is on its way out
# A plant that has been built. One still on paper has no inspection to read and ships nothing.
BUILT = ("operating", "built", "closing")
SOLE = {"only": "Only plant, by the company's own account",
        "own_only": "The company's only plant of its own for this",
        "one_of_two": "One of two plants, by the company's own account",
        "one_of_many": "One of many plants that each make it for patients nearby"}
SPREAD = "one_of_many"       # a dose that lasts hours is made near each patient, so no one plant
                             # holds up its sales
RESULTS = {"NAI": "No action", "VAI": "Voluntary action", "OAI": "Official action"}
WORST = ("NAI", "VAI", "OAI")
# FDA areas that look at how a product is made. Trial inspections (Bioresearch Monitoring),
# animal drugs and food are other subjects, and an official action there says nothing about
# whether a medicine can ship.
MAKING_AREAS = ("Drug Quality Assurance", "Human Cellular, Tissue, and Gene Therapies",
                "Vaccines and Allergenic Products", "Blood and Blood Products",
                "Compliance: Devices")
SOURCE_KINDS = ("regulator", "register", "label", "law", "filing", "company", "government",
                "paper", "press", "gazetteer")
OFFICIAL = ("regulator", "register", "label", "law", "filing")
RATINGS = {"A": "A regulator or filing from the last 18 months, and a second source with "
                "its own knowledge",
           "B": "One regulator or filing from the last two years, or a company source that "
                "another source confirms",
           "C": "The company alone, or nothing newer than two years",
           "D": "Trade press only"}
DECISIONS = ("PDUFA", "regulatory decision")
# What a calendar's title says besides the medicine's name: 'zanzalintinib PDUFA, treatment of ...'
# and 'lonvoguran ziclumeran ("lonvo-z") PDUFA, ...'.
NOT_THE_NAME = re.compile(r"\s*\(.*?\)|\s(?:PDUFA|decision)\b.*$")
FEED_DAYS = 120         # as far back as the feed reads material filings
NEWER_SHOWN, NEWER_LONG = 8, 240        # sentences of newer filings on the page, and their length
# What a fact known only to the country can be: where a label says a medicine comes from, a
# place the company works in without saying where, a tie that is neither a place nor a sale,
# and where a therapy is on sale or cleared for sale.
COUNTRY_KINDS = ("origin", "operations", "tie", "sold", "cleared")
DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="

LIMITS = (
    "A ring marks an only plant, and it is drawn only where a source says so. The only "
    "plant on file is not the same thing.",
    "FDA's list leaves out inspections before approval, those made by states, and any "
    "whose result is not final. None listed does not mean none happened.",
    "A product's sales are shown in full at every plant known to make it, because no "
    "filing splits them. Do not add plants together.",
    "The tariff shown is the rate for the country and the company's agreement. Which rate "
    "a given product pays is not worked out here.")
PAST_LIMIT = ("The registers were first filled on 28 December 2026. An earlier date shows "
              "today's record less whatever was not yet published or read by then, with sales "
              "for the last year that had ended 90 days before it.")
REPORTED_AFTER = 90     # days from a year's end to the report a past date can be read from

# Whose figure a forecast starts from, by the words its source opens with: "AbbVie FY2025 10-K",
# "BIIB FY2025 reported product revenue", "Amicus FY2025 10-K". Some start from a pace and not
# from a year: "a 2026 run rate, not a reported year".
FILED = re.compile(r"(\S.{0,39}?),? FY ?(20\d\d) (?:10-K|20-F|reported)\b")
PACE = re.compile(r"an? (20\d\d) run rate\b")
# A product row names the partner that sells the medicine abroad in its note: where the row counts
# the partner's sales too, and where it holds the company's own part in the US and nothing else.
SHARED = re.compile(r"\bthe rest of the world (\S+) sells\b")
HOME = re.compile(r"\bUS sales, the part [^:]+ records: (.{2,40}?) sells the rest of the world\b")


_lock = threading.Lock()
_held: dict = {}


# ---- Reading the registers ------------------------------------------------------------------

def _stamp(root: pathlib.Path) -> tuple:
    out = []
    for name in list(KEYS) + ["evidence"]:
        path = root / f"{name}.csv"
        found = path.stat() if path.exists() else None
        out.append((name, found.st_mtime_ns if found else 0, found.st_size if found else 0))
    return tuple(out)


def load(root=None) -> dict:
    """Every register as rows, read again only when a file has changed."""
    root = pathlib.Path(root or REGISTERS)
    stamp = _stamp(root)
    with _lock:
        held = _held.get(str(root))
        if held and held[0] == stamp:
            return held[1]
    book = {}
    for name in list(KEYS) + ["evidence"]:
        path = root / f"{name}.csv"
        if not path.exists():
            book[name] = []
            continue
        with open(path, newline="", encoding="utf-8") as handle:
            book[name] = [{k: (v or "").strip() for k, v in row.items()}
                          for row in csv.DictReader(handle)]
    with _lock:
        _held[str(root)] = (stamp, book)
    return book


def day(text: str, end: bool = False):
    """A date from YYYY, YYYY-MM or YYYY-MM-DD: the period's first day, or its last."""
    text = (text or "").strip()
    if re.fullmatch(r"\d{4}", text):
        return dt.date(int(text), 12, 31) if end else dt.date(int(text), 1, 1)
    if re.fullmatch(r"\d{4}-\d{2}", text):
        year, month = int(text[:4]), int(text[5:])
        if not end:
            return dt.date(year, month, 1)
        following = dt.date(year + (month == 12), month % 12 + 1, 1)
        return following - dt.timedelta(days=1)
    return dt.date.fromisoformat(text) if text else None


def _months_before(today: dt.date, months: int) -> dt.date:
    index = today.year * 12 + today.month - 1 - months
    year, month = divmod(index, 12)
    last = (dt.date(year + (month == 11), (month + 1) % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month + 1, min(today.day, last))


def _when(row: dict, source: dict, end: bool = False):
    """The day a piece of evidence speaks for. A page that is kept up to date speaks for the
    day it was read, unless the row gives a day of its own (the last inspection, say)."""
    if row["dated"]:
        return day(row["dated"], end)
    if source["standing"] == "living":
        return day(source["retrieved"], end)
    return day(source["dated"], end)


def rate(rows: list, sources: dict, today: dt.date) -> str:
    """A to D for the evidence behind one fact, as the plan approved on 2026-12-28 set it.

    ``origin`` is who knows the thing, not who printed it. A US label speaks for the firm
    that registered it and a trade paper quoting a release speaks for the company, so
    neither makes a second source beside that company's own filing."""
    fresh, recent = _months_before(today, 18), _months_before(today, 24)
    seen = []
    for row in rows:
        source = sources.get(row["source_id"])
        if source is None or source["kind"] == "gazetteer":
            continue
        seen.append((source["kind"], row["origin"] or source["origin"], _when(row, source)))
    if not seen:
        return "D"
    if all(kind == "press" for kind, _, _ in seen):
        return "D"
    live = [(kind, who) for kind, who, when in seen if when and when >= recent]
    voices = {who for _, who in live}
    if any(kind in OFFICIAL and when and when >= fresh and voices - {who}
           for kind, who, when in seen):
        return "A"
    if any(kind in OFFICIAL for kind, _ in live):
        return "B"
    if any(kind == "company" and voices - {who} for kind, who in live):
        return "B"
    return "C"


def numbers(site: dict) -> list:
    """FDA's numbers for a plant. It holds some plants under more than one, and the sites
    register writes those with a semicolon between them."""
    return [n for n in site["fei"].split(";") if n]


def _brand(name: str | None) -> str | None:
    """A brand as a sentence writes it: the book has some in the capitals FDA's register uses."""
    return name.capitalize() if name and name.isalpha() and name.isupper() and len(name) > 4 \
        else name


HOW = {"Autoinjector", "Copackaged"}      # how a medicine comes, and no name of its own


def called(name: str) -> str:
    """A medicine by the name a reader knows it by. The book writes some as a generic with the
    brand or the code after it, and that stands by itself: Epclusa, Zenddmya, RGX-121. How it
    comes says nothing of which it is: Wainua, not Wainua (Autoinjector). Where the registry
    runs on from a code into what the medicine is, the code is its name: RP-A701, NT-112."""
    name = re.sub(r"^(Drug|Biological|Genetic): ", "", name or "")
    name = re.sub(r"^(\S*\d.*?)(: | is an? ).+", r"\1", name)
    known = re.fullmatch(r"([^()]+) \(([A-Z][\w-]+)\)", name)
    if not known or re.fullmatch("[A-Z]+", known.group(2)):     # GIP and FDC are no brands
        return name
    return known.group(1 if known.group(2) in HOW else 2)


class Reading:
    """The registers as they stood on one day, tied to the book's products and revenue."""

    def __init__(self, conn, as_of: str | None = None, root=None):
        self.today = dt.date.fromisoformat(as_of) if as_of else dt.date.today()
        self.past = bool(as_of)
        self.conn = conn
        book = {table: [{**r, "product": called(r["product"])} for r in rows]
                if rows and "product" in rows[0] else rows for table, rows in load(root).items()}
        self.sources = {r["source_id"]: r for r in book["sources"]}
        self.evidence: dict = {}
        for row in book["evidence"]:
            source = self.sources[row["source_id"]]
            known = _when(row, source, end=True) or day(source["retrieved"])
            if self.past and known > self.today:
                continue
            for subject in row["subject"].split(";"):
                self.evidence.setdefault(subject, []).append(row)
        self.sites = {r["site_id"]: r for r in self._open(book, "sites", "site")}
        self.roles = {(r["ticker"], r["site_id"]): r for r in self._open(book, "roles", "role")
                      if r["site_id"] in self.sites}
        self.links = [r for r in self._open(book, "links", "link") if r["site_id"] in self.sites]
        self.events = [r for r in self._open(book, "events", "event")
                       if r["site_id"] in self.sites]
        self.projects = [r for r in self._open(book, "projects", "project")
                         if r["site_id"] in self.sites]
        self.countries = self._open(book, "countries", "country")
        self.counts = self._open(book, "counts", "count")
        self.areas = [r for r in book["by_country"] if self._stands(r) and self._counted(r)]
        self.rules = self._open(book, "rules", "rule")
        self.agreements = {r["ticker"]: r for r in self._open(book, "agreements", "agreement")}
        self.tariffs = [r for r in book["tariffs"] if self._stands(r)]
        self.tariff_from = next((r["from"] for r in book["tariffs"] if r["code"] == "*"), "")
        self.coverage = {r["ticker"]: r for r in book["coverage"]}
        self.gaps = book["gaps"]
        self.inspections: dict = {}
        for row in book["inspections"]:
            if day(row["ended"]) <= self.today:
                self.inspections.setdefault(row["fei"], []).append(row)
        self.root = pathlib.Path(root or REGISTERS)
        self.used: set = set()
        self._totals: dict = {}
        self.names, self.assets = self._book_names()
        self.revenue = self._revenue()
        self._chains(book)

    def _stands(self, row: dict) -> bool:
        start, stop = day(row.get("from") or ""), day(row.get("until") or "", end=True)
        return not ((start and start > self.today) or (stop and stop < self.today))

    def _open(self, book: dict, table: str, kind: str) -> list:
        """The table's rows that stood on the day and that something published by then backs."""
        key = KEYS[table]
        return [r for r in book[table]
                if self._stands(r) and self.backing(f"{kind}:{r[key]}")]

    def _chains(self, book: dict) -> None:
        """What a medicine goes through besides its plants: the steps written for each therapy,
        who sells a company's medicines, each one's own US label, and the US centres."""
        self.therapies = {r["therapy_id"]: r for r in self._open(book, "therapies", "therapy")}
        self.steps = {(r["therapy_id"], r["step"]): r
                      for r in self._open(book, "therapy_steps", "step")}
        self.channels = {(r["ticker"], r["product"]): r
                         for r in self._open(book, "channels", "channel")}
        self.lists = {r["list_id"]: r for r in self._open(book, "centre_lists", "list")}
        self.centres = {r["centre_id"]: r for r in book["centres"]}
        self.centre_rows: dict = {key: [] for key in self.lists}
        self.centre_on: dict = {}
        for row in book["centre_rows"]:
            if row["list_id"] in self.lists and self._stands(row):
                self.centre_rows[row["list_id"]].append(row)
                self.centre_on.setdefault(row["centre_id"], set()).add(row["list_id"])
        self.stays: dict = {}
        for row in book["centre_stays"]:
            if self._out(row["source_id"]):
                self.stays.setdefault(row["centre_id"], {})[row["year"]] = int(row["stays"])
        self.stays_in = max((year for held in self.stays.values() for year in held), default="")
        self.stays_from = {r["source_id"] for r in book["centre_stays"]}
        self.programmes = [r for r in book["programmes"]
                           if self._stands(r) and self._out(r["source_id"])]
        self.accredited = {r["centre_id"] for r in self.programmes if r["centre_id"]}
        self._labels(book["labels"])

    def _labels(self, rows: list) -> None:
        """{(ticker, asset id, or the name where the book holds none): the label read for how a
        medicine is kept and taken}. Each is a source like any other, and is the one on file
        where that version of it already is."""
        held = {(s["url"].rpartition("setid=")[2], s["dated"]): key
                for key, s in self.sources.items() if s["kind"] == "label"}
        self.labels: dict = {}
        for row in rows:
            if self.past and day(row["dated"]) > self.today:
                continue
            key = held.setdefault((row["setid"], row["dated"]), f"label-{row['setid'][:8]}")
            self.sources.setdefault(key, {
                "source_id": key, "kind": "label", "origin": "", "dated": row["dated"],
                "publisher": "DailyMed, US National Library of Medicine",
                "title": f"US label of {row['brand']}", "standing": "dated",
                "url": DAILYMED + row["setid"], "retrieved": row["retrieved"]})
            of = int(row["asset_id"]) if row["asset_id"] else row["brand"]
            self.labels[(row["ticker"], of)] = {**row, "source_id": key}

    @staticmethod
    def label_row(label: dict, origin: str, note: str) -> dict:
        """A medicine's US label as the evidence for what it says of it."""
        return {"source_id": label["source_id"], "origin": origin, "dated": "", "quote": "",
                "basis": "reported", "checked": "data", "note": note}

    def _out(self, source_id: str) -> bool:
        """Whether a source read whole was out by the day."""
        source = self.sources[source_id]
        return (not self.past or (_when({"dated": ""}, source, end=True)
                                  or day(source["retrieved"])) <= self.today)

    def able(self, list_id: str) -> int:
        """How many centres on a list can give the therapy."""
        return sum(r["kind"] in footprint_chain.GIVES for r in self.centre_rows[list_id])

    def since(self, months: int) -> str:
        """The day some months before the one read for."""
        return _months_before(self.today, months).isoformat()

    # ---- Evidence

    def backing(self, subject: str, field: str = "") -> list:
        """The evidence for a whole row, or for one optional field of it."""
        out = []
        for row in self.evidence.get(subject, []):
            fields = [f for f in row["fields"].split(";") if f]
            if (field in fields) if field else not fields:
                out.append(row)
        return out

    def _counted(self, row: dict) -> list:
        """The evidence for a figure by country. A table read whole backs every line of it, so
        a line with nothing of its own rests on what backs the total it is part of."""
        return (self.backing(f"area:{row['fact_id']}")
                or self.backing(f"area:{row['of']}", "parts"))

    def proof(self, rows: list) -> dict:
        """A rating and the sources behind it, newest first."""
        listed = []
        for row in rows:
            source = self.sources[row["source_id"]]
            self.used.add(row["source_id"])
            when = _when(row, source)
            mark = ("judgement" if row["basis"] == "judgement" else
                    "estimated" if row["basis"] == "estimated" else
                    "filed" if source["kind"] in OFFICIAL else "published")
            listed.append({"source": row["source_id"], "origin": row["origin"] or source["origin"],
                           "dated": when.isoformat() if when else None,
                           "shown": row["dated"] or source["dated"] or source["retrieved"],
                           "mark": mark, "quote": row["quote"], "checked": row["checked"],
                           "note": row["note"]})
        listed.sort(key=lambda e: e["dated"] or "", reverse=True)
        return {"rating": rate(rows, self.sources, self.today), "evidence": listed}

    # ---- What the book knows

    def _book_names(self) -> tuple:
        short = pending_acquisitions.short_name
        names = {r["ticker"]: short(r["name"]) or r["ticker"]
                 for r in self.conn.execute("SELECT ticker, name FROM companies")}
        assets = {r["id"]: {"ticker": r["ticker"],
                            "name": called(_brand(r["brand_name"]) or r["other"])}
                  for r in self.conn.execute(
            "SELECT a.id, c.ticker, a.brand_name, COALESCE(a.generic_name, a.internal_code) AS other"
            "  FROM assets a JOIN companies c ON c.id = a.owner_company_id")}
        return names, assets

    def _reported(self, year: int) -> bool:
        """Whether a full year's figures were out by the day."""
        wait = REPORTED_AFTER if self.past else 0
        return dt.date(year, 12, 31) + dt.timedelta(days=wait) <= self.today

    def _revenue(self) -> dict:
        """{asset id: its newest full year on file}, with who reported it.

        A product with no row of its own takes the figure its forecast starts from, which its
        source says the origin of: Vyjuvek's is in Krystal's own report, Galafold's 2025 sales
        are in Amicus's (``by``), and Livdelzi's is a pace and no year's sales (``basis``). Where
        a row counts what a partner sells abroad, only the part in the US is the company's, and
        ``partner`` names who has the rest."""
        ids = sorted({int(r["asset_id"]) for r in self.links if r["asset_id"]})
        out: dict = {}
        if not ids:
            return out
        marks = ",".join("?" * len(ids))
        for r in self.conn.execute(
                f"SELECT asset_id, fiscal_year, value, unit, note FROM asset_revenue"
                f" WHERE period = 'FY' AND value IS NOT NULL AND asset_id IN ({marks})"
                f" ORDER BY fiscal_year", ids):
            if self._reported(r["fiscal_year"]):
                out[r["asset_id"]] = self._booked(r)
        for r in self.conn.execute(
                f"SELECT asset_id, value, unit, source FROM assumptions"
                f" WHERE key = 'base_revenue' AND scenario = 'base' AND value IS NOT NULL"
                f"   AND asset_id IN ({marks})", ids):
            pace, filed = PACE.match(r["source"] or ""), FILED.match(r["source"] or "")
            unit = re.fullmatch(r"mm ([A-Z]{3})", (r["unit"] or "").strip())
            if r["asset_id"] in out or not unit or not (pace or filed):
                continue
            sales = {"value": r["value"] * 1e6, "unit": unit.group(1), "by": "", "partner": ""}
            if pace and not self.past:
                out[r["asset_id"]] = {**sales, "year": int(pace.group(1)), "basis": "pace"}
            elif filed and self._reported(int(filed.group(2))):
                who, owner = filed.group(1), self.assets[r["asset_id"]]["ticker"]
                own = who == owner or self.names.get(owner, owner).startswith(who)
                out[r["asset_id"]] = {**sales, "year": int(filed.group(2)), "basis": "reported",
                                      "by": "" if own else who}
        return out

    def _booked(self, row) -> dict:
        """One year of a product's sales, less what a partner sells where its row counts that."""
        out = {"value": row["value"], "unit": row["unit"], "year": row["fiscal_year"],
               "basis": "reported", "by": "", "partner": ""}
        note = row["note"] or ""
        home, shared = HOME.search(note), SHARED.search(note)
        if home:
            out["partner"] = home.group(1)
        elif shared:
            own = self.conn.execute(
                "SELECT value FROM asset_revenue_regions WHERE asset_id = ? AND fiscal_year = ?"
                " AND region = 'US' AND unit = ?",
                (row["asset_id"], row["fiscal_year"], row["unit"])).fetchone()
            # With no split on file the figure stays whole, and is nobody's share.
            out.update({"value": own["value"], "partner": shared.group(1)} if own else
                       {"by": f"it and {shared.group(1)}"})
        return out

    def total(self, ticker: str):
        """The company's own newest full year of revenue, with the products filed inside it."""
        if ticker in self._totals:
            return self._totals[ticker]
        out = None
        for row in self.conn.execute(
                "SELECT f.company_id, f.value, f.unit, f.fiscal_year FROM financials f"
                "  JOIN companies c ON c.id = f.company_id"
                " WHERE c.ticker = ? AND f.metric = 'Revenues' AND f.period_type = 'FY'"
                "   AND f.value IS NOT NULL ORDER BY f.period_end DESC", (ticker,)):
            if self._reported(row["fiscal_year"]):
                rows = asset_revenue.fy_product_rows(self.conn, row["company_id"],
                                                     row["fiscal_year"])
                # A row that counts a partner's sales is on file whole; its own part is held here.
                own = {r["asset_id"]: self._booked(r)["value"] for r in self.conn.execute(
                    "SELECT asset_id, fiscal_year, value, unit, note FROM asset_revenue"
                    " WHERE period = 'FY' AND fiscal_year = ? AND note LIKE '%rest of the world%'",
                    (row["fiscal_year"],))}
                out = {"value": row["value"], "unit": row["unit"], "year": row["fiscal_year"],
                       "rows": [{"asset_id": r["asset_id"], "name": r["name"],
                                 "value": own.get(r["asset_id"], r["value"]), "unit": r["unit"]}
                                for r in rows]}
                break
        self._totals[ticker] = out
        return out

    def inside(self, sales: dict | None, owner: str, ticker: str) -> bool:
        """Whether a product's figure is part of the company's own total: its product, the
        same year and currency, and reported by it rather than by whoever sold it then."""
        total = self.total(ticker)
        return bool(sales and total and total["value"] and owner == ticker
                    and sales["year"] == total["year"] and sales["unit"] == total["unit"]
                    and sales["basis"] == "reported" and not sales["by"])

    def owner(self, link: dict) -> str:
        asset = self.assets.get(int(link["asset_id"])) if link["asset_id"] else None
        return asset["ticker"] if asset else link["ticker"]

    def mine(self, link: dict, ticker: str) -> bool:
        return link["ticker"] == ticker or self.owner(link) == ticker

    # ---- One site

    def fda(self, site: dict) -> dict:
        """The plant's latest manufacturing inspection. Two areas on one day read as the
        worse of the two, and a plant FDA holds under several numbers is read under them all."""
        held = numbers(site)
        if not held:
            return {"state": "unknown", "text": "No FDA plant number on file", "history": []}
        rows = sorted((r for n in held for r in self.inspections.get(n, [])),
                      key=lambda r: r["ended"], reverse=True)
        if not rows:
            return {"state": "none", "text": "None listed", "history": []}
        latest = [r for r in rows if r["ended"] == rows[0]["ended"]]
        worst = max(latest, key=lambda r: WORST.index(r["result"]))
        history = [{"ended": r["ended"], "result": r["result"], "area": r["area"],
                    "citations": [c for c in r["citations"].split(" | ") if c]} for r in rows]
        self.used.add("fda-inspections")
        return {"state": worst["result"], "text": RESULTS[worst["result"]],
                "ended": worst["ended"], "area": worst["area"], "history": history}

    def tariff(self, code: str) -> dict | None:
        """The rate on a patented medicine made in a country, before any company agreement.
        None before the tariff began."""
        rules = {r["code"]: r for r in self.tariffs if r["scope"] == "country"}
        rule = rules.get(code) or rules.get("*")
        return self._rule(rule) if rule else None

    def _rule(self, row: dict) -> dict:
        return {"scope": row["scope"], "code": row["code"], "label": row["label"],
                "rate": float(row["rate_pct"]), "from": row["from"], "until": row["until"],
                "basis": row["basis"], "note": row["note"],
                **self.proof(self.backing(f"tariff:{row['rule_id']}"))}

    def link(self, row: dict, ticker: str | None = None) -> dict:
        owner = self.owner(row)
        money = self.revenue.get(int(row["asset_id"])) if row["asset_id"] else None
        counted = row["stage"] == "commercial" and row["step"] in MAKING
        backed = self.proof(self.backing(f"link:{row['link_id']}"))
        # What settles which ingredient it makes is listed too and never counts in the rating
        backed["evidence"] += self.proof(self.backing(f"link:{row['link_id']}", "part"))["evidence"]
        return {"id": row["link_id"], "asset_id": int(row["asset_id"]) if row["asset_id"] else None,
                "product": row["product"], "step": row["step"], "stage": row["stage"],
                "market": [m for m in row["market"].split(";") if m], "sole": row["sole"],
                "sole_text": SOLE.get(row["sole"], ""), "note": row["note"],
                "part": words.part(row["note"]) if row["step"] in words.INGREDIENT else None,
                "owner": owner, "owner_name": self.names.get(owner, owner),
                "mine": ticker is None or self.mine(row, ticker), "counted": counted,
                "revenue": money, **backed}

    def at_stake(self, links: list, ticker: str) -> dict:
        """What rests on one site for one company: each product made there counted once.

        ``value`` is products in the company's own reported revenue, so ``share`` is a share
        of something. A product a partner books is given at the partner's figure with no
        share. ``others`` are made there too and stand outside that total: an older year, a
        pace, or a year another company reported. ``size`` is what the marker is drawn at.
        ``spread`` names what is made there and at many plants like it, which rests on none.
        A site's ``firm`` is the same read from links rated A or B alone, where that differs."""
        made, spread = {}, {}
        for row in links:
            if not (row["counted"] and row["mine"] and row["revenue"]):
                continue
            if row["sole"] == SPREAD:
                spread[row["product"]] = self.alike(row["asset_id"])
                continue
            have = made.setdefault(row["asset_id"], {
                "name": row["product"], **row["revenue"], "owner": row["owner"], "sole": "",
                "alone": set(), "inside": self.inside(row["revenue"], row["owner"], ticker)})
            have["sole"] = row["sole"] or have["sole"]
            if row["sole"] in ("only", "own_only"):
                have["alone"].add(row["step"])
        rows = sorted(made.values(), key=lambda m: -m["value"])
        booked = [m for m in rows if m["owner"] != ticker]
        now = [m for m in rows if m["inside"]] or booked
        value, only = sum(m["value"] for m in now), [m for m in now
                                                     if m["sole"] in ("only", "own_only")]
        others = [{k: m[k] for k in ("name", "value", "unit", "year", "basis", "by")}
                  for m in rows if m not in now]
        total = self.total(ticker)
        share = total and now and now[0]["inside"]
        return {"value": value, "unit": (now or rows)[0]["unit"] if rows else None,
                "year": now[0]["year"] if now else None, "products": [m["name"] for m in now],
                "booked_by": self.names.get(now[0]["owner"]) if now and not share else None,
                "share": value / total["value"] if share else None,
                "only": sum(m["value"] for m in only), "only_products": [m["name"] for m in only],
                "only_for": words.alone_for([(m["name"], m["alone"]) for m in only]),
                "only_share": sum(m["value"] for m in only) / total["value"] if share else None,
                "others": others, "size": value or sum(m["value"] for m in others),
                "spread": [{"name": name, "plants": n} for name, n in sorted(spread.items())]}

    def buying(self, ticker: str) -> set:
        """The assets that come with a company this one has agreed to buy and does not own yet.
        The book holds them as the buyer's, and their own maker still sells them."""
        deals = pending_acquisitions.rows(closings=deal_closings.closed(self.conn))
        found = [acquired_models.find_asset(self.conn, ticker, deal["asset"])
                 for deal in deals if deal["acquirer"].upper() == ticker]
        return {asset["id"] for asset in found if asset}

    def alike(self, asset_id: int | None) -> int:
        """How many plants make a medicine that each of them makes for the patients nearby."""
        return len({r["site_id"] for r in self.links if r["sole"] == SPREAD
                    and r["asset_id"] == str(asset_id) and r["stage"] == "commercial"})

    def event(self, row: dict) -> dict:
        return {"id": row["event_id"], "site": row["site_id"], "ticker": row["ticker"],
                "company": self.names.get(row["ticker"], row["ticker"]), "kind": row["kind"],
                "product": row["product"], "date": row["date"], "agency": row["agency"],
                "title": row["title"], "detail": row["detail"],
                "ahead": day(row["date"], end=True) >= self.today and row["kind"] == "decision",
                **self.proof(self.backing(f"event:{row['event_id']}"))}

    def project(self, row: dict, ticker: str | None = None) -> dict:
        """One project. Two companies share many plants, so one that is not this company's
        says whose it is."""
        shared = row["shared_with"].split(";")          # one amount, printed for several sites
        twins = [p["name"] for p in self.projects if p["project_id"] in shared]
        owner = row["ticker"]
        return {"id": row["project_id"], "site": row["site_id"], "ticker": owner,
                "whose": "" if owner == ticker else self.names.get(owner, owner),
                "name": row["name"], "status": row["status"],
                "status_text": PROJECT_STATUS[row["status"]], "ahead": row["status"] in AHEAD,
                "leaving": row["status"] in LEAVING,
                "announced": row["announced"],
                "amount": float(row["amount"]) if row["amount"] else None,
                "currency": row["currency"], "shared_with": row["shared_with"],
                "shared_name": words.listed(twins), "due": row["due"],
                "due_text": row["due_text"], "jobs": int(row["jobs"]) if row["jobs"] else None,
                "purpose": row["purpose"],
                "place": self.place(self.sites[row["site_id"]]),
                **self.proof(self.backing(f"project:{row['project_id']}"))}

    def place(self, site: dict) -> str:
        """The town and what a reader needs to find it."""
        parts = [site["city"]]
        if site["country"] == "US" and site["region"]:
            parts.append(site["region"])
        elif COUNTRIES[site["country"]][1] != site["city"]:
            parts.append(COUNTRIES[site["country"]][1])
        return ", ".join(parts)

    def site(self, site_id: str, ticker: str | None = None) -> dict:
        """One place, in full. With a ticker, revenue and role are that company's."""
        row = self.sites[site_id]
        links = [self.link(l, ticker) for l in self.links if l["site_id"] == site_id]
        # A medicine two covered companies sell has a row for each, and a company reads its own.
        own = {(l["product"], l["step"]) for l in links if ticker and l["mine"]}
        links = [l for l in links if l["mine"] or (l["product"], l["step"]) not in own]
        links.sort(key=lambda l: (not l["mine"], not l["counted"],
                                  -(l["revenue"] or {}).get("value", 0), l["product"],
                                  list(STEPS).index(l["step"])))
        users = [{"ticker": t, "name": self.names.get(t, t), "role": r["role"], "uses": r["uses"]}
                 for (t, s), r in self.roles.items() if s == site_id]
        users.sort(key=lambda u: (u["role"] not in ("owned", "leased"), u["name"]))
        role = self.roles.get((ticker, site_id)) if ticker else None
        how = role["role"] if role else "partner"
        making = "manufacturing" in row["kind"].split(";")
        code = row["country"]
        facts = {f: {"text": row[f], **self.proof(self.backing(f"site:{site_id}", f))}
                 for f in ("since", "size", "staff", "capacity", "hazard")
                 if row[f] and self.backing(f"site:{site_id}", f)}
        out = {"id": site_id, "name": row["name"], "operator": row["operator"],
               "owner": ({"ticker": row["owner_ticker"],
                          "name": self.names.get(row["owner_ticker"], row["owner_ticker"])}
                         if row["owner_ticker"] else None),
               "kinds": row["kind"].split(";"), "address": row["address"], "city": row["city"],
               "region": row["region"], "postcode": row["postcode"], "country": code,
               "country_id": COUNTRIES[code][0], "country_name": COUNTRIES[code][1],
               "place": self.place(row), "lat": float(row["lat"]), "lon": float(row["lon"]),
               "precision": row["precision"], "fei": ", ".join(numbers(row)),
               "status": row["status"],
               "status_text": SITE_STATUS[row["status"]], "note": row["note"], "facts": facts,
               "role": how if ticker else None, "uses": role["uses"] if role else "",
               "group": (None if not ticker or not making else
                         "own" if how in ("owned", "leased") else "contract"),
               "built": making and row["status"] in BUILT,
               "users": users, "links": links, "fda": self.fda(row) if making else None,
               "events": sorted((self.event(e) for e in self.events if e["site_id"] == site_id),
                                key=lambda e: e["date"], reverse=True),
               "projects": sorted((self.project(p, ticker) for p in self.projects
                                   if p["site_id"] == site_id), key=lambda p: bool(p["whose"])),
               **self.proof(self.backing(f"site:{site_id}"))}
        self.used.add(row["geo_source"])
        out["geo_source"] = row["geo_source"]
        out["revenue"] = None
        if ticker:
            whole = self.at_stake(links, ticker)
            firm = self.at_stake([l for l in links if l["rating"] in ("A", "B")], ticker)
            out["revenue"] = {**whole, "firm": firm if firm != whole else None}
        return out

    # ---- One company

    def decisions(self, ticker: str) -> list:
        """The calendar's pending regulator dates. ``when`` is the period, where the day on file
        is only the last of the month, quarter or half the company gave. A row tied to another
        company's medicine is a mistake in the calendar and is left out. A date the registers
        hold themselves is dropped by the caller."""
        if self.past:       # the calendar holds today's pending dates only
            return []
        out = []
        for row in self.conn.execute(
                f"SELECT k.asset_id, COALESCE(k.guided_date, k.expected_date) AS date, k.title,"
                f"       CASE WHEN k.guided_date IS NULL THEN k.date_confidence"
                f"            ELSE k.guided_confidence END AS width"
                f"  FROM catalysts k JOIN companies c ON c.id = k.company_id"
                f" WHERE c.ticker = ? AND k.status = 'pending'"
                f"   AND k.catalyst_type IN ({','.join('?' * len(DECISIONS))})"
                f"   AND COALESCE(k.guided_date, k.expected_date) >= ?"
                f" ORDER BY 2, k.id", (ticker, *DECISIONS, self.today.isoformat())):
            asset = self.assets.get(row["asset_id"])
            if asset and asset["ticker"] != ticker:
                continue
            name = NOT_THE_NAME.sub("", row["title"]).strip()
            name = re.sub("^[a-z](?=[a-z])", lambda m: m[0].upper(), name)      # not mRNA-1010
            out.append({"asset_id": row["asset_id"], "date": row["date"], "title": row["title"],
                        "name": name,
                        "when": (readout_dates._period_label(row["date"], row["width"])
                                 if row["width"] in readout_dates.WIDTH_MONTHS else "")})
        return out

    def products(self, ticker: str, sites: list) -> tuple:
        """Each product of the company's once, with where it is made; and the products it
        sells that no source read ties to a plant."""
        total = self.total(ticker)
        found: dict = {}
        for site in sites:
            for link in site["links"]:
                if not link["mine"]:
                    continue
                key = link["asset_id"] or link["product"]
                have = found.setdefault(key, {
                    "key": str(key), "asset_id": link["asset_id"], "name": link["product"],
                    "revenue": link["revenue"], "owner": link["owner"],
                    "owner_name": link["owner_name"], "sites": []})
                have["sites"].append({"site": site["id"], "step": link["step"],
                                      "stage": link["stage"], "market": link["market"],
                                      "sole": link["sole"], "counted": link["counted"],
                                      **({"part": link["part"]} if link["part"] else {})})
        out = []
        for have in found.values():
            words.jobs(have["sites"])
            made = [s for s in have["sites"] if s["counted"]]
            have["placed"], have["alike"] = bool(made), self.alike(have["asset_id"])
            have["inside"] = self.inside(have["revenue"], have["owner"], ticker)
            have["share"] = have["revenue"]["value"] / total["value"] if have["inside"] else None
            # Where a US source (a US label, a filing) names a plant, where only the EU
            # register does, and where only a licence in Taiwan, Singapore or New Zealand
            # does. Neither of those two says what is shipped to the US. A plant said to make
            # it for China is none of the three.
            named = {s["site"] for s in made if {"US", "World"} & set(s["market"])}
            europe = {s["site"] for s in made if "EU" in s["market"]} - named
            asia = {s["site"] for s in made if {"Asia", "NZ"} & set(s["market"])} - named - europe
            have["us_named"], have["eu_only"] = sorted(named), sorted(europe)
            have["asia_only"] = sorted(asia)
            have["allowed"] = sorted({s["site"] for s in have["sites"]
                                      if s["stage"] == "authorised"})
            have["origin"] = sorted({c["country"] for c in self.countries
                                     if c["ticker"] == ticker and c["kind"] == "origin"
                                     and c["asset_id"] == str(have["asset_id"])})
            out.append(have)
        out.sort(key=lambda p: (-(p["revenue"] or {}).get("value", 0), p["name"]))
        placed = {p["asset_id"] for p in out if p["placed"]}
        unplaced = [{**r, "year": total["year"], "share": r["value"] / total["value"]}
                    for r in (total["rows"] if total else [])
                    if r["asset_id"] not in placed and r["value"] > 0]
        return out, unplaced

    def company(self, ticker: str) -> dict:
        known = {s for t, s in self.roles if t == ticker}
        known |= {l["site_id"] for l in self.links if self.mine(l, ticker)}
        sites = [self.site(s, ticker) for s in sorted(known)]
        products, unplaced = self.products(ticker, sites)
        total = self.total(ticker)
        placed = [p for p in products if p["placed"] and p["inside"]]
        dated = self._ahead(ticker, sites)
        for site in sites:
            site["next"] = next((d for d in dated if site["id"] in d["sites"]), None)
        name = self.names.get(ticker, ticker)
        found = self.coverage.get(ticker)
        out = {
            "ticker": ticker, "name": name, "as_of": self.today.isoformat(), "past": self.past,
            "researched": {"on": found["researched_on"], "note": found["note"]} if found else None,
            "researched_companies": [{"ticker": t, "name": self.names.get(t, t)}
                                     for t in sorted(self.coverage)],
            "revenue": {"total": total and {k: total[k] for k in ("value", "unit", "year")},
                        "placed": sum(p["revenue"]["value"] for p in placed),
                        "placed_share": sum(p["share"] for p in placed) if placed else None,
                        "unplaced": unplaced},
            "products": products, "sites": sites,
            "projects": sorted((self.project(p, ticker) for p in self.projects
                                if p["site_id"] in known and p["ticker"] == ticker),
                               key=self._project_order),
            "countries": [{"code": c["country"], "id": COUNTRIES[c["country"]][0],
                           "name": COUNTRIES[c["country"]][1], "kind": c["kind"],
                           "product": c["product"], "text": c["text"],
                           **self.proof(self.backing(f"country:{c['fact_id']}"))}
                          for c in self.countries if c["ticker"] == ticker],
            "tariff": self._company_tariff(ticker, sites),
            "by_country": self.by_country(ticker), "rules": self._rules(),
            "counts": [{"what": c["what"], "stated": c["stated"], "as_of": c["as_of"],
                        "note": c["note"], **self.proof(self.backing(f"count:{c['count_id']}"))}
                       for c in self.counts if c["ticker"] == ticker],
            "gaps": [g["text"] for g in self.gaps if g["ticker"] == ticker] if found else [],
            "changed": self.changed(known, ticker, self.today - dt.timedelta(days=365)),
            "due": dated,
            "limits": list(LIMITS) + ([PAST_LIMIT] if self.past else []),
            "ratings": RATINGS}
        out["counts"] += [self._staff(r) for r in out["by_country"]
                          if r["what"] == "staff" and r["value"] and r["area"]]
        out["trials"] = footprint_trials.for_page(self, ticker, products, self.root)
        out["matters"] = self._matters(sites)
        out["china"], out["people"] = views.china(out), views.people(out)
        out["chain"] = footprint_chain.build(self, out) if found or products else None
        out["engine"] = self._engine(ticker)
        out["views"], out["opens"] = views.offered(out)
        out["answers"] = words.answers(out)
        out["gaps"] += words.undecided(dated)       # after the answers, which open with the first
        out["sources"] = self._sources()
        return out

    # ---- Country by country

    def by_country(self, ticker: str) -> list:
        """The company's sales and staff by country or region, each with its share of the
        total it is part of. A region the company names and no map draws has no code."""
        rows = [r for r in self.areas if r["ticker"] == ticker]
        whole = {r["fact_id"]: float(r["value"]) for r in rows if r["area"] == "*"}
        out = []
        for r in rows:
            value = float(r["value"]) if r["value"] else None
            of = whole.get(r["of"])
            out.append({"id": r["fact_id"], "what": r["what"], "area": r["area"],
                        "covers": r["covers"], "label": r["label"], "value": value,
                        "unit": r["unit"], "as_of": r["as_of"], "period": r["period"],
                        "stated": r["stated"], "of": r["of"], "note": r["note"],
                        "share": value / of if of and value is not None else None,
                        "figure": self._figure(r, value, of),
                        "listed": bool(self.backing(f"area:{r['fact_id']}", "covers")),
                        **self.proof(self._counted(r))})
        out.sort(key=lambda r: (r["what"], r["area"] != "*", -(r["value"] or 0), r["label"]))
        return out

    @staticmethod
    def _figure(row: dict, value: float | None, of: float | None) -> str:
        """The figure in words: "$5.43bn of $46.88bn" or "Over 17,000 of 96,100"."""
        if value is None:
            return ""
        say = (lambda v: words.money(v, row["unit"])) if row["what"] == "sales" else (
            lambda v: f"{v:,.0f}")
        first = row["stated"] or say(value)
        return f"{first} of {say(of)}" if of else first

    def _staff(self, row: dict) -> dict:
        """A staff figure as one of the counts the company states."""
        return {"what": "Employees" + (f" in {row['label']}" if row["area"] != "*" else ""),
                "stated": row["stated"] or f"{row['value']:,.0f}", "as_of": row["as_of"],
                "note": row["note"], "rating": row["rating"], "evidence": row["evidence"]}

    def _rules(self) -> list:
        """The law that bears on where a medicine comes from. A rule on how one reaches a patient
        is read with the step it is about."""
        return [self.rule(r["rule_id"]) for r in self.rules if r["country"] != "US"]

    def rule(self, rule_id: str) -> dict | None:
        row = next((r for r in self.rules if r["rule_id"] == rule_id), None)
        return row and {"id": rule_id, "country": row["country"], "title": row["title"],
                        "text": row["text"], **self.proof(self.backing(f"rule:{rule_id}"))}

    def _engine(self, ticker: str) -> str | None:
        """Which of the terminal's three kinds of company this is, as the valuation reads it."""
        company = self.conn.execute("SELECT id FROM companies WHERE ticker = ?",
                                    (ticker,)).fetchone()["id"]
        rates = {"USD": 1.0, **{r["base"]: r["rate"] for r in self.conn.execute(
            "SELECT base, rate FROM fx_rates WHERE quote = 'USD' AND as_of ="
            " (SELECT MAX(as_of) FROM fx_rates WHERE quote = 'USD')")}}
        return engines.assign(self.conn, company,
                              productivity.latest_revenue(self.conn, company, rates))

    def _sources(self) -> dict:
        return {k: {f: self.sources[k][f] for f in
                    ("kind", "publisher", "title", "dated", "standing", "url", "retrieved")}
                for k in sorted(self.used)}

    @staticmethod
    def _project_order(row: dict) -> tuple:
        return (not row["ahead"], row["due"] or "9999", -(row["amount"] or 0), row["name"])

    def _company_tariff(self, ticker: str, sites: list) -> dict:
        """The company's own agreement, the rate where each of its plants stands, and the
        rules for whole classes of product. Nothing here is turned into a cost."""
        codes = {s["country"] for s in sites if s["group"]}
        codes |= {c["country"] for c in self.countries if c["ticker"] == ticker}
        row = self.agreements.get(ticker)
        out = {"status": "unread", "summary": "Not checked for this company.", "rate": None,
               "until": "", "rating": None, "evidence": []}
        if row is not None:
            out = {"status": row["status"], "summary": row["summary"],
                   "rate": float(row["rate_pct"]) if row["rate_pct"] else None,
                   "until": row["until"], **self.proof(self.backing(f"agreement:{ticker}"))}
        out["countries"] = {code: rule for code in sorted(codes)
                            for rule in [self.tariff(code)] if rule}
        out["rules"] = [self._rule(r) for r in self.tariffs if r["scope"] != "country"]
        out["from"] = self.tariff_from      # the day it reached every company
        if row is None and not self.tariff("*"):
            out |= {"status": "before", "summary": words.not_yet(out)}
        return out

    def _ahead(self, ticker: str, sites: list) -> list:
        """What is due next: the regulator's decisions, and openings, closures and sales at a
        site on file. A decision on a medicine with no plant on file has no sites, and a plant
        that makes it for China alone is not one FDA's decision turns on. ``key`` is the
        medicine's own, as ``products`` gives it, whether or not the book holds it. A site a past
        day did not know yet is never named, because nothing on the page opens it."""
        here, where, names, pairs = {s["id"] for s in sites}, {}, {}, {}
        for site in sites:
            for link in site["links"]:
                if link["mine"] and link["step"] in MAKING:
                    key = link["asset_id"] or link["product"]
                    if link["market"] != ["China"]:
                        where.setdefault(key, set()).add(site["id"])
                    names[key] = link["product"]
                    pairs.update({name: key for name in link["product"].split(" / ")})
        out, held = [], set()
        for row in self.events:
            if (row["kind"] != "decision" or row["ticker"] != ticker
                    or day(row["date"], end=True) < self.today):
                continue
            held.add((row["asset_id"], row["date"]))
            key = int(row["asset_id"]) if row["asset_id"] else row["product"]
            out.append({"date": row["date"], "title": row["title"], "kind": "decision",
                        "product": row["product"], "key": str(key),
                        "sites": sorted(where.get(key, set()) | {row["site_id"]} & here),
                        "from": "register",
                        **self.proof(self.backing(f"event:{row['event_id']}"))})
        for row in self.decisions(ticker):
            key = row["asset_id"]
            if (str(key or ""), row["date"]) in held:
                continue
            if key not in where:        # one row of the registers can be for two brands
                key = pairs.get(row["name"], key)
            out.append({"date": row["date"], "title": row["title"], "kind": "decision",
                        "product": names.get(key, row["name"]), "key": str(key or ""),
                        "sites": sorted(where.get(key, ())), "from": "calendar",
                        **({"when": row["when"]} if row["when"] else {})})
        for row in self.projects:
            if (row["ticker"] == ticker and row["status"] in AHEAD + LEAVING and row["due"]
                    and row["site_id"] in here and day(row["due"], end=True) >= self.today):
                title = f"{row['name']} due" if row["status"] in AHEAD else row["name"]
                out.append({"date": row["due"], "title": title, "kind": "project",
                            "product": "", "key": "", "sites": [row["site_id"]],
                            "from": "register",
                            "when": row["due_text"]})
        return sorted(out, key=lambda d: (day(d["date"], end=True), d["title"]))

    def changed(self, known: set, ticker: str, since: dt.date, rows: bool = False) -> list:
        """What has happened at a company's sites since a day, newest first. ``rows`` adds the
        record behind each line, for a reader outside the page."""
        out = []
        for site_id in sorted(known):
            site = self.sites[site_id]

            def add(date: str, kind: str, title: str, row: dict | None) -> None:
                out.append({"date": date, "site": site_id, "kind": kind, "title": title,
                            "place": self.place(site), **({"row": row} if rows else {})})
            for row in sorted((e for e in self.events if e["site_id"] == site_id),
                              key=lambda e: e["date"], reverse=True):
                if (row["kind"] != "decision" and since <= day(row["date"], end=True)
                        and day(row["date"]) <= self.today):
                    # Another company's medicine, turned down over a plant this one uses too.
                    other = row["kind"] == "rejection" and row["ticker"] not in ("", ticker)
                    add(row["date"], row["kind"],
                        f"{site['city']}: {row['title']}" if other else row["title"], row)
            fda = self.fda(site) if "manufacturing" in site["kind"].split(";") else {}
            if fda.get("state") == "OAI" and day(fda["ended"]) >= since:
                add(fda["ended"], "inspection",
                    f"FDA inspection of {site['name']}: official action indicated", None)
            for row in self.projects:
                told = day(row["announced"]) if len(row["announced"]) == 10 else None
                if (row["site_id"] == site_id and row["ticker"] == ticker and told
                        and since <= told <= self.today and row["status"] != "operating"):
                    add(row["announced"], "project", f"{row['name']} announced", row)
        return sorted(out, key=lambda c: c["date"], reverse=True)

    def feed(self, days: int, ticker: str | None = None) -> list:
        """The same as lines of the terminal's change feed, for one company or for all.

        FDA trouble at a plant concerns everyone who uses it. It is rated high for the company
        that runs the plant and for one whose medicines, sold or lined up, are made there. A
        rejection, a change or a plan with a company's name on it is that company's alone."""
        where, made = {}, {}
        for held, site_id in self.roles:
            where.setdefault(held, set()).add(site_id)
        for link in self.links:
            for held in {link["ticker"], self.owner(link)}:
                where.setdefault(held, set()).add(link["site_id"])
                names = made.setdefault((held, link["site_id"]), [])
                if (link["step"] in MAKING and link["stage"] in ("commercial", "planned")
                        and link["sole"] != SPREAD and link["product"] not in names):
                    names.append(link["product"])
        since, out = self.today - dt.timedelta(days=days), []
        for held in [ticker] if ticker else sorted(where):
            for line in self.changed(where.get(held, set()), held, since, rows=True):
                row, kind, site_id = line["row"] or {}, line["kind"], line["site"]
                plant = kind in ("inspection", "warning_letter")
                if not plant and row["ticker"] not in ("", held):
                    continue
                here = made.get((held, site_id), [])
                role = self.roles.get((held, site_id)) or {"role": "partner"}
                runs = role["role"] in ("owned", "leased")
                headline, reason = f"{held} {line['title']}", line["place"]
                if plant:
                    named = here[:2] + ([f"{len(here) - 2} more"] if len(here) > 2 else [])
                    reason = (f"plant behind {words.listed(named)}" if here else
                              "its own plant" if runs else "a plant it uses")
                elif kind == "rejection":
                    reason = f"over {self.sites[site_id]['name']}"
                elif kind == "project":
                    if row["status"] != "announced":
                        reason += f"; {PROJECT_STATUS[row['status']].lower()}"
                    if row["amount"] and not row["shared_with"]:
                        headline += f", {words.money(float(row['amount']), row['currency'])}"
                key = "project" if kind == "project" else "event"
                backed = (self.proof(self.backing(f"{key}:{row[key + '_id']}"))["evidence"]
                          if row else [])
                source = backed[0]["source"] if backed else "fda-inspections"
                out.append({"kind": "site", "change_type": f"site_{kind}", "date": line["date"],
                            "significance": ("high" if kind == "rejection" or plant and
                                             (here or runs) else "medium"),
                            "ticker": held, "site": site_id, "headline": headline,
                            "reason": reason, "url": self.sources[source]["url"]})
        return out

    @staticmethod
    def _matters(sites: list) -> list:
        """The three plants with most resting on them. Where no sales are placed at one, the
        plants that make a medicine whose sales are not on file, else those lined up to make
        one, else those that make what is in trials."""
        def firm(site):
            return (site["group"] != "own", site["rating"],
                    -len({e["origin"] for e in site["evidence"]}), site["name"])
        selling = [s for s in sites if s["revenue"]["size"]]
        if selling:
            picked = sorted(selling, key=lambda s: (-s["revenue"]["value"],
                                                    -s["revenue"]["size"], *firm(s)))
            return [s["id"] for s in picked[:3]]
        for stage in ("commercial", "planned", "clinical"):
            picked = sorted(words.doing(sites, stage)[0], key=lambda s: (
                s["status"] != "operating",
                min(list(STEPS).index(l["step"]) for l in s["links"] if l["mine"]), *firm(s)))
            if picked:
                break
        return [s["id"] for s in picked[:3]]


# ---- The routes' two reads ----------------------------------------------------------------------

def for_company(conn, ticker: str, as_of: str | None = None, root=None,
                verdict: dict | None = None) -> dict | None:
    """The Footprint tab for one company, or None where the ticker is not covered.

    ``verdict`` is the company's valuation as it was last computed, passed in so that a
    product can show the value the terminal already gives it. None is computed here."""
    own = conn is None
    conn = conn or db.get_connection()
    try:
        ticker = ticker.strip().upper()
        if not conn.execute("SELECT 1 FROM companies WHERE ticker = ?", (ticker,)).fetchone():
            return None
        reading = Reading(conn, as_of, root)
        page = reading.company(ticker)
        page["peers"] = footprint_peers.for_page(reading, page, _stamp(reading.root))
        page["values"] = _values(conn, ticker, None if as_of else verdict)
        page["newer"] = None if as_of else _newer(conn, ticker, root)
        return page
    finally:
        if own:
            conn.close()


def for_feed(conn, days: int = FEED_DAYS, ticker: str | None = None, root=None) -> list:
    """What happened at the companies' sites, as lines of the terminal's change feed."""
    own = conn is None
    conn = conn or db.get_connection()
    try:
        return Reading(conn, None, root).feed(days, ticker.strip().upper() if ticker else None)
    finally:
        if own:
            conn.close()


def _newer(conn, ticker: str, root=None) -> dict | None:
    """What the company has said of its sites, or was expected to have done, since its records
    were last read: each filing with its sentences. It points to a source to read and is never
    a fact of the page's own."""
    import footprint_upkeep     # it reads this module's registers, so it is asked for here
    got = footprint_upkeep.for_company(conn, ticker, root=root)
    if not got or not got["items"]:
        return None
    rows: list = []
    for item in got["items"][:NEWER_SHOWN]:
        text = words.trimmed(item["text"], NEWER_LONG)
        if item["kind"] != "filing":
            rows.append({"date": item["date"], "title": text, "url": item["url"], "said": []})
            continue
        if not rows or not rows[-1]["said"] or rows[-1]["url"] != item["url"]:
            rows.append({"date": item["date"], "title": f"{item['title']} filing",
                         "url": item["url"], "said": []})
        rows[-1]["said"].append(text)
    return {"since": got["read"], "count": len(got["items"]),
            "more": max(0, len(got["items"]) - NEWER_SHOWN), "rows": rows}


def _values(conn, ticker: str, verdict: dict | None) -> dict:
    """{asset id: the company's share of its rNPV} from the last valuation, in the currency
    the book keeps the company in."""
    if not verdict or not verdict.get("modelled"):
        return {"loaded": False, "unit": None, "rows": {}}
    unit = conn.execute("SELECT reporting_currency FROM companies WHERE ticker = ?",
                        (ticker,)).fetchone()["reporting_currency"]
    return {"loaded": True, "unit": unit or "USD",
            "rows": {str(m["asset_id"]): {"value": m["rnpv_share"] * 1e6,
                                          "counted": bool(m.get("counted"))}
                     for m in verdict["modelled"] if m.get("rnpv_share") is not None}}


def for_site(conn, site_id: str, as_of: str | None = None, root=None) -> dict | None:
    """One site with every company and product tied to it, or None where it is not on file."""
    own = conn is None
    conn = conn or db.get_connection()
    try:
        reading = Reading(conn, as_of, root)
        if site_id not in reading.sites:
            return None
        site = reading.site(site_id)
        rule = reading.tariff(site["country"]) if site["fda"] else None
        return {"as_of": reading.today.isoformat(), "site": site, "tariff": rule,
                "ratings": RATINGS, "sources": reading._sources()}
    finally:
        if own:
            conn.close()
