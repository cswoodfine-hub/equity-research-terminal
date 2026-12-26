"""The class against one population, the Class view of the Comps tab's indication landscape
(backend/class_view.py, frontend/class_panel_view.py; roadmap R5, audit W3-05).

The class total is what the book's own forecasts come to once every member draws on one
pool. The outside forecasts stand beside it and never bound it: used as the bound they
would make every member's revenue a broker's figure. These tests pin the sums, who is in
the pool and who is out with the reason, and that the outside rows change nothing.
"""

from __future__ import annotations

import pathlib
import re
import sqlite3
import sys

import pytest

import class_view as CV
import pool_crowding as PC

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import class_panel_view as CP  # noqa: E402

YEARS = list(range(2026, 2041))
BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")


def _flat(level, start=2026, pos=1.0):
    return {"years": YEARS, "revenue_after_loe": [level if y >= start else 0.0 for y in YEARS],
            "pos": pos}


@pytest.fixture
def book(tmp_path, monkeypatch):
    path = tmp_path / "class.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE refresh_runs (id INTEGER PRIMARY KEY, started_at TEXT)")
    con.execute("INSERT INTO refresh_runs (started_at) VALUES ('2026-12-26T07:27:15Z')")
    con.commit()
    con.close()
    claims = [{"asset_id": 1, "name": "pipe-a", "ticker": "AAA", "indication": "Obesity",
               "indication_id": 15, "pos": 0.5},
              {"asset_id": 2, "name": "pipe-b", "ticker": "BBB", "indication": "Obesity",
               "indication_id": 15, "pos": 0.25}]
    rows = [{"group_key": "obesity", "ticker": "LLY", "brand": "Obeso", "label": "obesity",
             "price": 3000.0, "price_basis": "per_beneficiary", "price_source": "CMS halved",
             "note": ""},
            {"group_key": "obesity", "ticker": "NVO", "brand": "Diabo",
             "label": "type 2 diabetes", "price": 4000.0, "price_basis": "per_beneficiary",
             "price_source": "CMS halved", "note": ""},
            {"group_key": "obesity", "ticker": "NVO", "brand": "Unpriced", "label": "obesity",
             "price": None, "price_basis": "none", "price_source": "no Part D row",
             "note": ""},
            {"group_key": "obesity", "ticker": "NVO", "brand": "Combo",
             "label": "type 2 diabetes", "price": None, "price_basis": "excluded",
             "price_source": "an insulin combination", "note": ""}]
    ids = {"Obeso": 10, "Diabo": 11, "Unpriced": 12, "Combo": 13}
    solve = {"years": list(range(2026, 2050)), "pool": 100e6, "conserved": True,
             "rationed_years": 0,
             "assets": [{"asset_id": 1, "indication_id": 15, "kind": "pipeline",
                         "ratio": 0.8, "pooled": True},
                        {"asset_id": 2, "indication_id": 15, "kind": "pipeline",
                         "ratio": 0.7, "pooled": True},
                        {"asset_id": 10, "kind": "incumbent", "stock": [5e6] * 24,
                         "kept": [1.0] * 24},
                        {"asset_id": 11, "kind": "incumbent", "stock": [2e6] * 24,
                         "kept": [1.0] * 24}],
             "shared_at_odds": [{"year": y, "incumbents": 7e6, "treated": 9e6,
                                 "untreated": 91e6} for y in range(2026, 2050)]}
    forecasts = {1: _flat(1000.0, 2030, 0.5), 2: _flat(400.0, 2032, 0.25),
                 10: _flat(5000.0), 11: _flat(3000.0), 12: _flat(50.0)}
    monkeypatch.setattr(CV, "_group_indication", lambda conn, group: 15)
    monkeypatch.setattr(CV, "_forecast", lambda conn, asset_id: forecasts.get(asset_id))
    monkeypatch.setattr(PC, "group_solve", lambda conn, ind, scen="base": solve)
    monkeypatch.setattr(PC, "claimants", lambda conn, ind, scen="base": claims)
    monkeypatch.setattr(PC, "incumbent_rows", lambda path=None: rows)
    monkeypatch.setattr(PC, "incumbent_asset", lambda conn, t, b: ids.get(b))
    monkeypatch.setattr(PC, "_usd_per_unit", lambda conn, asset_id: 1.0)
    return str(path)


def test_the_class_sums_every_members_whole_forecast(book):
    got = CV.build(book)
    s30 = next(s for s in got["series"] if s["year"] == 2030)
    assert s30["marketed"] == pytest.approx(5000 + 3000 + 50)
    assert s30["pipeline"] == pytest.approx(1000)
    assert s30["pipeline_risked"] == pytest.approx(500)
    assert s30["unrisked"] == pytest.approx(9050) and s30["risked"] == pytest.approx(8550)
    s35 = next(s for s in got["series"] if s["year"] == 2035)
    assert s35["pipeline_risked"] == pytest.approx(1000 * 0.5 + 400 * 0.25)


def test_the_obesity_lines_leave_out_the_diabetes_brands(book):
    s30 = next(s for s in CV.build(book)["series"] if s["year"] == 2030)
    assert s30["obesity"] == pytest.approx(5000 + 50 + 1000)
    assert s30["obesity_risked"] == pytest.approx(5000 + 50 + 500)


def test_a_member_with_no_sourced_price_is_in_the_total_and_out_of_the_pool(book):
    got = CV.build(book)
    by = {m["name"]: m for m in got["members"]}
    assert by["Unpriced"]["in_pool"] is False and by["Unpriced"]["revenue"][2030] == 50
    assert by["Obeso"]["in_pool"] is True and by["Obeso"]["patients"][2026] == 5e6
    assert [e["name"] for e in got["excluded"]] == ["Combo"]
    assert "Combo" not in by


def test_the_outside_forecasts_change_nothing(book, tmp_path, monkeypatch):
    with_rows = CV.build(book)
    assert any(o["publisher"] == "Morgan Stanley Research" for o in with_rows["outside"])
    empty = tmp_path / "none.csv"
    empty.write_text("group_key,publisher,published,year,low_usd_bn,base_usd_bn,high_usd_bn,"
                     "scope,us_treated_pct,url,read_on,note\n")
    monkeypatch.setattr(CV, "OUTSIDE", empty)
    without = CV.build(book)
    assert without["outside"] == []
    assert without["series"] == with_rows["series"]


def test_the_pool_reads_the_solve_at_its_odds(book):
    pool = CV.build(book)["pool"]
    first = pool["by_year"][0]
    assert pool["population"] == 100e6 and pool["conserved"] is True
    assert first["incumbents"] == 7e6 and first["pipeline"] == pytest.approx(2e6)
    assert first["share"] == pytest.approx(0.09)


def test_every_outside_row_names_its_source_and_the_day_it_was_read():
    rows = CV.outside_forecasts()
    assert {o["publisher"] for o in rows} >= {"Morgan Stanley Research", "Goldman Sachs Research"}
    for o in rows:
        assert o["url"].startswith("https://") and re.match(r"\d{4}-\d{2}-\d{2}", o["read_on"])
        assert o["base"] is not None


# --- the panel ----------------------------------------------------------------------
def test_the_panel_draws_and_reads_in_house_style(book):
    import json
    payload = json.loads(json.dumps(CV.build(book), default=str))   # as the API sends it
    html = CP.panel_html(payload)
    assert "Obesity and incretins against one population" in html
    assert "never binds" in html and "never bound it" in html
    assert "$9bn unrisked in 2035" in html                           # 9,450mm, in billions
    assert "<svg" in html and "Public summary" in html
    text = re.sub(r"<[^>]+>", " ", html).lower()
    assert "—" not in text
    assert not [w for w in BANNED if re.search(rf"\b{w}\b", text)]
    # the API's string-keyed years still fill the members' cells
    assert "$5.0bn" in html


def test_a_panel_with_no_payload_says_so():
    assert CP.NO_DATA in CP.panel_html(None)


# --- where it is drawn --------------------------------------------------------------
def test_only_a_population_with_a_class_offers_the_class_view():
    assert CV.available("obesity")
    assert not CV.available("nsclc") and not CV.available("indication:99999")


def test_an_indication_reaches_its_populations_class(book, monkeypatch):
    monkeypatch.setattr(PC, "group_of", lambda conn, ind: "obesity" if ind == 15 else "nsclc")
    con = sqlite3.connect(book)
    con.execute("CREATE TABLE indications (id INTEGER PRIMARY KEY, name TEXT)")
    con.executemany("INSERT INTO indications (id, name) VALUES (?, ?)",
                    [(15, "Obesity"), (16, "Carcinoma, Non-Small-Cell Lung")])
    con.commit()
    con.close()
    got = CV.for_indication(book, 15)
    assert got and got["group"] == "obesity" and got["series"]
    assert CV.for_indication(book, 16) is None       # a landscape with no class
    assert CV.for_indication(book, 404) is None      # no such indication


def test_the_universe_tab_no_longer_draws_the_class_panel():
    """The owner moved it on 2026-12-26: it belongs beside the obesity landscape."""
    page = (FRONTEND / "universe_page.py").read_text(encoding="utf-8")
    assert "class_panel" not in page and "/universe/class" not in page
    app = (FRONTEND / "streamlit_app.py").read_text(encoding="utf-8")
    body = app[app.index("def _indication_landscape("):]
    body = body[:body.index("\ndef ", 10)]
    assert '"Class"' in body and "class_view" in body
    assert "/indications/{pick}/class" in app
