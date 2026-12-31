"""The Footprint tab's sentences: what each view answers, said from the rows on file.

Written by rule, so the page, a test and any later reader say the same thing, and nothing
is said that the payload does not hold. ``footprint.Reading.company`` builds that payload.
"""

from __future__ import annotations

import datetime as dt
import re

import footprint_trials as trial_sites

LEADS = 0.10     # an only plant leads the page where this much of revenue rests on it
SMALL = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
# The steps that make a medicine. Packing, testing and signing off a batch do not.
MAKING = ("api", "biologic", "vector", "cells", "fill", "device")


def money(value: float, unit: str = "USD") -> str:
    sign = {"USD": "$", "GBP": "£", "EUR": "€"}.get(unit, f"{unit} ")
    if value >= 9.995e8:
        return f"{sign}{value / 1e9:,.2f}bn"
    return f"{sign}{value / 1e6:,.0f}m"


def last_day(iso: str) -> dt.date:
    """The last day of YYYY, YYYY-MM or YYYY-MM-DD."""
    if len(iso) == 4:
        return dt.date(int(iso), 12, 31)
    if len(iso) == 7:
        year, month = int(iso[:4]), int(iso[5:])
        return dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return dt.date.fromisoformat(iso)


def _date(iso: str) -> str:
    when = last_day(iso)
    if len(iso) == 4:
        return iso
    return f"{when:%B %Y}" if len(iso) == 7 else f"{when.day} {when:%B %Y}"


def _and(words: list) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def listed(names: list) -> str:
    """Names as a sentence carries them, and nothing where there are none."""
    return _and(names) if names else ""


def parts(text: str) -> list:
    """The names in a field that holds several, with a semicolon between them."""
    return [name.strip() for name in text.split(";") if name.strip()]


def trimmed(text: str, most: int) -> str:
    """A long passage cut at a word, with the cut marked."""
    if len(text) <= most:
        return text
    return text[:most - 1].rsplit(" ", 1)[0].rstrip(" ,;:(") + "\u2026"


def _number(n: int) -> str:
    return SMALL[n] if n < 10 else f"{n:,}"


def _count(n: int, noun: str) -> str:
    return f"{_number(n)} {noun if n == 1 else noun + 's'}"


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _lower(text: str) -> str:
    """Words carried on inside a sentence. "H1 2027" keeps its capital."""
    return text[:1].lower() + text[1:] if text[1:2].islower() else text


def _owned(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _medicines(names: list) -> str:
    """One, two or three by name, or how many there are."""
    return _and(names) + "," if len(names) <= 3 else _count(len(names), "medicine")


# What a plant can do towards a medicine, in the two halves a reader knows: the active
# ingredient, and the tablets or filled syringes it ends up in.
INGREDIENT, FINISHED = {"api", "biologic", "vector"}, {"fill", "device"}


def _half(steps: set) -> str:
    """The half of the making that these steps are, or nothing where they are both or cells."""
    if not steps:
        return ""
    return ("active ingredient" if steps <= INGREDIENT else
            "finished dose" if steps <= FINISHED else "")


# How a row's note says that a plant makes some of a medicine's several active ingredients, all of
# them, or an unknown one (footprint/README.md, rule 20).
SOME = re.compile(r"(?:^|\. )([^.]+), (one|two|three) of its (two|three|four) ingredients\b")
UNSAID = re.compile(r"\bwhich of its (two|three|four) ingredients\b")
EVERY = re.compile(r"\b(Both|All (?:three|four)) of its ingredients\b")


def part(note: str) -> dict | None:
    """Which of a medicine's active ingredients a plant makes, where it is not said to make them
    all: their names, none where the source does not say, and how many the medicine has."""
    some, unsaid = SOME.search(note), UNSAID.search(note)
    if some:
        return {"names": [_lower(name) for name in re.split(", | and ", some[1])],
                "of": SMALL.index(some[3])}
    return {"names": [], "of": SMALL.index(unsaid[1])} if unsaid else None


def jobs(rows: list) -> None:
    """What each plant does for a medicine with several active ingredients, one job an ingredient
    (``api:emtricitabine``), so that a plant is only ever a second for the same one. Where the
    source does not say which it makes, the job is its own (``api?ansan-yuhan``), and only a plant
    that makes them all is known to do it too. Any other row's one job is its step."""
    for step in {row["step"] for row in rows if row.get("part")}:
        here = [row for row in rows if row["step"] == step]
        some = [row for row in here if row.get("part")]
        names = sorted({name for row in some for name in row["part"]["names"]})
        for row in some:
            row["jobs"] = ([f"{step}:{name}" for name in row["part"]["names"]]
                           or [f"{step}?{row['site']}"])
        every = sorted({job for row in some for job in row["jobs"]})
        if len(names) < some[0]["part"]["of"]:
            every.append(f"{step}:")            # the ingredients that no row names
        for row in here:
            row.setdefault("jobs", every)


def _made(names: list, does: dict, where: str, some: set = frozenset()) -> str:
    """Medicines and where they are made, naming the half where the plant does only one.
    ``does`` is the steps done there for each, and ``some`` the medicines with more active
    ingredients than the plant is known to make: nothing may read as all of those made there."""
    halves, partly = {_half(does[name]) for name in names}, bool(some & set(names))
    half = halves.pop() if len(halves) == 1 else None
    if partly and half and does[names[0]] <= INGREDIENT:
        return (f"{_medicines(names)} at least one of its active ingredients made {where}"
                if len(names) == 1 else
                f"{_medicines(names).rstrip(',')}, each with at least one active ingredient "
                f"made {where}")
    if half is None or partly:
        how = "partly" if len(names) == 1 else "wholly or partly"
        return f"{_medicines(names)} made {how} {where}"
    if not half:
        return f"{_medicines(names)} made {where}"
    if len(names) > 3:
        return f"{_medicines(names)} whose {half}s are made {where}"
    of = f"its {half}" if len(names) == 1 else f"their {half}s"
    return f"{_medicines(names)} {of} made {where}"


def alone_for(made: list) -> str:
    """What a plant is the only one for: each medicine by name, or the half of it where the plant
    does only that, since a second plant can be the only one for the other half."""
    halves: dict = {}
    for name, steps in sorted(made, key=lambda m: _half(m[1]) != ""):
        halves.setdefault(_half(steps), []).append(name)
    said = [f"the {half}{'s' if len(names) > 1 else ''} of {_and(names)}" if half else _and(names)
            for half, names in halves.items()]
    return (" and " if all(len(n) == 1 for n in halves.values()) else ", and ").join(said)


# Countries whose names want an article, the two everybody shortens among them.
SPOKEN = {"United States": "the US", "United Kingdom": "the UK",
          "United Arab Emirates": "the UAE", "Netherlands": "the Netherlands",
          "Philippines": "the Philippines", "Dominican Republic": "the Dominican Republic"}


def spoken(name: str) -> str:
    """A country's name inside a sentence."""
    return SPOKEN.get(name, name)


def _by_country(sites: list) -> str:
    """Where a set of sites stands, the country with most first."""
    seen: dict = {}
    for site in sites:
        seen[site["country_name"]] = seen.get(site["country_name"], 0) + 1
    return _and([f"{_number(n)} in {spoken(name)}"
                 for name, n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))])


def on_sale(page: dict) -> str:
    """Is a medicine of the company's on sale? "sold", or "cleared" where one is approved and
    no sale of it is on file, else "". One a partner sells is on sale, though the company may
    then have no sales of its own to report."""
    kinds = {c["kind"] for c in page["countries"]}
    if ("sold" in kinds or page["revenue"]["unplaced"]
            or any(r["what"] == "sales" and r["value"] for r in page["by_country"])
            or any(l["mine"] and l["stage"] == "commercial"
                   for s in page["sites"] for l in s["links"])):
        return "sold"
    return "cleared" if "cleared" in kinds else ""


def _built(page: dict) -> tuple:
    """The plants that stand, and what to call them where some are still on paper."""
    plants = [s for s in page["sites"] if s["group"] and s["status"] != "closed"]
    made = [s for s in plants if s["built"]]
    return made, "plant" if len(made) == len(plants) else "built plant"


def _nothing(page: dict) -> tuple:
    """Why a view has nothing to say: nobody has looked, or somebody has and found none. What
    is not known is then the most useful thing there is to say."""
    if page["researched"]:
        name, why = page["name"], page["gaps"][0] if page["gaps"] else ""
        sells = on_sale(page) == "sold"
        if any(s["group"] and s["status"] != "closed" for s in page["sites"]):
            return (f"No plant on file is known to make what {name} "
                    f"{'sells' if sells else 'hopes to sell'}.", why)
        return f"No plant is on file for {name}.", why
    found = _upper(_count(len(page["sites"]), "place"))
    return (f"No site research has been done for {page['name']} yet.",
            f"{found} came up while others were researched." if page["sites"] else "")


def undecided(due: list) -> list:
    """The medicines FDA is to decide on that no plant on file makes: one line, or none.
    The day is the one the company gives, or the last of the period it gives."""
    names = [f"{d['product']} (by {_date(d['date'])})" for d in due
             if d["kind"] == "decision" and not d["sites"]]
    if not names:
        return []
    what = ("An FDA decision is due on a medicine" if len(names) == 1
            else "FDA decisions are due on medicines")
    return [f"{what} whose plants are not on file: {_and(names)}."]


def answers(page: dict) -> dict:
    """What each view answers: its answer in one sentence, and what a reader should know
    beside it."""
    told = {"plants": plants(page), "fda": standing(page), "supply": supply(page),
            "capacity": capacity(page), "china": china(page), "trials": trials(page)}
    if page["chain"]:
        told["chain"] = chain(page)
    if "people" in page["views"]:
        told["people"] = people(page)
    if page["sites"] and not page["researched"]:
        n = len(page["sites"])
        partial = (f"{page['name']} has not been researched yet. Its {_count(n, 'place')} on file "
                   f"came up while others were.")
        told.update({view: (told[view][0], partial) for view in ("fda", "supply")})
    return {view: {"lead": lead, "more": more} for view, (lead, more) in told.items()}


def _by_word(site: dict, drugs: list) -> str:
    """A warning where most of the sales a plant leads the page with are tied to it by trade
    press and nothing better."""
    ties: dict = {}
    for link in site["links"]:
        if link["mine"] and link["counted"] and link["product"] in drugs:
            ties.setdefault(link["product"], []).append(link)
    worth = {name: rows[0]["revenue"]["value"] for name, rows in ties.items()}
    weak = [name for name in drugs if all(l["rating"] == "D" for l in ties[name])]
    if 2 * sum(worth[name] for name in weak) < sum(worth.values()) or not weak:
        return ""
    these = ("it" if len(drugs) == 1 else "them") if len(weak) == len(drugs) else _and(weak)
    return f"Only trade press ties {these} to this plant."


def _covered(page: dict) -> str:
    """How much of the revenue the plants on file speak for, where it is not all of it."""
    revenue = page["revenue"]
    if not revenue["total"] or revenue["placed_share"] is None or not revenue["unplaced"]:
        return ""
    largest = revenue["unplaced"][0]
    # Not "the largest gap": sales that a company does not split by product can be far larger.
    return (f"Plants are on file for {revenue['placed_share']:.0%} of {revenue['total']['year']} "
            f"revenue; the largest product without one is {largest['name']}, "
            f"{money(largest['value'], largest['unit'])}.")


def _coming(page: dict, drugs: list) -> str:
    """The plants lined up to make the same medicines, where nothing is missing to say first."""
    more = [s for s in page["sites"] if any(l["mine"] and l["product"] in drugs
                                            and l["stage"] == "planned" for l in s["links"])]
    if len(more) == 1:
        state = "" if more[0]["status"] == "operating" else f" {more[0]['status_text']}."
        return f"One more plant is lined up: {more[0]['name']}.{state}"
    return (f"{_upper(_count(len(more), 'more plant'))} are lined up: "
            f"{_and([s['name'] for s in more])}." if more else "")


def _whereabouts(sites: list) -> str:
    """Where some plants are, in a sentence of its own."""
    if len({s["country"] for s in sites}) > 1:
        return f"{_upper(_by_country(sites))}."
    every = "Both" if len(sites) == 2 else f"All {_number(len(sites))}"
    return f"{every} are in {spoken(sites[0]['country_name'])}."


def _step(job: str) -> str:
    """The step a job is part of."""
    return re.split("[:?]", job)[0]


def _steps(page: dict, site: str, drugs: list) -> dict:
    """Each medicine made at a site: the jobs done there, and the other plants on file that do
    each of them. A job is a step, or one ingredient of a medicine that has several."""
    out: dict = {}
    for product in page["products"]:
        if product["name"] in drugs:
            made = [(x["site"], x.get("jobs") or [x["step"]]) for x in product["sites"]
                    if x["counted"]]
            out[product["name"]] = {
                job: {other for other, does in made if job in does and other != site}
                for here, mine in made if here == site for job in mine}
    return out


def _backup(steps: dict) -> str:
    """Whether another plant on file does the same for the medicines a plant makes. Where no
    source says which ingredient a plant makes, another is only not known to make the same."""
    unsure = any("?" in job for of in steps.values() for job, others in of.items() if not others)
    does, do = ("is known to do", "are known to do") if unsure else ("does", "do")
    backed = [name for name, of in steps.items() if of and all(of.values())]
    if len(steps) == 1:
        of = next(iter(steps.values()))
        if backed:
            others = set().union(*of.values())
            split = "" if all(doing == others for doing in of.values()) else " between them"
            return (f"{_upper(_count(len(others), 'other plant'))} on file "
                    f"{'does' if len(others) == 1 else 'do'} the same{split}.")
        alone = [job for job, others in of.items() if not others]
        half = _half({_step(job) for job in alone})
        if not half or unsure or not any(of.values()):
            return f"No other plant on file {does} the same."
        named = [job.split(":")[1] for job in alone if ":" in job]
        return (f"No other plant on file makes its {_and(named)}." if all(named) and named else
                f"No other plant on file makes its {half}.")
    some, whole = _number(len(backed)), _number(len(steps))
    if not backed:
        part = sum(any(of.values()) for of in steps.values())
        return (f"Other plants on file do part of the work for {_number(part)} of the {whole}, "
                "and all of it for none." if part else
                f"No other plant on file {does} the same for any of them.")
    if some == whole:
        some = "both" if len(steps) == 2 else f"all {whole}"
        return f"Other plants on file do the same for {some}."
    return f"Other plants on file {do} the same for {some} of the {whole}."


def _some(page: dict, site: str) -> set:
    """The medicines with more active ingredients than a plant is known to make."""
    return {p["name"] for p in page["products"]
            if any(x["site"] == site and x["counted"] and x.get("part") for x in p["sites"])}


def doing(sites: list, stage: str) -> tuple:
    """(the plants still in use that make a medicine of the company's at this stage, their links
    for it)"""
    found = [(site, [l for l in site["links"]
                     if l["mine"] and l["stage"] == stage and l["step"] in MAKING])
             for site in sites if site["status"] != "closed"]
    return [site for site, links in found if links], [l for _, links in found for l in links]


def _opening(page: dict) -> str:
    """What the company sells, where no sales are placed at a plant."""
    state = on_sale(page)
    if not state:
        return f"{page['name']} has nothing on sale."
    rows = [c for c in page["countries"] if c["kind"] == state]
    if not rows:
        return f"No plant on file is known to make what {page['name']} sells."
    drugs, lands = (sorted({of(c) for c in rows}) for of in
                    (lambda c: c["product"], lambda c: spoken(c["name"])))
    said = f"{_and(drugs)} {'is' if len(drugs) == 1 else 'are'}"
    if state == "cleared":
        return f"{said} approved, and no sales are on file."
    return (f"{said} on sale in "
            f"{_and(lands) if len(lands) < 4 else _number(len(lands)) + ' countries'}.")


def _lined_up(page: dict) -> tuple:
    """Who will make a first medicine, or the next one, for a company with no sales placed at a
    plant."""
    planned, links = doing(page["sites"], "planned")
    opening, drugs = _opening(page), sorted({l["product"] for l in links})
    steps, named = {l["step"] for l in links}, opening.startswith(f"{_and(drugs)} is ")
    what = "it" if named else _and(drugs)
    # One plant that does half the work is not said to do it all. A vector is the medicine.
    half = _half(steps) if len(planned) == 1 and "vector" not in steps else ""
    if half:
        what = f"its {half}" if named else f"the {half} of {what}"
    if {m for l in links for m in l["market"]} == {"EU"}:
        what += " for the EU"
    firms = sorted({s["operator"] for s in planned})
    if len(planned) == 1:
        # What the same plant already makes for trials comes before what it will make.
        now = sorted({l["product"] for l in doing(planned, "clinical")[1]} - set(drugs))
        does = (f"makes {_and(now)} for trials, with {what} to follow" if now else
                f"is lined up to make {what}")
        return (f"{opening} {_whose(planned[0])} plant in {planned[0]['place']} {does}.",
                links[0]["note"])
    if all("judgement" in {e["mark"] for e in l["evidence"]} for l in links):
        # The company names its supplier and not the plant.
        return (f"{opening} {_and(firms)} {'is' if len(firms) == 1 else 'are'} "
                f"lined up to make {what}, at one or more of {_count(len(planned), 'plant')} on "
                "file.", _whereabouts(planned))
    return (f"{opening} {_upper(_count(len(planned), 'plant'))} of {_and(firms)} "
            f"are lined up to make {what}.", _whereabouts(planned))


def _whose(site: dict) -> str:
    return "Its own" if site["group"] == "own" else _owned(site["operator"])


def _unplaced(page: dict) -> tuple:
    """For a company with no sales placed at a plant: who makes a medicine whose sales are not
    on file, who is lined up to make one, or who makes what is still in trials."""
    why = page["gaps"][0] if page["gaps"] else ""
    made, links = doing(page["sites"], "commercial")
    if made:
        drugs = sorted({l["product"] for l in links})
        return (f"{_upper(_count(len(made), 'plant'))} on file make{'s' * (len(made) == 1)} "
                f"{_and(drugs)}. {'Its' if len(drugs) == 1 else 'Their'} sales are not on file.",
                why)
    if doing(page["sites"], "planned")[0]:
        return _lined_up(page)
    state = on_sale(page)
    drugs = sorted({c["product"] for c in page["countries"] if c["kind"] == state})
    if state == "cleared":
        return (f"{_and(drugs)} {'is' if len(drugs) == 1 else 'are'} approved, and no plant on "
                f"file is known to make {'it' if len(drugs) == 1 else 'them'}.", why)
    made, links = doing(page["sites"], "clinical")
    if state or not made:
        return _nothing(page)
    drugs = sorted({l["product"] for l in links})
    what = _and(drugs) if len(drugs) < 4 else _count(len(drugs), "medicine")
    whose = (f"{_whose(made[0])} plant in {made[0]['place']} makes" if len(made) == 1 else
             f"{_upper(_count(len(made), 'plant'))} on file make")
    return f"{_opening(page)} {whose} {what} for trials.", why


def plants(page: dict) -> tuple:
    """What depends on one place?"""
    name, sites = page["name"], {s["id"]: s for s in page["sites"]}
    wide = max((p for p in page["products"] if p["alike"] and p["inside"]),
               key=lambda p: p["revenue"]["value"], default=None)
    if not page["researched"]:
        return _nothing(page)
    top = sites[page["matters"][0]] if page["matters"] else None
    held = top["revenue"] if top else {"value": 0, "size": 0, "share": None}
    if wide and wide["revenue"]["value"] > held["value"]:
        sales = wide["revenue"]
        return (f"{wide['share']:.0%} of {_owned(name)} {sales['year']} revenue, "
                f"{money(sales['value'], sales['unit'])}, comes from {wide['name']}, which "
                f"{_count(wide['alike'], 'plant')} each make for patients nearby.",
                f"Of the rest, {top['place']} matters most, with {held['share']:.0%} of revenue."
                if held["share"] else _covered(page))
    if not held["size"]:
        return _unplaced(page)
    if held["booked_by"]:
        made = [s for s in sites.values() if s["revenue"]["size"]]
        return (f"{_and(held['products'])}, {money(held['value'], held['unit'])} of sales in "
                f"{held['year']} booked by {held['booked_by']}, is made at "
                f"{_count(len(made), 'plant')} on file.", f"{_upper(_by_country(made))}.")
    if held["share"] is None:
        return f"{top['place']} makes {_and([o['name'] for o in held['others']])}.", ""
    sole = max(sites.values(), key=lambda s: s["revenue"]["only_share"] or 0)
    share = sole["revenue"]["only_share"] or 0
    if share < LEADS:
        does = _steps(page, top["id"], held["products"])
        said = _made(held["products"], {name: {_step(job) for job in of}
                                        for name, of in does.items()},
                     f"in {top['place']}", _some(page, top["id"]))
        return (f"{held['share']:.0%} of {_owned(name)} {held['year']} revenue, "
                f"{money(held['value'], held['unit'])}, comes from {said}.",
                " ".join(filter(None, (
                    _by_word(top, held["products"]), _backup(does),
                    _covered(page) or _coming(page, held["products"])))))
    rests = sole["revenue"]
    drugs = rests["only_products"]
    # A company can say "our only plant" and still have an outside firm make the medicine.
    alone = [l for l in sole["links"] if l["mine"] and l["counted"] and l["product"] in drugs
             and l["sole"] in ("only", "own_only")]
    whose = f"{name} plant" if any(l["sole"] == "own_only" for l in alone) else "plant"
    said = _made(drugs, {name: {l["step"] for l in alone if l["product"] == name}
                         for name in drugs}, f"at only one {whose}: {sole['place']}")
    # The plant with no second is not always the one that most of the sales pass through.
    wider = (f"Medicines bringing in {held['share']:.0%} pass through {top['place']}."
             if top["id"] != sole["id"] and held["share"] - share >= LEADS else "")
    return (f"{share:.0%} of {_owned(name)} {rests['year']} revenue, "
            f"{money(rests['only'], rests['unit'])}, comes from {said}.",
            " ".join(filter(None, (wider, _covered(page) or _coming(page, drugs)))))


def standing(page: dict) -> tuple:
    """Could an inspection stop a drug?"""
    made, noun = _built(page)
    if not made:
        return _nothing(page)
    of: dict = {}
    for site in made:
        state = site["fda"]["state"]
        of.setdefault("none" if state == "unknown" else state, []).append(site)
    whose = f"{_owned(page['name'])} {_count(len(made), noun)} on file"
    blank, official = len(of.get("none", [])), of.get("OAI", [])
    if blank == len(made):
        return f"FDA lists no manufacturing inspection of {whose}.", ""
    none = "Neither" if len(made) == 2 else "None"
    lead = (f"{_upper(_number(len(official))) if official else none} of {whose} had serious "
            "findings at FDA's latest inspection")
    if len(made) == 1:
        lead = (f"{_owned(page['name'])} one {noun} on file had {'' if official else 'no '}serious "
                "findings at FDA's latest inspection")
    if official:
        # "Halle, Germany" reads well beside one other, and as a list of commas beside two.
        lead += f": {_and([s['place' if len(official) < 3 else 'city'] for s in official])}"
    rest = [f"{_number(len(of[state]))} had {words}" for state, words in
            (("VAI", "some findings"), ("NAI", "no findings")) if of.get(state)]
    if blank:
        rest.append(f"{_number(blank)} {'has' if blank == 1 else 'have'} no result listed")
    return f"{lead}.", f"{_upper(_and(rest))}." if rest and len(made) > 1 else ""


def not_yet(tariff: dict) -> str:
    """The tariff on a day before it was in force for everyone."""
    return ("The US tariff on patented medicines did not reach every company until "
            f"{_date(tariff['from'])}, which is after this date.")


def supply(page: dict) -> tuple:
    """Where is each US product made, and what tariff would it meet?"""
    deal, name, rates = page["tariff"], page["name"], page["tariff"]["countries"]
    made, noun = _built(page)
    if not made:
        return _nothing(page)
    if any(s["country"] not in rates for s in made):
        return not_yet(deal), ""
    if deal["status"] == "agreement":
        lead = (f"{name} pays no extra US tariff until {_date(deal['until'])}, under its own "
                "agreement.")
    elif deal["status"] == "none":
        lead = f"No US tariff agreement was found for {name}."
    elif deal["status"] == "listed":
        lead = (f"{name} is on the list the US tariff reached first. Whether it has an agreement "
                "was not checked.")
    else:
        lead = f"Whether {name} has a US tariff agreement was not checked."
    groups: dict = {}
    for site in made:
        groups.setdefault(-1.0 if site["country"] == "US" else rates[site["country"]]["rate"],
                          []).append(site)
    where = ["in the US" if rate < 0 else f"where the rate is {rate:.0f}%"
             for rate in sorted(groups)]
    if len(made) == 1:
        return lead, f"Its one {noun} on file is {where[0]}."
    if len(groups) == 1:
        every = "Both" if len(made) == 2 else f"All {_number(len(made))}"
        return lead, f"{every} of its {noun}s on file are {where[0]}."
    parts = [f"{_number(len(groups[rate]))} {'is' if len(groups[rate]) == 1 else 'are'} {words}"
             for rate, words in zip(sorted(groups), where)]
    return lead, f"Of its {_count(len(made), noun)} on file, {_and(parts)}."


def _soonest(projects: list) -> list:
    """Those with a date, the nearest first."""
    return sorted((p for p in projects if p["due"]), key=lambda p: last_day(p["due"]))


def _on_the_way_out(leaving: list) -> str:
    """What a company is closing and what it is selling, counted."""
    selling = sum(p["status"] == "selling" for p in leaving)
    closing = len(leaving) - selling
    are = lambda n: "is" if n == 1 else "are"
    parts = [f"{_count(closing, 'site')} or {'line' if closing == 1 else 'lines'} "
             f"{are(closing)} closing"] if closing else []
    if selling:
        parts.append(f"{_number(selling) if closing else _count(selling, 'site')} "
                     f"{are(selling)} being sold")
    return _and(parts)


def _others_build(page: dict) -> str:
    """What the map shows of a company with no project of its own: the ones other companies
    have at the plants it uses."""
    held = [[p["whose"] for p in site["projects"]] for site in page.get("sites", [])]
    held = [owners for owners in held if owners and all(owners)]
    if not held:
        return ""
    where = "a plant" if len(held) == 1 else f"{_number(len(held))} plants"
    owners = {name for names in held for name in names}
    whose = "other companies'" if len(owners) > 1 else _owned(owners.pop())
    noun = "project" if sum(map(len, held)) == 1 else "projects"
    return f"The map shows {whose} {noun} at {where} it uses."


def capacity(page: dict) -> tuple:
    """Is growth being built, and when? And what is on its way out?"""
    ahead = [p for p in page["projects"] if p["ahead"]]
    leaving = [p for p in page["projects"] if p.get("leaving")]
    if not ahead and leaving:
        first = (_soonest(leaving) or leaving)[0]
        return (f"No new capacity is on file for {page['name']}, and {_on_the_way_out(leaving)}.",
                f"{'First: ' if len(leaving) > 1 else ''}{first['name']}, "
                f"{_lower(first['due_text'])}.")
    if not ahead:
        return (_nothing(page) if not page["researched"] else
                (f"No new or changing capacity is on file for {page['name']}.",
                 _others_build(page)))
    told, dollars, more = set(), 0.0, False
    for project in ahead:
        if project["id"] in told:          # one amount, printed for several sites, counts once
            continue
        if project["amount"] and project["currency"] == "USD":
            dollars += project["amount"]
            told.update(project["shared_with"].split(";"))
        else:
            more = True
    going = f"{_upper(_on_the_way_out(leaving))}." if leaving else ""
    if len(ahead) == 1:
        only = ahead[0]
        priced = f", {money(dollars)}" if dollars else ""
        when = f"Due: {only['due_text']}." if only["due"] else "No date is given."
        return (f"One project on file is not open yet: {only['name']}{priced}.",
                " ".join(filter(None, (when, going))))
    lead = f"{_upper(_count(len(ahead), 'project'))} on file are not open yet"
    if dollars:
        lead += f", with {'at least ' if more else ''}{money(dollars)} announced"
    today = dt.date.fromisoformat(page.get("as_of") or "0001-01-01")
    dated = _soonest(ahead)
    late = [p for p in dated if last_day(p["due"]) < today]
    coming = dated[len(late):]
    nearest = (f"Next due: {coming[0]['name']}, {_lower(coming[0]['due_text'])}." if coming
               else "" if late else "None has a date.")
    behind = (f"{_upper(_number(len(late)))} {'was' if len(late) == 1 else 'were'} due earlier, "
              f"and no source read says {'it is' if len(late) == 1 else 'they are'} open."
              if late else "")
    return f"{lead}.", " ".join(filter(None, (nearest, behind, going)))


# ---- Where the evidence will come from ---------------------------------------------------------

def _share(share: float) -> str:
    return "under 1%" if 0 < share < 0.01 else f"{share:.0%}"


def _mix(mix: dict, names: dict) -> str:
    """The three countries with most sites. The US is always among them, because whether it
    is there is what a reader of a trial wants to know first."""
    total = sum(mix.values())
    first = list(mix)[:3]
    said = [f"{_share(mix[c] / total)} in {spoken(names[c][1])}" for c in first]
    if "US" not in first:
        said.append(f"{_share(mix['US'] / total)} in the US" if "US" in mix else "none in the US")
    return _and(said)


def trials(page: dict) -> tuple:
    """Where will the evidence come from?"""
    held, name = page["trials"], page["name"]
    if held["note"]:
        return held["note"], ""
    late = [r for r in held["rows"] if r["late"]]
    rows = late or held["rows"]
    if not rows:
        return f"No active trial is on file for {name}.", ""
    kind, n = "late-stage trial" if late else "trial", len(rows)
    mix, names = trial_sites.tally(rows), held["countries"]
    whose = _owned(name) if late else "Its"
    if n == 1:
        drug = next((m["name"] for m in held["medicines"] if m["key"] == rows[0]["medicine"]), "")
        lead = f"{whose} one {kind}, {rows[0]['name']}{f' ({drug})' if drug else ''}, lists"
    else:
        runs = {r.get("partner") for r in rows}
        by = "" if len(runs) > 1 or None in runs else (
            f", {'both' if n == 2 else 'all'} run by {next(iter(runs))},")
        lead = f"{whose} {_number(n)} {kind}s{by} list"
    listed = _count(sum(mix.values()), "site")
    if not mix:
        lead += " no site yet"
    elif len(mix) == 1:
        lead += f" {listed}{', all' if sum(mix.values()) > 1 else ''} in {spoken(names[next(iter(mix))][1])}"
    else:
        lead += f" {listed} in {_number(len(mix))} countries: {_mix(mix, names)}"
    if not late:
        lead = f"{name} has no late-stage trial. {lead}"
    return f"{lead}.", _leaning(rows, names)


def _leaning(rows: list, names: dict) -> str:
    """Trials with no American site, and trials that rest on one country."""
    if len({c for r in rows for c in r["mix"]}) < 2:
        return ""
    none = sum(trial_sites.no_us(r) for r in rows)
    if len(rows) == 1:
        return "It lists no US site." if none else ""
    lean: dict = {}
    for code in filter(None, map(trial_sites.leader, rows)):
        lean[code] = lean.get(code, 0) + 1
    said = [f"{_upper(_number(none))} {'lists' if none == 1 else 'list'} no US site." if none
            else "Every one lists a US site."]
    if not lean:
        return f"{said[0]} None has most of its sites in one country."
    n, top = sum(lean.values()), max(lean, key=lambda c: (lean[c], c))
    where = spoken(names[top][1])
    whose = _upper(_number(n)) if n < len(rows) else "Both" if n == 2 else "All"
    said.append(f"One has most of its sites in {where}." if n == 1 else
                f"{whose} have most of their sites in {where}." if lean[top] == n else
                f"{whose} have most of their sites in one country, {_number(lean[top])} of them "
                f"in {where}.")
    return " ".join(said)


# ---- How much rests on China -------------------------------------------------------------------

def china(page: dict) -> tuple:
    """How much rests on China? The shares first, then what stands there, then who has a hold
    on the company from there, then what was read and came to nothing."""
    name, read = page["name"], page["china"]
    bars = {b["key"]: b for b in read["bars"]}
    kind = "late-stage trial" if read["late"] else "trial"
    shares = [f"{'about ' if bars[k]['about'] else ''}{_share(bars[k]['share'])} of {{}} {words}"
              for k, words in (("sales", "sales"), ("trials", f"{kind} sites"), ("staff", "staff"))
              if bars[k]["share"]]
    facts = []
    if shares:
        facts.append(f"China accounts for {_and([shares[0].format(_owned(name))] + [x.format('its') for x in shares[1:]])}.")
    there = [s for s in page["sites"] if s["built"] and s["country"] == "CN"]
    if there:
        facts.append(_there(page, there))
    facts += [c["text"].split(". ")[0].rstrip(".") + "." for c in page["countries"]
              if c["code"] == "CN" and c["kind"] == "tie"][:1]
    if read["only"]:
        n = len(read["only"])
        facts.append(f"{_upper(_number(n))} {kind}{'' if n == 1 else 's'} "
                     f"{'runs' if n == 1 else 'run'} only there.")
    nothing = [words for key, words in (("sales", "sales"), ("trials", f"{kind} sites"))
               if bars[key]["share"] == 0]
    if not page["researched"]:
        unread = "Its sales, staff, plants and suppliers there have not been read yet."
        if not facts:
            facts.append(f"None of {_owned(name)} {kind} sites is in China." if nothing else
                         f"Nothing has been read on what rests on China for {name}.")
        return facts[0], " ".join(facts[1:2] + [unread])
    if not facts:
        facts.append(f"Nothing on file rests on China for {name}.")
        nothing += ["plants", "suppliers"]
    if nothing:
        # "It" would read as whoever the sentence before is about
        who = "It" if facts[-1].endswith(f" for {name}.") else name
        facts.append(f"{who} has no {_and(nothing).replace(' and ', ' or ')} there.")
    return facts[0], " ".join(facts[1:3])


def _of_them(links: list) -> str:
    """What these rows make of their medicines, to go before the names, or nothing where they
    make both halves. A plant can make one of a medicine's several active ingredients."""
    half = _half({l["step"] for l in links})
    if half == "active ingredient" and any(l.get("part") for l in links):
        return f"at least one {half} of "
    return f"the {half} of " if half else ""


def _there(page: dict, sites: list) -> str:
    """Its plants and suppliers in China, and whether one is known to supply the US."""
    name, read = page["name"], page["china"]
    if len(sites) == 1 and sites[0]["group"] == "contract":
        done = _of_them([l for l in sites[0]["links"] if l["mine"] and l["counted"]])
        made = f", which makes {done}{_and(read['made'])}" if read["made"] else ""
        return f"One {name} supplier is in China: {sites[0]['operator']}{made}."
    whole = sum(1 for s in page["sites"] if s["built"])
    some = len(sites) < whole
    lead = (f"{_upper(_number(len(sites)))} of {_owned(name)} {_number(whole)} plants on file "
            f"{'is' if len(sites) == 1 else 'are'} in China" if some else
            f"Every {name} plant on file is in China")
    sold = read["to_us"]
    if sold:
        done = _of_them([l for s in sites for l in s["links"]
                         if l["mine"] and l["counted"] and {"US", "World"} & set(l["market"])])
        return (f"{lead}, and {done or 'part or all of '}{_and(sold)}, sold in the US, is made "
                "there.")
    return f"{lead}, {'not' if len(sites) == 1 else 'none'} known to supply the US."


# ---- Each medicine's supply chain ---------------------------------------------------------------

def chain(page: dict) -> tuple:
    """Where does a medicine come from, and who can give it? The one the view opens on leads,
    and how much of the company's sales can be traced to a plant follows."""
    told = page["chain"]
    lead = next(m for m in told["medicines"] if m["key"] == told["default"])
    traced, total = told["traced"], page["revenue"]["total"]
    if not traced or not total:
        return lead["say"], ""
    whole = "a plant on file for both the active ingredient and the finished dose."
    return lead["say"], (f"{traced['both']:.0%} of {total['year']} sales are medicines with {whole}"
                         if traced["both"] >= 0.005 else f"No medicine it sells has {whole}")


# ---- Where it employs and earns ----------------------------------------------------------------

# A region's name inside a sentence, where it is not a proper name.
REGIONS = {"Rest of world": "the rest of the world", "Outside the US": "other countries",
           "Other countries": "other countries", "All other countries": "all other countries",
           "Emerging markets": "emerging markets", "Royalties and alliances": "royalties",
           "Other emerging markets": "other emerging markets",
           "Established rest of world": "Japan, Canada and Australasia",
           "International": "its International region", "China region": "the China region",
           "Americas outside the US": "the rest of the Americas",
           "Asia, Africa, Australasia": "Asia, Africa and Australasia",
           "US and Canada": "the US and Canada",
           "United States and Puerto Rico": "the US and Puerto Rico"}
MANY_OF = ("countries", "markets", "Australasia")      # the names above that take a plural verb
# What is left of the world means nothing in a sentence that has not named the rest of it.
LEFT = tuple(REGIONS[k] for k in ("Rest of world", "Other countries", "All other countries"))
APART = re.compile(r"(.+?) (?:is|are) counted apart")   # how a row's note says who is not in it
IN_FULL = 5                         # a split no finer than this is said whole


def _region(row: dict) -> str:
    """A part of the world inside a sentence. One that leaves out some of its countries, because
    the company counts them apart, says which: "Europe outside Germany and Switzerland"."""
    label, apart = row["label"], APART.match(row["note"])
    if label in REGIONS and (not apart or REGIONS[label] in LEFT):
        return REGIONS[label]
    name = re.sub(r"^(Rest of|Other) ", "", label)
    if apart:
        return f"{REGIONS.get(name, spoken(name))} outside {re.sub('^The ', 'the ', apart[1])}"
    return spoken(label) if name == label else f"the rest of {name}"


def _over(period: str) -> str:
    """"Year 2025" as "in 2025", and "Nine months to ..." as "in the nine months to ..."."""
    first, _, rest = period.partition(" ")
    return f"in {rest}" if first == "Year" and rest.isdigit() else f"in the {_lower(period)}"


def _counted_on(iso: str) -> str:
    return f"at the end of {iso[:4]}" if iso.endswith("-12-31") else f"on {_date(iso)}"


def _parts(page: dict, key: str) -> tuple:
    """(the total a measure is part of, its parts with a place on the map, largest first)"""
    rows = {r["id"]: r for r in page["by_country"]}
    measure = next((m for m in page["people"]["measures"] if m["key"] == key), None)
    if measure is None:
        return None, []
    return rows[measure["total"]], [{**rows[r["id"]], "rest": r["rest"]} for r in measure["rows"]
                                    if r["at"] and rows[r["id"]]["value"]]


def _staff(page: dict) -> str:
    """How many it employs, when that was counted, and the place with most of them. The rest of
    the world is not a place, so it is named only where nothing else can be."""
    whole, parts = _parts(page, "staff")
    if whole is None:
        return ""
    said = re.fullmatch(r"(\D*)([\d,]+)(.*)", whole["stated"] or f"{whole['value']:,.0f}")
    much = f"{_lower(said[1])}{said[2]} employees{said[3]}"
    when = "" if said[3] else f" {_counted_on(whole['as_of'])}"
    by = ""
    if not parts:
        parts, by = _parts(page, "tax")[1], ", by its tax report"
    if not parts:
        return f"{much}{when}"
    top = next((r for r in parts if not r["rest"]), parts[0])
    share = "all" if top["share"] > 0.995 else _share(top["share"])
    return f"{much}{when}, {share} of them in {_region(top)}{by}"


def people(page: dict) -> tuple:
    """Where does it employ and earn? Sales first, then staff. A company that gives no split
    says so, with the figure there is."""
    name, staff = page["name"], _staff(page)
    whole, parts = _parts(page, "sales")
    if whole is None:
        state = on_sale(page)
        why = ("has no sales by country on file" if state == "sold" else
               "has reported no sales yet" if state else "has nothing on sale")
        if not staff:
            return f"{name} {why}, and no staff count is on file.", ""
        split = "" if _parts(page, "staff")[1] else "It gives no split of its staff by country."
        return f"{name} {why} and had {staff}.", split
    more = f"{name} had {staff}." if staff else f"No staff count is on file for {name}."
    whose, of, rest = whole["label"].partition(", ")
    whose = _owned(name if whose.startswith("All") or not of else whose)
    kind = "revenue" if "revenue" in whole["label"] else "sales"
    if not parts:
        verb = "was" if kind == "revenue" else "were"
        return (f"{whose} {kind} {verb} {money(whole['value'], whole['unit'])} "
                f"{_over(whole['period'])}, with no split by country.", more)
    if parts[0]["share"] > 0.995:
        return f"All of {whose} {kind} are made in {_region(parts[0])}.", more
    # The three largest places. Where what is left of the world would be among them, every place
    # is said and it comes last, or it is kept for the panel if the places are many.
    named = [r for r in parts if _region(r) not in LEFT]
    left = [r for r in parts if r not in named]
    whole = len(parts) <= IN_FULL and any(r in parts[:3] for r in left)
    first, *others = named + left if whole else named[:3]
    place = _region(first)
    verb = "bring in" if place.endswith(MANY_OF) else "brings in"
    lead = f"{_upper(place)} {verb} {_share(first['share'])} of {whose} {kind}"
    told = _and([lead] + [f"{_region(r)} {_share(r['share'])}" for r in others])
    return f"{told}.", more
