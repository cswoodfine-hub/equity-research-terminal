"""Checks on the Footprint registers: every way they can be wrong that a program can see.

    backend/.venv/bin/python backend/footprint_check.py            # one line a fault
    backend/.venv/bin/python backend/footprint_check.py quotes     # quotes against the filings held
    backend/.venv/bin/python backend/footprint_check.py show BMRN  # what the tab says, as text

A place is held to its country by the outlines the globe draws, so a swapped sign or a
latitude typed for a longitude cannot reach the page. Every row, and every size, staff
count, capacity, hazard and "only plant", needs a source of its own.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys

import db
from footprint import (COUNTRIES, KEYS, MAKING_AREAS, OFFICIAL, PROJECT_STATUS, RESULTS, ROLES,
                       ROOT, SITE_KINDS, SITE_STATUS, SOLE, SOURCE_KINDS, STAGES, STEPS, day,
                       for_company, load)
from footprint_words import money

SEED = ROOT / "data" / "companies_seed.csv"
OUTLINES = ROOT / "frontend" / "components" / "footprint" / "vendor" / "countries-50m.json"
COAST = 0.1          # degrees a harbour plant may stand off the coast the outlines give it
QUOTE_WORDS = 15     # a quote from a web page is shorter than this, and there is one a page

# The evidence a subject like "site:novato-biomarin" is about, and the fields of a row that
# say more than "this exists" and so need evidence of their own.
SUBJECTS = {"site": "sites", "role": "roles", "link": "links", "event": "events",
            "project": "projects", "country": "countries", "agreement": "agreements",
            "tariff": "tariffs", "count": "counts"}
FIELDS = {"site": ("since", "size", "staff", "capacity", "hazard"), "link": ("sole",)}
# What the page prints in our own words, held to the house style.
OWN_WORDS = {"sites": ("name", "size", "staff", "capacity", "hazard", "note"), "roles": ("uses",),
             "links": ("note",), "events": ("title", "detail"),
             "projects": ("name", "due_text", "purpose"), "countries": ("text",),
             "tariffs": ("label", "basis", "note"), "agreements": ("summary",),
             "counts": ("what", "stated", "note"), "gaps": ("text",), "coverage": ("note",),
             "evidence": ("note",)}
DATES = {"sources": ("dated", "retrieved"), "sites": ("since", "from", "until"),
         "roles": ("from", "until"), "links": ("from", "until"), "inspections": ("ended",),
         "events": ("date",), "projects": ("announced", "due", "from", "until"),
         "countries": ("from", "until"), "tariffs": ("from", "until"),
         "agreements": ("from", "until"), "counts": ("as_of",), "coverage": ("researched_on",)}
ALLOWED = {"sources": {"kind": SOURCE_KINDS, "standing": ("living", "dated")},
           "sites": {"status": SITE_STATUS, "precision": ("address", "postcode", "city"),
                     "country": COUNTRIES},
           "roles": {"role": ROLES},
           "links": {"step": STEPS, "stage": STAGES, "sole": ("", *SOLE)},
           "inspections": {"result": RESULTS, "area": MAKING_AREAS},
           "events": {"kind": ("warning_letter", "rejection", "decision", "change")},
           "projects": {"status": PROJECT_STATUS},
           "countries": {"kind": ("origin", "operations"), "country": COUNTRIES},
           "tariffs": {"scope": ("country", "company", "class")},
           "agreements": {"status": ("agreement", "listed", "none")}}


# ---- The outlines ---------------------------------------------------------------------------

def rings(path=None) -> dict:
    """{country number: rings of (lon, lat)} from the file the globe draws."""
    with open(path or OUTLINES, encoding="utf-8") as handle:
        topo = json.load(handle)
    (kx, ky), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        line = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            line.append((x * kx + tx, y * ky + ty))
        arcs.append(line)
    out: dict = {}
    for shape in topo["objects"]["countries"]["geometries"]:
        polygons = {"Polygon": [shape.get("arcs")],
                    "MultiPolygon": shape.get("arcs")}.get(shape["type"]) or []
        for ring in (ring for polygon in polygons for ring in polygon):
            points: list = []
            for index in ring:
                line = arcs[index] if index >= 0 else arcs[~index][::-1]
                points += line[1:] if points else line
            out.setdefault(str(shape.get("id")).zfill(3), []).append(points)
    return out


def inside(lon: float, lat: float, shape: list) -> bool:
    hit = False
    for ring in shape:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


def near(lon: float, lat: float, shape: list, degrees: float = COAST) -> bool:
    """Whether a point is within a distance of the outline."""
    kx = max(0.1, math.cos(math.radians(lat)))
    for ring in shape:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            ax, ay = (x1 - lon) * kx, y1 - lat
            dx, dy = (x2 - x1) * kx, y2 - y1
            length = dx * dx + dy * dy
            t = max(0.0, min(1.0, -(ax * dx + ay * dy) / length)) if length else 0.0
            if math.hypot(ax + t * dx, ay + t * dy) <= degrees:
                return True
    return False


# ---- The rules ------------------------------------------------------------------------------

def problems(book: dict | None = None, conn=None, outlines=None) -> list:
    """Every fault found, one line each. An empty list is a pass."""
    book = book or load()
    ids = {table: {row[key] for row in book[table]} for table, key in KEYS.items()}
    return (_shape(book, ids) + _places(book, outlines) + _tied(book, ids)
            + _products(book, conn) + _evidence(book, ids))


def _name(table: str, row: dict) -> str:
    return f"{table} {row.get(KEYS.get(table, ''), row.get('subject', ''))[:70]}"


def _shape(book: dict, ids: dict) -> list:
    """Ids once each, dates that are dates, words from the lists, covered companies, and
    our own words in the house style."""
    out = []
    with open(SEED, newline="", encoding="utf-8") as handle:
        covered = {r["ticker"] for r in csv.DictReader(handle)}
    for table, key in KEYS.items():
        if "" in ids[table]:
            out.append(f"{table}: a row with no {key}")
        if len(ids[table]) != len(book[table]):
            seen: set = set()
            out += [f"{_name(table, r)}: twice" for r in book[table]
                    if r[key] in seen or seen.add(r[key])]
    for table, rows in book.items():
        for row in rows:
            for field in DATES.get(table, ()):
                try:
                    day(row[field])
                except ValueError:
                    out.append(f"{_name(table, row)}: {field} is not a date: {row[field]}")
            for field, allowed in ALLOWED.get(table, {}).items():
                if row[field] not in allowed:
                    out.append(f"{_name(table, row)}: {field} is {row[field] or 'blank'}")
            for field in ("ticker", "owner_ticker"):
                if row.get(field) and row[field] not in covered:
                    out.append(f"{_name(table, row)}: {row[field]} is not covered")
            for field in OWN_WORDS.get(table, ()):
                if "\u2014" in row[field] or "\u2013" in row[field]:
                    out.append(f"{_name(table, row)}: a dash in {field}")
    for row in book["sources"]:
        if not row["url"].startswith("https://"):
            out.append(f"{_name('sources', row)}: no https address")
        if not row["origin"]:
            out.append(f"{_name('sources', row)}: nobody vouches for it")
        if row["standing"] == "dated" and not row["dated"]:
            out.append(f"{_name('sources', row)}: no date")
    return out


def _places(book: dict, outlines=None) -> list:
    """One row a plant, each inside the country it names."""
    out, numbers, points = [], {}, {}
    path = outlines or OUTLINES
    shapes = rings(path) if path.exists() else {}
    for row in book["sites"]:
        name = _name("sites", row)
        if not set(row["kind"].split(";")) <= set(SITE_KINDS):
            out.append(f"{name}: kind is {row['kind'] or 'blank'}")
        if row["fei"] and numbers.setdefault(row["fei"], row["site_id"]) != row["site_id"]:
            out.append(f"{name}: has the FDA number of {numbers[row['fei']]}")
        where = (row["operator"].lower(), row["address"].lower(), row["city"].lower())
        if row["address"] and points.setdefault(where, row["site_id"]) != row["site_id"]:
            out.append(f"{name}: the same firm and address as {points[where]}")
        if row["country"] not in COUNTRIES:
            continue
        lat, lon = float(row["lat"]), float(row["lon"])
        code = "PR" if row["region"] == "Puerto Rico" else row["country"]
        shape = shapes.get(COUNTRIES[code][0])
        if shape and not inside(lon, lat, shape) and not near(lon, lat, shape):
            out.append(f"{name}: {lat}, {lon} is not in {COUNTRIES[code][1]}")
    return out


def _tied(book: dict, ids: dict) -> list:
    """Every pointer lands on a row, and a product is tied to a plant only for a company
    with a role there."""
    out = []
    roles = {(r["ticker"], r["site_id"]) for r in book["roles"]}
    numbers = {r["fei"] for r in book["sites"] if r["fei"]}
    for table in ("roles", "links", "events", "projects"):
        out += [f"{_name(table, r)}: no site {r['site_id']}" for r in book[table]
                if r["site_id"] not in ids["sites"]]
    out += [f"{_name('sites', r)}: no source for its point" for r in book["sites"]
            if r["geo_source"] not in ids["sources"]]
    out += [f"{_name('links', r)}: no role for {r['ticker']} there" for r in book["links"]
            if (r["ticker"], r["site_id"]) not in roles]
    for row in book["links"]:
        markets = set(filter(None, row["market"].split(";")))
        if not markets <= {"US", "EU", "World"} or (not markets and row["stage"] != "planned"):
            out.append(f"{_name('links', row)}: market is {row['market'] or 'blank'}")
    for row in book["inspections"]:
        if row["fei"] not in numbers or row["source_id"] not in ids["sources"]:
            out.append(f"{_name('inspections', row)}: no site or no source")
    for row in book["projects"]:
        if bool(row["amount"]) != bool(row["currency"]):
            out.append(f"{_name('projects', row)}: an amount and its currency go together")
        if row["shared_with"] and row["shared_with"] not in ids["projects"]:
            out.append(f"{_name('projects', row)}: shares its amount with no such project")
        if not row["due_text"]:
            out.append(f"{_name('projects', row)}: says nothing on when")
    return out


def _products(book: dict, conn) -> list:
    """The book's asset is the product named. Skipped without a book to ask."""
    if conn is None:
        return []
    names = {str(r["id"]): " ".join(x for x in tuple(r)[1:] if x).lower() for r in conn.execute(
        "SELECT id, brand_name, generic_name, internal_code FROM assets")}
    return [f"{_name(table, row)}: asset {row['asset_id']} is not {row['product']}"
            for table in ("links", "events", "countries") for row in book[table]
            if row["asset_id"]
            and row["product"].lower().split()[0] not in names.get(row["asset_id"], "")]


def _evidence(book: dict, ids: dict) -> list:
    """Every row and every field that claims more has evidence, and no page is quoted at
    length or twice."""
    out = []
    kinds = {r["source_id"]: r["kind"] for r in book["sources"]}
    whole: set = set()
    parts: dict = {}
    said: dict = {}
    for row in book["evidence"]:
        name = f"evidence from {row['source_id']} for {row['subject'][:60]}"
        if row["source_id"] not in kinds:
            out.append(f"{name}: no such source")
            continue
        if row["basis"] not in ("reported", "estimated", "judgement"):
            out.append(f"{name}: basis is {row['basis'] or 'blank'}")
        if row["checked"] not in ("text", "data", "reader"):
            out.append(f"{name}: checked is {row['checked'] or 'blank'}")
        if row["quote"] and kinds[row["source_id"]] not in OFFICIAL:
            said.setdefault(row["source_id"], set()).add(row["quote"])
            if len(row["quote"].split()) >= QUOTE_WORDS:
                out.append(f"{name}: a quote of {QUOTE_WORDS} words or more")
        fields = [f for f in row["fields"].split(";") if f]
        for subject in row["subject"].split(";"):
            kind, _, key = subject.partition(":")
            if key not in ids.get(SUBJECTS.get(kind, ""), ()):
                out.append(f"{name}: no such row {subject}")
            if not fields:
                whole.add(subject)
            for field in fields:
                if field not in FIELDS.get(kind, ()):
                    out.append(f"{name}: {field} takes no evidence of its own")
                parts.setdefault((subject, field), []).append(row)
    out += [f"source {source}: {len(quoted)} different quotes, and one is the most to print"
            for source, quoted in said.items() if len(quoted) > 1]
    for kind, table in SUBJECTS.items():
        for row in book[table]:
            subject = f"{kind}:{row[KEYS[table]]}"
            if subject not in whole:
                out.append(f"{subject}: nothing backs it")
            out += [f"{subject}: nothing backs its {field}" for field in FIELDS.get(kind, ())
                    if row[field] and (subject, field) not in parts]
    out += [f"{subject}: called an only plant, and no quote says so"
            for (subject, field), rows in parts.items() if field == "sole"
            and not any(re.search(r"\b(only|sole|single|one of two)\b", r["quote"], re.I)
                        for r in rows)]
    return out


# ---- Quotes against the filings the book holds ----------------------------------------------

def _plain(text: str) -> str:
    for mark, plain in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'),
                        ("\u00a0", " "), ("\u2011", "-")):
        text = text.replace(mark, plain)
    return re.sub(r"\s+", " ", text).strip().lower()


def quotes(book: dict, conn) -> dict:
    """Each quote from an SEC filing against the parts of that filing the book keeps. The
    book keeps some sections of a filing and not others, so a quote it does not find is one
    to look up at the source, not a wrong one."""
    out: dict = {"found": 0, "not_held": 0, "elsewhere": []}
    held: dict = {}
    sources = {r["source_id"]: r for r in book["sources"]}
    for row in book["evidence"]:
        source = sources[row["source_id"]]
        filed = re.search(r"/data/\d+/(\d{10})(\d{2})(\d{6})/", source["url"])
        if not row["quote"] or source["kind"] != "filing" or not filed:
            continue
        accession = "-".join(filed.groups())
        if accession not in held:
            held[accession] = " ".join(_plain(r["text"] or "") for r in conn.execute(
                "SELECT text FROM filing_sections WHERE accession = ?", (accession,)))
        if not held[accession]:
            out["not_held"] += 1
        elif _plain(row["quote"]) in held[accession]:
            out["found"] += 1
        else:
            out["elsewhere"].append(f"{row['source_id']}: {row['quote'][:110]}")
    return out


def _show(conn, ticker: str) -> None:
    page = for_company(conn, ticker)
    if page is None:
        print(f"{ticker}: not covered")
        return
    print(f"\n{page['name']}: {len(page['sites'])} sites")
    for view, words in page["answers"].items():
        print(f"  {view}: {words['lead']} {words['more']}".rstrip())
    for site in (s for i in page["matters"] for s in page["sites"] if s["id"] == i):
        rests = site["revenue"]
        print(f"  {site['name']} ({site['rating']}), {site['place']}: "
              + (money(rests["value"], rests["unit"]) if rests["value"] else "no sales yet"))


def main(argv: list) -> int:
    what = argv[1] if len(argv) > 1 else "check"
    conn = db.get_connection()
    try:
        if what == "show":
            for ticker in argv[2:]:
                _show(conn, ticker)
            return 0
        if what == "quotes":
            got = quotes(load(), conn)
            print(f"{got['found']} quotes found word for word, {got['not_held']} from filings the "
                  f"book does not hold, {len(got['elsewhere'])} from a part it does not keep")
            print("\n".join(got["elsewhere"]))
            return 0
        found = problems(conn=conn)
        print("\n".join(found) or "no problems")
        return 1 if found else 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
