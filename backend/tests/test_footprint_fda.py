"""FDA's saved files read against the plants on file: invented plants, in the workbooks' shape."""

import csv
import datetime as dt
import io
import zipfile

import openpyxl
import pytest

import footprint
import footprint_fda as fda

TODAY = dt.date(2027, 1, 20)
OAI, VAI, NAI = ("Official Action Indicated (OAI)", "Voluntary Action Indicated (VAI)",
                 "No Action Indicated (NAI)")
DRUGS = "Drug Quality Assurance"


def _book(path, head, *rows):
    book = openpyxl.Workbook()
    book.active.append(head)
    for row in rows:
        book.active.append(row)
    book.save(path)


@pytest.fixture
def folder(tmp_path):
    """The four files, dates held each way FDA's files have held them."""
    _book(tmp_path / fda.INSPECTIONS,
          ["FEI Number", "Legal Name", "Inspection ID", "Inspection End Date", "Classification",
           "Project Area"],
          [100, "MILL", 11, dt.datetime(2026, 11, 2), OAI, DRUGS],
          [100, "MILL", 12, "03/14/2025", NAI, DRUGS],                          # on file, unchanged
          [100, "MILL", 13, 46082, VAI, DRUGS],                                 # on file as NAI
          [100, "MILL", 14, "06/01/2026", VAI, "Bioresearch Monitoring"],       # not about making
          [999, "SOMEBODY ELSE", 15, "06/02/2026", OAI, DRUGS])
    _book(tmp_path / fda.CITATIONS,
          ["Inspection ID", "Program Area", "Act/CFR Number", "Short Description"],
          [11, "Drugs", "21 CFR 211.192", "Investigations"],
          [11, "Drugs", "21 CFR 211.192", "Investigations"],
          [11, "Drugs", "21 CFR 211.113(b)", "Sterile gowning"],
          [11, "Foods", "21 CFR 117", "Pests"],
          [15, "Drugs", "21 CFR 211.22", "Quality unit"])
    _book(tmp_path / fda.ACTIONS, ["FEI Number", "Action Type", "Action Taken Date"],
          [100, "Warning Letter", "12/03/2026"], [100, "Warning Letter", "08/01/2026"],
          [100, "Import Alert", "12/04/2026"], [999, "Warning Letter", "12/05/2026"])
    text = "FEI_NUMBER\tFIRM_NAME\tCONTACT_NAME\tCONTACT_EMAIL\tEXPIRATION_DATE\n"
    text += "0000100\tMILL\tA PERSON\tperson@mill.example\t12/31/2026\n"
    text += "200\tQUAY\tB PERSON\tperson@quay.example\t12/31/2026\n200\tQUAY\t\t\t12/31/2027\n"
    with zipfile.ZipFile(tmp_path / fda.REGISTER, "w") as out:
        out.writestr("drls_reg.txt", text.encode("latin-1"))
    return tmp_path


def _held(key, ended, result, citations=""):
    return {"inspection_id": key, "fei": "100", "ended": ended, "result": result, "area": DRUGS,
            "citations": citations, "source_id": "fda-inspections"}


@pytest.fixture
def book():
    def link(site, market, stage="commercial"):
        return {"site_id": site, "stage": stage, "step": "fill", "market": market, "until": ""}
    return {"sites": [{"site_id": "mill", "name": "The Mill", "fei": "100"},
                      {"site_id": "quay", "name": "The Quay", "fei": "200;201"},
                      {"site_id": "bay", "name": "The Bay", "fei": "300"},
                      {"site_id": "lab", "name": "The Lab", "fei": "400"}],
            "links": [link("mill", "US"), link("quay", "World"), link("bay", "EU"),
                      link("lab", "US", "clinical")],
            "inspections": [_held("12-drug-quality-assurance", "2025-03-14", "NAI"),
                            _held("13-drug-quality-assurance", "2026-03-01", "NAI")],
            "upkeep": [{"check_id": "fda-inspections", "done": "2026-12-28"}]}


def test_new_and_changed_inspections_are_told_from_the_ones_on_file(folder, book):
    got = fda.news(folder, book, TODAY)
    assert got["new"] == [_held(
        "11-drug-quality-assurance", "2026-11-02", "OAI",
        "21 CFR 211.192 Investigations | 21 CFR 211.113(b) Sterile gowning")]
    assert [(was["result"], now["result"], now["ended"]) for was, now in got["changed"]] == [
        ("NAI", "VAI", "2026-03-01")]


def test_a_letter_is_new_for_as_long_as_fda_may_have_taken_to_post_it(folder, book):
    # Read last on 28 December: August's letter had been there to read, December's may not have.
    assert fda.news(folder, book, TODAY)["letters"] == [("2026-12-03", "100")]


def test_only_a_plant_that_ships_to_the_us_is_missed_from_fdas_register(folder, book):
    assert fda.news(folder, book, TODAY)["gone"] == ["100"]
    assert fda.news(folder, book, dt.date(2026, 12, 31))["gone"] == []


def test_no_name_or_address_is_taken_from_fdas_register(folder, monkeypatch):
    seen = fda.registered(folder)
    assert seen == {"100": "2026-12-31", "200": "2027-12-31"}
    assert "PERSON" not in repr(seen) and "@" not in repr(seen)


def test_a_file_that_was_not_saved_says_nothing(tmp_path, book):
    got = fda.news(tmp_path, book, TODAY)
    assert (got["new"], got["changed"], got["letters"], got["gone"]) == ([], [], [], [])


@pytest.mark.parametrize("held, day", [
    (dt.datetime(2026, 3, 1), "2026-03-01"), (46082, "2026-03-01"), ("46082.0", "2026-03-01"),
    ("3/1/2026", "2026-03-01"), ("2026-03-01", "2026-03-01")])
def test_a_date_is_read_however_the_workbook_holds_it(held, day):
    assert fda._day(held) == day


def test_a_date_it_cannot_read_is_an_error_and_not_a_guess():
    with pytest.raises(ValueError):
        fda._day("March")


def test_writing_corrects_a_line_in_place_and_adds_the_new_one(folder, book, tmp_path):
    root = tmp_path / "registers"
    root.mkdir()
    out = io.StringIO()
    lines = csv.DictWriter(out, fda.FIELDS, lineterminator="\n")
    lines.writeheader()
    lines.writerows(book["inspections"])
    (root / "inspections.csv").write_text(out.getvalue(), encoding="utf-8")
    got = fda.news(folder, book, TODAY)
    fda.write(got["new"] + [now for _, now in got["changed"]], root)
    book["inspections"] = footprint.load(root)["inspections"]
    assert [(r["inspection_id"].partition("-")[0], r["result"]) for r in book["inspections"]] == [
        ("12", "NAI"), ("13", "VAI"), ("11", "OAI")]
    again = fda.news(folder, book, TODAY)
    assert (again["new"], again["changed"]) == ([], [])         # the files say nothing more


def test_the_register_of_inspections_has_the_columns_it_writes():
    with open(footprint.REGISTERS / "inspections.csv", newline="", encoding="utf-8") as handle:
        assert tuple(next(csv.reader(handle))) == fda.FIELDS
