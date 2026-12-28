"""What the price charts mark, and the drawings kept beside them (chart_reads.py,
chart_drawings.py and their routes)."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

import chart_drawings
import chart_reads as CR
import db

TODAY = dt.date(2026, 12, 28)


@pytest.fixture
def book(tmp_path, monkeypatch):
    path = tmp_path / "book.db"
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init(path)
    conn = db.get_connection(path)
    with conn:
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'Alpha')")
        for aid, brand in ((1, "ZEPBOUND"), (2, "Newco")):
            conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, brand_name,"
                         " is_marketed) VALUES (?, 1, ?, ?, 1)", (aid, brand.lower(), brand))
        for aid, year, period, value in ((1, 2025, "FY", 9e6), (1, 2026, "Q1", 3e6),
                                         (2, 2026, "Q2", 2e6), (2, 2026, "Q3", 5e6),
                                         (2, 2025, "Q4", 1e6)):
            conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit)"
                         " VALUES (?, ?, ?, ?, 'USD')", (aid, year, period, value))
        conn.execute("INSERT INTO approvals (asset_id, region, approval_date) VALUES"
                     " (1, 'US', '2023-11-08')")
        for day, close in (("2026-12-23", 150.0), ("2026-12-24", 151.0)):
            conn.execute("INSERT INTO benchmark_prices (symbol, as_of, close) VALUES"
                         " ('XLV', ?, ?)", (day, close))
    conn.close()
    return path


def test_drug_names_read_as_a_person_writes_them():
    assert [CR.drug_name(n) for n in ("ZEPBOUND", "RYZ101", "Gazyva/Gazyvaro", "Kisunla® (donanemab)")
            ] == ["Zepbound", "RYZ101", "Gazyva", "Kisunla"]


def test_events_are_dated_past_and_oldest_first(book):
    out = CR.events(book, "aaa", TODAY)
    assert [(e["date"], e["kind"], e["label"]) for e in out["events"]] == [
        ("2023-11-08", "approval", "Zepbound approved")]
    assert CR.events(book, "AAA", dt.date(2020, 1, 1))["events"] == []
    assert CR.events(book, "ZZZ") is None


def test_quarters_stand_in_only_where_no_recent_full_year_is_held(book):
    out = CR.sales_to_date(book, "AAA")["products"]
    assert out == {"2": {"year": 2026, "quarters": ["Q2", "Q3"], "value": 7e6, "unit": "USD"}}
    assert CR.sales_to_date(book, "ZZZ") is None


def test_the_sectors_closes_or_nothing(book):
    assert CR.closes(book)["points"] == [["2026-12-23", 150.0], ["2026-12-24", 151.0]]
    assert CR.closes(book, "NONE") is None


LINE = {"k": "line", "c": "#F2C94C", "p": [[1.0, 10.0], [2.0, 11.0]]}


@pytest.fixture
def file(tmp_path, monkeypatch):
    path = tmp_path / "drawings.json"
    monkeypatch.setenv("ER_TOOL_DRAWINGS", str(path))
    return path


def test_drawings_are_kept_by_company_and_come_back_as_drawn(file):
    assert chart_drawings.save("aaa", [LINE])["ok"] and chart_drawings.save("BBB", [LINE])["ok"]
    assert chart_drawings.load("AAA")["drawings"] == [LINE]
    chart_drawings.save("AAA", [])                       # cleared, and nobody else's with it
    assert chart_drawings.load("AAA")["drawings"] == []
    assert chart_drawings.load("BBB")["drawings"] == [LINE]


def test_what_is_not_a_drawing_is_left_out():
    note = {"k": "note", "c": "#F2C94C", "p": [[1, 2]], "s": "  Buy   the dip? "}
    bad = [{"k": "spiral", "c": "#F2C94C", "p": [[1, 2]]}, dict(LINE, p=[[1, 2]]),
           dict(LINE, c="red"), dict(LINE, p=[[1, float("nan")], [2, 3]]), dict(note, s=" "), 7]
    assert chart_drawings.clean([*bad, note]) == [dict(note, p=[[1, 2]], s="Buy the dip?")]
    assert chart_drawings.clean("x") == []


def test_a_file_that_cannot_be_read_is_not_written_over(file):
    file.write_text("{half a fi")
    assert chart_drawings.load("AAA")["problem"]
    assert not chart_drawings.save("AAA", [LINE])["ok"]
    assert file.read_text() == "{half a fi"
    assert not chart_drawings.save("../../x", [LINE])["ok"]


def test_the_routes_answer_and_a_saved_drawing_leaves_the_book_alone(book, file):
    import main
    api = TestClient(main.app)
    assert api.get("/companies/AAA/price-events").json()["ticker"] == "AAA"
    assert api.get("/companies/ZZZ/price-events").status_code == 404
    assert api.get("/companies/AAA/sales-to-date").json()["products"]["2"]["value"] == 7e6
    assert len(api.get("/benchmarks/XLV/closes").json()["points"]) == 2
    assert api.get("/benchmarks/NONE/closes").status_code == 404
    before = book.stat().st_mtime_ns
    assert api.put("/desk/drawings/AAA", json={"drawings": [LINE]}).status_code == 200
    assert api.get("/desk/drawings/AAA").json()["drawings"] == [LINE]
    assert api.put("/desk/drawings/a b", json={"drawings": []}).status_code == 422
    assert book.stat().st_mtime_ns == before
    assert json.loads(file.read_text())["companies"]["AAA"]
