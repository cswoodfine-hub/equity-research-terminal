"""The Footprint tab's supply chain view: each medicine's steps in order, the lines between the
places on file for them, the centres that can give a therapy, and the words the record allows.
"""

import re
from types import SimpleNamespace

import pytest

import footprint
import footprint_chain as chain
import footprint_words as words
from test_footprint import conn, page, path  # noqa: F401  the small book and its pages

PILOT = ("BMRN", "KRYS", "LEGN", "JNJ", "VKTX", "REGN", "INCY", "NVO", "SNY")


def _medicine(got, name):
    return next(m for m in got["chain"]["medicines"] if m["name"] == name)


def _step(medicine, step):
    return next(s for s in medicine["steps"] if s["id"] == step)


def _said(medicine):
    """Every sentence the page prints for one medicine."""
    return [medicine["say"], *(w["text"] for w in medicine["weak"]),
            *(s["text"] for s in medicine["steps"] if s["text"])]


# --- one medicine's steps --------------------------------------------------------------------

def test_a_cell_therapy_starts_and_ends_with_the_patient(page):
    made = _medicine(page("LEGN"), "Carvykti")
    assert made["kind"] == "cell" and made["sold"] and made["list"] == "carvykti"
    assert [s["id"] for s in made["steps"]] == list(chain.ORDER["cell"])
    assert [s["n"] for s in made["steps"]] == [1, 2, 3, 4, 5, 6]
    # The same hospitals take the cells and give the dose back, and make nothing.
    assert [s["id"] for s in made["steps"] if s["clinics"]] == ["collect", "give"]
    assert not _step(made, "collect")["places"] and not _step(made, "give")["places"]
    assert "stock" in " ".join(w["text"] for w in made["weak"])
    # The rule that every dose is tested stands on the regulation, beside the plants' own records.
    rule = footprint.load()["evidence"]
    cited = {r["source_id"] for r in rule if r["subject"] == "rule:us-lot-release"}
    assert cited and cited <= {e["source"] for e in _step(made, "check")["evidence"]}


def test_the_company_that_books_a_therapy_sees_the_same_chain_as_its_partner(page):
    one, other = (_medicine(page(t), "Carvykti") for t in ("LEGN", "JNJ"))
    assert [(s["id"], s["head"]) for s in one["steps"]] == [(s["id"], s["head"])
                                                           for s in other["steps"]]
    assert one["lines"] == other["lines"] and one["hub"] == other["hub"] == "raritan-janssen"


def test_a_step_with_nothing_on_file_says_so(page):
    made = _medicine(page("JNJ"), "Caplyta")
    assert [s["id"] for s in made["steps"]] == ["ingredient", "fill", "pack", "check", "sold",
                                                "take"]
    assert [s["id"] for s in made["steps"] if s["none"]] == ["fill", "pack", "check"]
    missing = _step(made, "fill")
    assert (missing["head"], missing["text"], missing["rating"], missing["evidence"]) == (
        "", "", "", [])
    assert {"tone": "muted", "step": "fill",
            "text": "No source read names the plant that makes the finished dose."} in made["weak"]
    # A device is a step only where a medicine is known to have one.
    assert "device" not in [s["id"] for s in made["steps"]]


def test_the_only_plant_is_the_companys_word_and_one_on_file_is_not(page):
    got = page("BMRN")
    vimizim, voxzogo = _medicine(got, "Vimizim"), _medicine(got, "Voxzogo")
    assert voxzogo["weak"][0] == {
        "tone": "down", "step": "ingredient",
        "text": "Novato is the only plant that makes the active ingredient, by the company's own "
                "account."}
    assert {"tone": "flag", "step": "fill",
            "text": "One plant on file for the finished dose: Ravensburg. No second is on "
                    "file."} in vimizim["weak"]
    assert not any("only plant that makes" in text for text in _said(vimizim))


def test_a_plant_named_with_no_word_that_it_makes_it_is_not_passed_over(page):
    """The page lists such a plant as "use not confirmed", so it can't say none is named."""
    vyjuvek = _medicine(page("KRYS"), "Vyjuvek")
    assert {"tone": "flag", "step": "fill",
            "text": "One plant on file is known to make the finished vials: Pittsburgh. Another is "
                    "named but not confirmed."} in vyjuvek["weak"]
    said = []
    two = {"id": "ingredient", "places": [{"site": k, "stage": "unstated"} for k in "bc"]}
    small = SimpleNamespace(sites={"a": {"city": "Torrance"}}, coming=lambda step: "",
                            note=lambda *row: said.append(row[-1]))
    for sole in ("", "one_of_two"):
        chain.Medicine.alone(small, two, "the active ingredient", {"site": "a", "sole": sole})
    assert said == ["One plant on file is known to make the active ingredient: Torrance. Others "
                    "are named but not confirmed.",
                    "One plant on file for the active ingredient: Torrance. The company says it "
                    "has two."]


def test_a_second_plant_for_one_ingredient_is_no_second_for_another():
    """Akeega holds two. Geel makes one of them and two plants the other, so two more that make an
    ingredient and don't say which can't be passed over, and can't be counted either."""
    def said(**makes):
        """The notes for a medicine of two: what each plant makes, "" where it isn't said."""
        rows = [{"site": k, "step": "api", "counted": True,
                 "part": {"names": v.split(";") if v else [], "of": 2} if v != "both" else None}
                for k, v in makes.items()]
        words.jobs(rows)
        out = []
        made = SimpleNamespace(sites={k: {"city": k.capitalize()} for k in makes},
                               product={"sites": rows}, coming=lambda step: "",
                               note=lambda *row: out.append(row[-1]))
        made.alone = lambda *row: chain.Medicine.alone(made, *row)
        chain.Medicine.several(made, {"id": "ingredient", "places": [
            {"site": k, "stage": "commercial", "sole": ""} for k in makes]})
        return out

    assert said(geel="abiraterone", shanghai="niraparib", changzhou="niraparib") == [
        "One plant on file for abiraterone: Geel. No second is on file."]
    assert said(geel="abiraterone", shanghai="niraparib", linhai="", xianju="") == [
        "One plant on file is known to make abiraterone: Geel. Linhai and Xianju may too.",
        "One plant on file is known to make niraparib: Shanghai. Linhai and Xianju may too.",
        "Two more plants, in Linhai and Xianju, make an ingredient, and no source read says which."]
    assert said(limerick="", rensselaer="") == [
        "No source read says which of its two ingredients are made at Limerick and Rensselaer."]
    assert said(brandon="estrogens", newbridge="estrogens") == [
        "No source read names a plant for its other ingredient."]
    # A plant that makes both is a second for either, and the one plant for what no other makes.
    assert said(geel="abiraterone", shanghai="both") == [
        "One plant on file for its other ingredient: Shanghai. No second is on file."]
    assert said(geel="abiraterone", shanghai="both", changzhou="niraparib") == []


def test_what_fda_found_at_a_plant_is_told_where_the_medicine_is_made(page):
    weak = _medicine(page("REGN"), "Dupixent")["weak"]
    assert weak[0]["tone"] == "down" and weak[0]["step"] == "fill"
    assert re.fullmatch(r"FDA found serious problems at Waterford and sent a warning letter in "
                        r"\w{3} 2026\.", weak[0]["text"])


def test_a_medicine_nobody_sells_yet_is_not_said_to_reach_patients(page):
    got = page("VKTX")
    made = _medicine(got, "VK2735")
    assert not made["sold"] and "sold" not in [s["id"] for s in made["steps"]]
    assert made["say"].startswith("Viking does not sell VK2735 yet. 5 places are on file for "
                                  "making it, in 5 countries.")
    assert got["answers"]["chain"]["lead"] == made["say"]


def test_a_medicine_that_waits_on_a_plant_fda_failed_says_what_fda_asks(page):
    """Ralinepag's only ingredient plant failed its inspection in June 2026, and FDA has said it
    must be put right first. No medicine on sale is made there, so only this chain can say it."""
    got = page("UTHR")
    made = _medicine(got, "Ralinepag")
    assert made["say"].startswith("United Therapeutics does not sell Ralinepag yet. FDA decides by "
                                  "24 Jun 2027. 5 places are on file for making it")
    first, second, third = made["weak"]
    assert {w["tone"] for w in made["weak"]} == {"down"}
    assert [w["step"] for w in made["weak"]] == ["ingredient", "ingredient", "fill"]
    assert first["text"] == ("Tainan is the only plant for the active ingredient so far, by the "
                             "company's own account. Another is lined up, at Silver Spring.")
    assert second["text"].startswith("FDA's last visit to Tainan, in Jun 2026, found serious "
                                     "problems. FDA says")
    assert third["text"].startswith("Plankstadt is the only plant for the finished dose so far")
    # The words about FDA stand on the filing that says so.
    due = next(d for d in got["due"] if d["kind"] == "decision")
    assert due["key"] == made["key"] == "3272" and "tainan-scinopharm" in due["sites"]
    assert any("required before the FDA can approve" in e["quote"] for e in due["evidence"])
    # A plant in no trouble, for a medicine still in trials, is not a fault to report.
    assert _medicine(page("VKTX"), "VK2735")["weak"] == []


def test_a_decision_finds_the_plants_of_a_medicine_the_book_does_not_hold(page):
    due = next(d for d in page("ATRA")["due"] if d["kind"] == "decision")
    assert (due["product"], due["key"]) == ("Ebvallo", "Ebvallo")
    assert {"memphis-rose", "thousand-oaks-fujifilm"} < set(due["sites"])


def test_storage_and_route_come_from_the_label_and_are_one_companys_word(page):
    made = _medicine(page("BMRN"), "Voxzogo")
    kept, taken = _step(made, "sold"), _step(made, "take")
    assert (kept["head"], kept["keep"], taken["head"]) == (
        "Fridge, 2 to 8 °C", "fridge", "Injected under the skin")
    # The label and the annual report say different things of one medicine, and both are BioMarin's.
    assert len({e["source"] for e in kept["evidence"]}) > 1
    assert {e["origin"] for e in kept["evidence"]} == {"BioMarin"} and kept["rating"] != "A"


def test_a_medicine_still_being_bought_is_not_sold_through_its_buyer(page, monkeypatch):
    """Arikayce was once said to go to Sanofi's three largest customers. Insmed sells it."""
    def told():
        got = page("SNY")
        return {m["name"]: next((s["text"] for s in m["steps"] if s["id"] == "sold"), None)
                for m in got["chain"]["medicines"]}
    said = told()
    assert said["Arikayce"].startswith("Insmed sells it") and said["Arikayce"] == said["Brinsupri"]
    assert said["Dupixent"].startswith("Sanofi's three largest customers")

    opened = footprint.Reading._open
    monkeypatch.setattr(footprint.Reading, "_open", lambda self, book, table, kind: [
        r for r in opened(self, book, table, kind)
        if not (table == "channels" and r["product"] in ("Arikayce", "Brinsupri"))])
    said = told()
    assert not said["Arikayce"] and not said["Brinsupri"]       # nothing, and not the buyer's
    monkeypatch.setattr(footprint.pending_acquisitions, "rows", lambda **kw: [])
    assert told()["Arikayce"] == said["Dupixent"]               # its own once the deal is done


def test_a_company_nobody_has_read_has_no_chain(page):
    got = page("ZZNR")
    assert got["chain"] is None and "chain" not in got["views"] and "chain" not in got["answers"]


def test_a_past_day_leaves_out_what_was_not_yet_known(page):
    got = page("LEGN", as_of="2026-06-30")
    made = _medicine(got, "Carvykti")
    assert made["list"] is None and got["chain"]["lists"] == {}     # read in December
    assert "US centres" not in made["say"]
    assert page("LEGN", as_of="2020-01-01")["chain"] is None


# --- the lines between places ------------------------------------------------------------------

def test_a_line_joins_two_places_of_steps_that_follow_each_other(page):
    drawn = 0
    for ticker in PILOT:
        for made in page(ticker)["chain"]["medicines"]:
            held = [{p["site"]: p for p in s["places"]} for s in made["steps"] if s["places"]]
            ends = [tuple(line[:2]) for line in made["lines"]]
            assert len(set(ends)) == len(ends) and all(a != b for a, b in ends)
            for one, other, step in made["lines"]:
                drawn += 1
                at = [i for i, places in enumerate(held)
                      if one in places and i + 1 < len(held) and other in held[i + 1]]
                assert at, (ticker, made["name"], one, other)
                assert any(chain._meets(held[i][one]["market"], held[i + 1][other]["market"])
                           for i in at)
                assert step in [s["id"] for s in made["steps"]]
    assert drawn > 100


def test_places_on_two_countries_records_are_not_joined():
    assert chain._meets(["US"], ["US", "EU"]) and chain._meets([], ["EU"])
    assert chain._meets(["World"], ["JP"]) and not chain._meets(["US"], ["EU"])


def test_one_hub_only_where_the_us_is_served_from_one_place(page):
    """Two plants in Raritan and one 40 km away serve Carvykti's US centres. A medicine whose
    centres nobody has listed has no hub, since nothing would be drawn from it."""
    assert _medicine(page("LEGN"), "Carvykti")["hub"] == "raritan-janssen"
    assert _medicine(page("KRYS"), "Vyjuvek")["hub"] is None


# --- the centres -------------------------------------------------------------------------------

def test_a_list_counts_the_centres_that_can_give_it(page):
    got = page("LEGN")["chain"]
    listed = got["lists"]["carvykti"]
    assert listed["whole"] and listed["n"] == 172 == sum(n for _, n in listed["by_state"])
    has = {state for state, _ in listed["by_state"]}
    assert len(chain.STATES) == 50 and has <= set(chain.STATES) | {"DC", "PR"}
    assert set(listed["without"]) == set(chain.STATES) - has    # the capital is not a state
    assert listed["rating"] and listed["evidence"]
    assert _medicine(page("LEGN"), "Carvykti")["say"].endswith(
        " countries, and 172 named US centres that can give it.")
    mine = [row for row in got["compare"] if row["mine"]]
    assert [(r["key"], r["n"]) for r in mine] == [("carvykti", 172)]


def test_every_list_on_file_is_told_whole_or_in_part(conn):
    reading = footprint.Reading(conn)
    assert len(reading.lists) > 10
    for key, row in reading.lists.items():
        got = chain.centre_list(reading, key)
        kinds = {p[5] for p in got["places"]}
        assert kinds <= set(chain.CENTRE_KINDS) and kinds & set(chain.GIVES), key
        # A centre that only collects cells, takes the tumour or is in training is not counted.
        able = [p for p in got["places"] if p[5] in chain.GIVES]
        assert got["n"] == len(able) == reading.able(key) > 0, key
        assert got["whole"] is (row["whole"] == "yes") and got["products"], key
        assert all(p[2] in (*chain.STATES, "DC", "PR") for p in got["places"]), key
        assert got["evidence"] and all(e["source"] in reading.sources for e in got["evidence"])


def test_a_part_list_is_worth_what_its_weakest_source_is(conn):
    """Vertex named nine centres and an insurer nine more, so no centre has two sources, and the
    filing that counts them all names none."""
    reading = footprint.Reading(conn)
    listed = chain.centre_list(reading, "casgevy")
    assert not listed["whole"] and listed["stated"] and listed["rating"] == "C"
    assert {e["origin"] for e in listed["evidence"]} == {"Cigna", "Vertex"}
    counted = reading.backing("list:casgevy") + reading.backing("list:casgevy", "stated")
    assert reading.proof(counted)["rating"] == "A"


def test_days_from_cells_to_dose_are_read_as_ranges(page):
    days = {d["name"]: d for d in page("LEGN")["chain"]["days"]}
    assert days["Carvykti"]["mine"] and not days["Yescarta"]["mine"]
    assert days["Yescarta"]["ready"] == [17, 18] and all(d["evidence"] for d in days.values())
    ends = [(d["given"] or d["ready"])[0] for d in page("LEGN")["chain"]["days"]]
    assert ends == sorted(ends)
    assert [chain._range(t) for t in ("17-18", "20", "27-33.5", "")] == [
        [17, 18], [20, 20], [27, 33.5], None]


# --- the company -------------------------------------------------------------------------------

def test_how_much_of_the_sales_can_be_traced(page):
    got = page("BMRN")
    traced = got["chain"]["traced"]
    assert traced["both"] <= min(traced["ingredient"], traced["dose"]) <= 1
    assert got["answers"]["chain"]["more"] == (
        "94% of 2025 sales are medicines with a plant on file for both the active ingredient and "
        "the finished dose.")
    # A share that rounds to nought is said in words.
    assert page("INCY")["answers"]["chain"]["more"] == (
        "No medicine it sells has a plant on file for both the active ingredient and the "
        "finished dose.")


def test_the_view_opens_on_a_therapy_unless_something_sold_is_far_larger():
    small = {"key": "a", "list": "one", "sold": True, "value": 100.0}
    large = {"key": "b", "list": None, "sold": True, "value": 400.0}
    ahead = {"key": "c", "list": None, "sold": False, "value": None}
    assert chain._opens([large, small])["key"] == "a"
    assert chain._opens([{**large, "value": 600.0}, small])["key"] == "b"
    assert chain._opens([ahead, large])["key"] == "b"       # sold before what is in trials
    assert chain._opens([ahead])["key"] == "c"


def test_the_words_keep_the_house_style_and_claim_no_route(page):
    banned = re.compile(r"\u2014|\u2013|\b(?:additionally|highlight|underscore|pivotal|showcase|"
                        r"testament|at risk|None|nan)\b", re.I)
    for ticker in PILOT:
        got = page(ticker)["chain"]
        for made in got["medicines"]:
            for text in _said(made):
                assert text.endswith(".") and not banned.search(text), (ticker, text)
                assert "  " not in text and "{" not in text and ".." not in text, text
            for step in made["steps"]:
                assert not step["head"].endswith(".") and len(step["head"]) < 60, step["head"]
                assert step["none"] is not bool(step["places"] or step["head"] or step["text"])
                assert bool(step["evidence"]) is bool(step["rating"]), (ticker, made["name"],
                                                                       step["id"])


def test_every_place_and_source_a_chain_names_is_on_the_page(page):
    for ticker in PILOT:
        got = page(ticker)
        sites, links = {s["id"] for s in got["sites"]}, {l["id"] for s in got["sites"]
                                                        for l in s["links"]}
        for made in got["chain"]["medicines"]:
            for step in made["steps"]:
                assert all(p["site"] in sites and set(p["links"]) <= links
                           for p in step["places"])
                assert all(e["source"] in got["sources"] for e in step["evidence"])


@pytest.mark.parametrize("n, lands, said", [
    (1, ["Ireland"], "One plant on file"),
    (3, ["Ireland"] * 3, "3 plants in Ireland"),
    (2, ["United States"] * 2, "2 plants in the US"),
    (2, ["Ireland", "Italy"], "2 plants in 2 countries"),
])
def test_places_are_counted_in_a_few_words(n, lands, said):
    sites = {str(i): {"country_name": land} for i, land in enumerate(lands)}
    assert chain._tally("plant", [{"site": str(i)} for i in range(n)], sites) == said
