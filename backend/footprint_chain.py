"""Each medicine's way from its ingredient to its patient, worked out from the registers.

The places come from the company's own links. How a medicine is kept and taken comes from its
US label (``labels.csv``), who sells it on from the company's report (``channels.csv``), and the
steps of the cell, gene and radioactive medicines from ``therapy_steps.csv``, each written with
its source. Nothing is guessed: a step with nothing on file says so.

A line between two places means that one step follows the other. It is not a route that anything
is known to travel. The hospitals that give a therapy are kept apart from the plants, because
they make nothing: ``centre_lists.csv`` says whose list each comes from and whether it is whole,
and a part of a list is a floor and never a count.
"""

from __future__ import annotations

import math
from collections import Counter

import footprint_words as words

# Each step: its title, the word a mark on the map has room for, and what its places are called.
STEP = {"vector": ("Virus made", "Virus", "plant"),
        "collect": ("Cells collected", "Collect", "centre"),
        "cells": ("Cells made into the dose", "Make", "plant"),
        "isotope": ("Radioactive part made", "Isotope", "plant"),
        "ingredient": ("Active ingredient made", "Ingredient", "plant"),
        "fill": ("Finished dose made", "Dose", "plant"),
        "device": ("Device put together", "Device", "plant"),
        "pack": ("Packed", "Pack", "plant"),
        "check": ("Tested and released", "Check", "site"),
        "ship": ("Shipped", "Ship", "plant"),
        "sold": ("Stored and sold on", "Sell", "plant"),
        "give": ("Given to the patient", "Give", "centre"),
        "take": ("Reaches the patient", "Patient", "centre"),
        "trial": ("Given in its trials", "Trial", "hospital")}
TITLES = {"gene": {"fill": "Filled into vials"},
          "radio": {"fill": "Radioactive dose made", "ingredient": "Starting material made"}}
# The steps a kind of medicine goes through, in order, and those that are shown to be missing
# where nothing is on file. A cell therapy made without a virus has no step for one.
ORDER = {"cell": ("vector", "collect", "cells", "check", "ship", "give"),
         "gene": ("vector", "fill", "check", "ship", "give"),
         "radio": ("isotope", "ingredient", "fill", "check", "ship", "give"),
         "plain": ("ingredient", "fill", "device", "pack", "check", "sold", "take")}
EXPECTED = {"cell": ("cells", "check"), "gene": ("vector", "fill", "check"), "radio": ("fill",)}
# Which of those steps a plant's own step belongs to.
PLAIN = {"api": "ingredient", "biologic": "ingredient", "vector": "ingredient",
         "cells": "ingredient", "fill": "fill", "device": "device", "pack": "pack",
         "test": "check", "release": "check"}
BOXED = {**PLAIN, "device": "fill", "pack": "check"}
GROUP = {"plain": PLAIN, "radio": BOXED,
         "gene": {**BOXED, **dict.fromkeys(("api", "biologic", "vector", "cells"), "vector")},
         "cell": {**BOXED, **dict.fromkeys(("api", "biologic", "vector"), "vector"),
                  **dict.fromkeys(("cells", "fill", "device"), "cells")}}
THERAPIES = {"cell": "Cell therapy", "gene": "Gene therapy", "radio": "Radioactive medicine"}
MADE_FROM = ("", "patient", "donor")
TOLD = ("vector", "collect", "cells", "isotope", "ingredient", "fill", "ship", "give")
KEEP = ("fridge", "room", "frozen", "cool")
# What a place on a list of centres does. Those that only collect cells, take the tumour sample
# or are still being trained can't give the therapy yet.
CENTRE_KINDS = ("gives", "named", "network", "trained", "training", "collects", "surgery")
GIVES = ("gives", "named", "network", "trained")
STATES = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV "
          "NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY").split()
LIVE = "commercial"
ABLE = (LIVE, "authorised", "unstated")     # a medicine whose plants are at one of these is sold
RANK = {LIVE: 0, "unstated": 1, "authorised": 2, "clinical": 3, "planned": 4}
EU_ONLY = "Batches are certified here for the EU. It is not proof they are made here."
NEAR_KM = 100       # plants this close serve the centres from one place
JOINED = 20         # a step at more places than this is drawn without lines
SOURCES = 4         # and shows this many of its places' sources
AHEAD = 5           # a medicine this many times larger opens the view before a therapy does


# ---- Places ---------------------------------------------------------------------------------

def _km(one: dict, other: dict) -> float:
    a, b = math.radians(one["lat"]), math.radians(other["lat"])
    turn = math.radians(other["lon"] - one["lon"])
    half = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(turn / 2) ** 2
    return 12742 * math.asin(math.sqrt(half))


def _many(n: int, one: str, more: str = "") -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def _tally(noun: str, places: list, sites: dict) -> str:
    """How many places a step has on file and where, in as few words as a card has room for."""
    where = Counter(sites[p["site"]]["country_name"] for p in places)
    if len(places) == 1:
        return f"One {noun} on file"
    if len(where) == 1:
        return f"{_many(len(places), noun)} in {words.spoken(next(iter(where)))}"
    return f"{_many(len(places), noun)} in {_many(len(where), 'country', 'countries')}"


def _held(page: dict) -> dict:
    """{product key: every (site, link) that ties it to a place}."""
    out: dict = {}
    for site in page["sites"]:
        for link in site["links"]:
            if link["stage"] != "ended":
                out.setdefault(str(link["asset_id"] or link["product"]), []).append((site, link))
    return out


def _places(ties: list, kind: str) -> dict:
    """{step: the places on file for it}, those in use first, then those a US source names."""
    found: dict = {}
    for site, link in ties:
        at = found.setdefault(GROUP[kind][link["step"]], {}).setdefault(site["id"], {
            "site": site["id"], "links": [], "market": [], "stage": link["stage"], "sole": "",
            "does": []})
        at["links"].append(link["id"])
        at["market"] += [m for m in link["market"] if m not in at["market"]]
        if link["sole"] and link["sole"] != "one_of_many":
            at["sole"] = at["sole"] or link["sole"]
        if link["stage"] == LIVE:
            at["stage"] = LIVE
        if link["step"] not in at["does"]:
            at["does"].append(link["step"])
    sites = {site["id"]: site for site, _ in ties}
    return {step: sorted(at.values(), key=lambda p: (
        RANK[p["stage"]], "US" not in p["market"], sites[p["site"]]["country_name"],
        sites[p["site"]]["city"], p["site"])) for step, at in found.items()}


class Medicine:
    """One medicine with what is on file for it, and the steps written from that."""

    def __init__(self, reading, page: dict, product: dict, ties: list, told: dict | None):
        self.reading, self.page, self.product, self.told = reading, page, product, told
        self.sites = {site["id"]: site for site, _ in ties}
        self.links = {link["id"]: link for _, link in ties}
        self.kind = told["kind"] if told else "plain"
        self.held = _places(ties, self.kind)
        # The regulator's next decision on it, where one is on file.
        self.due = next((d for d in page["due"] if d["kind"] == "decision"
                         and d["key"] == product["key"]), None)
        self.steps: list = []
        self.on_sale = True

    # ---- One step

    def backed(self, places: list) -> tuple:
        """The best rating among a step's places, and their sources, each once."""
        links = sorted((self.links[i] for p in places for i in p["links"]),
                       key=lambda l: l["rating"])
        seen: dict = {}
        for link in links:
            for row in link["evidence"]:
                seen.setdefault(row["source"], row)
        return (links[0]["rating"] if links else ""), list(seen.values())[:SOURCES]

    def add(self, step: str, head: str = "", text: str = "", places=(), own=None,
            named=(), clinics: bool = False, keep: str = "") -> None:
        """A step with its places. ``own`` is the evidence for its words, and rates it: a step
        with none is rated on the best of its places."""
        title, short, noun = STEP[step]
        rating, rows = self.backed(places)
        if own and own["evidence"]:
            told = {row["source"] for row in own["evidence"]}
            rating = own["rating"]
            rows = own["evidence"] + [row for row in rows if row["source"] not in told]
        live = [p for p in places if p["stage"] == LIVE]
        head = head or (_tally(noun, live or places, self.sites) if places else "")
        out = {"id": step, "n": len(self.steps) + 1,
               "title": TITLES.get(self.kind, {}).get(step, title), "short": short,
               "head": head, "text": text, "places": list(places), "named": list(named),
               "none": not (places or head or text), "clinics": clinics, "rating": rating,
               "evidence": rows}
        if keep:
            out["keep"] = keep
        self.steps.append(out)

    # ---- The kinds of medicine

    def therapy(self) -> None:
        """A cell, gene or radioactive medicine: its steps as the register tells them, each
        joined to the places on file for it."""
        listed = self.told["list_id"] if self.told["list_id"] in self.reading.lists else ""
        for step in ORDER[self.kind]:
            row = self.reading.steps.get((self.told["therapy_id"], step))
            places = self.held.get(step, [])
            if step == "check":
                self.checked(places)
            elif row:
                head = row["headline"]
                if not head and step == "give" and listed:
                    able = self.reading.able(listed)
                    head = f"{_many(able, 'US centre')} named"
                elif not head and not places:
                    head = "No place on file"
                self.add(step, head, row["text"], places,
                         self.reading.proof(self.reading.backing(f"step:{row['step_id']}")),
                         words.parts(row["named"]), bool(listed) and step in ("collect", "give"))
            elif places or step in EXPECTED[self.kind]:
                self.add(step, places=places)

    def checked(self, places: list) -> None:
        """Testing. A dose made for one patient is a batch of its own, and US rules hold every
        batch until it has passed."""
        rule = self.reading.rule("us-lot-release") if self.told["made_from"] == "patient" else None
        if rule:
            own = None if places else {k: rule[k] for k in ("rating", "evidence")}
            self.add("check", "" if places else "Every dose is tested", rule["text"], places, own)
            if places:
                self.steps[-1]["evidence"] += rule["evidence"]
        elif places or "check" in EXPECTED[self.kind]:
            self.add("check", "", self.certified(places), places)

    @staticmethod
    def certified(places: list) -> str:
        """An EU record says where a batch is signed off, which is not where it is made."""
        return EU_ONLY if places and all(set(p["market"]) == {"EU"} for p in places) else ""

    def plain(self, label: dict | None) -> None:
        """Any other medicine: the plants on file, then its own label and the company's report."""
        for step in ("ingredient", "fill", "device", "pack", "check"):
            places = self.held.get(step, [])
            origin = [c for c in self.page["countries"] if c["kind"] == "origin"
                      and c["product"] == self.product["name"]] if step == "ingredient" else []
            if origin and not places:
                self.add(step, f"Made in {words.listed([words.spoken(c['name']) for c in origin])}",
                         "The US label gives the country and not the plant.",
                         own={"rating": origin[0]["rating"],
                              "evidence": [e for c in origin for e in c["evidence"]][:SOURCES]})
            elif places or step != "device":
                self.add(step, "", self.certified(places) if step == "check" else "", places)
        able = any(p["stage"] in ABLE for places in self.held.values() for p in places)
        self.on_sale = bool(self.product["revenue"] or label or able)
        if self.on_sale:
            self.sold(label)

    def sold(self, label: dict | None) -> None:
        """How it is kept and who sells it on, then how a patient takes it. A label and an
        annual report are one company's word, so the two never make a second source."""
        reading, ticker = self.reading, self.page["ticker"]
        report = reading.channels.get((ticker, self.product["name"]))
        own = self.product["owner"] in (None, "", ticker) and not self.product["buying"]
        if report is None and own:
            report = reading.channels.get((ticker, ""))
        told = reading.backing(f"channel:{report['channel_id']}") if report else []
        whose = (told[0]["origin"] or reading.sources[told[0]["source_id"]]["origin"]
                 if told else self.page["name"])
        rows = [reading.label_row(label, whose, "Storage on the US label")] \
            if label and label["kept"] else []
        head = label["kept"] if label else ""
        self.add("sold", head or ("Storage not on file" if report else ""),
                 report["text"] if report else "", own=reading.proof(rows + told),
                 named=words.parts(report["named"]) if report else (),
                 keep=label["keep"] if label else "")
        if label and label["taken"]:
            row = reading.label_row(label, whose, "Route and form on the US label")
            self.add("take", label["taken"], own=reading.proof([row]))

    def planned(self) -> None:
        """A medicine still in trials: where it is made or will be, and its trials' hospitals."""
        self.on_sale = False
        for step in ORDER[self.kind]:
            if step in self.held:
                self.add(step, places=self.held[step])
        trials = self.page["trials"]
        found = next((m for m in trials["medicines"] if m["key"] == self.product["key"]), None)
        if found and found["sites"]:
            self.add("trial", f"{_many(found['sites'], 'hospital site')} in "
                              f"{_many(found['n'], 'trial')}",
                     "The places its trials list on ClinicalTrials.gov. The clinical trials view "
                     "shows them.",
                     own={"rating": trials["rating"], "evidence": trials["evidence"]})

    # ---- What the steps come to

    def step(self, step: str) -> dict | None:
        return next((s for s in self.steps if s["id"] == step), None)

    def lines(self) -> list:
        """Each place joined to the nearest place of the step before it on the same record."""
        rows = [(s["id"], [p for p in s["places"] if p["stage"] == LIVE] or s["places"])
                for s in self.steps]
        rows = [(step, places) for step, places in rows if places and len(places) <= JOINED]
        out: list = []

        def join(one: dict, other: dict, step: str) -> None:
            ends = [one["site"], other["site"]]
            if ends[0] != ends[1] and not any(line[:2] == ends for line in out):
                out.append([*ends, step])

        def nearest(to: dict, among: list) -> dict | None:
            """The closest of some places that a source for the same market names."""
            near = [p for p in among if _meets(p["market"], to["market"])]
            return min(near, key=lambda p: _km(self.sites[p["site"]], self.sites[to["site"]])) \
                if near else None
        for (_, before), (step, after) in zip(rows, rows[1:]):
            for place in after:
                came = nearest(place, before)
                if came:
                    join(came, place, step)
            for place in before:
                if any(line[0] == place["site"] and line[2] == step for line in out):
                    continue
                goes = nearest(place, after)
                if goes and not any(p["site"] == place["site"] for p in after
                                    if _meets(p["market"], place["market"])):
                    join(place, goes, step)
        return out

    def hub(self) -> str | None:
        """The plant the US centres are served from: only where every plant that makes the dose
        for the US stands in one place."""
        made = self.step("cells") or self.step("fill")
        live = [p for p in made["places"] if p["stage"] == LIVE] if made else []
        home = [p for p in live if not p["market"] or {"US", "World"} & set(p["market"])]
        if not home or (len(home) < len(live) and not any("US" in p["market"] for p in home)):
            return None
        at = [self.sites[p["site"]] for p in home]
        if any(_km(a, b) > NEAR_KM for a in at for b in at):
            return None
        middle = {k: sum(s[k] for s in at) / len(at) for k in ("lat", "lon")}
        return min(at, key=lambda s: (_km(middle, s), s["id"]))["id"]

    def say(self, able: int) -> str:
        """The chain in a sentence: how many places are on file for it, and who can give it. Never
        that it goes through them all, since several can do the same step."""
        name = self.product["name"]
        held = sorted({p["site"] for s in self.steps for p in s["places"]
                       if (p["stage"] == LIVE) == self.on_sale})
        where = self.where(held)
        if not self.on_sale:
            first = (f"{'One place is' if len(held) == 1 else f'{len(held)} places are'} on file "
                     f"for making it, {where}" if held else "No plant is on file for it")
            trial = self.step("trial")
            if self.due:
                return (f"{self.page['name']} does not sell {name} yet. FDA decides by "
                        f"{_day(self.due['date'])}. {first}.")
            said = f"{self.page['name']} does not sell {name} yet. {first}."
            return f"{said} Its trials run at {trial['head']}." if trial else said
        ahead = [p for s in self.steps for p in s["places"]]
        if not held and ahead:
            sites = sorted({p["site"] for p in ahead})
            some, where = "One is" if len(sites) == 1 else f"{len(sites)} are", self.where(sites)
            return (f"No plant is on file as making {name} yet. {some} lined up, {where}."
                    if any(p["stage"] == "planned" for p in ahead) else
                    f"No plant is on file as making {name}. {some} named that may, {where}.")
        if held and all(p["market"] == ["China"] for p in ahead if p["stage"] == LIVE):
            when = f"FDA decides by {_day(self.due['date'])}, and no" if self.due else "No"
            return f"{name} is made {where} for China. {when} plant for the US is on file."
        known = (f"{'One place is' if len(held) == 1 else f'{len(held)} places are'} on file "
                 f"for {name}, {where}")
        if able:
            centres = f"{able} named US centre{'s' if able > 1 else ''}"
            if not held:
                return f"No plant is on file for {name}. {centres} can give it."
            return f"{known}, and {centres} that can give it."
        return f"{known}." if held else f"No plant is on file for {name} yet."

    def where(self, held: list) -> str:
        """The town of a single place, the country several share, or how many countries."""
        if len(held) == 1:
            return f"in {self.sites[held[0]]['city']}"
        lands = sorted({self.sites[i]["country_name"] for i in held})
        return (f"in {words.spoken(lands[0])}" if len(lands) == 1 else
                f"in {len(lands)} countries")

    # ---- Where it is thin

    def weak(self) -> list:
        """What could stop it reaching patients, worst first, in the words the record allows."""
        self.found: list = []
        making = [s for s in self.steps if s["id"] in ("vector", "cells", "ingredient", "fill")]
        for step in making:
            what = self.what(step["id"])
            live = [p for p in step["places"] if p["stage"] == LIVE]
            for place in live if self.on_sale else step["places"]:
                self.trouble(step, what, place)
            if any(self.links[i]["part"] for p in live for i in p["links"]):
                self.several(step)
            elif len(live) == 1 and live[0]["sole"] in ("", "one_of_two"):
                self.alone(step, what, live[0])
            if not live and step["places"] and self.on_sale:
                self.unsure(step, what)
            if not step["places"]:
                self.unnamed(step, what)
        dose = next((s for s in reversed(making) if s["id"] in ("fill", "cells")), None)
        if dose:
            self.abroad(dose)
        if self.told and self.told["made_from"] == "patient":
            self.note("flag", "cells", 4, "Each dose is made for one patient, so there is no "
                                          "stock to fall back on.")
        if self.kind == "radio":
            self.note("flag", "ship", 4,
                      "The dose fades within hours, so it is made near each scanner."
                      if self.product.get("alike") else
                      "The dose fades within days, so there is no stock to fall back on.")
        said: dict = {}
        for rank, row in sorted(self.found, key=lambda f: f[0]):
            said.setdefault(row["text"], row)
        return list(said.values())

    def note(self, tone: str, step: str, rank: int, text: str) -> None:
        self.found.append((rank, {"tone": tone, "step": step, "text": text}))

    def what(self, step: str) -> str:
        """What a step makes, inside a sentence."""
        return {"vector": "the virus", "cells": "the cells",
                "ingredient": "the starting material" if self.kind == "radio"
                else "the active ingredient",
                "fill": {"radio": "the dose", "gene": "the finished vials"}.get(
                    self.kind, "the finished dose")}[step]

    def coming(self, step: dict, but: str = "") -> str:
        """The other plants lined up for a step, in a sentence, or nothing."""
        towns = list(dict.fromkeys(self.sites[p["site"]]["city"] for p in step["places"]
                                   if p["stage"] in ("planned", "authorised")
                                   and p["site"] != but))
        return (f" {'Another is' if len(towns) == 1 else 'Others are'} lined up, at "
                f"{words.listed(towns)}." if towns else "")

    def trouble(self, at: dict, what: str, place: dict) -> None:
        """An only plant, an FDA finding, a warning letter or a rejection at a plant in use, or
        at one lined up for a medicine not on sale."""
        step, site = at["id"], self.sites[place["site"]]
        town, since = site["city"], self.reading.since(18)
        if place["sole"] == "only" and not self.on_sale:
            self.note("down", step, 0, f"{town} is the only plant for {what} so far, by the "
                                       f"company's own account.{self.coming(at, place['site'])}")
        elif place["sole"] == "only":
            self.note("down", step, 0, f"{town} is the only plant that makes {what}, by the "
                                       "company's own account.")
        elif place["sole"] == "own_only":
            self.note("down", step, 0, f"{town} is the company's only plant of its own for "
                                       f"{what}.")
        found = self.failed(site, since)
        if found:
            # What FDA has said it needs from this plant before it decides.
            asks = next((f" {e['detail']}" for e in site["events"] if e["kind"] == "decision"
                         and e["ahead"] and e["product"] == self.product["name"]
                         and e["detail"]), "")
            self.note("down", step, 0 if asks else 1, found + asks)
        for event in site["events"]:
            if (event["kind"] == "rejection" and event["product"] == self.product["name"]
                    and event["date"] >= since):
                self.note("down", step, 1, f"{event['title']} in {_month(event['date'])}, and the "
                                           f"plant in {town} was named.")

    @staticmethod
    def failed(site: dict, since: str) -> str:
        """FDA's most serious result at a plant's last inspection, or a warning letter since a
        day, in a sentence. Nothing for any other plant."""
        town, fda = site["city"], site["fda"] or {}
        letter = max((e["date"] for e in site["events"]
                      if e["kind"] == "warning_letter" and e["date"] >= since), default="")
        sent = f"FDA sent {town} a warning letter in {_month(letter)}"
        if fda.get("state") != "OAI":
            return f"{sent}." if letter else ""
        seen = _month(fda["ended"])
        if letter and fda["ended"] > letter:
            return f"{sent}, and its last visit, in {seen}, still found serious problems."
        if letter:
            return (f"FDA found serious problems at {town} and sent a warning letter in "
                    f"{_month(letter)}.")
        return f"FDA's last visit to {town}, in {seen}, found serious problems."

    def alone(self, step: dict, what: str, place: dict) -> None:
        """One plant in use on file, which is not the same as the only one: another may be lined
        up, or named with no word on whether it makes this."""
        town, ahead = self.sites[place["site"]]["city"], self.coming(step)
        named = {p["site"] for p in step["places"] if p["stage"] == "unstated"}
        one = f"One plant on file for {what}: {town}."
        if place["sole"]:
            text = f"{one} The company says it has two."
        elif ahead:
            text = f"One working plant on file for {what}: {town}.{ahead}"
        elif named:
            text = (f"One plant on file is known to make {what}: {town}. "
                    f"{'Another is' if len(named) == 1 else 'Others are'} named but not confirmed.")
        else:
            text = f"{one} No second is on file."
        self.note("flag", step["id"], 2, text)

    def several(self, step: dict) -> None:
        """A medicine of several active ingredients: each with a single plant in use on file, the
        plants whose source does not say which they make, and how many have no plant at all."""
        rows = [row for row in self.product["sites"] if row.get("jobs")]
        live = [row for row in rows if row["counted"]]
        of = next(row["part"]["of"] for row in rows if row.get("part"))
        made = {job: job.split(":")[1] for row in live for job in row["jobs"] if ":" in job}
        left = of - len([name for name in made.values() if name])
        rest = "ingredient" if left == 1 else f"{words.SMALL[left]} ingredients"
        unsaid = [self.sites[row["site"]]["city"] for row in live
                  if row.get("part") and not row["part"]["names"]]
        towns = words.listed(list(dict.fromkeys(unsaid)))
        for job, name in sorted(made.items()):
            what = name or f"its other {rest}"
            who = {row["site"] for row in rows if job in row["jobs"]}
            places = [p for p in step["places"] if p["site"] in who]
            using = [p for p in places if p["stage"] == LIVE]
            if len(using) == 1 and unsaid:
                self.note("flag", step["id"], 2, f"One plant on file is known to make {what}: "
                          f"{self.sites[using[0]['site']]['city']}. {towns} may too.")
            elif len(using) == 1:
                self.alone({**step, "places": places}, what, using[0])
        if unsaid and made:
            makes = "plant" if len(unsaid) == 1 else "plants"
            self.note("flag", step["id"], 2, f"{words.SMALL[len(unsaid)].capitalize()} more "
                      f"{makes}, in {towns}, {'makes' if len(unsaid) == 1 else 'make'} an "
                      "ingredient, and no source read says which.")
        elif unsaid:
            self.note("flag", step["id"], 2, f"No source read says which of its {words.SMALL[of]} "
                      f"ingredients are made at {towns}.")
        elif left and "" not in made.values():
            self.note("muted", step["id"], 5,
                      f"No source read names a plant for its other {rest}.")

    def unsure(self, step: dict, what: str) -> None:
        """Plants that are lined up, or named with no word that they make it."""
        towns = words.listed(list(dict.fromkeys(self.sites[p["site"]]["city"]
                                                for p in step["places"])))
        planned = any(p["stage"] == "planned" for p in step["places"])
        self.note("flag", step["id"], 2,
                  f"No plant on file makes {what} yet. Lined up: {towns}." if planned else
                  f"No source read says which plant makes {what}. Named, and may: {towns}.")

    def unnamed(self, step: dict, what: str) -> None:
        if step["head"].startswith("Made in "):
            self.note("muted", step["id"], 5, f"The label says where {what} is made "
                                              f"({step['head'][8:]}) and not at which plant.")
        elif step["named"]:
            verb = "is" if len(step["named"]) == 1 else "are"
            self.note("muted", step["id"], 5, f"{words.listed(step['named'])} {verb} named for "
                                              f"{what}, but no plant is.")
        elif not (self.told and step["id"] == "ingredient"):
            self.note("muted", step["id"], 5, f"No source read names the plant that makes {what}.")

    def abroad(self, dose: dict) -> None:
        """Every plant a US source names for the dose stands outside the US."""
        home = [self.sites[p["site"]] for p in dose["places"]
                if p["stage"] == LIVE and "US" in p["market"]]
        if home and all(s["country"] != "US" for s in home):
            lands = sorted({s["country_name"] for s in home})
            self.note("flag", dose["id"], 3, "Every plant on the US record for "
                      f"{self.what(dose['id'])} is abroad: "
                      f"{words.listed([words.spoken(name) for name in lands])}.")

    # ---- For the page

    def out(self) -> dict:
        told, sales = self.told, self.product["revenue"] or {}
        listed = told["list_id"] if told and told["list_id"] in self.reading.lists else None
        able = self.reading.able(listed) if listed else 0
        noted = told["centres_note"] if told and not listed else ""
        biologic = any(l["step"] == "biologic" for l in self.links.values())
        rule = self.reading.rule(told["rule_id"]) if told and told["rule_id"] else None
        return {"key": self.product["key"], "name": self.product["name"],
                "kind": self.kind if told or self.kind != "plain" else
                "biologic" if biologic else "plain",
                "what": told["what"] if told else "", "value": sales.get("value"),
                "unit": sales.get("unit"), "year": sales.get("year"),
                "share": self.product["share"], "sold": self.on_sale, "steps": self.steps,
                "list": listed, "programmes": bool(noted), "centres_note": noted,
                "rule": rule, "weak": self.weak(), "lines": self.lines(),
                "hub": self.hub() if listed or noted else None, "say": self.say(able)}


def _meets(one: list, other: list) -> bool:
    """Whether two places can stand on one record: the same market, or one of them on all."""
    return not one or not other or "World" in one + other or bool(set(one) & set(other))


def _month(iso: str) -> str:
    return f"{words.last_day(iso):%b %Y}" if len(iso) > 4 else iso


def _day(iso: str) -> str:
    return f"{words.last_day(iso).day} {_month(iso)}" if len(iso) == 10 else _month(iso)


# ---- The centres ------------------------------------------------------------------------------

def centre_list(reading, key: str) -> dict:
    """One list of US centres: whose it is, what it says of itself, how many can give the
    therapy in each state, and each centre with what else it is named for."""
    row, places = reading.lists[key], []
    for at in reading.centre_rows[key]:
        centre = reading.centres[at["centre_id"]]
        also = sorted({reading.lists[k]["name"] for k in reading.centre_on[at["centre_id"]]
                       if k != key})
        places.append([at["listed_as"] or centre["name"], centre["city"], centre["state"],
                       float(centre["lat"]), float(centre["lon"]), at["kind"], also,
                       reading.stays.get(at["centre_id"]),
                       at["centre_id"] in reading.accredited, centre["address"],
                       centre["precision"] == "city"])
    gives = Counter(p[2] for p in places if p[5] in GIVES)
    named, whole = reading.backing(f"list:{key}"), row["whole"] == "yes"
    proof = reading.proof(named + reading.backing(f"list:{key}", "stated"))
    # The rating is of the names. On a list put together from several sources each name rests on
    # one of them, so the list is worth what its weakest source is.
    proof["rating"] = max(reading.proof(rows)["rating"]
                          for rows in ([named] if whole else [[r] for r in named]))
    dated = [reading.sources[r["source_id"]] for r in named]
    return {"name": row["name"], "by": row["by"], "products": words.parts(row["products"]),
            "whole": whole, "stated": row["stated"],
            "dated": max((s["dated"] for s in dated if s["standing"] == "dated"), default=""),
            "count": dict(Counter(p[5] for p in places)), "n": sum(gives.values()),
            "by_state": gives.most_common(), "without": [s for s in STATES if not gives.get(s)],
            "places": places, **proof}


def _read_whole(reading, sources: set) -> dict:
    """The rating and the source of a register read whole, whose lines have no evidence of their
    own: the accredited programmes, and the Medicare stays."""
    return reading.proof([{"source_id": s, "basis": "reported", "origin": "", "dated": "",
                           "quote": "", "checked": "data", "note": ""} for s in sorted(sources)])


def _programmes(reading) -> list:
    """The accredited programmes, for a therapy whose own list of centres nobody could read."""
    reading.used |= {row["source_id"] for row in reading.programmes}
    out = []
    for row in reading.programmes:
        at = reading.centres.get(row["centre_id"]) or row
        out.append([row["organisation"], row["city"], row["state"], float(at["lat"]),
                    float(at["lon"])])
    return out


def _days(reading, names: set) -> list:
    """Days from taking a patient's cells to a dose that is ready, and to the day it is given,
    for every therapy whose label or company says."""
    out = []
    for row in reading.therapies.values():
        proof = reading.backing(f"therapy:{row['therapy_id']}", "ready") \
            + reading.backing(f"therapy:{row['therapy_id']}", "given")
        if (row["ready"] or row["given"]) and proof:
            out.append({"name": row["product"], "ready": _range(row["ready"]),
                        "given": _range(row["given"]), "mine": row["product"] in names,
                        **reading.proof(proof)})
    return sorted(out, key=lambda r: ((r["given"] or r["ready"])[0], r["name"]))


def _range(text: str) -> list | None:
    """"17-18" or "20" as its two ends."""
    ends = [float(n) for n in text.split("-")] if text else []
    return [int(n) if n == int(n) else n for n in (ends[0], ends[-1])] if ends else None


def _traced(page: dict) -> dict | None:
    """How much of the company's sales has a plant on file at each part of the way."""
    does = {"ingredient": {"api", "biologic", "vector", "cells"}, "dose": {"fill", "cells"}}
    have = [(p["share"], {s["step"] for s in p["sites"] if s["stage"] == LIVE})
            for p in page["products"] if p["inside"] and p["share"]]
    if not have:
        return None
    share = (lambda test: round(sum(s for s, steps in have if test(steps)), 4))
    return {**{part: share(lambda steps, of=of: bool(steps & of)) for part, of in does.items()},
            "both": share(lambda steps: all(steps & of for of in does.values()))}


# ---- The company --------------------------------------------------------------------------------

def _products(reading, page: dict) -> list:
    """The company's medicines in the order the page has them, with those it sells that no source
    ties to a plant, and any therapy of its own that is on file with neither plant nor sales."""
    out = list(page["products"])
    blank = {"owner": page["ticker"], "owner_name": page["name"], "sites": [], "alike": 0}
    known = {p["asset_id"] for p in out}
    for row in page["revenue"]["unplaced"]:
        if row["asset_id"] not in known and (page["ticker"], row["asset_id"]) in reading.labels:
            sales = {k: row[k] for k in ("value", "unit", "year")}
            out.append({**blank, "key": str(row["asset_id"]), "asset_id": row["asset_id"],
                        "name": row["name"], "revenue": {**sales, "basis": "reported", "by": "",
                                                         "partner": ""},
                        "share": row["share"], "inside": True})
    named = {p["name"] for p in out}
    for told in reading.therapies.values():
        if told["ticker"] == page["ticker"] and told["product"] not in named:
            out.append({**blank, "key": told["asset_id"] or told["product"],
                        "asset_id": int(told["asset_id"]) if told["asset_id"] else None,
                        "name": told["product"], "revenue": None, "share": None,
                        "inside": False, "told": True})
    out.sort(key=lambda p: (-(p["revenue"] or {}).get("value", 0), "told" not in p, p["name"]))
    return out


def _told(reading, ticker: str, product: dict) -> dict | None:
    """The therapy a product is, by its asset, or by its name where the book holds none."""
    for row in reading.therapies.values():
        if row["asset_id"] == str(product["asset_id"]) or (
                not row["asset_id"] and row["ticker"] == ticker
                and row["product"] == product["name"]):
            return row
    return None


def _medicine(reading, page: dict, product: dict, ties: list) -> Medicine | None:
    """One medicine's chain, or None where nothing on file says how it is made or kept."""
    told = _told(reading, page["ticker"], product)
    label = reading.labels.get((page["ticker"], product["asset_id"] or product["name"]))
    stages = {s["stage"] for s in product["sites"]}
    made = Medicine(reading, page, product, ties, told)
    if told:
        made.therapy()
        return made
    if stages == {"ended"} or not (stages or product["revenue"] or label):
        return None
    if "ended" in stages and not stages & set(ABLE) and product["revenue"]:
        return None
    if product["revenue"] or label or stages & set(ABLE):
        made.plain(label)
        return made
    does = {s["step"] for s in product["sites"]}
    made.kind = "cell" if "cells" in does else "gene" if "vector" in does else "plain"
    made.held = _places(ties, made.kind)
    made.planned()
    return made if made.steps else None


def _opens(medicines: list) -> dict:
    """The medicine the view opens on: the largest therapy whose centres are listed, unless
    something else the company sells is far larger, and else its largest medicine."""
    listed = [m for m in medicines if m["list"]]
    sold = [m for m in medicines if m["sold"]] or medicines
    if listed:
        lead = max(listed, key=lambda m: m["value"] or 0)
        if not any((m["value"] or 0) > AHEAD * (lead["value"] or 1) for m in sold):
            return lead
    return sold[0]


def build(reading, page: dict) -> dict | None:
    """The supply chain view for one company, or None where no medicine of its has a chain."""
    held, buying = _held(page), reading.buying(page["ticker"])
    made = [_medicine(reading, page, {**product, "buying": product["asset_id"] in buying},
                      held.get(product["key"], []))
            for product in _products(reading, page)]
    medicines = [m.out() for m in made if m]
    if not medicines:
        return None
    lists = {m["list"]: centre_list(reading, m["list"]) for m in medicines if m["list"]}
    out = {"default": _opens(medicines)["key"], "medicines": medicines, "lists": lists,
           "traced": _traced(page)}
    therapies = [m for m in medicines if m["kind"] in THERAPIES and m["sold"]]
    if therapies:
        out["compare"] = sorted(({
            "key": key, "name": row["name"], "by": row["by"], "n": reading.able(key),
            "whole": row["whole"] == "yes", "mine": key in lists}
            for key, row in reading.lists.items()), key=lambda r: (-r["n"], r["name"]))
        out["register"] = {
            "programmes": len(reading.programmes), "places": len(reading.centres),
            "stays": reading.stays_in, "counted": _read_whole(reading, reading.stays_from),
            "accredited": _read_whole(reading, {r["source_id"] for r in reading.programmes})}
    if any(m["kind"] == "cell" for m in therapies):
        out["days"] = _days(reading, {m["name"] for m in medicines})
    if any(m["programmes"] for m in medicines):
        out["programmes"] = _programmes(reading)
    return out
