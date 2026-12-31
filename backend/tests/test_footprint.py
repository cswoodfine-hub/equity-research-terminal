"""The Footprint registers and the reading of them.

The committed registers are read against a small book holding the real figures the pilot
companies filed for 2025, so the two examples the tab was approved on are reproduced from
their sources: BioMarin's Novato plant and Novo Nordisk's Bloomington plant.
"""

import csv
import datetime as dt
import shutil
import sqlite3

import pytest

import db
import footprint
import footprint_check
import footprint_words as words
import response_cache

TODAY = "2026-12-28"
BMRN = {93: ("Voxzogo", 926.923), 638: ("Vimizim", 792.051), 543: ("Naglazyme", 485.4),
        572: ("Palynziq", 433.31), 463: ("Brineura", 186.397), 441: ("Aldurazyme", 208.508),
        51: ("Kuvan", 99.53), 408: ("Roctavian", 35.64), 3433: ("Galafold", None),
        3435: ("Pombiliti", None)}
OTHERS = {419: (53, "Vyjuvek", None), 414: (6, "Carvykti", 1887.0), 3275: (35, "VK2735", None),
          491: (16, "Eylea Hd", 2569.6), 654: (45, "Zynyz", 66.351), 1197: (6, "Caplyta", None),
          3272: (44, "Ralinepag", None), 4142: (12, "Brinsupri", None),
          4143: (12, "Arikayce Kit", None)}
# Regeneron's row for Eylea HD counts what Bayer sells abroad, and its note says so. The split
# beside it gives Regeneron's own part.
EYLEA_NOTE = ("(In millions) U.S. ROW (f) Total EYLEA HD (a) $ 1,636.9 $ 932.7 $ 2,569.6: total "
              "sales of the Regeneron-discovered product, U.S. and the rest of the world Bayer "
              "sells, the basis of the quarterly rows on file")
# The same product's row since the fix list: Regeneron's own part and nothing else.
EYLEA_HOME = ("Net product sales consist of the following: (In millions) 2025 2024 2023 EYLEA HD "
              "U.S. $ 1,636.9 $ 1,201.1 $ 165.8 (US sales, the part Regeneron records: Bayer sells "
              "the rest of the world and its profit share is a company line)")
CAPLYTA_PACE = ("a 2026 run rate, not a reported year: the nine months of 2026 as reported, "
                "$1,029mm, and the fourth quarter at the third quarter's pace, $398mm. FY2025 is "
                "in no row on file")
COMPANIES = [(43, "BMRN", "BioMarin Pharmaceutical Inc.", 3221.253),
             (53, "KRYS", "Krystal Biotech, Inc.", 389.13),
             (19, "LEGN", "Legend Biotech Corporation", 1028.9),
             (6, "JNJ", "Johnson & Johnson", 94193.0), (35, "VKTX", "Viking Therapeutics, Inc.", 0.0),
             (16, "REGN", "Regeneron Pharmaceuticals Inc", 14342.9),
             (45, "INCY", "Incyte Corporation", 5141.242), (2, "NVO", "Novo Nordisk A/S", None),
             (12, "SNY", "Sanofi", None), (44, "UTHR", "United Therapeutics Corporation", None),
             (59, "ATRA", "Atara Biotherapeutics, Inc.", None),
             (99, "ZZNR", "Unread Therapeutics, Inc.", None)]


@pytest.fixture(scope="module")
def path(tmp_path_factory):
    """A book of the pilot companies' filed 2025 figures, in millions of dollars above."""
    path = tmp_path_factory.mktemp("footprint") / "book.db"
    db.init(path)
    out = db.get_connection(path)
    for key, ticker, name, total in COMPANIES:
        out.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                    " VALUES (?, ?, ?, 'USD')", (key, ticker, name))
        if total is not None:
            out.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value,"
                        " unit, fiscal_year) VALUES (?, '2025-12-31', 'FY', 'Revenues', ?, 'USD',"
                        " 2025)", (key, total * 1e6))
    assets = {k: (43, *v) for k, v in BMRN.items()}
    assets.update(OTHERS)
    for key, (owner, name, sales) in assets.items():
        out.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (?, ?, ?)",
                    (key, owner, name))
        if sales is not None:
            out.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                        " VALUES (?, 2025, 'FY', ?, 'USD')", (key, sales * 1e6))
    out.execute("UPDATE asset_revenue SET note = ? WHERE asset_id = 491", (EYLEA_NOTE,))
    out.executemany("INSERT INTO asset_revenue_regions (asset_id, fiscal_year, member, region,"
                    " value, unit) VALUES (491, 2025, ?, ?, ?, 'USD')",
                    [("U.S.", "US", 1636.9e6), ("ROW (Rest of world)", "INTL", 932.7e6)])
    # Three products with no row of their own: Vyjuvek is all of Krystal's revenue, Pombiliti's
    # 2025 sales are in the report of the company that sold it then, and Caplyta's figure is a
    # year at the pace of this one, whatever year its source goes on to name.
    for key, value, source in ((419, 389.13, "KRYS FY2025 10-K"), (1197, 1427.0, CAPLYTA_PACE),
                               (3435, 112.508, "Amicus FY2025 10-K")):
        out.execute("INSERT INTO assumptions (asset_id, scenario, key, value, unit, source)"
                    " VALUES (?, 'base', 'base_revenue', ?, 'mm USD', ?)", (key, value, source))
    out.commit()
    out.close()
    return path


@pytest.fixture(scope="module")
def conn(path):
    out = db.get_connection(path)
    yield out
    out.close()


@pytest.fixture
def page(conn, monkeypatch):
    class Day(dt.date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(TODAY)
    monkeypatch.setattr(footprint.dt, "date", Day)
    return lambda ticker, **kw: footprint.for_company(conn, ticker, **kw)


@pytest.mark.parametrize("name, said", [
    ("Denecimig (Frehemgo)", "Frehemgo"),                       # its brand, once it has one
    ("KYV-101 (miv-cel)", "KYV-101 (miv-cel)"),                 # a second name, and not a brand
    ("Wainua (Autoinjector)", "Wainua"),                        # how it is given
    ("Insulinotropic Polypeptide (GIP)", "Insulinotropic Polypeptide (GIP)"),   # its letters
    ("Drug: EDIT-401", "EDIT-401"),                             # the registry's kind of thing
    ("NT-112: Autologous, engineered T cells", "NT-112"),       # a code, then what it is
    ("RP-A701 is a recombinant viral vector", "RP-A701"),
    ("PF-07055480 (giroctocogene fitelparovec): AAV2/6",
     "PF-07055480 (giroctocogene fitelparovec)"),
    ("Voxzogo", "Voxzogo")])
def test_a_medicine_goes_by_the_name_a_reader_knows(name, said):
    assert footprint.called(name) == said


def _site(page, site_id):
    return next(s for s in page["sites"] if s["id"] == site_id)


# --- the registers themselves ----------------------------------------------------------------

def test_the_registers_pass_their_own_checks():
    assert footprint_check.problems() == []


def test_every_product_named_is_the_books_product(book):
    assert footprint_check.problems(conn=book) == []


def _planted(tmp_path, table, key, edits, extra=None):
    """The checks' answer to a copy of the registers with one row changed."""
    root = tmp_path / "footprint"
    shutil.copytree(footprint.REGISTERS, root)
    path = root / f"{table}.csv"
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    found = [r for r in rows if r[footprint.KEYS.get(table, "subject")] == key]
    assert found, f"no {table} row {key}"
    found[0].update(edits)
    if extra:
        rows.append({**found[0], **extra})
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return footprint_check.problems(footprint.load(root))


@pytest.mark.parametrize("table,key,edits,extra,said", [
    ("sites", "novato-biomarin", {"lat": "-122.534498", "lon": "38.07206"}, None,
     "is not in United States"),
    ("sites", "novato-biomarin", {"lon": "122.534498"}, None, "is not in United States"),
    ("sites", "novato-biomarin", {}, {"site_id": "novato-again"}, "has the FDA number of"),
    ("sites", "novato-biomarin", {"fei": "1;3005949964"}, None, "has the FDA number of"),
    ("sites", "novato-biomarin", {"country": "XX"}, None, "country is XX"),
    ("sites", "novato-biomarin", {"since": "a while ago"}, None, "since is not a date"),
    ("sites", "novato-biomarin", {"owner_ticker": "ZZZZ"}, None, "ZZZZ is not covered"),
    ("sites", "novato-biomarin", {"note": "No source read says which medicines."}, None,
     "and a link names one"),
    ("links", "novato-biomarin.voxzogo.biologic", {"step": "mixing"}, None, "step is mixing"),
    ("links", "novato-biomarin.voxzogo.biologic", {"site_id": "nowhere"}, None, "no site nowhere"),
    ("links", "novato-biomarin.voxzogo.biologic", {"market": "US;Mars"}, None, "market is US;Mars"),
    ("links", "novato-biomarin.voxzogo.biologic", {}, {"link_id": "made-up"}, "nothing backs it"),
    ("links", "sant-celoni-uquifa.biktarvy.api", {"note": ""}, None,
     "does not say which ingredient, and others do"),
    ("links", "sant-celoni-uquifa.biktarvy.api",
     {"note": "Emtricitabine, two of its three ingredients."}, None, "names 1, and says 2 of 3"),
    ("links", "sant-celoni-uquifa.biktarvy.api",
     {"note": "Emtricitabine, one of its two ingredients."}, None, "give [2, 3] ingredients"),
    ("links", "sant-celoni-uquifa.biktarvy.api", {"step": "fill"}, None,
     "says which ingredient, and makes none"),
    ("links", "sant-celoni-uquifa.biktarvy.api", {"sole": "only"}, None,
     "the only plant, and not of every ingredient"),
    ("projects", "krys-astra", {"amount": "5000000"}, None, "an amount and its currency"),
    ("projects", "krys-astra", {"name": "ASTRA \u2014 second plant"}, None, "a dash in name"),
    ("projects", "krys-astra", {"jobs": "Hundreds"}, None, "jobs is not a number: Hundreds"),
    ("projects", "krys-astra", {"amount": "$5m", "currency": "USD"}, None, "amount is not a number"),
    ("links", "novato-biomarin.voxzogo.biologic", {"asset_id": "Voxzogo"}, None,
     "asset_id is not a number"),
    ("sites", "novato-biomarin", {"lat": ""}, None, "no point on the map"),
    ("links", "novato-biomarin.voxzogo.biologic", {"product": "voxzogo"}, None,
     "elsewhere"),
    ("links", "greenville-patheon.emend.fill", {"product": "Emend"}, None,
     "Emend is asset 18 elsewhere"),
    ("inspections", None, {"result": "FAIL"}, None, "result is FAIL"),
    ("therapies", "carvykti", {"kind": "herbal"}, None, "kind is herbal"),
    ("therapies", "carvykti", {"ready": "about 30"}, None, "ready is not a number"),
    ("therapies", "carvykti", {"rule_id": "us-nothing"}, None, "rule_id is us-nothing"),
    ("therapies", "carvykti", {"list_id": "nobody"}, None, "list_id is nobody"),
    ("therapies", "carvykti", {"centres_note": "None listed."}, None,
     "a word on why there is none"),
    ("therapy_steps", "carvykti.ship", {"step": "post"}, None, "step is post"),
    ("therapy_steps", "carvykti.ship", {"therapy_id": "yescarta"}, None,
     "its id is not yescarta.ship"),
    ("centre_lists", "carvykti", {}, {"list_id": "empty"}, "names nobody who can give it"),
    ("centres", None, {"lat": "48.85", "lon": "2.35"}, None, "is not in the US"),
    ("centres", None, {"name": "Mercy Hospital, 555-010-0000"}, None, "a way to reach one"),
    ("centres", None, {}, {"centre_id": "new-hospital"}, "on no list"),
    ("centre_rows", None, {"centre_id": "nowhere"}, None, "centre_id is nowhere"),
    ("channels", "abbv", {"asset_id": "nine"}, None, "asset_id is not a number"),
    ("labels", None, {"keep": ""}, None, "is not clear"),
    ("labels", None, {}, {"label_id": "again"}, "twice, or says nothing"),
])
def test_a_planted_fault_is_caught(tmp_path, table, key, edits, extra, said):
    if key is None:
        key = footprint.load()[table][0][footprint.KEYS[table]]
    assert any(said in line for line in _planted(tmp_path, table, key, edits, extra))


def test_an_only_plant_needs_the_sources_words(tmp_path):
    book = footprint.load()
    row = next(r for r in book["evidence"] if r["fields"] == "sole")
    said = _planted(tmp_path, "evidence", row["subject"], {})
    assert said == []
    root = tmp_path / "bare"
    shutil.copytree(footprint.REGISTERS, root)
    text = (root / "evidence.csv").read_text(encoding="utf-8")
    for quote in {r["quote"] for r in book["evidence"] if r["fields"] == "sole"}:
        text = text.replace(quote.replace('"', '""'), "It makes our products")
    (root / "evidence.csv").write_text(text, encoding="utf-8")
    assert any("called an only plant, and no quote says so" in line
               for line in footprint_check.problems(footprint.load(root)))


@pytest.mark.parametrize("quote, says", [
    ("KKC is our sole supplier of commercial quantities of Crysvita.", True),
    ("We rely entirely on MannKind to manufacture Tyvaso DPI", True),
    ("We manufacture our entire supply of Orenitram without an approved back-up site.", True),
    ("one of two manufacturing facilities for VIMIZIM", True),
    ("we have dual sourcing for the APIs for all three of our PMO commercial products", True),
    ("We manufacture Orenitram drug product at this location.", False),
])
def test_how_a_company_says_there_is_no_other_plant(quote, says):
    assert bool(footprint_check.ONLY.search(quote)) is says


def test_a_products_name_is_read_however_it_is_spaced():
    book = sqlite3.connect(":memory:")
    book.row_factory = sqlite3.Row
    book.execute("CREATE TABLE assets (id, brand_name, generic_name, internal_code)")
    book.execute("INSERT INTO assets VALUES (754, 'Novo Rapid And Novo Log', NULL, NULL)")
    rows = {t: [] for t in ("links", "events", "countries", "therapies", "channels")}
    for name, faults in (("NovoRapid / NovoLog", 0), ("Novo Rapid", 0), ("Ozempic", 1)):
        rows["links"] = [{"link_id": "one", "asset_id": "754", "product": name}]
        assert len(footprint_check._products(rows, book)) == faults


def test_the_registers_hold_no_contact_details():
    """FDA's registration file carries names and emails. None may reach the repository."""
    for path in footprint.REGISTERS.glob("*.csv"):
        assert "@" not in path.read_text(encoding="utf-8"), path.name


# --- dates and ratings -----------------------------------------------------------------------

def test_a_part_date_is_a_period():
    assert footprint.day("2027") == dt.date(2027, 1, 1)
    assert footprint.day("2027", end=True) == dt.date(2027, 12, 31)
    assert footprint.day("2028-02", end=True) == dt.date(2028, 2, 29)
    assert footprint.day("2025-12", end=True) == words.last_day("2025-12") == dt.date(2025, 12, 31)
    assert footprint.day("") is None
    with pytest.raises(ValueError):
        footprint.day("Q4 2027")


SOURCES = {"filing": {"kind": "filing", "origin": "BioMarin", "standing": "dated",
                      "dated": "2026-10-28", "retrieved": TODAY},
           "old": {"kind": "filing", "origin": "BioMarin", "standing": "dated",
                   "dated": "2024-06-01", "retrieved": TODAY},
           "older-than-18": {"kind": "filing", "origin": "BioMarin", "standing": "dated",
                             "dated": "2025-03-01", "retrieved": TODAY},
           "fda": {"kind": "register", "origin": "FDA", "standing": "living", "dated": "",
                   "retrieved": TODAY},
           "label": {"kind": "label", "origin": "BioMarin", "standing": "living", "dated": "",
                     "retrieved": TODAY},
           "site": {"kind": "company", "origin": "BioMarin", "standing": "living", "dated": "",
                    "retrieved": TODAY},
           "paper": {"kind": "press", "origin": "Fierce", "standing": "dated",
                     "dated": "2026-11-01", "retrieved": TODAY},
           "reprint": {"kind": "press", "origin": "BioMarin", "standing": "dated",
                       "dated": "2026-11-01", "retrieved": TODAY},
           "map": {"kind": "gazetteer", "origin": "GeoNames", "standing": "living", "dated": "",
                   "retrieved": TODAY}}


@pytest.mark.parametrize("sources,rating", [
    (["filing", "fda"], "A"),              # a filing, and a regulator that looked for itself
    (["filing", "paper"], "A"),
    (["filing"], "B"),
    (["filing", "label"], "B"),            # one company's word in two documents is one source
    (["filing", "reprint"], "B"),
    (["older-than-18", "paper"], "B"),     # official, but not in the last 18 months
    (["site", "paper"], "B"),
    (["site"], "C"),
    (["site", "reprint"], "C"),
    (["old"], "C"),
    (["old", "paper"], "C"),
    (["paper"], "D"),
    (["map"], "D"),                        # where a town is says nothing about the plant
    ([], "D"),
])
def test_a_rating_follows_the_rule_the_plan_set(sources, rating):
    rows = [{"source_id": s, "origin": "", "dated": ""} for s in sources]
    assert footprint.rate(rows, SOURCES, dt.date.fromisoformat(TODAY)) == rating


def test_what_settles_an_ingredient_is_listed_and_never_rated(conn):
    """That Lantus's label names Frankfurt for insulin glargine says which half of Soliqua it
    makes. It is no second source that the plant makes Soliqua."""
    book = footprint.Reading(conn)
    found = {r["link_id"]: r for r in book.links if book.backing(f"link:{r['link_id']}", "part")}
    assert "frankfurt-sanofi.soliqua-100-33.biologic" in found and len(found) > 10
    for key, row in found.items():
        whole, aside = (book.backing(f"link:{key}", field) for field in ("", "part"))
        got = book.link(row)
        assert whole and got["rating"] == footprint.rate(whole, book.sources, book.today)
        assert [e["source"] for e in got["evidence"]][len(whole):] == [
            e["source_id"] for e in aside]
        assert {e["basis"] for e in aside} == {"judgement"}


# --- what rests on a plant -------------------------------------------------------------------

def test_novato_is_biomarins_only_plant_for_64_percent_of_its_sales(page):
    got = page("BMRN")
    novato = _site(got, "novato-biomarin")["revenue"]
    assert sorted(novato["only_products"]) == ["Aldurazyme", "Naglazyme", "Palynziq", "Voxzogo"]
    assert novato["only"] == pytest.approx(2_054.141e6)
    assert novato["only_share"] == pytest.approx(0.638, abs=0.001)
    assert got["answers"]["plants"]["lead"] == (
        "64% of BioMarin's 2025 revenue, $2.05bn, comes from four medicines whose active "
        "ingredients are made at only one BioMarin plant: Novato, California.")
    assert got["answers"]["plants"]["more"].startswith(
        "Plants are on file for 97% of 2025 revenue; the largest product without one is "
        "Roctavian, $36m.")
    assert "earthquake" in _site(got, "novato-biomarin")["facts"]["hazard"]["text"].lower()


def test_the_plant_with_no_second_is_named_beside_the_one_most_sales_pass_through():
    """Tyvaso DPI is finished only at MannKind's plant. United makes its active ingredient, and
    those of its other medicines, at Silver Spring."""
    def link(step, sole=""):
        return {"mine": True, "counted": True, "product": "Tyvaso DPI", "step": step,
                "sole": sole, "stage": "commercial"}

    def site(key, place, share, only, *links):
        return {"id": key, "place": place, "links": list(links), "revenue": {
            "value": share * 3.18e9, "size": share * 3.18e9, "share": share, "unit": "USD",
            "year": 2025, "booked_by": None, "products": ["Tyvaso DPI"], "others": [],
            "only": only * 3.18e9, "only_share": only,
            "only_products": ["Tyvaso DPI"] if only else []}}

    page = {"name": "United Therapeutics", "researched": {"on": TODAY}, "products": [],
            "matters": ["spring", "danbury"],
            "revenue": {"total": {"year": 2025}, "placed_share": 1.0, "unplaced": []},
            "sites": [site("spring", "Silver Spring, Maryland", 0.98, 0, link("api")),
                      site("danbury", "Danbury, Connecticut", 0.41, 0.41, link("fill", "only"),
                           link("device", "only"))]}
    lead, more = words.plants(page)
    assert lead == ("41% of United Therapeutics' 2025 revenue, $1.30bn, comes from Tyvaso DPI, its "
                    "finished dose made at only one plant: Danbury, Connecticut.")
    assert more == "Medicines bringing in 98% pass through Silver Spring, Maryland."


def test_each_product_counts_once_at_a_plant_however_many_steps_it_has_there(page):
    novato = _site(page("BMRN"), "novato-biomarin")
    steps = [l for l in novato["links"] if l["product"] == "Voxzogo"]
    assert len({l["step"] for l in steps}) == len(steps)
    assert novato["revenue"]["products"].count("Voxzogo") == 1
    assert novato["revenue"]["value"] <= 3_221.253e6


def test_sales_another_company_booked_are_shown_apart_and_not_in_the_share(page):
    """Amicus reported Pombiliti's 2025 sales. BioMarin bought it in April 2026."""
    got = page("BMRN")
    pombiliti = next(p for p in got["products"] if p["name"] == "Pombiliti")
    assert pombiliti["revenue"]["basis"] == "reported" and pombiliti["revenue"]["by"] == "Amicus"
    assert pombiliti["share"] is None and not pombiliti["inside"]
    placed = sum(v[1] for k, v in BMRN.items() if v[1] and k != 408)
    assert got["revenue"]["placed_share"] == pytest.approx(placed / 3221.253, abs=1e-6)
    assert [u["name"] for u in got["revenue"]["unplaced"]] == ["Roctavian"]


def test_a_product_filed_nowhere_by_line_takes_the_base_its_forecast_starts_from(page):
    pittsburgh = _site(page("KRYS"), "pittsburgh-krystal")["revenue"]
    assert pittsburgh["value"] == pytest.approx(389.13e6) and pittsburgh["share"] == 1.0
    vyjuvek = next(p for p in page("KRYS")["products"] if p["name"] == "Vyjuvek")["revenue"]
    assert (vyjuvek["year"], vyjuvek["basis"], vyjuvek["by"]) == (2025, "reported", "")


def test_a_years_pace_is_dated_by_its_own_year_and_is_no_share_of_the_last_one(page):
    """Caplyta's figure is 2026 at the pace so far. Its source names FY2025 as well, which is
    how 2026 run rates were once shown as 2025 sales."""
    got = page("JNJ")
    caplyta = next(p for p in got["products"] if p["name"] == "Caplyta")
    assert (caplyta["revenue"]["year"], caplyta["revenue"]["basis"]) == (2026, "pace")
    assert not caplyta["inside"] and caplyta["share"] is None
    plant = _site(got, "evionnaz-siegfried")["revenue"]
    assert plant["value"] == 0 and plant["share"] is None
    assert plant["size"] == pytest.approx(1427e6) and plant["unit"] == "USD"
    assert [(o["name"], o["year"], o["basis"]) for o in plant["others"]] == [
        ("Caplyta", 2026, "pace")]
    # A page read as of a past day has no pace to give: it was worked out this year.
    before = page("JNJ", as_of="2026-03-01")
    assert next(p for p in before["products"] if p["name"] == "Caplyta")["revenue"] is None


def test_a_row_that_counts_a_partners_sales_gives_the_companys_own_part(page, conn):
    """Bayer sells Eylea outside the US, and its sales are no part of Regeneron's revenue."""
    got = page("REGN")
    eylea = next(p for p in got["products"] if p["asset_id"] == 491)
    assert eylea["revenue"]["value"] == pytest.approx(1636.9e6)
    assert eylea["revenue"]["partner"] == "Bayer" and eylea["inside"]
    assert eylea["share"] == pytest.approx(1636.9 / 14342.9)
    assert got["revenue"]["placed_share"] == pytest.approx(1636.9 / 14342.9)
    # With no split on file it is shown whole and is nobody's share.
    reading = footprint.Reading(conn, TODAY)
    row = {"asset_id": 491, "fiscal_year": 2024, "value": 1441e6, "unit": "USD", "note": EYLEA_NOTE}
    assert reading._booked(row) == {"value": 1441e6, "unit": "USD", "year": 2024,
                                    "basis": "reported", "by": "it and Bayer", "partner": ""}


def test_a_row_of_the_companys_own_part_still_names_who_sells_the_rest(page, conn):
    """A row can hold the US sales alone. The page says "in the US", and who sells it elsewhere."""
    conn.execute("UPDATE asset_revenue SET value = 1636.9e6, note = ? WHERE asset_id = 491"
                 " AND fiscal_year = 2025 AND period = 'FY'", (EYLEA_HOME,))
    eylea = next(p for p in page("REGN")["products"] if p["asset_id"] == 491)
    assert eylea["revenue"]["value"] == pytest.approx(1636.9e6)
    assert eylea["revenue"]["partner"] == "Bayer" and eylea["inside"]
    assert eylea["share"] == pytest.approx(1636.9 / 14342.9)
    # Every row the register words so is read: one worded another way would pass for all sales.
    with (db.BACKEND_DIR.parent / "data" / "product_revenue.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle if not line.startswith("#")))
    named = [r for r in rows if "sells the rest of the world" in r["quote"]]
    assert not [(r["ticker"], r["brand"], r["period_end"]) for r in named
                if not footprint.HOME.search(r["quote"])]


def _by_press_alone(reading, site_id, product):
    """The same registers, with nothing better than trade press tying a medicine to a plant."""
    press = next(key for key, s in reading.sources.items() if s["kind"] == "press")
    for row in reading.links:
        if row["site_id"] == site_id and row["product"] == product:
            subject = f"link:{row['link_id']}"
            reading.evidence[subject] = [{**r, "source_id": press}
                                         for r in reading.evidence[subject]]


def test_what_is_surely_made_at_a_plant_leaves_the_weaker_ties_out(conn):
    """The page's evidence box draws a plant at what sources rated A or B tie to it."""
    reading = footprint.Reading(conn, TODAY)
    whole = reading.site("novato-biomarin", "BMRN")["revenue"]
    assert whole["firm"] is None                     # nothing weaker there, so nothing to say twice
    _by_press_alone(reading, "novato-biomarin", "Voxzogo")
    novato = reading.site("novato-biomarin", "BMRN")["revenue"]
    assert novato["value"] == whole["value"]
    assert novato["firm"]["value"] == pytest.approx(whole["value"] - 926.923e6)
    assert "Voxzogo" in novato["products"] and "Voxzogo" not in novato["firm"]["products"]


def test_a_plant_tied_to_its_medicines_by_trade_press_alone_says_so():
    def link(product, rating, value):
        return {"product": product, "mine": True, "counted": True, "rating": rating,
                "revenue": {"value": value}}
    both = {"links": [link("One", "D", 5), link("Two", "D", 3)]}
    assert words._by_word(both, ["One", "Two"]) == "Only trade press ties them to this plant."
    assert words._by_word(both, ["One"]) == "Only trade press ties it to this plant."
    most = {"links": [link("One", "D", 5), link("Two", "B", 3)]}
    assert words._by_word(most, ["One", "Two"]) == "Only trade press ties One to this plant."
    # A smaller medicine is marked on the plant's own card, and one better source is enough.
    few = {"links": [link("One", "B", 5), link("Two", "D", 3)]}
    backed = {"links": [link("One", "D", 5), link("One", "C", 5)]}
    assert words._by_word(few, ["One", "Two"]) == ""
    assert words._by_word(backed, ["One"]) == ""


def test_a_partners_sales_carry_no_share_of_the_companys_own(page):
    raritan = _site(page("LEGN"), "raritan-legend")["revenue"]
    assert raritan["value"] == pytest.approx(1_887e6)
    assert raritan["booked_by"] == "Johnson & Johnson" and raritan["share"] is None


def test_packing_testing_and_release_put_no_sales_on_a_plant(page):
    sites = {s["id"]: s for s in page("LEGN")["sites"]}
    for name in ("lancaster-eurofins", "rockville-bioreliance", "leiden-janssen"):
        assert sites[name]["revenue"]["size"] == 0, name
        ours = [l for l in sites[name]["links"] if l["product"] == "Carvykti"]
        assert ours and not any(l["counted"] for l in ours), name


def test_only_a_product_on_sale_counts(page):
    """Planned, trial and allowed uses are shown and never sized."""
    book = footprint.load()
    for row in book["links"]:
        if row["stage"] != "commercial":
            assert footprint.STAGES[row["stage"]]
    viking = page("VKTX")
    assert all(s["revenue"]["size"] == 0 for s in viking["sites"])
    assert viking["matters"] and viking["answers"]["plants"]["lead"].startswith("Viking has nothing on sale")


def _alike(tmp_path, n):
    """The registers with Vyjuvek made at ``n`` plants alike and nowhere else."""
    root = tmp_path / "alike"
    shutil.copytree(footprint.REGISTERS, root)
    book = footprint.load(root)
    ours = [r for r in book["links"] if r["product"] == "Vyjuvek" and r["stage"] == "commercial"]
    gone = {f"link:{r['link_id']}" for r in ours}
    known = {r["site_id"] for r in book["roles"] if r["ticker"] == "KRYS"}
    places = [s["site_id"] for s in book["sites"] if s["country"] == "US"
              and s["site_id"] not in known][:n]
    links = [{**ours[0], "link_id": f"{at}.vyjuvek.fill", "site_id": at, "step": "fill",
              "sole": "one_of_many", "note": ""} for at in places]
    backed = next(r for r in book["evidence"] if gone & set(r["subject"].split(";")))
    roles = [{**next(r for r in book["roles"] if r["ticker"] == "KRYS"), "site_id": at,
              "role_id": f"KRYS.{at}", "role": "contract"} for at in places]
    tables = {"links": [r for r in book["links"] if r not in ours] + links,
              "roles": book["roles"] + roles,
              "evidence": [{**r, "subject": ";".join(s for s in r["subject"].split(";")
                                                      if s not in gone)} for r in book["evidence"]
                           if set(r["subject"].split(";")) - gone]
              + [{**backed, "fields": "", "subject": f"link:{r['link_id']};role:KRYS.{r['site_id']}"}
                 for r in links]}
    for table, rows in tables.items():
        with open(root / f"{table}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    return root, places


def test_a_dose_made_at_many_plants_alike_rests_on_none_of_them(conn, tmp_path):
    """A scan's dose is made at the pharmacy nearest the patient. Each is lit, none is sized,
    and the medicine still counts as one whose plants are known."""
    root, places = _alike(tmp_path, 12)
    assert footprint_check.problems(footprint.load(root)) == []
    got = footprint.for_company(conn, "KRYS", as_of=TODAY, root=root)
    made = [s for s in got["sites"] if s["id"] in places]
    assert len(made) == 12 and all(s["revenue"]["size"] == 0 for s in made)
    assert made[0]["revenue"]["spread"] == [{"name": "Vyjuvek", "plants": 12}]
    vyjuvek = next(p for p in got["products"] if p["name"] == "Vyjuvek")
    assert vyjuvek["alike"] == 12 and vyjuvek["placed"]
    assert got["revenue"]["placed_share"] == 1.0
    assert got["answers"]["plants"]["lead"] == (
        "100% of Krystal Biotech's 2025 revenue, $389m, comes from Vyjuvek, which 12 plants "
        "each make for patients nearby.")


def test_a_few_plants_are_not_many(tmp_path):
    root, _ = _alike(tmp_path, 3)
    assert any("called one of many, and 3 plants are on file" in line
               for line in footprint_check.problems(footprint.load(root)))


def test_what_is_left_beside_a_spread_dose_is_said():
    top = {"id": "a", "place": "North Billerica, Massachusetts",
           "revenue": {"value": 4e8, "size": 4e8, "share": 0.27}, "links": []}
    scan = {"name": "Pylarify", "alike": 68, "inside": True, "share": 0.64,
            "revenue": {"value": 9.89e8, "unit": "USD", "year": 2025}}
    lead, more = words.plants({"name": "Lantheus", "researched": {"on": TODAY}, "matters": ["a"],
                               "sites": [top], "products": [scan]})
    assert lead == ("64% of Lantheus' 2025 revenue, $989m, comes from Pylarify, which 68 plants "
                    "each make for patients nearby.")
    assert more == ("Of the rest, North Billerica, Massachusetts matters most, with 27% of "
                    "revenue.")


def test_a_plant_lined_up_for_the_same_medicine_is_named_beside_the_one_that_makes_it(page):
    """Krystal's second plant is built and makes nothing for sale, so it carries no revenue and
    the answer still says it is there."""
    got = page("KRYS")
    assert got["answers"]["plants"]["lead"].endswith("comes from Vyjuvek, made in Pittsburgh, Pennsylvania.")
    assert got["answers"]["plants"]["more"].startswith(
        "No other plant on file does the same. One more plant is lined up: ASTRA, Coraopolis.")
    assert _site(got, "coraopolis-krystal")["revenue"]["size"] == 0


# --- how the opening lines say it -------------------------------------------------------------

@pytest.mark.parametrize("names, steps, said", [
    (["A"], {"api"}, "A, its active ingredient made in Tianjin"),
    (["A", "B"], {"fill", "device"}, "A and B, their finished doses made in Tianjin"),
    (["A", "B", "C", "D"], {"fill"}, "four medicines whose finished doses are made in Tianjin"),
    (["A"], {"api", "fill"}, "A, made in Tianjin"),
    (["A"], {"cells"}, "A, made in Tianjin"),
])
def test_a_plant_is_said_to_make_the_half_it_makes(names, steps, said):
    assert words._made(names, dict.fromkeys(names, steps), "in Tianjin") == said


def test_an_only_plant_is_said_with_the_half_it_makes():
    assert (words._made(["A"], {"A": {"fill"}}, "at only one plant: Tianjin")
            == "A, its finished dose made at only one plant: Tianjin")


@pytest.mark.parametrize("does, said", [
    ({"A": {"api"}}, "A, at least one of its active ingredients made in Ansan"),
    ({"A": {"api"}, "B": {"api"}},
     "A and B, each with at least one active ingredient made in Ansan"),
    ({"A": {"api"}, "B": {"api"}, "C": {"api"}, "D": {"api"}},
     "four medicines, each with at least one active ingredient made in Ansan"),
    ({"A": {"api", "fill"}}, "A, made partly in Ansan"),
    ({"A": {"api", "fill"}, "B": {"fill"}}, "A and B, made wholly or partly in Ansan"),
])
def test_a_plant_that_makes_one_of_several_ingredients_is_never_said_to_make_them_all(does, said):
    assert words._made(list(does), does, "in Ansan", {"A"}) == said


@pytest.mark.parametrize("note, names, of", [
    ("Emtricitabine, one of its three ingredients.", ["emtricitabine"], 3),
    ("Cobicistat, elvitegravir and emtricitabine, three of its four ingredients.",
     ["cobicistat", "elvitegravir", "emtricitabine"], 4),
    ("Ono holds the licence. Nivolumab, one of its two ingredients.", ["nivolumab"], 2),
    ("The US label does not say which of its two ingredients.", [], 2),
])
def test_a_rows_note_says_which_ingredients_the_plant_makes(note, names, of):
    assert words.part(note) == {"names": names, "of": of}


@pytest.mark.parametrize("note", [
    "", "Both of its ingredients.", "All three of its ingredients.", "Ono holds the licence.",
    "Lazertinib, the ingredient of Lazcluze."])
def test_a_row_that_says_nothing_of_the_kind_is_for_the_whole_step(note):
    assert words.part(note) is None


def test_each_ingredient_is_a_job_of_its_own():
    def row(site, step="api", names=None):
        return {"site": site, "step": step, "part": names if names is None else
                {"names": names, "of": 3}}

    rows = [row("ansan", names=["emtricitabine"]), row("edmonton"), row("linhai", names=[]),
            row("foster", step="fill")]
    words.jobs(rows)
    assert [set(r.get("jobs", ())) for r in rows] == [
        {"api:emtricitabine"}, {"api:", "api:emtricitabine", "api?linhai"}, {"api?linhai"}, set()]


@pytest.mark.parametrize("steps, said", [
    ({"A": {"fill": set()}}, "No other plant on file does the same."),
    ({"A": {"fill": {"x"}}}, "One other plant on file does the same."),
    ({"A": {"api": {"x", "y"}, "fill": {"x", "y"}}}, "Two other plants on file do the same."),
    ({"A": {"api": {"x"}, "fill": {"y"}}}, "Two other plants on file do the same between them."),
    ({"A": {"api": set(), "fill": {"x"}}}, "No other plant on file makes its active ingredient."),
    ({"A": {"fill": {"x"}}, "B": {"fill": {"y"}}}, "Other plants on file do the same for both."),
    ({"A": {"fill": {"x"}}, "B": {"fill": set()}, "C": {"fill": set()}},
     "Other plants on file do the same for one of the three."),
    ({"A": {"api": set(), "fill": {"x"}}, "B": {"fill": set()}},
     "Other plants on file do part of the work for one of the two, and all of it for none."),
    ({"A": {"fill": set()}, "B": {"fill": set()}},
     "No other plant on file does the same for any of them."),
    # One plant of a medicine with several active ingredients
    ({"A": {"api:emtricitabine": set(), "api:cobicistat": {"x"}}},
     "No other plant on file makes its emtricitabine."),
    ({"A": {"api:emtricitabine": {"x"}, "api:cobicistat": {"y"}}},
     "Two other plants on file do the same between them."),
    ({"A": {"api?a": set()}}, "No other plant on file is known to do the same."),
    ({"A": {"api?a": set()}, "B": {"api": {"x"}}},
     "Other plants on file are known to do the same for one of the two."),
])
def test_whether_another_plant_does_the_same_is_said(steps, said):
    """A plant that fills the dose is no stand-in for the one that makes its ingredient."""
    assert words._backup(steps) == said


def _held(name="Ionis", **over):
    """As much of a page as the opening lines read."""
    return {"name": name, "researched": {"on": TODAY}, "gaps": [], "products": [], "sites": [],
            "revenue": {"unplaced": []}, "by_country": [], "countries": [], **over}


def test_a_company_with_no_maker_on_file_says_what_is_not_known():
    plant = {"group": "own", "status": "operating", "links": []}
    page = _held(sites=[plant], gaps=["Its filings name no maker."],
                 revenue={"unplaced": [{"name": "Tryngolza"}]})
    assert words._nothing(page) == ("No plant on file is known to make what Ionis sells.",
                                    "Its filings name no maker.")
    page["revenue"]["unplaced"] = []
    assert words._nothing(page)[0] == (
        "No plant on file is known to make what Ionis hopes to sell.")
    plant["status"] = "closed"
    assert words._nothing(page)[0] == "No plant is on file for Ionis."


def test_who_will_make_a_first_medicine_is_said_no_more_surely_than_it_is_known():
    def plant(n, mark, group="contract", operator="Akeso"):
        return {"group": group, "operator": operator, "place": f"Town {n}", "country": "CN",
                "country_name": "China", "status": "operating", "links": [{
                    "mine": True, "stage": "planned", "step": "biologic", "market": ["US"],
                    "product": "Ivonescimab", "note": "By 2027.", "evidence": [{"mark": mark}]}]}
    says = lambda *sites: words._lined_up(_held("Summit", sites=list(sites)))
    assert says(plant(1, "judgement"), plant(2, "judgement")) == (
        "Summit has nothing on sale. Akeso is lined up to make Ivonescimab, at one or more of two "
        "plants on file.", "Both are in China.")
    assert says(plant(1, "reported"), plant(2, "reported"))[0] == (
        "Summit has nothing on sale. Two plants of Akeso are lined up to make Ivonescimab.")
    assert says(plant(1, "reported")) == (
        "Summit has nothing on sale. Akeso's plant in Town 1 is lined up to make the active "
        "ingredient of Ivonescimab.", "By 2027.")
    assert says(plant(1, "reported", "own", "Summit"))[0] == (
        "Summit has nothing on sale. Its own plant in Town 1 is lined up to make the active "
        "ingredient of Ivonescimab.")


def _plant(product, stage, step="cells", place="Newark, California", group="own", market=("US",)):
    return {"group": group, "operator": "Catalent", "place": place, "country": "US",
            "country_name": "United States", "status": "operating", "built": True, "links": [{
                "mine": True, "stage": stage, "step": step, "market": list(market), "note": "",
                "counted": stage == "commercial", "product": product, "evidence": [{"mark": ""}]}]}


def test_a_company_with_no_sales_at_a_plant_says_what_its_plants_do():
    """Trials only, sold by a partner, approved and not yet sold: none of them is the same as
    having no plant that makes what the company hopes to sell."""
    def says(sites, *countries, name="Allogene"):
        return words._unplaced(_held(name, sites=sites, gaps=["Not named."], countries=[
            {"kind": kind, "product": product, "name": place} for kind, product, place in countries]))

    trials = [_plant("ALLO-316", "clinical"), _plant("ALLO-329", "clinical")]
    assert says(trials[:1]) == ("Allogene has nothing on sale. Its own plant in Newark, California "
                                "makes ALLO-316 for trials.", "Not named.")
    assert says(trials)[0] == ("Allogene has nothing on sale. Two plants on file make ALLO-316 and "
                               "ALLO-329 for trials.")
    # A plant for trials is not the maker of an approved medicine.
    assert says(trials, ("cleared", "Kresladi", "United States"), name="Rocket")[0] == (
        "Kresladi is approved, and no plant on file is known to make it.")
    # A plant that already makes others for trials says so before what it is lined up for.
    both = _plant("CNTY-813", "planned")
    both["links"] += _plant("CNTY-101", "clinical")["links"] + _plant("CNTY-308", "clinical")["links"]
    assert says([both], name="Century")[0] == (
        "Century has nothing on sale. Its own plant in Newark, California makes CNTY-101 and "
        "CNTY-308 for trials, with CNTY-813 to follow.")
    # Sold in one place, and a plant lined up to make it for another.
    planned = [_plant("Kostaive", "planned", "biologic", "Madison, Wisconsin", "contract", ("EU",))]
    sold = ("sold", "Kostaive", "Japan")
    assert says(planned, sold, name="Arcturus")[0] == (
        "Kostaive is on sale in Japan. Catalent's plant in Madison, Wisconsin is lined up to make "
        "its active ingredient for the EU.")
    planned[0]["links"][0]["step"] = "vector"
    assert says(planned, sold, name="Arcturus")[0].endswith("is lined up to make it for the EU.")
    # On sale, made at a plant on file, and no sales figure to go with it.
    assert says([_plant("Ebvallo", "commercial")], ("sold", "Ebvallo", "France"), name="Atara") == (
        "One plant on file makes Ebvallo. Its sales are not on file.", "Not named.")
    # Signing off a batch is not making it.
    assert says([_plant("Ubeslo", "planned", "release")])[0] == (
        "No plant on file is known to make what Allogene hopes to sell.")


def test_two_plants_are_both_or_neither():
    page = _held("Kyverna", tariff={"status": "none", "countries": {}, "from": "", "until": ""},
                 sites=[{**_plant("KYV-101", "planned"), "fda": {"state": state}}
                        for state in ("NAI", "unknown")])
    page["tariff"]["countries"] = {"US": {"rate": 0.0}}
    assert words.standing(page)[0].startswith("Neither of Kyverna's two plants on file had")
    assert words.supply(page)[1] == "Both of its plants on file are in the US."


def test_a_date_carried_into_a_sentence_keeps_its_capitals():
    assert [words._lower(text) for text in ("Late 2027", "H1 2027", "Q3 2027", "2028")] == [
        "late 2027", "H1 2027", "Q3 2027", "2028"]


def test_a_supplier_in_china_is_said_to_make_what_it_makes():
    made = {"mine": True, "counted": True, "step": "api"}
    page = {"name": "Lantheus", "china": {"made": ["Pylarify"], "to_us": []}, "sites": []}
    site = {"group": "contract", "operator": "Asymchem", "links": [made]}
    assert words._there(page, [site]) == (
        "One Lantheus supplier is in China: Asymchem, which makes the active ingredient of "
        "Pylarify.")
    site["links"].append({**made, "step": "fill"})
    assert words._there(page, [site]).endswith("Asymchem, which makes Pylarify.")
    # One of a medicine's several active ingredients is never called the active ingredient of it.
    site["links"] = [made, {**made, "part": {"names": ["emtricitabine"], "of": 3}}]
    assert words._there(page, [site]).endswith(
        "Asymchem, which makes at least one active ingredient of Pylarify.")


def test_a_medicine_made_in_china_is_told_by_the_part_made_there(page):
    """Brinsupri's tablets are made in Canada, so nothing may read as all of it made there."""
    assert page("SNY")["answers"]["china"]["more"].endswith(
        "are in China, and the active ingredient of Brinsupri, sold in the US, is made there.")
    assert "are in China, and part or all of Akeega, " in page("JNJ")["answers"]["china"]["lead"]


# --- regulators ------------------------------------------------------------------------------

def test_one_plant_reaches_three_covered_companies(page):
    """Bloomington: two official action results, a warning letter and three rejections. Every
    company that uses it sees the same record and the same list of users."""
    seen = [_site(page(t), "bloomington-novo") for t in ("NVO", "REGN", "INCY")]
    for site in seen:
        assert [u["ticker"] for u in site["users"]] == [u["ticker"] for u in seen[0]["users"]]
        assert {"NVO", "REGN", "INCY"} <= {u["ticker"] for u in site["users"]}
        assert site["fda"]["state"] == "OAI" and site["fda"]["ended"] == "2026-04-24"
        assert "2025-07-14" in {h["ended"] for h in site["fda"]["history"] if h["result"] == "OAI"}
        kinds = [e["kind"] for e in site["events"]]
        assert kinds.count("rejection") == 3 and kinds.count("warning_letter") == 1


def test_no_inspection_listed_is_never_a_clean_record(page):
    for ticker in ("BMRN", "KRYS", "LEGN", "VKTX"):
        for site in page(ticker)["sites"]:
            if site["fda"] and not site["fda"]["history"]:
                assert site["fda"]["state"] in ("none", "unknown")
                assert "no action" not in site["fda"]["text"].lower()


def test_two_areas_on_one_day_read_as_the_worse(conn):
    reading = footprint.Reading(conn, TODAY)
    reading.inspections["1"] = [
        {"ended": "2026-01-01", "result": r, "area": a, "citations": ""}
        for r, a in (("NAI", "Drug Quality Assurance"), ("OAI", "Blood and Blood Products"))]
    assert reading.fda({"fei": "1"})["state"] == "OAI"


def test_a_plant_under_two_fda_numbers_is_read_under_both(conn):
    reading = footprint.Reading(conn, TODAY)
    for number, ended, result in (("1", "2026-01-01", "NAI"), ("2", "2026-05-01", "VAI")):
        reading.inspections[number] = [{"ended": ended, "result": result, "citations": "",
                                        "area": "Drug Quality Assurance"}]
    got = reading.fda({"fei": "1;2"})
    assert (got["state"], got["ended"], len(got["history"])) == ("VAI", "2026-05-01", 2)
    assert reading.fda({"fei": "1"})["state"] == "NAI"


def test_a_plant_only_a_licence_abroad_names_is_never_a_us_source(conn):
    """A Taiwan, Singapore or New Zealand licence shows who makes it, not what goes to the US."""
    reading = footprint.Reading(conn, TODAY)
    site = reading.site("novato-biomarin", "BMRN")
    row = next(l for l in site["links"] if l["counted"])

    def named(*markets):
        links = [{**row, "market": m.split(";")} for m in markets]
        found = reading.products("BMRN", [{**site, "links": links}])[0][0]
        return [k for k in ("us_named", "eu_only", "asia_only") if found[k]]
    assert named("Asia") == named("NZ") == named("Asia;NZ") == ["asia_only"]
    assert named("Asia", "EU") == named("EU;Asia") == ["eu_only"]
    assert named("NZ", "EU") == ["eu_only"]
    assert named("Asia", "EU", "US") == named("World;Asia") == named("US;NZ") == ["us_named"]


def test_a_medicine_two_companies_sell_is_listed_once_on_each_page(conn):
    """Dupixent is Sanofi's asset and Regeneron's, so a plant has a row for each of them."""
    reading = footprint.Reading(conn, TODAY)
    row = next(l for l in reading.links
               if l["site_id"] == "bloomington-novo" and l["ticker"] == "REGN")
    reading.links.append({**row, "ticker": "NVO", "asset_id": ""})

    def rows(ticker=None):
        return [l["mine"] for l in reading.site("bloomington-novo", ticker)["links"]
                if (l["product"], l["step"]) == (row["product"], row["step"])]
    assert rows("REGN") == rows("NVO") == [True]
    assert len(rows()) == 2 and rows("INCY") == [False, False]


# --- tariffs and projects --------------------------------------------------------------------

def test_a_tariff_is_a_rate_and_never_an_amount(page):
    got = page("BMRN")["tariff"]
    assert got["status"] == "none" and got["countries"]["IE"]["rate"] == 15.0
    assert got["countries"]["US"]["rate"] == 0.0
    text = " ".join([got["summary"], *page("BMRN")["answers"]["supply"].values()])
    assert "$" not in text


def test_a_day_before_the_tariff_says_so_and_names_no_rate(page):
    got = page("BMRN", as_of="2026-06-30")
    tariff = got["tariff"]
    assert (tariff["status"], tariff["countries"], tariff["rules"]) == ("before", {}, [])
    assert "until 29 September 2026" in tariff["summary"]
    assert got["answers"]["supply"]["lead"] == tariff["summary"]


@pytest.mark.parametrize("day", ["2024-12-31", "2026-06-30", "2026-12-20"])
def test_a_past_day_never_leads_to_a_site_it_did_not_know(page, day):
    """Sanofi's Modulus plant had an opening date on file before the plant itself was."""
    for _, ticker, _, _ in COMPANIES:
        got = page(ticker, as_of=day)
        named = {s for d in got["due"] for s in d["sites"]} | {c["site"] for c in got["changed"]}
        assert named | {p["site"] for p in got["projects"]} <= {s["id"] for s in got["sites"]}


def test_an_amount_printed_for_two_sites_is_counted_once():
    shared = {"ahead": True, "amount": 2e9, "currency": "USD", "due": "2029", "due_text": "2029"}
    got, _ = words.capacity({"name": "A", "researched": {}, "projects": [
        {**shared, "id": "one", "name": "One", "shared_with": "two"},
        {**shared, "id": "two", "name": "Two", "shared_with": "one"},
        {"ahead": True, "amount": 5e8, "currency": "USD", "due": "", "due_text": "", "id": "three",
         "name": "Three", "shared_with": ""}]})
    assert "$2.50bn announced" in got and got.startswith("Three projects")
    trio = [{**shared, "id": a, "name": a, "shared_with": ";".join({"one", "two", "three"} - {a})}
            for a in ("one", "two", "three")]
    assert "$2.00bn announced" in words.capacity({"name": "A", "researched": {}, "projects": trio})[0]


def _project(name, status, due="", text="No date given"):
    return {"id": name, "name": name, "status": status, "ahead": status in footprint.AHEAD,
            "leaving": status in footprint.LEAVING, "amount": None, "currency": "", "due": due,
            "due_text": text, "shared_with": ""}


@pytest.mark.parametrize("projects, lead, more", [
    ([_project("Exit from Elm", "closing", "2028-06", "By 30 June 2028")],
     "No new capacity is on file for A, and one site or line is closing.",
     "Exit from Elm, by 30 June 2028."),
    ([_project("Elm sale", "selling"), _project("Oak sale", "selling", "2027-09", "By September 2027"),
      _project("Ash closure", "closing", "2028", "In 2028")],
     "No new capacity is on file for A, and one site or line is closing and two are being sold.",
     "First: Oak sale, by September 2027."),
    ([_project("Ash plant", "construction", "2029", "2029"), _project("Elm sale", "selling")],
     "One project on file is not open yet: Ash plant.", "Due: 2029. One site is being sold."),
    ([_project("Elm plant", "sold"), _project("Oak plant", "cancelled")],
     "No new or changing capacity is on file for A.", ""),
])
def test_what_a_company_closes_or_sells_is_said_and_never_counted_as_new(projects, lead, more):
    page = {"name": "A", "researched": {"on": "2026-12-29"}, "projects": projects}
    assert words.capacity(page) == (lead, more)


def test_another_companys_project_says_whose_it_is(conn):
    """Two companies share many plants. A project belongs to one of them, and the map of the
    other draws it: argenx's once showed Regeneron's $3bn contract as if it were its own."""
    reading, seen = footprint.Reading(conn, TODAY), 0
    for ticker in sorted({c[1] for c in COMPANIES} & set(reading.coverage)):
        page = reading.company(ticker)
        assert all(p["whose"] == "" for p in page["projects"])
        for site in page["sites"]:
            owners = [p["whose"] for p in site["projects"]]
            assert owners == sorted(owners, key=bool)            # its own come first
            for p in site["projects"]:
                name = reading.names.get(p["ticker"], p["ticker"])
                assert p["whose"] == ("" if p["ticker"] == ticker else name)
                seen += p["ticker"] != ticker
    assert seen > 0


@pytest.mark.parametrize("owners, more", [
    ([], ""), ([""], ""),
    (["Lilly"], "The map shows Lilly's project at a plant it uses."),
    (["Lilly", "Lilly", ""], "The map shows Lilly's projects at two plants it uses."),
    (["Lilly", "Novartis"], "The map shows other companies' projects at two plants it uses."),
    (["Lilly;Novartis"], "The map shows other companies' projects at a plant it uses."),
    (["Lilly;Lilly"], "The map shows Lilly's projects at a plant it uses."),
])
def test_a_company_that_builds_nothing_says_whose_projects_the_map_shows(owners, more):
    sites = [{"projects": [{"whose": name} for name in names.split(";")]} for names in owners]
    page = {"name": "A", "researched": {"on": "2026-12-29"}, "projects": [],
            "sites": [{"projects": []}] + sites}
    assert words.capacity(page) == ("No new or changing capacity is on file for A.", more)


def test_a_date_that_has_passed_is_never_the_next_one():
    page = {"name": "A", "researched": {"on": "2026-12-29"}, "as_of": "2026-12-29", "projects": [
        _project("Elm plant", "built", "2025-12", "Due to run by the end of 2025"),
        _project("Oak plant", "announced", "2032", "2032")]}
    lead, more = words.capacity(page)
    assert lead == "Two projects on file are not open yet."
    assert more == ("Next due: Oak plant, 2032. One was due earlier, and no source read says it "
                    "is open.")
    page["projects"][1] = _project("Oak plant", "announced")
    assert words.capacity(page)[1] == "One was due earlier, and no source read says it is open."


def test_a_sale_ahead_is_due_under_its_own_name(page):
    got = page("SNY")
    due = {d["title"]: d["when"] for d in got["due"] if d["kind"] == "project"}
    assert due["Sale of the Jurong plant"].startswith("By the third quarter of 2027")
    named = {p["name"]: p["ahead"] for p in got["projects"]}
    for title in due:                               # an opening is "due", a sale is itself
        assert named.get(title) is False or named[title.removesuffix(" due")]


@pytest.fixture
def ahead(conn, page):
    """A company's decisions ahead, with these rows in the book's calendar."""
    def read(ticker, *rows):
        key = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()["id"]
        conn.executemany(
            "INSERT INTO catalysts (company_id, asset_id, title, expected_date, date_confidence,"
            "                       guided_date, guided_confidence, catalyst_type)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'PDUFA')", [(key, *row) for row in rows])
        got = page(ticker)
        return got, [d for d in got["due"] if d["kind"] == "decision" and d["from"] == "calendar"]
    yield read
    conn.rollback()


def test_every_decision_ahead_is_on_the_page_whether_or_not_its_plant_is_on_file(ahead):
    day = "confirmed"
    got, due = ahead(
        "BMRN", (51, "Kuvan PDUFA, phenylketonuria", "2027-03-01", day, None, None),
        (None, "vosoritide (\"BMN 111\") PDUFA, treatment of idiopathic short stature",
         "2027-04-01", day, None, None),
        (None, "mRNA-1010 decision, influenza", "2027-05-01", day, None, None),
        (None, "Oldazol PDUFA, asthma", "2026-12-01", day, None, None),     # gone by
        (491, "Eylea Hd PDUFA, retinal vein occlusion", "2027-06-01", day, None, None))
    # The last is Regeneron's medicine, so a row that gives it to BioMarin is a mistake.
    assert [(d["product"], d["key"], bool(d["sites"])) for d in due] == [
        ("Kuvan", "51", True), ("Vosoritide", "", False), ("mRNA-1010", "", False)]
    assert not any("when" in d for d in due)        # each is a day
    assert got["gaps"][-1] == ("FDA decisions are due on medicines whose plants are not on file: "
                               "Vosoritide (by 1 April 2027) and mRNA-1010 (by 1 May 2027).")


def test_a_period_is_not_shown_as_a_day(ahead):
    _, due = ahead(
        "BMRN", (51, "Kuvan PDUFA, one", "2027-02-28", "month", None, None),
        (51, "Kuvan PDUFA, two", "2027-03-01", "confirmed", "2027-06-30", "quarter"),
        (51, "Kuvan PDUFA, three", "2027-03-01", "month", "2027-07-15", "confirmed"),
        (51, "Kuvan PDUFA, four", "2027-12-31", "half", None, None))
    assert [(d["date"], d.get("when")) for d in due] == [
        ("2027-02-28", "Feb 2027"), ("2027-06-30", "Q2 2027"), ("2027-07-15", None),
        ("2027-12-31", "H2 2027")]


def test_a_decision_is_said_once_and_finds_a_row_kept_for_two_brands(ahead, monkeypatch):
    # Atara's is in the registers and in the calendar under another name, and the book holds
    # the medicine under neither.
    got, due = ahead("ATRA", (None, "Tab-cel PDUFA, a rare lymphoma", "2027-03-31", "confirmed",
                              None, None))
    assert not due and [d["product"] for d in got["due"]] == ["Ebvallo"]
    assert not any("decision is due" in g for g in got["gaps"])
    # The registers keep one row for a medicine's two brands, and the book an entry for each.
    real = footprint.load
    monkeypatch.setattr(footprint, "load", lambda *a: {
        k: [{**r, "product": "Vimizim / Vimizim Sub"} if r.get("asset_id") == "638" else r
            for r in rows] for k, rows in real(*a).items()})
    got, due = ahead("BMRN", (None, "Vimizim Sub PDUFA, Morquio syndrome", "2027-04-01",
                              "confirmed", None, None))
    assert [(d["product"], d["key"]) for d in due] == [("Vimizim / Vimizim Sub", "638")]
    assert "novato-biomarin" in due[0]["sites"]


def test_a_plant_that_makes_it_for_china_is_not_the_one_fda_decides_on(ahead, monkeypatch):
    real = footprint.load
    monkeypatch.setattr(footprint, "load", lambda *a: {
        k: [{**r, "market": "China"} if k == "links" and r["asset_id"] == "638" else r
            for r in rows] for k, rows in real(*a).items()})
    got, due = ahead("BMRN", (638, "Vimizim PDUFA, Morquio syndrome", "2027-04-01", "confirmed",
                              None, None))
    assert [d["sites"] for d in due] == [[]]
    assert got["gaps"][-1].endswith("not on file: Vimizim (by 1 April 2027).")
    vimizim = next(p for p in got["products"] if p["name"] == "Vimizim")
    assert not (vimizim["asia_only"] or vimizim["us_named"] or vimizim["eu_only"])
    assert next(m["say"] for m in got["chain"]["medicines"] if m["name"] == "Vimizim").endswith(
        "for China. FDA decides by 1 Apr 2027, and no plant for the US is on file.")


def test_another_companys_rejection_is_told_as_news_of_the_plant(page):
    told = {t: [c["title"] for c in page(t)["changed"] if "Zynyz" in c["title"]]
            for t in ("INCY", "REGN")}
    assert told == {"INCY": ["FDA rejected Zynyz in lung cancer"],
                    "REGN": ["Bloomington: FDA rejected Zynyz in lung cancer"]}


def test_every_project_state_has_a_mark_on_the_map():
    source = (footprint.ROOT / "frontend/components/footprint/core.js").read_text("utf-8")
    drawn = source.split("PROJECT_FILL = {", 1)[1].split("}", 1)[0]
    fills = dict(part.strip().split(": ") for part in drawn.split(",") if part.strip())
    assert set(fills) == set(footprint.PROJECT_STATUS)
    assert not [s for s in footprint.LEAVING if fills[s] != '"cross"']


# --- an earlier date, and the routes ---------------------------------------------------------

def test_an_earlier_date_knows_nothing_published_after_it(page):
    was = page("BMRN", as_of="2025-12-31")
    assert was["past"] and footprint.PAST_LIMIT in was["limits"]
    for site in was["sites"]:
        for entry in site["evidence"]:
            assert entry["dated"] <= "2025-12-31"
        for entry in (site["fda"] or {"history": []})["history"]:
            assert entry["ended"] <= "2025-12-31"
    assert was["revenue"]["total"] is None          # 2025's figures were not out yet
    assert not was["values"]["loaded"]
    assert "after this date" in was["answers"]["supply"]["lead"]


def test_three_plants_with_official_results_are_named_by_town():
    """Two read well as "Bloomington, Indiana and Halle, Germany". Three make a list of commas."""
    def site(city, region):
        return {"group": "contract", "status": "operating", "built": True, "city": city,
                "place": f"{city}, {region}", "fda": {"state": "OAI"}}
    three = [site("Bloomington", "Indiana"), site("Halle", "Germany"), site("Incheon", "South Korea")]
    said = [words.standing({"name": "A", "researched": {}, "sites": three[:n]})[0] for n in (2, 3)]
    assert said[0].endswith("latest inspection: Bloomington, Indiana and Halle, Germany.")
    assert said[1].endswith("latest inspection: Bloomington, Halle and Incheon.")


def _unread(tmp_path, *tickers):
    """The registers as they stood before these companies were researched."""
    root = tmp_path / "unread"
    shutil.copytree(footprint.REGISTERS, root)
    lines = (root / "coverage.csv").read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if line.split(",")[0] not in tickers]
    assert len(kept) == len(lines) - len(tickers)
    (root / "coverage.csv").write_text("".join(kept), encoding="utf-8")
    return root


def test_a_company_nobody_has_researched_says_so(page, tmp_path):
    unread = page("ZZNR")
    assert unread["researched"] is None and unread["sites"] == []
    told = unread["answers"]
    assert {told[view]["lead"] for view in ("plants", "fda", "supply", "capacity")} == {
        "No site research has been done for Unread yet."}
    assert told["china"]["lead"] == "Nothing has been read on what rests on China for Unread."
    assert told["trials"]["lead"] == "No active trial is on file for Unread."
    root = _unread(tmp_path, "NVO", "REGN")
    novo = page("NVO", root=root)
    assert novo["researched"] is None and novo["sites"]
    assert "came up while others were researched" in novo["answers"]["plants"]["more"]
    # A result on a plant that came up by the way is told, and so is that it is not all of them.
    regeneron = page("REGN", root=root)["answers"]["fda"]
    assert "Bloomington, Indiana" in regeneron["lead"] or "serious findings" in regeneron["lead"]
    assert "has not been researched yet" in regeneron["more"]


def test_every_sentence_keeps_the_house_style(page):
    for ticker in ("BMRN", "KRYS", "VKTX", "LEGN", "NVO", "REGN", "INCY", "ZZNR"):
        said = page(ticker)["answers"].values()
        for text in [t["lead"] for t in said] + [t["more"] for t in said if t["more"]]:
            assert text.endswith(".") and "\u2014" not in text and "  " not in text
            assert not any(w in text.lower() for w in ("additionally", "highlight", "pivotal"))


def test_the_routes_answer_and_are_never_cached(path, monkeypatch):
    from fastapi.testclient import TestClient

    import main
    monkeypatch.setattr(db, "DB_PATH", path)
    client = TestClient(main.app)
    assert client.get("/companies/bmrn/footprint").json()["ticker"] == "BMRN"
    assert client.get("/companies/ZZZZ/footprint").status_code == 404
    assert client.get("/companies/BMRN/footprint?as_of=soon").status_code == 400
    site = client.get("/sites/bloomington-novo").json()
    assert {"NVO", "REGN", "INCY"} <= {u["ticker"] for u in site["site"]["users"]}
    assert client.get("/sites/atlantis").status_code == 404
    assert not response_cache.cacheable("/companies/BMRN/footprint", "")
    assert not response_cache.cacheable("/sites/bloomington-novo", "")


def test_a_corrected_site_revalues_nothing():
    """The registers sit outside the folder whose newest file stamps every valuation, and
    no module but the API's and Book and data's reads them."""
    assert response_cache.DATA_DIR not in footprint.REGISTERS.parents
    readers = [p.name for p in db.BACKEND_DIR.glob("*.py")
               if "import footprint" in p.read_text(encoding="utf-8")
               or "from footprint" in p.read_text(encoding="utf-8")]
    assert sorted(name for name in readers if not name.startswith("footprint")) == [
        "book_data.py", "main.py"]
