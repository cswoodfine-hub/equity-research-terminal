"""Where every trial on the book is run, kept as two small registers.

ClinicalTrials.gov lists a trial's sites one by one, each with its town, its country and a
point for the town. The Footprint tab needs less: how many sites a trial has in each town, and
how many are open. So some 280,000 rows come down to two files.

``footprint/trial_places.csv``  a town once, under a number that never changes
``footprint/trial_sites.csv``   a trial on the day it was read: its sites, and where they are

``backend/fetchers/trial_sites_ctgov.py`` reads the trials that change between two loads, a
hundred or so on a working day, by the same rules.

A trial is written again only when its list has changed, so an earlier date still reads the
list as it stood and the file grows with the news. Three things the numbers do not say:

1. They count sites. The registry does not give patients by site, and a site may enrol none.
2. A site the sponsor has withdrawn is left out. One that has finished is not.
3. A site's own state (open, waiting to open) is listed only while its trial recruits. A blank
   is unknown and never nought.

A town the registry gives no point for takes the point the registry gives that town elsewhere.
Failing that it counts in its country and is never drawn. ``footprint/town_names.csv`` holds the
spellings only a load of every trial teaches ("Shinjuku-ku" is in Tokyo), so a load of a few
trials places them the same way.

The registry places some towns wrongly: on 2026-12-28 it had Milan in Umbria, Rome by the Po and
Munich in Brandenburg, 3% of the sites outside the US. ``footprint/town_points.csv`` lists the
points found wrong and the right ones, which are GeoNames'. The sites' own postcodes showed most
of them. A row with ``zips`` speaks only for the sites whose postcode starts that way.

It also moves towns without notice: on 2026-12-29 Gurgaon had gone from one wrong place to another.
So a new point for a town whose name is on file once is taken to be that town. Tried on every site
with each point left out in turn, the two disagreed on 3,552 sites: the name was right for 3,381 of
them and the new point for 131.
"""

from __future__ import annotations

import collections
import csv
import gzip
import json
import pathlib
import re
import sys
import unicodedata

from footprint_places import code_of

ROOT = pathlib.Path(__file__).resolve().parent.parent / "footprint"
PLACES, SITES, WRONG = "trial_places.csv", "trial_sites.csv", "town_points.csv"
NAMES = "town_names.csv"
PLACE_FIELDS = ("place_id", "city", "region", "country", "lat", "lon")
NAME_FIELDS = ("country", "region", "city", "town", "place_id")
SITE_FIELDS = ("nct_id", "read", "updated", "sites", "open", "waiting", "at")
LEFT_OUT = "WITHDRAWN"

# Cities that are a region of their own, whose districts the registry often names as towns.
CITY_REGIONS = {"JP": ("tokyo",), "KR": ("seoul", "busan", "incheon", "daegu", "daejeon",
                                         "gwangju", "ulsan"),
                "CN": ("beijing", "shanghai", "tianjin", "chongqing"), "TH": ("bangkok",),
                "TW": ("taipei",)}
CITY_STATES = {"HK": "hong kong", "SG": "singapore"}
BUENOS_AIRES = re.compile(r"(caba|capital federal|ciudad (autonoma )?(de )?buenos aires?)( .*)?")
ENDINGS = re.compile(r"( (shi|si|city|county|cedex ?\d*|\d+))+$")
LETTERS = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ı": "i",
                         "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe"})


def sites_of(study: dict, read: str) -> list:
    """One study's sites from the registry's own answer (API v2), one row a site."""
    protocol = study.get("protocolSection") or {}
    status = protocol.get("statusModule") or {}
    head = {"nct_id": (protocol.get("identificationModule") or {}).get("nctId"), "read": read,
            "updated": (status.get("lastUpdatePostDateStruct") or {}).get("date") or ""}
    out = []
    for site in (protocol.get("contactsLocationsModule") or {}).get("locations") or []:
        point = site.get("geoPoint") or {}
        out.append({**head, "status": site.get("status") or "", "city": site.get("city") or "",
                    "state": site.get("state") or "", "country": site.get("country") or "",
                    "zip": site.get("zip") or "",
                    "lat": point.get("lat", ""), "lon": point.get("lon", "")})
    return out or [{**head, "status": "", "city": "", "state": "", "country": None, "zip": "",
                    "lat": "", "lon": ""}]


def plain(name: str) -> str:
    """A town's name to compare by: no accents, no case, no punctuation."""
    flat = unicodedata.normalize("NFKD", (name or "").translate(LETTERS))
    return re.sub(r"[^a-z0-9?]+", " ", flat.encode("ascii", "ignore").decode().lower()).strip()


def spelling(row: dict) -> tuple:
    """A town as the registry writes it, to compare by."""
    return row["country"], plain(row["region"]), plain(row["city"])


def point_of(site: dict) -> tuple:
    """The town a site is at, as its country and its point to about a kilometre."""
    return site["code"], f"{float(site['lat']):.2f}", f"{float(site['lon']):.2f}"


def put_right(site: dict, wrong: dict) -> dict:
    """The site, moved where the registry's own point for its town is known to be wrong."""
    if site["lat"] in ("", None):
        return site
    zipped = re.sub(r"[^0-9A-Z]", "", (site.get("zip") or "").upper())
    for row in wrong.get(point_of(site), ()):
        if zipped.startswith(tuple(row["zips"].split()) or ""):
            return {**site, "lat": row["to_lat"], "lon": row["to_lon"], "town": row["town"]}
    return site


class Places:
    """The towns on file, and the new ones a load brings, numbered from ``first`` or from the
    highest number on file, whichever is later. ``known`` is the spellings on file."""

    def __init__(self, rows: list, known: list = (), first: int = 1):
        self.rows = [dict(r) for r in rows]
        self.known = {spelling(r): r["place_id"] for r in known}
        self.by_point, self.unplaced = {}, {}
        self.names: dict = collections.defaultdict(collections.Counter)
        self.held: dict = collections.defaultdict(list)     # the towns on file, by country and name
        for row in self.rows:
            if row["lat"]:
                self.by_point[point_of({**row, "code": row["country"]})] = row
                self._name(row["country"], row["city"], row["region"], row, 1)
                self.held[(row["country"], plain(row["city"]))].append(row)
            else:
                self.unplaced[row["country"]] = row
        self.next = max([first - 1, *(int(r["place_id"]) for r in self.rows)]) + 1

    def _name(self, code: str, city: str, region: str, row: dict, n: int) -> None:
        for key in {(code, plain(region), plain(city)), (code, None, plain(city))}:
            self.names[key][row["place_id"]] += n

    def learn(self, sites: list) -> None:
        """Take in every point a load gives, the busiest towns first, and what each is called."""
        seen: dict = {}
        named: dict = collections.defaultdict(collections.Counter)
        sure = {point_of(s) for s in sites if s.get("town")}        # where a correction put it
        for site in sites:
            if site["lat"] not in ("", None):
                point, state = point_of(site), site["state"].strip()
                called = seen.setdefault(point, collections.Counter())
                called[(site["city"].strip(), state)] += 1
                named[point][(site.get("town") or site["city"].strip(), state)] += 1
        for point, called in sorted(seen.items(), key=lambda kv: (-sum(kv[1].values()), kv[0])):
            code, lat, lon = point
            if point not in self.by_point:
                (city, region), _ = min(named[point].items(), key=lambda kv: (-kv[1], kv[0]))
                have = None if point in sure else self._on_file(code, city, region)
                self.by_point[point] = have or self._add(city, region if code == "US" else "",
                                                         code, lat, lon)
            for (city, region), n in called.items():
                self._name(code, city, region, self.by_point[point], n)
        # A district found by its region ("Shinjuku-ku", Tokyo) then stands without one.
        for site in sites:
            if site["lat"] in ("", None) and site["state"]:
                found = self._named(site)
                if found:
                    self.names[(site["code"], None, plain(site["city"]))][found] += 1

    def _on_file(self, code: str, city: str, region: str) -> dict | None:
        """The one town on file by this name, in the site's own state in the US. None where there
        is no such town, or more than one."""
        have = [r for r in self.held.get((code, plain(city)), ())
                if code != "US" or plain(r["region"]) == plain(region)]
        if not have:
            spelt = (self.known.get((code, plain(region), plain(city)))
                     or self.known.get((code, "", plain(city))))
            have = [r for r in self.rows if spelt and r["place_id"] == spelt]
        return have[0] if len(have) == 1 else None

    def _add(self, city: str, region: str, code: str, lat: str, lon: str) -> dict:
        row = {"place_id": str(self.next), "city": city, "region": region, "country": code,
               "lat": lat, "lon": lon}
        self.next += 1
        self.rows.append(row)
        if lat:
            self._name(code, city, region, row, 1)
        return row

    def find(self, site: dict) -> str:
        """The place a site is at, by its point, by its town's name, or by its country alone."""
        code = site["code"]
        if site["lat"] not in ("", None):
            return self.by_point[point_of(site)]["place_id"]
        found = self._named(site)
        if found:
            return found
        if code not in self.unplaced:
            self.unplaced[code] = self._add("", "", code, "", "")
        return self.unplaced[code]["place_id"]

    def _named(self, site: dict) -> str | None:
        """The place a site with no point is at, by the name of its town."""
        code, city = site["code"], site["city"]
        return (self.known.get(spelling({**site, "country": code, "region": site["state"]}))
                or self._by_name(code, city, site["state"])
                or self.known.get((code, "", plain(city))))

    def _by_name(self, code: str, city: str, region: str) -> str | None:
        first, city, region = plain(city.split(",")[0]), plain(city), plain(region)
        if code == "AR" and BUENOS_AIRES.fullmatch(city):
            city = "buenos aires"
        own = CITY_STATES.get(code) or next(
            (c for c in CITY_REGIONS.get(code, ()) if re.search(rf"\b{c}\b", f"{city} {region}")),
            None)
        for name in (city, first, ENDINGS.sub("", first), own):
            if not name:
                continue
            for key in ((code, region, name), (code, None, name)):
                have = self.names.get(key)
                # In the US one name is many towns, so there the state has to agree.
                if have and (key[1] is not None or code != "US" or len(have) == 1):
                    return have.most_common(1)[0][0]
            if "?" in name and len(name) > 4:       # a letter the registry lost: "Wroc?aw"
                shape = re.compile(re.escape(name).replace(r"\?", "."))
                close = [n for (c, r, n) in self.names if c == code and r is None
                         and shape.fullmatch(n)]
                if len(close) == 1:
                    return self.names[(code, None, close[0])].most_common(1)[0][0]
        return None


def pack(places: dict) -> str:
    """{place: sites} as "12x3 77 80x2", in the places' own order."""
    return " ".join(f"{p}x{n}" if n > 1 else p
                    for p, n in sorted(places.items(), key=lambda kv: int(kv[0])))


def unpack(text: str) -> dict:
    out = {}
    for part in text.split():
        place, _, n = part.partition("x")
        out[place] = int(n or 1)
    return out


def unknown_countries(sites: list) -> dict:
    """{a country's name ``footprint_places`` has no code for: the trials that list it}."""
    out: dict = {}
    for site in sites:
        if site["country"] and not code_of(site["country"]):
            out.setdefault(site["country"], set()).add(site["nct_id"])
    return out


def counted(sites: list, book: Places, wrong: list = ()) -> list:
    """A load as the register's own rows, one a trial. ``sites`` is one row a site, as
    ``sites_of`` gives them, ``wrong`` the points the registry gets wrong, and ``book`` takes in
    the towns the load brings."""
    moved = collections.defaultdict(list)
    for row in sorted(wrong, key=lambda r: not r["zips"]):      # a postcode's own row speaks first
        moved[point_of({**row, "code": row["country"]})].append(row)
    trials: dict = {}
    for site in sites:
        have = trials.setdefault(site["nct_id"], {"read": site["read"],
                                                  "updated": site["updated"], "sites": []})
        if site["country"] and site["status"] != LEFT_OUT:
            have["sites"].append(put_right({**site, "code": code_of(site["country"])}, moved))
    book.learn([s for t in trials.values() for s in t["sites"]])
    out = []
    for nct_id, trial in sorted(trials.items()):
        states = collections.Counter(s["status"] for s in trial["sites"])
        told = any(states[s] for s in states if s)      # the registry gave a state to any site
        out.append({"nct_id": nct_id, "read": trial["read"], "updated": trial["updated"],
                    "sites": str(len(trial["sites"])),
                    "open": str(states["RECRUITING"]) if told else "",
                    "waiting": str(states["NOT_YET_RECRUITING"]) if told else "",
                    "at": pack(collections.Counter(book.find(s) for s in trial["sites"]))})
    return out


def newest(held: list) -> dict:
    """{trial: its latest row}. On one day the row that comes last is the latest."""
    out = {}
    for row in sorted(held, key=lambda r: r["read"]):
        out[row["nct_id"]] = row
    return out


def same_list(was: dict | None, row: dict) -> bool:
    """Whether a trial's sites stand as they did when they were last written down."""
    return bool(was) and all(was[k] == row[k] for k in ("sites", "open", "waiting", "at"))


def build(sites: list, places: list, held: list, wrong: list = (), known: list = ()) -> tuple:
    """The two registers with a load's rows taken in: (places, trials, how many trials were
    new or had changed)."""
    unknown = sorted(unknown_countries(sites))
    if unknown:
        raise ValueError(f"countries to add to footprint_places: {', '.join(unknown)}")
    book = Places(places, known)
    last, out, fresh = newest(held), {(r["nct_id"], r["read"]): r for r in held}, 0
    for row in counted(sites, book, wrong):
        if not same_list(last.get(row["nct_id"]), row):
            fresh += 1
            out[(row["nct_id"], row["read"])] = row     # a day's second read replaces its first
    return book.rows, [out[key] for key in sorted(out)], fresh


def taught(sites: list, places: list, wrong: list = (), known: list = ()) -> list:
    """``town_names.csv`` with the spellings only this load places: the ones ``places`` alone
    would leave without a town or put in another."""
    whole, alone = Places(places, known), Places(places, known)
    counted(sites, whole, wrong)
    town, new = {r["place_id"]: r for r in whole.rows if r["lat"]}, {}
    for site in sites:
        if site["country"] and site["status"] != LEFT_OUT and site["lat"] in ("", None):
            row = {"country": code_of(site["country"]), "region": site["state"].strip(),
                   "city": site["city"].strip()}
            at = whole.find({**site, "code": row["country"]})
            if at in town and alone.find({**site, "code": row["country"]}) != at:
                new.setdefault(spelling(row), {**row, "town": town[at]["city"], "place_id": at})
    return sorted([*known, *new.values()], key=lambda r: (r["country"], r["region"], r["city"]))


# ---- What the daily refresh has read since ------------------------------------------------------

FIRST_OWN = 100001          # the book numbers its own towns from here, clear of the registers'
READS, TOWNS = "trial_site_reads", "trial_site_places"


def from_book(conn, places: list, trials: list | None = None) -> tuple:
    """(towns, rows) read since the registers were made, in the registers' own shape: every
    trial's, or only those named. A town the registers have since taken in goes by their number.
    Nothing from a book made before the two tables."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (READS,)).fetchone():
        return [], []
    named, given = "", ()
    if trials is not None:
        named, given = " WHERE nct_id IN (SELECT value FROM json_each(?))", (json.dumps(trials),)
    held = [_told(r, SITE_FIELDS) for r in conn.execute(
        f"SELECT {', '.join(SITE_FIELDS)} FROM {READS}{named} ORDER BY nct_id, read", given)]
    towns = [_told(r, PLACE_FIELDS) for r in conn.execute(
        f"SELECT {', '.join(PLACE_FIELDS)} FROM {TOWNS} ORDER BY place_id")] if held else []
    if not towns:
        return [], held
    spot = {(r["country"], r["lat"], r["lon"]): r["place_id"] for r in places}
    now = {r["place_id"]: spot.get((r["country"], r["lat"], r["lon"])) for r in towns}
    for row in held if any(now.values()) else ():
        at: collections.Counter = collections.Counter()
        for place, n in unpack(row["at"]).items():
            at[now.get(place) or place] += n
        row["at"] = pack(at)
    return [r for r in towns if not now[r["place_id"]]], held


def _told(row, fields: tuple) -> dict:
    return {f: "" if row[f] is None else str(row[f]) for f in fields}


def next_own(conn) -> int:
    """The number the book's next town takes. One it has given is never given again, though the
    town may by now go by the registers' number."""
    return max(FIRST_OWN - 1, conn.execute(f"SELECT MAX(place_id) FROM {TOWNS}").fetchone()[0]
               or 0) + 1


def keep(conn, towns: list, trials: list) -> None:
    """Write a load's rows to the book. A trial's row for a day replaces that day's."""
    conn.executemany(f"INSERT OR REPLACE INTO {TOWNS} ({', '.join(PLACE_FIELDS)})"
                     " VALUES (?, ?, ?, ?, ?, ?)", [[r[f] for f in PLACE_FIELDS] for r in towns])
    conn.executemany(
        f"INSERT OR REPLACE INTO {READS} ({', '.join(SITE_FIELDS)}) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [[r[f] if r[f] != "" or f == "at" else None for f in SITE_FIELDS] for r in trials])


# ---- The files --------------------------------------------------------------------------------

def rows(path: pathlib.Path) -> list:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write(path: pathlib.Path, fields: tuple, table: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        out = csv.DictWriter(handle, fields, extrasaction="ignore", lineterminator="\n")
        out.writeheader()
        out.writerows(table)


def saved(folder: pathlib.Path) -> list:
    """The rows of a saved pull, in the shape ``sites_of`` gives: ``trials_read.csv`` with a
    trial a line, and its sites in ``trial_sites*.csv``, gzipped or not."""
    about = {r["nct_id"]: r for r in rows(folder / "trials_read.csv") if r["found"] == "yes"}
    out, seen, day = [], set(), ""
    for path in sorted(folder.glob("trial_sites*.csv*")):
        opened = gzip.open if path.suffix == ".gz" else open
        with opened(path, "rt", newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                day = row["retrieved_at"][:10]
                seen.add(row["nct_id"])
                out.append({**row, "read": day,
                            "updated": about[row["nct_id"]]["last_update_posted"]})
    none = {"status": "", "city": "", "state": "", "zip": "", "country": "", "lat": "", "lon": ""}
    return out + [{**none, "nct_id": nct_id, "read": day, "updated": r["last_update_posted"]}
                  for nct_id, r in about.items() if nct_id not in seen]


def load(sites: list, root: pathlib.Path = ROOT) -> str:
    """Take a load into the registers, and say what it changed."""
    places, held = rows(root / PLACES), rows(root / SITES)
    wrong, known = rows(root / WRONG), rows(root / NAMES)
    towns, trials, fresh = build(sites, places, held, wrong, known)
    names = taught(sites, towns, wrong, known)
    _write(root / PLACES, PLACE_FIELDS, towns)
    _write(root / SITES, SITE_FIELDS, trials)
    _write(root / NAMES, NAME_FIELDS, names)
    return (f"{fresh} trials written, {len(towns) - len(places)} new places, "
            f"{len(names) - len(known)} new spellings, "
            f"{len(trials)} rows and {len(towns)} places on file")


def main(argv: list) -> int:
    """``footprint_registry.py FOLDER...``: load the saved pulls in these folders."""
    if not argv:
        print(main.__doc__)
        return 2
    print(load([row for folder in argv for row in saved(pathlib.Path(folder))]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
