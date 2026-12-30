"""A company's plants, sales and trials against the others of its kind.

Eight measures, each a share the company's own Footprint page already prints. What is new here is
where it stands: among the big pharma companies, the biotechs, or the cell and gene companies, by
the same split the valuation reads (``engines.assign``).

A measure is compared only where the record behind it is wide enough to mean something. A largest
plant's share of sales says little of a company with half its sales tied to no plant, so both
measures of sales by plant wait for three fifths of them. A measure needs five companies with a
figure, and a company with none is not ranked. Two of the eight have a better end. The rest are
said and not judged.

The other companies' pages are read once and kept: the 76 take about three seconds. They are read
again on a new day, after a refresh, and when a register changes.
"""

from __future__ import annotations

import threading

KINDS = {"pharma": "big pharma", "biotech": "biotechs", "cellgene": "cell and gene companies"}
PLACED = 0.6            # of a company's sales tied to a plant, before those shares are compared
PLANTS, TESTS = 5, 20   # working plants, and late trials' sites, before a share of them is
FEWEST = 5              # companies with a figure, before a measure is
RECENT = 18             # months a warning letter counts for, as everywhere on the page
ALIKE = 3               # one in this many on the same figure is a crowd, and has no rank
EDGE = 4                # and one in this many at either end is told as good or bad

MEASURES = (
    ("top", "plants", "Largest plant's share of sales", "low"),
    ("trouble", "fda", "Sales using plants with serious FDA findings", "low"),
    ("us_plants", "supply", "Plants in the US", ""),
    ("own", "plants", "Plants it runs itself", ""),
    ("us_sales", "people", "Sales in the US", ""),
    ("cn_sales", "china", "Sales in China", ""),
    ("us_tests", "trials", "Trial sites in the US", ""),
    ("cn_tests", "china", "Trial sites in China", ""))

_lock = threading.Lock()
_held: dict = {}


def measure(page: dict, since: str) -> dict:
    """One company's figures, each left out where its record is too thin. ``since`` is the day a
    warning letter has to be newer than."""
    out: dict = {}
    if page["revenue"]["total"] and (page["revenue"]["placed_share"] or 0) >= PLACED:
        out["top"] = max((s["revenue"].get("share") or 0 for s in page["sites"]), default=0)
        bad = {s["id"] for s in page["sites"] if s["built"] and _troubled(s, since)}
        out["trouble"] = sum(p["share"] for p in page["products"]
                             if p["share"] and p["inside"]
                             and any(at["counted"] and at["site"] in bad for at in p["sites"]))
    plants = [s for s in page["sites"] if s["built"] and s["group"]]
    if len(plants) >= PLANTS:
        out["us_plants"] = sum(s["country"] == "US" for s in plants) / len(plants)
        out["own"] = sum(s["group"] == "own" for s in plants) / len(plants)
    sold = {r["area"]: r["share"] for r in page["by_country"] if r["what"] == "sales"}
    late = [r for r in page["trials"]["rows"] if r["late"]]
    sites = sum(r["sites"] for r in late)
    for code, land in (("US", "us"), ("CN", "cn")):
        if sold.get(code) is not None:
            out[f"{land}_sales"] = sold[code]
        if sites >= TESTS:
            out[f"{land}_tests"] = sum(r["mix"].get(code, 0) for r in late) / sites
    return out


def _troubled(site: dict, since: str) -> bool:
    return (site["fda"] or {}).get("state") == "OAI" or any(
        e["kind"] == "warning_letter" and e["date"] >= since for e in site["events"])


def table(reading) -> dict:
    """{ticker: its kind, name and figures} for every covered company."""
    since = reading.since(RECENT)
    out = {}
    for row in reading.conn.execute("SELECT ticker FROM companies ORDER BY ticker").fetchall():
        page = reading.company(row["ticker"])
        out[page["ticker"]] = {"kind": page["engine"], "name": page["name"],
                               "is": measure(page, since)}
    return out


def _table(reading, stamp: tuple) -> dict:
    """The table as it was last read, for as long as what it was read from stands."""
    latest = reading.conn.execute(
        "SELECT MAX(id) AS id FROM refresh_runs WHERE finished_at IS NOT NULL").fetchone()["id"]
    book = reading.conn.execute("PRAGMA database_list").fetchone()["file"]
    if not book:                    # a book in memory has no name to keep the table under
        return table(reading)
    key = (stamp, reading.today.isoformat(), latest)
    with _lock:
        held = _held.get(book)
        if held and held[0] == key:
            return held[1]
        found = table(reading)
        _held[book] = (key, found)
        return found


def _nth(n: int) -> str:
    end = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{end}"


def rank(mine: float, everyone: list, better: str) -> tuple:
    """Where a figure stands, counted from its nearer end, and whether that is good or bad."""
    under, over = sum(v < mine for v in everyone), sum(v > mine for v in everyone)
    same = len(everyone) - under - over
    low = under < over or (under == over and better == "low")
    place, end = (under if low else over) + 1, "lowest" if low else "highest"
    if same > 1 and same >= len(everyone) / ALIKE:
        said = f"same as {same - 1} others"
    else:
        said = f"{end if place == 1 else f'{_nth(place)} {end}'} of {len(everyone)}"
    if not better:
        return said, ""
    good, bad = (under, over) if better == "low" else (over, under)
    few = len(everyone) / EDGE
    return said, "up" if good < few else "down" if bad < few else ""


def against(everyone: dict, ticker: str, views: list) -> dict | None:
    """The company beside the others of its kind, a line a measure that both it and enough of
    them have. ``views`` are the ones its page is offered, since each line opens one."""
    own = everyone.get(ticker)
    if not own or own["kind"] not in KINDS:
        return None
    alike = {t: r for t, r in everyone.items() if r["kind"] == own["kind"]}
    rows = []
    for key, view, label, better in MEASURES:
        have = {t: round(r["is"][key], 4) for t, r in alike.items() if key in r["is"]}
        if ticker not in have or len(have) < FEWEST or view not in views:
            continue
        said, tone = rank(have[ticker], list(have.values()), better)
        rows.append({"id": key, "view": view, "label": label, "value": have[ticker],
                     "rank": said, "tone": tone,
                     "all": sorted(have.items(), key=lambda pair: (pair[1], pair[0]))})
    return {"kind": KINDS[own["kind"]], "n": len(alike) - 1, "rows": rows,
            "names": {t: r["name"] for t, r in alike.items()}} if rows else None


def for_page(reading, page: dict, stamp: tuple) -> dict | None:
    """The comparison for one company's page as things stand. A past day has none, since the
    others would all have to be read as they stood."""
    if reading.past:
        return None
    return against(_table(reading, stamp), page["ticker"], page["views"])
