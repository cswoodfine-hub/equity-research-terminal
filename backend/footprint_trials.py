"""Where a company's evidence comes from: its trials, by country and town.

Reads the two registers ``footprint_registry`` keeps beside the book's own list of active
trials, which has the phase, the state, the medicine and the readout date. Display only.

A trial is the company's where the company sponsors it, or where a partner runs it for a
medicine the site registers tie to the company (Johnson & Johnson runs Carvykti's trials with
Legend). Every tally on the page is summed from one place, a trial's ``mix`` of sites by
country, so a sentence, a bar and a map label cannot disagree.
"""

from __future__ import annotations

import pathlib
import re
import threading

import footprint_registry as registry
import readout_dates
from footprint_places import COUNTRIES

STOPPED = ("Terminated", "Withdrawn")       # no evidence will come from these
LATE = ("Phase 3", "Phase 2/3")             # what an approval usually rests on
HALF = 0.5
PART_OF = {"PR": "US"}                      # FDA counts a site in Puerto Rico as American
SOURCE = "ctgov-sites"
FIRST_READ = "Trial sites were first read on 28 December 2026, so none are shown for this date."

# Where a sponsor puts a study's name when it leaves the registry's own field for it empty: in
# brackets at the end of the title, or before a colon at its start.
CLOSING = re.compile(r"[(\[]([^()\[\]]+)(?:\([^()]*\))?[)\]]\W*$")
OPENING = re.compile(r"([^:()]+):")
# The first word of one, set off from what follows it: STOP in STOP-PN1, never MK in MK-3475-587.
FIRST = re.compile(r"(?:J-)?([A-Za-z]{4,})(?![A-Za-z0-9])")
NUMBERED = re.compile(r"[ -][A-Za-z]*[ -]?[A-Z]?\d{1,3}[A-Z]?$")
AT_MOST = 40                                # longer is a sentence, not a name
NOT_A_STUDY = ("COVID", "KRAS", "NRAS", "BRAF", "EGFR", "ENGOT", "NSABP", "SUBSTUDY")

_lock = threading.Lock()
_held: dict = {}


def load(root: pathlib.Path) -> tuple:
    """(places by id, each trial's rows by day), read again only when a file has changed."""
    paths = [root / registry.PLACES, root / registry.SITES]
    stamp = tuple((p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None for p in paths)
    with _lock:
        held = _held.get(str(root))
        if held and held[0] == stamp:
            return held[1]
    places = {r["place_id"]: r for r in registry.rows(paths[0])}
    trials: dict = {}
    for row in registry.rows(paths[1]):
        trials.setdefault(row["nct_id"], []).append(row)
    for rows in trials.values():
        rows.sort(key=lambda r: r["read"])
    with _lock:
        _held[str(root)] = (stamp, (places, trials))
    return places, trials


def _number(text: str):
    return int(text) if text else None


def _is_name(text: str, before: str) -> bool:
    """Whether a bracket's words name a study. The rest are diseases (NSCLC), codes and groups."""
    found = FIRST.match(text)
    if not found or len(text) > AT_MOST or found[1].upper() in NOT_A_STUDY:
        return False
    word, rest = found[1], text[found.end():]
    if NUMBERED.search(text) or len(word) > 4 and re.match(r"-[A-Za-z]*[A-Z]{2}", rest):
        return True                         # STOP-PN1, Breakfree-SLE
    coined = len(re.findall("[A-Z]", word)) > 1 and len(re.findall("[AEIOUY]", word.upper())) > 1
    # A short one that the words before it spell is their abbreviation: "IgA Nephropathy (IgAN)".
    near = " ".join(re.findall(r"\w+", before)[-len(word) - 1:])
    return coined and (len(word) > 5 or not re.search(r"\b" + ".*".join(word), near, re.I))


def study_name(title: str) -> str:
    """The study's name where only its title gives it: "... Bladder Cancer (MK-3475-676/KEYNOTE-676)"
    is KEYNOTE-676 and "HELIOS-B: A Study ..." is HELIOS-B. "" where nothing there reads as one."""
    title = (title or "").strip()
    held = CLOSING.search(title)
    if held:
        parts = [part.strip() for part in re.split(r"[/,]", held[1])]
        names = [part for part in parts if _is_name(part, title[:held.start()])]
        if names:
            # With no code beside it the bracket is one name, slash and all: AUTOGRAPH - SLE/LN.
            coded = any(re.search(r"\d", part) for part in parts if part not in names)
            return "/".join(names) if coded else held[1].strip()
    held = OPENING.match(title)
    return held[1].strip() if held and _is_name(held[1].strip(), "") else ""


def _packed(at: dict) -> str:
    """{index: sites} as steps from one index to the next: "0x2 3 1x4" is two sites at 0, one
    at 3 and four at 4. It is a third of the size of the indexes themselves."""
    out, was = [], 0
    for index in sorted(at):
        out.append(f"{index - was}x{at[index]}" if at[index] > 1 else str(index - was))
        was = index
    return " ".join(out)


def country_of(place: dict) -> str:
    return PART_OF.get(place["country"], place["country"])


def name_of(place: dict) -> str:
    """A town as a reader finds it. Many American towns share a name, so the state follows."""
    return f"{place['city']}, {place['region']}" if place["region"] else place["city"]


def _ours(conn, ticker: str, partnered: set) -> list:
    """The book's trials that are the company's, with whether a partner runs each."""
    marks = ",".join("?" * len(partnered))
    return [dict(r) for r in conn.execute(
        f"SELECT t.nct_id, t.asset_id, t.title, t.acronym, t.phase, t.overall_status, t.enrollment,"
        f"       t.start_date, t.primary_completion_date, t.lead_sponsor,"
        f"       COALESCE(t.last_update_posted, '') AS posted, SUBSTR(t.fetched_at, 1, 10) AS seen,"
        f"       c.ticker AS run_by, t.sponsor_company_id"
        f"  FROM trials t JOIN companies c ON c.id = t.sponsor_company_id"
        f" WHERE c.ticker = ?" + (f" OR t.asset_id IN ({marks})" if partnered else ""),
        (ticker, *sorted(partnered)))]


def _readouts(conn, trials: list) -> dict:
    """{trial: when it is expected to read out, and who says so} for its pending readout."""
    out: dict = {}
    for company in sorted({t["sponsor_company_id"] for t in trials}):
        for nct_id, basis in readout_dates.for_company(conn, company)["by_nct"].items():
            if basis.get("window") or basis.get("day"):
                window = basis.get("window") or [basis["day"], basis["day"]]
                out[nct_id] = {"from": window[0], "to": window[1], "basis": basis["basis"],
                               "url": basis.get("source_url") or ""}
    return out


def for_page(reading, ticker: str, products: list, root: pathlib.Path) -> dict:
    """The company's trials for the Footprint page. ``reading`` is the registers as they stood
    on the page's day, and ``products`` what they tie to the company."""
    places, held = load(root)
    today = reading.today.isoformat()
    partnered = {p["asset_id"] for p in products if p["asset_id"] and p["owner"] != ticker}
    ours = [t for t in _ours(reading.conn, ticker, partnered) if t["overall_status"] not in STOPPED]
    due = {} if reading.past else _readouts(reading.conn, ours)
    # What the daily refresh has read since the registers were made. On one day it is the later.
    towns, since = registry.from_book(reading.conn, list(places.values()),
                                      [t["nct_id"] for t in ours])
    places = {**places, **{r["place_id"]: r for r in towns}}
    newer: dict = {}
    for row in since:
        newer.setdefault(row["nct_id"], []).append(row)
    index: dict = {}
    rows, unread, read_on, by = [], 0, "", {}
    for trial in ours:
        found = [r for r in held.get(trial["nct_id"], []) + newer.get(trial["nct_id"], [])
                 if r["read"] <= today]
        if not found:
            unread += 1
            continue
        row = max(reversed(found), key=lambda r: r["read"])
        # The sites stand on the last day the registry said the record had not moved on.
        moved_on = not reading.past and trial["posted"] > row["updated"]
        unread += moved_on
        read_on = max(read_on, row["read"], "" if reading.past or moved_on else trial["seen"] or "")
        by[trial["nct_id"]] = registry.unpack(row["at"])
        asset = reading.assets.get(trial["asset_id"])
        rows.append({
            "id": trial["nct_id"],
            "name": trial["acronym"] or study_name(trial["title"]) or trial["nct_id"],
            "title": trial["title"], "phase": trial["phase"] or "",
            "late": trial["phase"] in LATE, "state": trial["overall_status"],
            "patients": trial["enrollment"], "start": trial["start_date"] or "",
            "medicine": str(trial["asset_id"]) if asset else "", "sites": int(row["sites"]),
            "open": _number(row["open"]), "waiting": _number(row["waiting"]),
            "readout": due.get(trial["nct_id"])})
        if trial["run_by"] != ticker:
            rows[-1]["partner"] = reading.names[trial["run_by"]]
    # The towns this company uses, the busiest first so that most steps are short.
    busy: dict = {}
    for at in by.values():
        for place, n in at.items():
            busy[place] = busy.get(place, 0) + n
    for place in sorted(busy, key=lambda p: (-busy[p], int(p))):
        index[place] = len(index)
    for row in rows:
        mix: dict = {}
        for place, n in by[row["id"]].items():
            code = country_of(places[place])
            mix[code] = mix.get(code, 0) + n
        row["mix"] = dict(sorted(mix.items(), key=lambda kv: (-kv[1], kv[0])))
        row["at"] = _packed({index[p]: n for p, n in by[row["id"]].items()})
    rows.sort(key=lambda r: (not r["late"], -r["sites"], r["id"]))
    codes = sorted({c for r in rows for c in r["mix"]})
    return {"read": read_on, "note": FIRST_READ if ours and not rows else "",
            "places": [[name_of(places[p]), country_of(places[p]), *_point(places[p])]
                       for p in index],
            "rows": rows, "unread": unread,
            "countries": {c: [COUNTRIES[c][0], COUNTRIES[c][1]] for c in codes},
            "medicines": _medicines(rows, reading.assets),
            **reading.proof([_read(read_on)] if rows else [])}


def _read(day: str) -> dict:
    """The registry's records as one piece of evidence: every count here comes from them."""
    return {"subject": "", "fields": "", "source_id": SOURCE, "origin": "", "dated": day,
            "basis": "reported", "quote": "", "checked": "data", "note": ""}


def _point(place: dict) -> list:
    """To about a kilometre, which is as well as a town stands for a hospital."""
    return [round(float(place[k]), 2) if place[k] else None for k in ("lat", "lon")]


def _medicines(rows: list, assets: dict) -> list:
    """The medicines with a trial, most sites first."""
    out: dict = {}
    for row in rows:
        if row["medicine"]:
            have = out.setdefault(row["medicine"], {
                "key": row["medicine"], "name": assets[int(row["medicine"])]["name"],
                "sites": 0, "n": 0})
            have["n"] += 1
            have["sites"] += row["sites"]
    return sorted(out.values(), key=lambda m: (-m["sites"], m["name"]))


# ---- Tallies, from ``mix`` alone ---------------------------------------------------------------

def tally(rows: list) -> dict:
    """{country: sites} over some trials, most first."""
    out: dict = {}
    for row in rows:
        for code, n in row["mix"].items():
            out[code] = out.get(code, 0) + n
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def no_us(row: dict) -> bool:
    """A trial with sites and none of them American."""
    return bool(row["mix"]) and "US" not in row["mix"]


def share_in(row: dict, code: str) -> float:
    total = sum(row["mix"].values())
    return row["mix"].get(code, 0) / total if total else 0.0


def leader(row: dict) -> str:
    """The one country with more than half of a trial's sites, or nothing."""
    code = next(iter(row["mix"]), "")
    return code if code and share_in(row, code) > HALF else ""
