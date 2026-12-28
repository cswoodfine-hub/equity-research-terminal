"""The Footprint tab's sentences: what each view answers, said from the rows on file.

Written by rule, so the page, a test and any later reader say the same thing, and nothing
is said that the payload does not hold. ``footprint.Reading.company`` builds that payload.
"""

from __future__ import annotations

import datetime as dt

LEADS = 0.10     # an only plant leads the page where this much of revenue rests on it
SMALL = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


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


def _number(n: int) -> str:
    return SMALL[n] if n < 10 else str(n)


def _count(n: int, noun: str) -> str:
    return f"{_number(n)} {noun if n == 1 else noun + 's'}"


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _owned(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _medicines(names: list) -> str:
    """One, two or three by name, or how many there are."""
    return _and(names) + "," if len(names) <= 3 else _count(len(names), "medicine")


def _by_country(sites: list) -> str:
    """Where a set of sites stands, the country with most first."""
    seen: dict = {}
    for site in sites:
        seen[site["country_name"]] = seen.get(site["country_name"], 0) + 1
    return _and([f"{_number(n)} in {'the ' if name.startswith('United') else ''}{name}"
                 for name, n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))])


def _built(page: dict) -> tuple:
    """The plants that stand, and what to call them where some are still on paper."""
    plants = [s for s in page["sites"] if s["group"] and s["status"] != "closed"]
    made = [s for s in plants if s["built"]]
    return made, "plant" if len(made) == len(plants) else "built plant"


def _nothing(page: dict) -> tuple:
    """Why a view has nothing to say: nobody has looked, or somebody has and found none."""
    if page["researched"]:
        return f"No plant is on file for {page['name']}.", ""
    found = _upper(_count(len(page["sites"]), "place"))
    return (f"No site research has been done for {page['name']} yet.",
            f"{found} came up while others were researched." if page["sites"] else "")


def answers(page: dict) -> dict:
    """What each view answers: its answer in one sentence, and what a reader should know
    beside it."""
    told = {"plants": plants(page), "fda": standing(page), "supply": supply(page),
            "capacity": capacity(page)}
    if page["sites"] and not page["researched"]:
        n = len(page["sites"])
        partial = (f"{page['name']} has not been researched yet. Its {_count(n, 'place')} on file "
                   f"came up while others were.")
        told.update({view: (told[view][0], partial) for view in ("fda", "supply")})
    return {view: {"lead": lead, "more": more} for view, (lead, more) in told.items()}


def _covered(page: dict) -> str:
    """How much of the revenue the plants on file speak for, where it is not all of it."""
    revenue = page["revenue"]
    if not revenue["total"] or revenue["placed_share"] is None or not revenue["unplaced"]:
        return ""
    largest = revenue["unplaced"][0]
    return (f"Plants are on file for medicines that made {revenue['placed_share']:.0%} of "
            f"{revenue['total']['year']} revenue. The largest with none is {largest['name']}, "
            f"{money(largest['value'], largest['unit'])}.")


def _coming(page: dict, drugs: list) -> str:
    """The plants lined up to make the same medicines, where nothing is missing to say first."""
    more = [s for s in page["sites"] if any(l["mine"] and l["product"] in drugs
                                            and l["stage"] == "planned" for l in s["links"])]
    if len(more) == 1:
        return f"One more plant is lined up: {more[0]['name']}. {more[0]['status_text']}."
    return (f"{_upper(_count(len(more), 'more plant'))} are lined up: "
            f"{_and([s['name'] for s in more])}." if more else "")


def plants(page: dict) -> tuple:
    """What depends on one place?"""
    name, sites = page["name"], {s["id"]: s for s in page["sites"]}
    if not page["researched"] or not page["matters"]:
        return _nothing(page)
    top = sites[page["matters"][0]]
    held = top["revenue"]
    if not held["size"]:
        planned = [s for s in sites.values()
                   if any(l["mine"] and l["stage"] == "planned" for l in s["links"])]
        drugs = sorted({l["product"] for s in planned for l in s["links"]
                        if l["mine"] and l["stage"] == "planned"})
        firms = _and(sorted({s["operator"] for s in planned}))
        return (f"{name} has nothing on sale. {_upper(_count(len(planned), 'plant'))} of {firms} "
                f"{'is' if len(planned) == 1 else 'are'} lined up to make {_and(drugs)}.",
                f"{_upper(_by_country(planned))}.")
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
        return (f"{held['share']:.0%} of {_owned(name)} {held['year']} revenue, "
                f"{money(held['value'], held['unit'])}, comes from "
                f"{_medicines(held['products'])} made in {top['place']}.",
                _covered(page) or _coming(page, held["products"]))
    rests = sole["revenue"]
    drugs = rests["only_products"]
    # A company can say "our only plant" and still have an outside firm make the medicine.
    whose = f"{name} plant" if any(l["sole"] == "own_only" for l in sole["links"]) else "plant"
    return (f"{share:.0%} of {_owned(name)} {rests['year']} revenue, "
            f"{money(rests['only'], rests['unit'])}, comes from {_medicines(drugs)} made at only "
            f"one {whose}: {sole['place']}.", _covered(page) or _coming(page, drugs))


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
    lead = (f"{_upper(_number(len(official))) if official else 'None'} of {whose} had official "
            "action indicated at FDA's latest inspection")
    if len(made) == 1:
        lead = (f"{_owned(page['name'])} one {noun} on file had {'' if official else 'no '}official "
                "action indicated at FDA's latest inspection")
    if official:
        lead += f": {_and([s['place'] for s in official])}"
    rest = [f"{_number(len(of[state]))} had {words}" for state, words in
            (("VAI", "voluntary action"), ("NAI", "no action")) if of.get(state)]
    if blank:
        rest.append(f"{_number(blank)} {'has' if blank == 1 else 'have'} no result listed")
    return f"{lead}.", f"{_upper(_and(rest))}." if rest and len(made) > 1 else ""


def supply(page: dict) -> tuple:
    """Where is each US product made, and what tariff would it meet?"""
    deal, name, rates = page["tariff"], page["name"], page["tariff"]["countries"]
    made, noun = _built(page)
    if not made:
        return _nothing(page)
    if any(s["country"] not in rates for s in made):
        return ("The US tariff on patented medicines did not reach every company until "
                f"{_date(deal['from'])}, which is after this date."), ""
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
        return lead, f"All {_number(len(made))} of its {noun}s on file are {where[0]}."
    parts = [f"{_number(len(groups[rate]))} {'is' if len(groups[rate]) == 1 else 'are'} {words}"
             for rate, words in zip(sorted(groups), where)]
    return lead, f"Of its {_count(len(made), noun)} on file, {_and(parts)}."


def capacity(page: dict) -> tuple:
    """Is growth being built, and when?"""
    ahead = [p for p in page["projects"] if p["ahead"]]
    if not ahead:
        return (_nothing(page) if not page["researched"] else
                (f"No new or changing capacity is on file for {page['name']}.", ""))
    told, dollars, more = set(), 0.0, False
    for project in ahead:
        if project["id"] in told:          # one amount, printed for two sites, counts once
            continue
        if project["amount"] and project["currency"] == "USD":
            dollars += project["amount"]
            told.add(project["shared_with"])
        else:
            more = True
    dated = sorted((p for p in ahead if p["due"]), key=lambda p: last_day(p["due"]))
    if len(ahead) == 1:
        priced = f", {money(dollars)}" if dollars else ""
        when = f"Due: {ahead[0]['due_text']}" if dated else "No date is given"
        return f"One project on file is not open yet: {ahead[0]['name']}{priced}.", f"{when}."
    lead = f"{_upper(_count(len(ahead), 'project'))} on file are not open yet"
    if dollars:
        lead += f", with {'at least ' if more else ''}{money(dollars)} announced"
    if not dated:
        return f"{lead}.", "None has a date."
    return f"{lead}.", f"Next due: {dated[0]['name']}, {dated[0]['due_text'].lower()}."
