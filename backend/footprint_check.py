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
import footprint_registry as registry
from footprint import (COUNTRIES, COUNTRY_KINDS, KEYS, MAKING_AREAS, OFFICIAL, PROJECT_STATUS,
                       REGISTERS, RESULTS, ROLES, ROOT, SITE_KINDS, SITE_STATUS, SOLE,
                       SOURCE_KINDS, SPREAD, STAGES, STEPS, day, for_company, load, numbers)
from footprint_chain import CENTRE_KINDS, GIVES, KEEP, MADE_FROM, STATES, THERAPIES, TOLD
from footprint_places import GROUPS
from footprint_views import MEASURES, NOWHERE, REST, spread
from footprint_words import EVERY, INGREDIENT, SMALL, SOME, money, part

SEED = ROOT / "data" / "companies_seed.csv"
OUTLINES = ROOT / "frontend" / "components" / "footprint" / "vendor" / "countries-50m.json"
COAST = 0.1          # degrees a harbour plant may stand off the coast the outlines give it
FAR = 0.5            # and a town, which the outlines leave out where its island is small
TWICE_KM = 10        # two points of one name this close are one town
WHY = ("name", "postcode", "region")     # how the registry's point for a town was found wrong
MANY = 10            # plants that make one medicine alike before it can be said to rest on none
QUOTE_WORDS = 15     # a quote from a web page is shorter than this, and there is one a page
# How a company says there is no other plant: "our sole supplier", "we rely entirely on" one
# firm, or "our entire supply, without an approved back-up". And that there is one more: "one of
# two facilities", or "dual sourcing".
ONLY = re.compile(r"\b(only|sole|single|one of two|dual|entire|entirely)\b", re.I)

# The evidence a subject like "site:novato-biomarin" is about, and the fields of a row that
# say more than "this exists" and so need evidence of their own.
SUBJECTS = {"site": "sites", "role": "roles", "link": "links", "event": "events",
            "project": "projects", "country": "countries", "agreement": "agreements",
            "tariff": "tariffs", "count": "counts", "area": "by_country", "rule": "rules",
            "therapy": "therapies", "step": "therapy_steps", "channel": "channels",
            "list": "centre_lists"}
FIELDS = {"site": ("since", "size", "staff", "capacity", "hazard"), "link": ("sole",),
          "therapy": ("centres_note", "ready", "given"), "list": ("stated",)}
# Evidence about a row that is not for the row itself: that a total's document gives its parts
# too, line by line, that a region's countries are the company's own list, and which of a
# medicine's ingredients a plant makes, read from another medicine's record or FDA's list.
ASIDE = {"area": ("parts", "covers"), "link": ("part",)}
# What the page prints in our own words, held to the house style.
OWN_WORDS = {"sites": ("name", "size", "staff", "capacity", "hazard", "note"), "roles": ("uses",),
             "links": ("note",), "events": ("title", "detail"),
             "projects": ("name", "due_text", "purpose"), "countries": ("text",),
             "tariffs": ("label", "basis", "note"), "agreements": ("summary",),
             "counts": ("what", "stated", "note"), "gaps": ("text",), "coverage": ("note",),
             "by_country": ("label", "period", "stated", "note"), "rules": ("title", "text"),
             "therapies": ("what", "centres_note"), "therapy_steps": ("headline", "text", "named"),
             "channels": ("text", "named"), "labels": ("kept", "taken"),
             "centre_lists": ("name", "by", "stated"), "centre_rows": ("listed_as",),
             "centres": ("name", "note"), "programmes": ("organisation",),
             "evidence": ("note",), "upkeep": ("name", "how")}
DATES = {"sources": ("dated", "retrieved"), "sites": ("since", "from", "until"),
         "roles": ("from", "until"), "links": ("from", "until"), "inspections": ("ended",),
         "events": ("date",), "projects": ("announced", "due", "from", "until"),
         "countries": ("from", "until"), "tariffs": ("from", "until"),
         "agreements": ("from", "until"), "counts": ("as_of",), "coverage": ("researched_on",),
         "by_country": ("as_of", "from", "until"), "rules": ("from", "until"),
         "therapies": ("from", "until"), "therapy_steps": ("as_of", "from", "until"),
         "channels": ("as_of", "from", "until"), "labels": ("dated", "retrieved"),
         "centre_lists": ("from", "until"), "centre_rows": ("from", "until"),
         "programmes": ("from", "until"), "upkeep": ("done",)}
# What the page reads as a number. A word here would stop the company's page from opening.
WHOLE, REAL, SPAN = r"\d+", r"-?\d+(\.\d+)?", r"\d+(\.\d+)?(-\d+(\.\d+)?)?"
NUMBERS = {"sites": {"lat": REAL, "lon": REAL}, "projects": {"amount": REAL, "jobs": WHOLE},
           "tariffs": {"rate_pct": REAL}, "agreements": {"rate_pct": REAL},
           "upkeep": {"every_days": WHOLE}, "centre_stays": {"year": r"\d{4}", "stays": WHOLE},
           "therapies": {"asset_id": WHOLE, "ready": SPAN, "given": SPAN},
           **{table: {"lat": REAL, "lon": REAL} for table in ("centres", "programmes")},
           **{table: {"asset_id": WHOLE} for table in ("links", "events", "countries", "channels",
                                                       "labels")}}
ALLOWED = {"sources": {"kind": SOURCE_KINDS, "standing": ("living", "dated")},
           "sites": {"status": SITE_STATUS, "precision": ("address", "postcode", "city"),
                     "country": COUNTRIES},
           "roles": {"role": ROLES},
           "links": {"step": STEPS, "stage": STAGES, "sole": ("", *SOLE)},
           "inspections": {"result": RESULTS, "area": MAKING_AREAS},
           "events": {"kind": ("warning_letter", "rejection", "decision", "change")},
           "projects": {"status": PROJECT_STATUS},
           "countries": {"kind": COUNTRY_KINDS, "country": COUNTRIES},
           "by_country": {"what": tuple(what for _, what, _ in MEASURES),
                          "area": ("", "*", *COUNTRIES)},
           "rules": {"country": COUNTRIES}, "labels": {"keep": ("", *KEEP)},
           "therapies": {"kind": tuple(THERAPIES), "made_from": MADE_FROM},
           "therapy_steps": {"step": TOLD}, "centre_lists": {"whole": ("yes", "no")},
           "centre_rows": {"kind": CENTRE_KINDS},
           **{table: {"state": (*STATES, "DC", "PR"), "precision": ("address", "postcode", "city")}
              for table in ("centres", "programmes")},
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
    return (_shape(book, ids) + _places(book, outlines) + _tied(book, ids) + _parts(book)
            + _areas(book) + _chains(book, ids, outlines) + _products(book, conn)
            + _evidence(book, ids))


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
            for field, shape in NUMBERS.get(table, {}).items():
                if row[field] and not re.fullmatch(shape, row[field]):
                    out.append(f"{_name(table, row)}: {field} is not a number: {row[field]}")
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
    out, held, points = [], {}, {}
    path = outlines or OUTLINES
    shapes = rings(path) if path.exists() else {}
    for row in book["sites"]:
        name = _name("sites", row)
        if not set(row["kind"].split(";")) <= set(SITE_KINDS):
            out.append(f"{name}: kind is {row['kind'] or 'blank'}")
        for number in numbers(row):
            if held.setdefault(number, row["site_id"]) != row["site_id"]:
                out.append(f"{name}: has the FDA number of {held[number]}")
        where = (row["operator"].lower(), row["address"].lower(), row["city"].lower())
        if row["address"] and points.setdefault(where, row["site_id"]) != row["site_id"]:
            out.append(f"{name}: the same firm and address as {points[where]}")
        if row["country"] not in COUNTRIES:
            continue
        if not all(re.fullmatch(REAL, row[f]) for f in ("lat", "lon")):
            out.append(f"{name}: no point on the map")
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
    held = {n for r in book["sites"] for n in numbers(r)}
    for table in ("roles", "links", "events", "projects"):
        out += [f"{_name(table, r)}: no site {r['site_id']}" for r in book[table]
                if r["site_id"] not in ids["sites"]]
    out += [f"{_name('sites', r)}: no source for its point" for r in book["sites"]
            if r["geo_source"] not in ids["sources"]]
    out += [f"{_name('links', r)}: no role for {r['ticker']} there" for r in book["links"]
            if (r["ticker"], r["site_id"]) not in roles]
    tied = {r["site_id"] for r in book["links"]}
    out += [f"{_name('sites', r)}: its note says no medicine is named there, and a link names one"
            for r in book["sites"] if r["site_id"] in tied and "says which medicines" in r["note"]]
    for row in book["links"]:
        markets = set(filter(None, row["market"].split(";")))
        if (not markets <= {"US", "EU", "World", "Asia", "China", "NZ"}
                or (not markets and row["stage"] != "planned")):
            out.append(f"{_name('links', row)}: market is {row['market'] or 'blank'}")
    # The page gathers a medicine's plants, origins and dates by its name.
    called: dict = {}
    holds: dict = {}
    for table in ("links", "events", "countries", "therapies", "channels"):
        for row in book[table]:
            if row["asset_id"]:
                first = called.setdefault((row["ticker"], row["asset_id"]), row["product"])
                if row["product"] != first:
                    out.append(f"{_name(table, row)}: {row['product']} is {first} elsewhere")
                other = holds.setdefault((row["ticker"], row["product"]), row["asset_id"])
                if row["asset_id"] != other:
                    out.append(f"{_name(table, row)}: {row['product']} is asset {other} elsewhere")
    for row in book["inspections"]:
        if row["fei"] not in held or row["source_id"] not in ids["sources"]:
            out.append(f"{_name('inspections', row)}: no site or no source")
    for row in book["projects"]:
        if bool(row["amount"]) != bool(row["currency"]):
            out.append(f"{_name('projects', row)}: an amount and its currency go together")
        if not set(filter(None, row["shared_with"].split(";"))) <= set(ids["projects"]):
            out.append(f"{_name('projects', row)}: shares its amount with no such project")
        if not row["due_text"]:
            out.append(f"{_name('projects', row)}: says nothing on when")
    return out


def _parts(book: dict) -> list:
    """Where a medicine has several active ingredients and one plant is not known to make them
    all, every plant that makes one says which (footprint/README.md, rule 20)."""
    out, held = [], {}
    for row in book["links"]:
        made, every = part(row["note"]), EVERY.search(row["note"])
        have = made["of"] if made else 2 if every and every[1] == "Both" else \
            SMALL.index(every[1].split()[1]) if every else 0
        if row["step"] in INGREDIENT:
            held.setdefault((row["ticker"], row["product"], row["step"]), []).append((row, have))
        elif have:
            out.append(f"{_name('links', row)}: says which ingredient, and makes none")
        if made and made["names"]:
            told = SMALL.index(SOME.search(row["note"])[2])
            if len(made["names"]) != told or told >= have:
                out.append(f"{_name('links', row)}: names {len(made['names'])}, and says "
                           f"{told} of {have}")
        if made and row["sole"] in ("only", "own_only"):
            out.append(f"{_name('links', row)}: the only plant, and not of every ingredient")
    for rows in held.values():
        counts = {have for _, have in rows if have}
        if len(counts) > 1:
            out.append(f"{_name('links', rows[0][0])}: its rows give {sorted(counts)} ingredients")
        if any(part(row["note"]) for row, _ in rows):
            out += [f"{_name('links', row)}: does not say which ingredient, and others do"
                    for row, have in rows if not have]
    return out


def _areas(book: dict) -> list:
    """A part of sales or staff is part of a total of its own kind, no larger than it, and one
    nobody states says why. Two rows for one country would count it twice, and a region says
    which countries it is drawn on, or that no map can draw it."""
    out, seen, parts, split = [], set(), {}, {}
    whole = {r["fact_id"]: r for r in book["by_country"] if r["area"] == "*"}
    for row in book["by_country"]:
        name, of = _name("by_country", row), whole.get(row["of"])
        if row["value"] and not re.fullmatch(r"\d+(\.\d+)?", row["value"]):
            out.append(f"{name}: value is {row['value']}")
            continue
        if not row["value"] and not row["note"]:
            out.append(f"{name}: no value and no word on why")
        if row["area"] == "*":
            continue
        if of is None or any(of[k] != row[k] for k in ("ticker", "what", "unit")):
            out.append(f"{name}: is not part of a total of its own kind")
            continue
        if row["area"] and (row["of"], row["area"]) in seen:
            out.append(f"{name}: {row['area']} twice in one total")
        seen.add((row["of"], row["area"]))
        parts[row["of"]] = parts.get(row["of"], 0.0) + float(row["value"] or 0)
        words = set(filter(None, row["covers"].split(";")))
        strange = sorted(words - set(GROUPS) - set(COUNTRIES) - {REST, NOWHERE})
        if strange:
            out.append(f"{name}: covers {', '.join(strange)}")
        elif not row["area"] and (not words or NOWHERE in words and len(words) > 1):
            out.append(f"{name}: does not say which countries it covers")
        elif row["value"]:
            split.setdefault(row["of"], []).append({**row, "id": row["fact_id"]})
    for of, rows in split.items():
        drawn: dict = {}
        for key, codes in spread(rows).items():
            for code in codes:
                drawn.setdefault(code, []).append(key)
        twice = sorted(c for c, keys in drawn.items() if len(keys) > 1)
        if twice:
            out.append(f"by_country {of}: two of its parts cover {', '.join(twice[:5])}")
    # A total is rounded where its parts are not, so they may pass it by a hair.
    out += [f"by_country {key}: its parts come to {total:,.0f}, more than it"
            for key, total in parts.items() if total > float(whole[key]["value"]) * 1.001]
    return out


CONTACT = re.compile(r"@|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b|^Dr\.? |, ?(MD|PhD|RN|M\.D|Ph\.D|R\.N)\b")


def _chains(book: dict, ids: dict, outlines=None) -> list:
    """What a medicine goes through besides its plants. Every step, list and centre lands on a
    row, a centre stands inside its own country, a list that gives nothing is no list, and
    nobody's name, telephone or address for letters is kept."""
    out = []
    for table, field, of in (("therapy_steps", "therapy_id", "therapies"),
                             ("therapies", "list_id", "centre_lists"),
                             ("therapies", "rule_id", "rules"),
                             ("centre_rows", "list_id", "centre_lists"),
                             ("centre_rows", "centre_id", "centres"),
                             ("centre_stays", "centre_id", "centres"),
                             ("centre_stays", "source_id", "sources"),
                             ("programmes", "centre_id", "centres"),
                             ("programmes", "source_id", "sources"),
                             ("programmes", "geo_source", "sources"),
                             ("centres", "geo_source", "sources")):
        needed = (table, field) not in (("therapies", "list_id"), ("therapies", "rule_id"),
                                        ("programmes", "centre_id"))
        out += [f"{_name(table, r)}: {field} is {r[field] or 'blank'}" for r in book[table]
                if (r[field] or needed) and r[field] not in ids[of]]
    given = {(r["list_id"], r["kind"] in GIVES) for r in book["centre_rows"]}
    out += [f"{_name('centre_lists', r)}: names nobody who can give it"
            for r in book["centre_lists"] if (r["list_id"], True) not in given]
    named = {r["centre_id"] for r in book["centre_rows"]}
    out += [f"{_name('centres', r)}: on no list" for r in book["centres"]
            if r["centre_id"] not in named]
    out += [f"{_name('therapies', r)}: a list of centres and a word on why there is none"
            for r in book["therapies"] if r["list_id"] and r["centres_note"]]
    # A row's own id says what it is a row of, so the same place can't be on a list twice.
    for table, made in (("therapy_steps", ("therapy_id", "step")),
                        ("centre_rows", ("list_id", "centre_id")),
                        ("centre_stays", ("centre_id", "year"))):
        out += [f"{_name(table, r)}: its id is not {'.'.join(r[k] for k in made)}"
                for r in book[table] if r[KEYS[table]] != ".".join(r[k] for k in made)]
    path = outlines or OUTLINES
    shapes = rings(path) if path.exists() else {}
    for table, name in (("centres", "name"), ("programmes", "organisation")):
        for row in book[table]:
            if CONTACT.search(row[name]) or CONTACT.search(row.get("address", "")):
                out.append(f"{_name(table, row)}: a person or a way to reach one")
            shape = shapes.get(COUNTRIES["PR" if row["state"] == "PR" else "US"][0])
            if shape and re.fullmatch(REAL, row["lat"]) and re.fullmatch(REAL, row["lon"]):
                lat, lon = float(row["lat"]), float(row["lon"])
                if not inside(lon, lat, shape) and not near(lon, lat, shape):
                    out.append(f"{_name(table, row)}: {lat}, {lon} is not in the US")
    once: set = set()
    for row in book["labels"]:
        of = (row["ticker"], row["asset_id"] or row["brand"])
        if of in once or not (row["kept"] or row["taken"]):
            out.append(f"{_name('labels', row)}: twice, or says nothing")
        once.add(of)
        if bool(row["kept"]) != bool(row["keep"]) or not re.fullmatch(r"[0-9a-f-]{36}",
                                                                     row["setid"]):
            out.append(f"{_name('labels', row)}: how it is kept, or whose label, is not clear")
    return out


def trials(places: list, sites: list, wrong: list, names: list = (), outlines=None) -> list:
    """The registry's towns and trials: each town once, inside its country and off the points
    the registry is known to get wrong, each spelling leading to one town of its own country,
    and each trial's sites adding up to what it says."""
    out = []
    path = outlines or OUTLINES
    shapes = rings(path) if path.exists() else {}

    def placed(name: str, code: str, lat: str, lon: str) -> None:
        if code not in COUNTRIES:
            out.append(f"{name}: country is {code or 'blank'}")
        elif lat:
            shape = shapes.get(COUNTRIES[code][0])
            if shape and not inside(float(lon), float(lat), shape) \
                    and not near(float(lon), float(lat), shape, FAR):
                out.append(f"{name}: {lat}, {lon} is not in {COUNTRIES[code][1]}")

    seen: dict = {}
    # A point some postcodes are moved off still stands for the rest.
    left = {(r["country"], r["lat"], r["lon"]) for r in wrong if not r["zips"]}
    for row in places:
        name = f"trial place {row['place_id']} {row['city'][:30]}"
        placed(name, row["country"], row["lat"], row["lon"])
        if (row["country"], row["lat"], row["lon"]) in left:
            out.append(f"{name}: on a point the registry gets wrong")
        same = seen.setdefault((row["country"], row["region"], bool(row["lat"]),
                                registry.plain(row["city"]) or row["city"]), [])
        if any(not row["lat"] or _km(row, other) < TWICE_KM for other in same):
            out.append(f"{name}: twice")
        same.append(row)
    for row in wrong:
        name = f"town point {row['country']} {row['called'][:30]} {row['zips']}".rstrip()
        placed(name, row["country"], row["to_lat"], row["to_lon"])
        if row["why"] not in WHY or not row["town"] or not row["to_lat"]:
            out.append(f"{name}: no town to move to, or no reason")
        if (row["country"], row["to_lat"], row["to_lon"]) in left:
            out.append(f"{name}: moved onto another wrong point")
    ids = {r["place_id"] for r in places}
    town = {r["place_id"]: (r["country"], r["city"]) for r in places if r["lat"]}
    once: set = set()
    for row in names:
        name = f"town name {row['country']} {row['region']} {row['city']}"
        if town.get(row["place_id"]) != (row["country"], row["town"]):
            out.append(f"{name}: {row['town']} is not trial place {row['place_id']}")
        if registry.spelling(row) in once or not row["city"]:
            out.append(f"{name}: twice, or blank")
        once.add(registry.spelling(row))
    for row in sites:
        at = registry.unpack(row["at"])
        name = f"trial {row['nct_id']}"
        if not re.fullmatch(r"NCT\d{8}", row["nct_id"]) or not day(row["read"]):
            out.append(f"{name}: no registry number or no day")
        if not set(at) <= ids:
            out.append(f"{name}: a site in no town on file")
        if sum(at.values()) != int(row["sites"]):
            out.append(f"{name}: {sum(at.values())} sites placed of {row['sites']}")
    return out


def _km(one: dict, other: dict) -> float:
    lat, lon = float(one["lat"]), float(one["lon"])
    return 111.2 * math.hypot(lat - float(other["lat"]),
                              (lon - float(other["lon"])) * math.cos(math.radians(lat)))


def _products(book: dict, conn) -> list:
    """The book's asset is the product named. Skipped without a book to ask."""
    if conn is None:
        return []
    names = {str(r["id"]): _bare("".join(x for x in tuple(r)[1:] if x)) for r in conn.execute(
        "SELECT id, brand_name, generic_name, internal_code FROM assets")}
    return [f"{_name(table, row)}: asset {row['asset_id']} is not {row['product']}"
            for table in ("links", "events", "countries", "therapies", "channels")
            for row in book[table]
            if row["asset_id"]
            and _bare(row["product"].split()[0]) not in names.get(row["asset_id"], "")]


def _bare(name: str) -> str:
    """A name with nothing but its letters and figures, as filers space them differently."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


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
                if field not in FIELDS.get(kind, ()) + ASIDE.get(kind, ()):
                    out.append(f"{name}: {field} takes no evidence of its own")
                parts.setdefault((subject, field), []).append(row)
    out += [f"source {source}: {len(quoted)} different quotes, and one is the most to print"
            for source, quoted in said.items() if len(quoted) > 1]
    alike: dict = {}
    for row in book["links"]:
        if row["sole"] == SPREAD and row["stage"] == "commercial":
            alike.setdefault((row["ticker"], row["product"], row["step"]), set()).add(row["site_id"])
    for kind, table in SUBJECTS.items():
        for row in book[table]:
            subject = f"{kind}:{row[KEYS[table]]}"
            if subject not in whole and (kind != "area"
                                         or (f"area:{row['of']}", "parts") not in parts):
                out.append(f"{subject}: nothing backs it")
            # Being one of many is counted from the rows themselves, where every other claim
            # about how many plants there are is the company's to make.
            spread = kind == "link" and row["sole"] == SPREAD
            n = len(alike.get((row["ticker"], row["product"], row["step"]), ())) if spread else 0
            if spread and n < MANY:
                out.append(f"{subject}: called one of many, and {n} plants are on file")
            out += [f"{subject}: nothing backs its {field}" for field in FIELDS.get(kind, ())
                    if row[field] and (subject, field) not in parts and not spread]
    out += [f"{subject}: called an only plant, and no quote says so"
            for (subject, field), rows in parts.items() if field == "sole"
            and not any(ONLY.search(r["quote"]) for r in rows)]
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
        found = problems(conn=conn) + trials(
            *(registry.rows(REGISTERS / f) for f in (registry.PLACES, registry.SITES,
                                                     registry.WRONG, registry.NAMES)))
        print("\n".join(found) or "no problems")
        return 1 if found else 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
