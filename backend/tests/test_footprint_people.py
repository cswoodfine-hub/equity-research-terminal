"""The Footprint tab's people and sales: which countries each figure is drawn on, what the page
says of them, and what the check refuses in the rows behind them.
"""

import csv
import json
import pathlib
import shutil

import pytest

import footprint
import footprint_check
import footprint_views as views
import footprint_words as words
from footprint_places import COUNTRIES, GROUPS
from test_footprint import conn, page, path  # noqa: F401  the small book and its pages

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUTLINES = ROOT / "frontend" / "components" / "footprint" / "vendor"


def _row(key, area="", covers="", **more):
    return {"id": key, "area": area, "covers": covers, **more}


# --- the countries a region covers --------------------------------------------------------------

def test_every_country_is_in_one_group_and_on_the_map():
    grouped = [c for codes in GROUPS.values() for c in codes.split()]
    assert sorted(grouped) == sorted(COUNTRIES)
    numbers = [number for number, _ in COUNTRIES.values()]
    assert len(set(numbers)) == len(numbers)
    shapes = json.loads((OUTLINES / "countries-50m.json").read_text(encoding="utf-8"))
    drawn = {str(g.get("id")).zfill(3) for g in shapes["objects"]["countries"]["geometries"]}
    assert set(numbers) <= drawn
    # What the map draws and no figure can be laid on: Antarctica and four groups of islands.
    assert drawn - set(numbers) - {"None"} == {"010", "304", "239", "334", "260"}


def test_a_country_with_a_figure_of_its_own_is_left_out_of_the_region_round_it():
    drawn = views.spread([_row("eu", covers="europe"), _row("de", "DE"), _row("us", "US"),
                          _row("row", covers="rest")])
    assert drawn["de"] == {"DE"} and "DE" not in drawn["eu"] and "FR" in drawn["eu"]
    assert "BR" in drawn["row"] and not drawn["row"] & (drawn["eu"] | drawn["us"] | drawn["de"])
    assert set().union(*drawn.values()) == set(COUNTRIES)


def test_puerto_rico_goes_with_the_us_unless_a_company_counts_it_elsewhere():
    assert views.spread([_row("us", "US")])["us"] == {"US", "PR"}
    apart = views.spread([_row("us", "US"), _row("out", covers="rest;PR")])
    assert apart["us"] == {"US"} and "PR" in apart["out"]
    named = views.spread([_row("us", "US"), _row("pr", "PR")])
    assert named == {"us": {"US"}, "pr": {"PR"}}


def test_a_figure_with_no_place_is_drawn_nowhere():
    drawn = views.spread([_row("us", "US"), _row("royalty", covers="none")])
    assert drawn["royalty"] == set()


def test_no_country_is_shaded_twice_for_any_company():
    book = footprint.load()
    parts = {}
    for row in book["by_country"]:
        if row["of"] and row["value"]:
            parts.setdefault(row["of"], []).append({**row, "id": row["fact_id"]})
    assert len(parts) > 60
    for of, rows in parts.items():
        drawn = [c for codes in views.spread(rows).values() for c in codes]
        assert len(drawn) == len(set(drawn)), of
        assert all(codes or "none" in r["covers"] or not float(r["value"])
                   for r, codes in zip(rows, views.spread(rows).values())), of


# --- what a page is given -----------------------------------------------------------------------

def test_a_page_has_one_total_a_measure_and_opens_on_one_it_can_shade(page):
    got = page("BMRN")
    rows = {r["id"]: r for r in got["by_country"]}
    assert [m["key"] for m in got["people"]["measures"]] == ["sales", "staff"]
    assert got["people"]["first"] == "sales" and got["views"][-1] == "people"
    sales, staff = got["people"]["measures"]
    assert rows[sales["total"]]["value"] == 2757551000 and sales["unsaid"] == ["bmrn-sales-cn"]
    assert rows["bmrn-sales-cn"]["note"] and rows["bmrn-sales-cn"]["share"] is None
    # What it books from a partner is in its sales and on no country.
    assert next(r["at"] for r in sales["rows"] if r["id"] == "bmrn-sales-sanofi") == []
    assert [r["id"] for r in sales["rows"] if r["rest"]] == ["bmrn-sales-row"]
    assert sum(rows[r["id"]]["share"] for r in sales["rows"]) == pytest.approx(1)
    assert sum(rows[r["id"]]["share"] for r in staff["rows"]) == pytest.approx(1)
    names = got["people"]["names"]
    assert names["840"] == ["US", "United States"] and names["630"] == ["PR", "Puerto Rico"]
    assert {n for m in (sales, staff) for r in m["rows"] for n in r["at"]} == set(names)


def test_a_company_that_gives_no_split_is_shaded_by_nothing_and_says_so(page):
    got = page("KRYS")
    staff = next(m for m in got["people"]["measures"] if m["key"] == "staff")
    assert staff["rows"] == [] and got["people"]["first"] == "sales"
    got = page("VKTX")                               # nothing on sale, and staff in one number
    assert [(m["key"], m["rows"]) for m in got["people"]["measures"]] == [("staff", [])]
    assert got["people"]["names"] == {} and got["views"][-1] == "people"
    assert "people" not in page("ZZNR")["views"]     # nobody has read its filings yet


def test_the_newest_total_with_a_split_is_the_one_drawn():
    def row(key, area, of="", share=None, as_of="2025-12-31", covers=""):
        return {"id": key, "what": "staff", "area": area, "of": of, "share": share,
                "as_of": as_of, "covers": covers}
    rows = [row("new", "*", as_of="2026-11-10"), row("new-cn", "CN", "new"),
            row("old", "*"), row("old-us", "US", "old", 0.6), row("old-row", "", "old", 0.4,
                                                                covers="rest")]
    got = views.people({"by_country": rows})
    assert got["measures"][0]["total"] == "old" and got["measures"][0]["unsaid"] == []
    bare = views.people({"by_country": rows[:2]})
    assert (bare["measures"][0]["total"], bare["measures"][0]["unsaid"]) == ("new", ["new-cn"])
    assert views.people({"by_country": []}) == {"measures": [], "first": "sales", "names": {}}


# --- what the page says ---------------------------------------------------------------------------

@pytest.mark.parametrize("ticker,lead,more", [
    ("BMRN", "The US brings in 35% of BioMarin's sales, Europe 32%, Latin America 11% and the rest "
             "of the world 17%.",
     "BioMarin had 3,221 employees at the end of 2025, 63% of them in the US and Canada."),
    ("KRYS", "The US brings in 76% of Krystal Biotech's sales, Europe 17% and Japan 7%.",
     "Krystal Biotech had 295 employees on 11 February 2026."),
    ("LEGN", "The US brings in 67% of Legend Biotech's sales and other countries 33%.",
     "Legend Biotech had about 3,300 employees on 10 November 2026."),
    ("VKTX", "Viking has nothing on sale and had 74 employees on 30 September 2026.",
     "It gives no split of its staff by country.")])
def test_the_opening_lines_say_where_it_earns_and_employs(page, ticker, lead, more):
    assert page(ticker)["answers"]["people"] == {"lead": lead, "more": more}


def _told(sales=(), staff=(), sales_total=None, staff_total=None, sold="sold"):
    """The two lines for a company with these parts: (label, share, covers, and any note)."""
    rows = []
    for what, unit, total, parts in (("sales", "USD", sales_total, sales),
                                     ("staff", "people", staff_total, staff)):
        if total is None:
            continue
        rows.append({"id": what, "what": what, "area": "*", "of": "", "covers": "", "share": None,
                     "label": "All countries", "value": total, "unit": unit, "stated": "",
                     "as_of": "2025-12-31", "period": "Year 2025", "note": ""})
        rows += [{"id": f"{what}-{n}", "what": what, "area": "", "of": what, "covers": covers,
                  "share": share, "label": label, "value": share * total, "unit": unit,
                  "stated": "", "as_of": "2025-12-31", "period": "Year 2025", "note": "".join(note)}
                 for n, (label, share, covers, *note) in enumerate(parts)]
    rows.sort(key=lambda r: (r["what"], r["area"] != "*", -r["value"]))
    book = {"name": "Vertex", "by_country": rows, "products": [], "sites": [], "countries": []}
    book["people"] = views.people(book)
    if sold == "sold":
        book["products"] = [{"name": "Trikafta", "revenue": {"value": 1}, "sites": [],
                             "company": {"value": 1}}]
    return words.people(book)


def test_what_is_left_of_the_world_comes_last_and_is_never_the_place_with_most_staff():
    split = [("Rest of world", 0.6, "rest"), ("United States", 0.3, "US"), ("Japan", 0.1, "JP")]
    lead, more = _told(split, split, 2e9, 1000)
    assert lead == ("The US brings in 30% of Vertex's sales, Japan 10% and the rest of the "
                    "world 60%.")
    assert more == "Vertex had 1,000 employees at the end of 2025, 30% of them in the US."


def test_what_is_left_of_the_world_is_said_only_with_every_place_it_leaves_out():
    five = [("United States", 0.6, "US"), ("Europe", 0.2, "europe"), ("Rest of world", 0.12, "rest"),
            ("China", 0.05, "CN"), ("Japan", 0.03, "JP")]
    assert _told(five, sales_total=2e9)[0] == (
        "The US brings in 60% of Vertex's sales, Europe 20%, China 5%, Japan 3% and the rest of the "
        "world 12%.")
    # A sixth place makes too long a sentence, so what is left waits for the panel.
    six = five[:4] + [("Japan", 0.025, "JP"), ("Canada", 0.005, "CA")]
    assert _told(six, sales_total=2e9)[0] == (
        "The US brings in 60% of Vertex's sales, Europe 20% and China 5%.")


def test_a_region_counted_without_some_of_its_countries_says_which():
    split = [("United States", 0.5, "US"), ("Rest of Europe", 0.3, "europe", "Germany and "
             "Switzerland are counted apart."), ("Rest of North America", 0.2, "north-america",
             "The US is counted apart. Worked out from the lines beside it.")]
    assert _told(split, sales_total=2e9)[0] == (
        "The US brings in 50% of Vertex's sales, Europe outside Germany and Switzerland 30% and "
        "North America outside the US 20%.")
    split[1] = ("Rest of Europe", 0.3, "europe")
    assert "sales, the rest of Europe 30%" in _told(split, sales_total=2e9)[0]


def test_a_total_with_no_split_is_said_to_have_none():
    assert _told(sales_total=2e9, staff_total=1000) == (
        "Vertex's sales were $2.00bn in 2025, with no split by country.",
        "Vertex had 1,000 employees at the end of 2025.")
    assert _told([("United States", 1.0, "US")], sales_total=2e9)[0] == (
        "All of Vertex's sales are made in the US.")
    assert _told(sales_total=2e9)[1] == "No staff count is on file for Vertex."


def test_the_people_sentences_keep_the_house_style(page):
    for ticker in ("BMRN", "KRYS", "LEGN", "VKTX", "JNJ", "REGN", "INCY", "NVO", "SNY"):
        for text in filter(None, page(ticker)["answers"]["people"].values()):
            assert text.endswith(".") and "  " not in text and "None" not in text
            assert not {"\u2014", "\u2013", "{", "*"} & set(text)


# --- what the check refuses -----------------------------------------------------------------------

def _said(tmp_path, edits, drop=()):
    """The check's answer to a copy of the registers with rows by country changed, and the
    evidence for the subjects in ``drop`` taken out."""
    root = tmp_path / "footprint"
    shutil.copytree(footprint.REGISTERS, root)
    for name, change in (("by_country", lambda r: r.update(edits.get(r["fact_id"], {}))),
                         ("evidence", None)):
        with open(root / f"{name}.csv", newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        if change:
            for row in rows:
                change(row)
        else:
            rows = [r for r in rows if (r["subject"], r["fields"]) not in drop]
        with open(root / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    return footprint_check.problems(footprint.load(root))


@pytest.mark.parametrize("edits,said", [
    ({"bmrn-sales-eu": {"covers": "europe;atlantis"}}, "covers atlantis"),
    ({"bmrn-sales-eu": {"covers": ""}}, "does not say which countries it covers"),
    ({"bmrn-sales-sanofi": {"covers": "none;rest"}}, "does not say which countries it covers"),
    ({"bmrn-sales-la": {"covers": "latin-america;europe"}}, "two of its parts cover"),
    ({"bmrn-sales-la": {"covers": "rest"}}, "two of its parts cover"),
    ({"bmrn-sales-us": {"value": "9000000000"}}, "more than it"),
    ({"bmrn-sales-eu": {"what": "sails"}}, "what is sails")])
def test_a_region_nobody_can_draw_or_drawn_twice_is_caught(tmp_path, edits, said):
    assert any(said in line for line in _said(tmp_path, edits))


def test_a_line_of_a_table_rests_on_the_table_and_on_nothing_less(tmp_path):
    total = "area:azn-tax-all"
    assert not [r for r in footprint.load()["evidence"] if r["subject"] == "area:azn-tax-se"]
    said = _said(tmp_path, {}, drop={(total, "parts")})
    assert "area:azn-tax-se: nothing backs it" in said


def test_a_line_with_no_evidence_is_never_on_a_page(conn, tmp_path):
    root = tmp_path / "footprint"
    shutil.copytree(footprint.REGISTERS, root)
    text = (root / "evidence.csv").read_text(encoding="utf-8").splitlines(keepends=True)
    (root / "evidence.csv").write_text("".join(
        line for line in text if not line.startswith("area:bmrn-sales-eu,")), encoding="utf-8")
    had = {r["id"] for r in footprint.for_company(conn, "BMRN")["by_country"]}
    left = {r["id"] for r in footprint.for_company(conn, "BMRN", root=root)["by_country"]}
    assert had - left == {"bmrn-sales-eu"}
