"""What the later views of the Footprint tab read, worked out once from the rows on file.

Four things: how much of a company rests on China, how a cell, gene or radioligand therapy
gets to a patient, which countries each figure for sales or staff is drawn on, and which views
a company is offered. The page draws these and works none of them out again, so a sentence, a
bar and a mark on the map cannot disagree.

Nothing is estimated. A share is one stated figure over another, and where a company does not
give one the row says so and says where the figure is hidden, if that is known.
"""

from __future__ import annotations

import footprint_trials as trials
import footprint_words as words
from footprint_places import COUNTRIES, GROUPS

CHINA = "CN"            # the mainland; Hong Kong, Macau and Taiwan are counted apart
REST = "rest"           # a region that is every country no other figure is for
NOWHERE = "none"        # and a figure no map can draw, such as royalties
# The three figures a map can be shaded by. Staff in a country's own tax report are counted
# another way from the annual report's, so the two are never added or laid together.
MEASURES = (("sales", "sales", "Sales"), ("staff", "staff", "Staff"),
            ("tax", "staff_tax", "Staff by country"))


# ---- How much rests on China? ------------------------------------------------------------------

def china(page: dict) -> dict:
    """Four shares side by side, and what stands behind them. ``None`` for a share means it
    is not reported, which is not nought."""
    rows = page["trials"]["rows"]
    late = [r for r in rows if r["late"]]
    read = late or rows
    plants = [s for s in page["sites"] if s["built"]]
    there = [s for s in plants if s["country"] == CHINA]
    making = [l for s in there for l in s["links"] if l["mine"] and l["counted"]]
    resting = [r for r in read if trials.share_in(r, CHINA) > trials.HALF]
    return {
        "bars": [_stated(page, "sales", "Sales"), _sites(page, read, bool(late)),
                 _plants(page, plants, there), _stated(page, "staff", "Staff")],
        "made": sorted({l["product"] for l in making}),
        "to_us": sorted({l["product"] for l in making if {"US", "World"} & set(l["market"])}),
        "late": bool(late),
        "resting": [r["id"] for r in resting],
        "only": [r["id"] for r in resting if set(r["mix"]) == {CHINA}]}


def _bar(key: str, label: str, share, text: str, note: str = "", proof: dict | None = None,
         about: bool = False) -> dict:
    return {"key": key, "label": label, "share": share, "text": text, "note": note,
            "about": about, **(proof or {"rating": None, "evidence": []})}


def _stated(page: dict, what: str, label: str) -> dict:
    """Sales or staff in China over the company's own total."""
    rows = {r["id"]: r for r in page["by_country"] if r["what"] == what}
    whole = next((r for r in rows.values() if r["area"] == "*"), None)
    part = next((r for r in rows.values() if r["area"] == CHINA), None)
    proof = part and {k: part[k] for k in ("rating", "evidence")}
    if part is None or part["value"] is None:
        note = part["note"] if part else ""
        if not page["researched"]:
            text = "Not read yet"
        elif whole is None and what == "sales":
            text, note = _unsaid(page)
        else:
            text = "Not reported"
        return _bar(what, label, None, text, note, proof)
    if not part["value"]:
        return _bar(what, label, 0.0, "None", part["note"], proof)
    return _bar(what, label, part["share"], part["figure"], part["note"], proof,
                about=bool(part["stated"]))


def _unsaid(page: dict) -> tuple:
    """(what stands in for a share of sales where no total is on file, the note under it)"""
    state = words.on_sale(page)
    if state != "sold":
        return "Approved, no sales reported yet" if state else "Nothing on sale yet", ""
    names = sorted({c["product"] for c in page["countries"] if c["kind"] == "sold"}
                   or {p["name"] for p in page["products"]
                       if any(s["stage"] == "commercial" for s in p["sites"])})
    return "Not reported", (f"{words.listed(names)} {'is' if len(names) == 1 else 'are'} on sale. "
                            "No sales by country are on file." if names else "")


def _sites(page: dict, rows: list, late: bool) -> dict:
    mix = trials.tally(rows)
    total, there = sum(mix.values()), mix.get(CHINA, 0)
    label = "Late-stage trial sites" if late else "Trial sites"
    if not total:
        return _bar("trials", label, None,
                    page["trials"]["note"] or "No trial on file", proof=None)
    return _bar("trials", label, there / total,
                f"{there:,} of {total:,}" if there else f"None of {total:,}",
                proof={k: page["trials"][k] for k in ("rating", "evidence")})


def _plants(page: dict, plants: list, there: list) -> dict:
    if not page["researched"]:
        return _bar("plants", "Plants on file", None, "Not researched yet")
    if not plants:
        return _bar("plants", "Plants on file", None, "No plant on file")
    return _bar("plants", "Plants on file", len(there) / len(plants),
                f"{len(there)} of {len(plants)}" if there else f"None of {len(plants)}")


# ---- Where does it employ and earn? ------------------------------------------------------------

def covered(row: dict) -> set:
    """The countries a figure says it is for: its own, and those of the regions it covers."""
    out = {row["area"]} - {"", "*"}
    for word in filter(None, row["covers"].split(";")):
        out |= set(GROUPS[word].split()) if word in GROUPS else {word} & set(COUNTRIES)
    return out | {"PR"} if "US" in out else out


def spread(rows: list) -> dict:
    """{row id: the countries its figure is drawn on}, for the parts of one total. A country
    with a figure of its own is left out of the region that holds it, and the rest of the
    world is every country no other part is for."""
    own = {r["area"]: r["id"] for r in rows if r["area"]}
    puerto_rico = next((r["id"] for r in rows if "PR" in r["covers"].split(";")), own.get("US"))
    if puerto_rico:
        own.setdefault("PR", puerto_rico)
    out = {r["id"]: {c for c in covered(r) if own.get(c, r["id"]) == r["id"]} for r in rows}
    left = set(COUNTRIES).difference(*out.values())
    for row in rows:
        if REST in row["covers"].split(";"):
            out[row["id"]] |= left
    return out


def people(page: dict) -> dict:
    """The ways this company's map can be shaded, one at a time, and the one it opens on.

    A figure for a country is never laid over one for the region round it: a country with 5%
    inside a region with 20% would read as the smaller place it is not."""
    measures, seen = [], set()
    for key, what, label in MEASURES:
        rows = [r for r in page["by_country"] if r["what"] == what]
        wholes = sorted((r for r in rows if r["area"] == "*"), key=lambda r: r["as_of"],
                        reverse=True)
        if not wholes:
            continue
        parts = {w["id"]: [r for r in rows if r["of"] == w["id"]] for w in wholes}
        whole = next((w for w in wholes if any(r["share"] for r in parts[w["id"]])), wholes[0])
        split = [r for r in parts[whole["id"]] if r["share"] is not None]
        drawn = spread(split)
        seen = seen.union(*drawn.values())
        measures.append({
            "key": key, "label": label, "total": whole["id"],
            "rows": [{"id": r["id"], "rest": REST in r["covers"].split(";"),
                      "at": sorted(COUNTRIES[c][0] for c in drawn[r["id"]])} for r in split],
            "unsaid": [r["id"] for r in parts[whole["id"]] if r["share"] is None]})
    share = {r["id"]: r["share"] for r in page["by_country"]}
    first = next((m["key"] for m in measures if any(share[r["id"]] for r in m["rows"])),
                 measures[0]["key"] if measures else "sales")
    return {"measures": measures, "first": first,
            "names": {COUNTRIES[c][0]: [c, COUNTRIES[c][1]] for c in sorted(seen)}}


# ---- Which views, and which one first -----------------------------------------------------------

def offered(page: dict, engine: str | None) -> tuple:
    """(the views this company is offered, the one its page opens on).

    Reaching patients is offered where there is a delivery chain on file, or the company is a
    cell and gene developer. A page opens on what matters most for the kind of company: how a
    therapy reaches a patient where that is all it sells, the plants its sales rest on, or,
    with nothing on sale or no site research yet, where its evidence will come from."""
    ids = ["plants", "fda", "supply", "capacity", "china", "trials"]
    chained = {r["product"] for r in page["delivery"]}
    if chained or engine == "cellgene":
        ids.append("patients")
    if page["researched"]:
        ids.append("people")
    sold = {p["name"] for p in page["products"]
            if p["revenue"] or any(s["stage"] == "commercial" for s in p["sites"])}
    if chained and sold <= chained:
        first = "patients"
    elif page["researched"] and (sold or not page["trials"]["rows"]):
        first = "plants"
    else:
        first = "trials" if page["trials"]["rows"] else "plants"
    return ids, first
