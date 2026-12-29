"""The Footprint tab's trials: the registry's sites read into two registers, and what the page
says from them about evidence, China and how a therapy reaches a patient.

``ctgov_trial_sites.json`` is a real answer from ClinicalTrials.gov cut to a dozen sites, each
showing something the reader has to handle, and a trial that lists none.
"""

import csv
import datetime as dt
import json
import pathlib
import shutil

import pytest

import db
import footprint
import footprint_check
import footprint_registry as registry
import footprint_trials as trials
import footprint_views as views

READ = "2026-12-28"
SAMPLE = pathlib.Path(__file__).parent / "fixtures" / "ctgov_trial_sites.json"
WRONG = registry.rows(footprint.REGISTERS / registry.WRONG)


@pytest.fixture(scope="module")
def sites():
    studies = json.loads(SAMPLE.read_text(encoding="utf-8"))["studies"]
    return [row for study in studies for row in registry.sites_of(study, READ)]


def _site(city="Leuven", country="Belgium", lat=50.88, lon=4.70, nct="NCT00000001", **kw):
    return {"nct_id": nct, "read": READ, "updated": READ, "status": "RECRUITING", "city": city,
            "state": "", "zip": "", "country": country, "lat": lat, "lon": lon, **kw}


# --- reading the registry ----------------------------------------------------------------------

def test_a_study_is_read_a_row_a_site_and_one_with_none_is_kept(sites):
    first = [r for r in sites if r["nct_id"] == "NCT07221253"]
    assert len(first) == 12 and {r["updated"] for r in first} == {"2026-11-23"}
    assert not {"facility", "contacts"} & set(first[0])
    empty = [r for r in sites if r["nct_id"] == "NCT07802626"]
    assert len(empty) == 1 and empty[0]["country"] is None


def test_the_counts_leave_out_a_withdrawn_site(sites):
    places, rows, fresh = registry.build(sites, [], [], WRONG)
    trial, none = {r["nct_id"]: r for r in rows}["NCT07221253"], rows[1]
    assert fresh == 2
    assert (trial["sites"], trial["open"], trial["waiting"]) == ("11", "8", "3")
    assert sum(registry.unpack(trial["at"]).values()) == 11
    assert "Louisville" not in {p["city"] for p in places}
    # No list of sites is not a list of none open.
    assert (none["sites"], none["open"], none["waiting"], none["at"]) == ("0", "", "", "")


def test_a_town_the_registry_puts_in_the_wrong_place_is_put_right(sites):
    given = next(r for r in sites if r["city"] == "Milan")
    assert float(given["lat"]) == pytest.approx(42.78, abs=0.01)          # in Umbria
    towns = {p["city"]: p for p in registry.build(sites, [], [], WRONG)[0]}
    assert float(towns["Milan"]["lat"]) == pytest.approx(45.46, abs=0.02)
    assert towns["Jinan"]["country"] == "CN" and "Shandong" not in towns  # a province, not a town
    assert float(towns["Pisa"]["lat"]) == pytest.approx(43.71, abs=0.01)  # right, so left alone


def test_a_postcode_speaks_before_the_town():
    wrong = [{"country": "BE", "lat": "50.88", "lon": "4.70", "called": "Leuven", "zips": zips,
              "town": town, "to_lat": lat, "to_lon": lon} for zips, town, lat, lon in
             (("", "Leuven", "50.90", "4.71"), ("90 91", "Gent", "51.05", "3.72"))]
    places, rows, _ = registry.build(
        [_site(zip="B-3000"), _site(zip="9000"), _site(zip="9100", nct="NCT00000002")], [], [], wrong)
    assert {p["city"]: p["lat"] for p in places} == {"Leuven": "50.90", "Gent": "51.05"}
    # With no row for every other postcode, a site at another one stays where the registry has it.
    only = registry.build([_site(zip="3000")], [], [], wrong[1:])[0]
    assert only[0]["lat"] == "50.88"


def test_a_town_with_no_point_takes_the_one_it_has_elsewhere(sites):
    more = sites + [_site("Takatsuki", "Japan", 34.85, 135.62)]
    places, rows, _ = registry.build(more, [], [], WRONG)
    of = {p["place_id"]: p for p in places}
    at = registry.unpack({r["nct_id"]: r for r in rows}["NCT07221253"]["at"])
    used = [of[p] for p in at]
    assert "34.85" in {p["lat"] for p in used if p["country"] == "JP"}
    # Greater London has none anywhere, so its site counts in its country and is never drawn.
    assert [(p["city"], p["lat"]) for p in used if p["country"] == "GB"] == [("", "")]


def test_a_spelling_on_file_places_a_site_a_small_load_could_not():
    towns = [{"place_id": n, "city": city, "region": "", "country": code, "lat": lat, "lon": lon}
             for n, city, code, lat, lon in (("25", "Tokyo", "JP", "35.69", "139.69"),
                                             ("80", "Sapporo", "JP", "43.07", "141.35"),
                                             ("155", "Daegu", "KR", "35.87", "128.60"))]
    known = [
        {"country": "JP", "region": "", "city": "Shinjuku-Ku", "town": "Tokyo", "place_id": "25"},
        {"country": "KR", "region": "Taegu", "city": "Buk-gu", "town": "Daegu", "place_id": "155"}]
    book = registry.Places(towns, known)
    def at(city, code, region=""):
        return book.find({"code": code, "city": city, "state": region, "lat": "", "lon": ""})
    assert at("Shinjuku-ku", "JP") == "25"                      # however it is typed
    assert at("Shinjuku-ku", "JP", "Shinanomachi") == "25"      # and whatever region it is given
    assert at("Buk-gu", "KR", "Taegu") == "155"
    # Four Korean cities have a Buk-gu, so one named with its city speaks for that city alone.
    assert at("Buk-gu", "KR", "Gwangju") not in {"25", "80", "155"}


def test_a_load_writes_down_the_spellings_only_it_can_place():
    load = [_site("Shinjuku-Ku", "Japan", "", ""), _site("Tokyo", "Japan", 35.69, 139.69),
            _site("Shinjuku-ku", "Japan", "", "", state="Tokyo", nct="NCT00000002")]
    towns, _, _ = registry.build(load, [], [])
    new = registry.taught(load, towns)
    assert [(r["country"], r["region"], r["city"], r["town"]) for r in new] == [
        ("JP", "", "Shinjuku-Ku", "Tokyo")]
    assert registry.taught(load, towns, known=new) == new       # once is enough
    small, _, _ = registry.build(load[:1], towns, [], known=new)
    assert small == towns                                       # and no new place is made for it


def _town(n, city, code, lat, lon, region=""):
    return {"place_id": str(n), "city": city, "region": region, "country": code, "lat": lat,
            "lon": lon}


def test_a_town_the_registry_has_moved_stays_where_it_is_on_file():
    held = [_town(1, "Gurgaon", "IN", "28.46", "77.03"),
            _town(2, "Taizhou", "CN", "28.66", "121.43"),
            _town(3, "Taizhou", "CN", "32.49", "119.91"),
            _town(4, "Portland", "US", "45.52", "-122.68", "Oregon"),
            _town(5, "Daegu", "KR", "35.87", "128.60")]
    known = [{"country": "KR", "region": "Taegu", "city": "Buk-gu", "town": "Daegu",
              "place_id": "5"}]
    def at(*sites, wrong=()):
        towns, rows, _ = registry.build(list(sites), held, [], wrong, known)
        of = {p["place_id"]: (p["city"], p["lat"]) for p in towns}
        return [of[p] for p in registry.unpack(rows[0]["at"])], len(towns) - len(held)
    # 200 km away under the same name on 2026-12-29, and however the name is typed.
    assert at(_site("Gurgaon", "India", 28.43549, 79.13486)) == ([("Gurgaon", "28.46")], 0)
    assert at(_site("Gūrgaon", "India", 28.43549, 79.13486)) == ([("Gurgaon", "28.46")], 0)
    # A spelling on file speaks as well, in its own region.
    assert at(_site("Buk-gu", "South Korea", 37.69, 126.60, state="Taegu")) == (
        [("Daegu", "35.87")], 0)
    # Two towns share the name, or the state is another one: the new point stands.
    assert at(_site("Taizhou", "China", 30.10, 120.50)) == ([("Taizhou", "30.10")], 1)
    assert at(_site("Portland", "United States", 43.66, -70.26, state="Maine")) == (
        [("Portland", "43.66")], 1)
    # So does one a correction gives, which has been read and is never overruled by a name.
    moved = [{"country": "IN", "lat": "21.00", "lon": "80.00", "called": "Gurgaon", "zips": "441",
              "town": "Gurgaon", "to_lat": "21.15", "to_lon": "79.08"}]
    assert at(_site("Gurgaon", "India", 21.0, 80.0, zip="441108"), wrong=moved) == (
        [("Gurgaon", "21.15")], 1)


def test_an_american_town_is_matched_only_in_its_own_state():
    portland = [_site("Portland", "United States", 45.52, -122.68, state="Oregon"),
                _site("Portland", "United States", 43.66, -70.26, state="Maine"),
                _site("Portland", "United States", "", "", state="Maine", nct="NCT00000002"),
                _site("Portland", "United States", "", "", nct="NCT00000003")]
    places, rows, _ = registry.build(portland, [], [])
    of = {p["place_id"]: p for p in places}
    found = {r["nct_id"]: of[next(iter(registry.unpack(r["at"])))] for r in rows}
    assert found["NCT00000002"]["region"] == "Maine" and found["NCT00000003"]["lat"] == ""


def test_a_trial_is_written_again_only_when_its_list_has_changed(sites):
    places, first, _ = registry.build(sites, [], [], WRONG)
    later = [{**r, "read": "2027-01-28", "updated": "2027-01-20"} for r in sites]
    same_places, same, fresh = registry.build(later, places, first, WRONG)
    assert fresh == 0 and same == first and same_places == places
    fewer = [r for r in later if r["city"] != "Pisa"]
    _, both, fresh = registry.build(fewer, places, first, WRONG)
    kept = [r for r in both if r["nct_id"] == "NCT07221253"]
    assert fresh == 1 and [(r["read"], r["sites"]) for r in kept] == [(READ, "11"), ("2027-01-28", "10")]


def test_a_country_new_to_the_list_stops_the_load():
    with pytest.raises(ValueError, match="Atlantis"):
        registry.build([_site(country="Atlantis")], [], [])


def test_the_sites_of_a_town_are_packed_and_unpacked():
    packed = registry.pack({"80": 2, "12": 3, "77": 1})
    assert packed == "12x3 77 80x2" and registry.unpack(packed) == {"12": 3, "77": 1, "80": 2}


# --- the committed registers ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def on_file():
    return [registry.rows(footprint.REGISTERS / f)
            for f in (registry.PLACES, registry.SITES, registry.WRONG, registry.NAMES)]


def test_the_trial_registers_pass_their_own_checks(on_file):
    assert footprint_check.trials(*on_file) == []


@pytest.mark.parametrize("which,edit,said", [
    (0, {"lat": "-45.46"}, "is not in Italy"),
    (0, {"lat": "42.78", "lon": "12.60"}, "on a point the registry gets wrong"),
    (1, {"sites": "9999"}, "sites"),
    (2, {"why": "a guess"}, "town point"),
    (3, {"place_id": "1"}, "is not trial place 1"),
    (3, {"country": "JP", "region": "", "city": "SHINJUKU KU"}, "twice"),
])
def test_a_planted_fault_in_the_trials_is_caught(on_file, which, edit, said):
    places, held, wrong, names = ([dict(r) for r in rows] for rows in on_file)
    row = {0: next(p for p in places if p["city"] == "Milan"), 1: held[0], 2: wrong[0],
           3: names[0]}[which]
    row.update(edit)
    assert any(said in line for line in footprint_check.trials(places, held, wrong, names))


# --- what the page says ----------------------------------------------------------------------------

TOWNS = [("1", "Boston", "Massachusetts", "US", "42.36", "-71.06"),
         ("2", "Shanghai", "", "CN", "31.22", "121.46"), ("3", "Seville", "", "ES", "37.38", "-5.97"),
         ("4", "San Juan", "", "PR", "18.47", "-66.11"), ("5", "", "", "CN", "", ""),
         ("6", "Tokyo", "", "JP", "35.69", "139.69")]
# A trial, its company, medicine, phase, state and the sites it has.
HELD = [("NCT01", 43, 93, "Phase 3", "Recruiting", "2x6 5x2 3x2", "HAN"),
        ("NCT02", 43, 93, "Phase 2/3", "Active, not recruiting", "1x3 4 6x2", ""),
        ("NCT03", 43, 572, "Phase 2", "Recruiting", "3x5", ""),
        ("NCT04", 43, 572, "Phase 3", "Terminated", "3x50", ""),
        ("NCT05", 53, 419, "Phase 3", "Recruiting", "1x5", "IOLITE"),
        ("NCT06", 6, 414, "Phase 3", "Recruiting", "1x3 3x2", "CARTITUDE-5"),
        ("NCT07", 6, 414, "Phase 3", "Recruiting", "1 6x4", "CARTITUDE-6"),
        ("NCT08", 35, 3275, "Phase 1", "Recruiting", "", ""),
        ("NCT09", 99, None, "Phase 3", "Recruiting", "2x3", "")]
COMPANIES = [(43, "BMRN", "BioMarin Pharmaceutical Inc."), (53, "KRYS", "Krystal Biotech, Inc."),
             (19, "LEGN", "Legend Biotech Corporation"), (6, "JNJ", "Johnson & Johnson"),
             (35, "VKTX", "Viking Therapeutics, Inc."), (99, "ZZNR", "Unread Therapeutics, Inc.")]


@pytest.fixture(scope="module")
def book(tmp_path_factory):
    """A small book with nine trials, and the registers with those trials' sites in them."""
    folder = tmp_path_factory.mktemp("trials")
    db.init(folder / "book.db")
    conn = db.get_connection(folder / "book.db")
    for key, ticker, name in COMPANIES:
        conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                     " VALUES (?, ?, ?, 'USD')", (key, ticker, name))
    for key, owner, name in ((93, 43, "Voxzogo"), (572, 43, "Palynziq"), (419, 53, "VYJUVEK"),
                             (414, 6, "Carvykti"), (3275, 35, "VK2735")):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (?, ?, ?)",
                     (key, owner, name))
    root = folder / "footprint"
    shutil.copytree(footprint.REGISTERS, root)
    with open(root / registry.PLACES, "w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([registry.PLACE_FIELDS, *TOWNS])
    with open(root / registry.SITES, "w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(registry.SITE_FIELDS)
        for nct_id, company, asset, phase, state, at, acronym in HELD:
            n = sum(registry.unpack(at).values())
            out.writerow([nct_id, READ, READ, n, n if state == "Recruiting" else "", "", at])
            conn.execute(
                "INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, acronym, phase,"
                " overall_status, enrollment, fetched_at) VALUES (?, ?, ?, 'A trial', ?, ?, ?, 100,"
                " ?)", (nct_id, company, asset, acronym, phase, state, READ))
        out.writerow(["NCT01", "2027-01-31", "2027-01-31", 1, 1, 0, "1"])   # read after the page's day
    conn.commit()
    yield conn, root
    conn.close()


@pytest.fixture
def page(book, monkeypatch):
    class Day(dt.date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(READ)
    monkeypatch.setattr(footprint.dt, "date", Day)
    return lambda ticker, **kw: footprint.for_company(book[0], ticker, root=book[1], **kw)


@pytest.mark.parametrize("title, name", (
    ("Study in Bladder Cancer (MK-3475-676/KEYNOTE-676)", "KEYNOTE-676"),
    ("Study in Endometrial Cancer (MK-3475-B21 / KEYNOTE-B21 / ENGOT-en11 / GOG-3053)", "KEYNOTE-B21"),
    ("Study in Breast Cancer (ASCENT-05/AFT-65 OptimICE-RD/GBG 119/NSABP B-63)", "ASCENT-05"),
    ("Study in Prurigo Nodularis (STOP-PN1)", "STOP-PN1"),
    ("Study in Lung Cancer (TROPION-Lung02).", "TROPION-Lung02"),
    ("Study in Lupus (Breakfree-SLE)", "Breakfree-SLE"),
    ("Study in Lupus (AUTOGRAPH - SLE/LN)", "AUTOGRAPH - SLE/LN"),
    ("Study in Sickle Cell Disease (RUBY)", "RUBY"),
    ("Study in Von Willebrand Disease (VIVID)", "VIVID"),
    ("Study in Small Cell Lung Cancer (SCLC) [EMBOLD SCLC-301]", "EMBOLD SCLC-301"),
    ("Study in Solid Tumors [TROPION-PanTumor04 (TP04)]", "TROPION-PanTumor04"),
    ("HELIOS-B: A Study in Amyloidosis With Cardiomyopathy (ATTR-CM)", "HELIOS-B"),
    # A disease, a code, a gene, a group, a drug and a plain remark name no study.
    ("Study in Non-small Cell Lung Cancer (NSCLC)", ""),
    ("Study in Alpha-1 Antitrypsin Deficiency (AATD)", ""),
    ("Study in Glycogen Storage Disease Type Ia (GSDIa)", ""),
    ("Study in Prostate Cancer (MK-5684-004)", ""),
    ("Study in Lung Cancer (KRAS G12C)", ""),
    ("Study in Lymphoma (BMT CTN 2203)", ""),
    ("Study in Ovarian Cancer (ENGOT-ov107)", ""),
    ("Study of a Vaccine Against Coronavirus Disease 2019 (COVID-19)", ""),
    ("Study in Multiple Sclerosis (Ocrelizumab)", ""),
    ("Substudy 06E: Study in Esophageal Cancer", ""),
    ("Study in Healthy Adults", ""), ("", ""), (None, "")))
def test_a_studys_name_is_read_from_its_title_where_the_registry_has_none(title, name):
    assert trials.study_name(title) == name


def test_a_trials_sites_are_counted_by_country_once_and_stopped_trials_not_at_all(page):
    held = page("BMRN")["trials"]
    assert [r["id"] for r in held["rows"]] == ["NCT01", "NCT02", "NCT03"]       # late stage first
    assert held["rows"][0]["mix"] == {"CN": 8, "ES": 2}
    assert held["rows"][1]["mix"] == {"US": 4, "JP": 2}                          # Puerto Rico is American
    assert held["read"] == READ and held["rows"][0]["sites"] == 10               # not January's list
    assert {m["name"]: (m["n"], m["sites"]) for m in held["medicines"]} == {
        "Voxzogo": (2, 16), "Palynziq": (1, 5)}
    assert held["countries"]["CN"] == ["156", "China"] and held["rating"] == "B"


def test_the_steps_lead_back_to_the_towns(page):
    held = page("BMRN")["trials"]
    for row in held["rows"]:
        at, back = 0, {}
        for step in row["at"].split():
            jump, _, n = step.partition("x")
            at += int(jump)
            code = held["places"][at][1]
            back[code] = back.get(code, 0) + int(n or 1)
        assert back == row["mix"]
    assert ["", "CN", None, None] in held["places"]         # no point on file, so never drawn


def test_the_evidence_is_said_by_country_with_the_us_always_named(page):
    told = page("BMRN")["answers"]["trials"]
    assert told["lead"] == ("BioMarin's two late-stage trials list 16 sites in four countries: 50% in "
                            "China, 25% in the US and 12% in Spain.")
    assert told["more"] == ("One lists no US site. Both have most of their sites in one country, one "
                            "of them in the US.")


def test_one_trial_is_named_with_its_medicine(page):
    assert page("KRYS")["answers"]["trials"] == {
        "lead": "Krystal Biotech's one late-stage trial, IOLITE (Vyjuvek), lists five sites, all in "
                "the US.", "more": ""}


def test_a_trial_a_partner_runs_is_the_companys_and_says_who_runs_it(page):
    legend = page("LEGN")
    assert {r["partner"] for r in legend["trials"]["rows"]} == {"Johnson & Johnson"}
    assert legend["answers"]["trials"]["lead"].startswith(
        "Legend Biotech's two late-stage trials, both run by Johnson & Johnson, list 10 sites")
    assert all("partner" not in r for r in page("JNJ")["trials"]["rows"])


def test_a_company_with_only_early_trials_says_so(page):
    assert page("VKTX")["answers"]["trials"]["lead"] == (
        "Viking has no late-stage trial. Its one trial, NCT08 (VK2735), lists no site yet.")


def test_china_is_read_side_by_side_and_nought_is_not_unreported(page):
    bars = {b["key"]: b for b in page("BMRN")["china"]["bars"]}
    assert bars["trials"]["share"] == 0.5 and bars["trials"]["text"] == "8 of 16"
    assert bars["sales"]["share"] is None and bars["sales"]["text"] == "Not reported"
    assert bars["plants"]["evidence"] == [] and 0 < bars["plants"]["share"] < 1
    none = {b["key"]: b for b in page("KRYS")["china"]["bars"]}
    assert none["trials"]["share"] == 0 and none["trials"]["text"] == "None of 5"
    assert page("KRYS")["answers"]["china"]["lead"] == (
        "Nothing on file rests on China for Krystal Biotech.")


def test_a_medicine_a_partner_sells_is_not_nothing_on_sale(page):
    viking = page("VKTX")

    def sales(*kinds):
        viking["countries"] = [{"code": "JP", "kind": k, "product": "VK2735", "text": ""}
                               for k in kinds]
        return {b["key"]: b for b in views.china(viking)["bars"]}["sales"]

    assert sales()["text"] == "Nothing on sale yet"
    assert sales("cleared")["text"] == "Approved, no sales reported yet"
    sold = sales("cleared", "sold")
    assert (sold["share"], sold["text"]) == (None, "Not reported")
    assert sold["note"] == "VK2735 is on sale. No sales by country are on file."


def test_a_trial_run_only_in_china_is_counted_and_an_unread_company_is_not_cleared(page):
    unread = page("ZZNR")
    assert unread["china"]["only"] == ["NCT09"] and unread["china"]["resting"] == ["NCT09"]
    told = unread["answers"]["china"]
    assert told["lead"] == "China accounts for 100% of Unread's late-stage trial sites."
    assert "have not been read yet" in told["more"]


def test_a_company_opens_on_what_matters_most_for_it(page):
    assert page("BMRN")["opens"] == "plants" and "patients" not in page("BMRN")["views"]
    for ticker in ("KRYS", "LEGN"):                 # one therapy on sale, and its chain is on file
        got = page(ticker)
        assert got["opens"] == "patients" and got["views"][-2:] == ["patients", "people"]
        assert {r["step"] for r in got["delivery"]} == set(footprint.DELIVERY)
        assert got["answers"]["patients"]["lead"] and got["answers"]["patients"]["more"]
    assert page("VKTX")["opens"] == "trials"        # nothing on sale
    assert page("ZZNR")["opens"] == "trials"         # no site research


def test_a_country_where_a_therapy_is_sold_or_cleared_names_its_source(page):
    for ticker, least in (("KRYS", 7), ("LEGN", 21)):
        got = page(ticker)
        rows = [c for c in got["countries"] if c["kind"] in ("sold", "cleared")]
        assert len(rows) >= least and {c["kind"] for c in rows} == {"sold", "cleared"}
        assert all(got["sources"][e["source"]]["url"] for c in rows for e in c["evidence"])
        assert all(c["evidence"] and c["product"] for c in rows)


def test_an_earlier_day_has_no_trial_sites_and_says_when_they_were_first_read(page):
    was = page("BMRN", as_of="2026-06-30")["trials"]
    assert was["rows"] == [] and was["note"] == trials.FIRST_READ
    assert page("BMRN", as_of="2026-06-30")["answers"]["trials"]["lead"] == trials.FIRST_READ


def test_the_new_sentences_keep_the_house_style(page):
    for ticker in ("BMRN", "KRYS", "LEGN", "VKTX", "ZZNR", "JNJ"):
        got = page(ticker)["answers"]
        for view in ("china", "trials", "patients"):
            for text in filter(None, (got.get(view) or {"lead": "", "more": ""}).values()):
                assert text.endswith(".") and "\u2014" not in text and "  " not in text
                assert "{" not in text and "None of its" not in text
