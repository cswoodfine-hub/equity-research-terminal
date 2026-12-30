"""The Catalysts tab's own read (backend/catalysts_tab.py) on a small made-up book, and the
evidence read by hand (evidence/readouts.json): every source it cites is there, it keeps the
house style, and it never types the book's odds."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import re

import pytest

import catalysts_tab as CT
import db

TODAY = dt.date(2026, 12, 29)
HELD = json.loads(CT.EVIDENCE.read_text(encoding="utf-8"))
MESH = json.dumps({"meshes": [{"term": "Psoriasis"}, {"term": "Syndrome"}]})
WIDE = json.dumps({"meshes": [{"term": "Syndrome"}]})


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "book.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     [(1, "AAA", "Alpha"), (2, "BBB", "Beta")])
    conn.executemany("INSERT INTO assets (id, owner_company_id, brand_name, generic_name) VALUES (?, ?, ?, ?)",
                     [(1, 1, None, "onemab"), (2, 2, "Twodrug", "two"), (3, 2, None, "threemab")])
    for nct, company, mesh in (("NCT00000001", 1, MESH), ("NCT00000002", 2, MESH), ("NCT00000003", 2, WIDE)):
        conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, title, phase, overall_status, enrollment,"
                     " mesh_terms) VALUES (?, ?, 'A study', 'Phase 3', 'Recruiting', 300, ?)", (nct, company, mesh))
    for k, (company, asset, nct, day) in enumerate([(1, 1, "NCT00000001", "2027-03-31"),
                                                    (2, 2, "NCT00000002", "2027-05-31"),
                                                    (2, 3, "NCT00000003", "2027-06-30")], 1):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, title, expected_date, nct_id,"
                     " status) VALUES (?, ?, ?, 'data readout', 'Phase 3 readout', ?, ?, 'pending')",
                     (k, company, asset, day, nct))
    conn.commit()
    yield conn
    conn.close()


def test_another_companys_readout_is_near_only_on_a_heading_that_names_a_disease(conn):
    got = CT.elsewhere(conn, 1, ["NCT00000001"], TODAY)
    assert got["NCT00000001"]["n"] == 1                     # "Syndrome" alone is no match
    assert got["NCT00000001"]["rows"][0]["drug"] == "Twodrug"
    assert got["NCT00000001"]["rows"][0]["disease"] == "Psoriasis"


def test_a_partners_drug_is_on_the_calendar_of_the_company_that_shares_it(conn):
    assert {r["asset_id"] for r in CT.pending(conn, 1, "AAA")} == {1}
    conn.execute("INSERT INTO assumptions (asset_id, scenario, key, text_value) VALUES (2, 'base', 'partner_ticker', 'AAA')")
    assert {r["asset_id"] for r in CT.pending(conn, 1, "AAA")} == {1, 2}


def test_the_study_is_the_registrys_own_row(conn):
    got = CT.studies(conn, 1, ["NCT00000001"])
    assert got["NCT00000001"]["n"] == 300 and got["NCT00000001"]["measures"] is None
    assert "NCT00000002" not in got


def test_an_outcome_recorded_with_the_button_is_listed_with_no_share_move(conn):
    conn.execute("UPDATE catalysts SET status = 'missed', updated_at = '2026-12-28 10:00:00' WHERE id = 1")
    got = CT.results(conn, 1, "AAA", TODAY)
    assert [(r["date"], r["drug"], r["met"], r["move"], r["pressed"]) for r in got] == [
        ("2026-12-28", "onemab", False, None, True)]
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source, dedupe)"
                 " VALUES (1, 'missed', '2026-12-20', 'hand', 'x')")
    assert CT.pressed(conn, 1, "2026-01-01") == []           # it has its own day now


def test_a_result_links_to_the_page_that_announced_it(conn):
    import events
    said = "https://aaa.example/fda-refuses-onemab"
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'FDA refuses onemab', ?, '2026-12-20')", (said,))
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title, url)"
                 " VALUES (1, '8-K', '2026-12-20', '0001-26-1', 'Other events', 'https://sec.example/8k')")
    assert CT.announced_at(conn, 1, events.event_id(url=said)) == said
    assert CT.announced_at(conn, 1, "filing:0001-26-1") == "https://sec.example/8k"
    assert CT.announced_at(conn, 1, None) is None and CT.announced_at(conn, 1, "url:nothing") is None
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, source, dedupe, event_id)"
                 " VALUES (1, 'missed', '2026-12-20', 'press', 'x', ?)", (events.event_id(url=said),))
    assert CT.results(conn, 1, "AAA", TODAY)[0]["url"] == said


def test_a_past_move_names_its_drug_where_one_document_or_one_day_does(conn, monkeypatch):
    import readout_moves
    at = "https://www.sec.gov/Archives/edgar/data/1/000000000126000007/x.htm"
    row = {"ticker": "AAA", "announced": "2026-05-01", "outcome": "pass", "phase": 2, "net_move": 0.1, "source_url": at}
    monkeypatch.setattr(readout_moves, "load", lambda: [row, {**row, "announced": "2025-01-05", "source_url": "https://b"},
                                                        {**row, "announced": "2024-01-05", "source_url": "https://c"}])
    for acc, drug, day in (("0000000001-26-000007", "Onemab", "2026-05-02"), ("n1", "Two", "2025-01-05"),
                           ("n2", "Two", "2024-01-05"), ("n3", "Three", "2024-01-05")):
        conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome, event_date, quote)"
                     " VALUES (?, 1, ?, 2, 'positive', ?, 'It met.')", (acc, drug, day))
    assert [x["drug"] for x in CT.past_moves(conn, 1, "AAA")] == ["Onemab", "Two", None]


def test_a_drugs_name_too_short_to_match_on_matches_nothing():
    said = [{"drug": "ABC-1", "quote": "It met.", "event_date": "2026-01-02", "phase": "3",
             "outcome": "positive", "source_url": "https://a.example"}]
    assert CT.announced(said, "ABC") == [] and CT.announced(said, None) == []
    assert CT.announced([{**said[0], "drug": "Onemab"}] * 2, "onemab")[0]["met"] is True


def test_a_reading_carries_only_its_own_companys_rows_and_sources(conn, tmp_path):
    path = tmp_path / "readouts.json"
    path.write_text(json.dumps({"sources": {"a": ["A", "https://a.example"], "b": ["B", "https://b.example"]},
                                "readouts": [{"companies": ["AAA"], "drug": "Onemab", "stage": "Ph 3", "pro": [["x", "a"]]},
                                             {"companies": ["BBB"], "drug": "Two", "stage": "Ph 3", "pro": [["y", "b"]]}]}))
    got = CT.evidence(conn, "AAA", path)
    assert list(got["sources"]) == ["a"] and got["rows"][0]["asset_ids"] == [1]
    assert CT.evidence(conn, "AAA", tmp_path / "none.json") == {"sources": {}, "rows": []}


# --- the readings on file -----------------------------------------------------------------
def _cites(e: dict) -> set:
    keys = {s for side in ("pro", "con") for _, s in e.get(side) or [] if s}
    keys |= {t["s"] for t in e.get("trials") or [] if t.get("s")}
    keys |= {p[3] for p in e.get("peers") or [] if len(p) > 3 and p[3]}
    doses = e.get("doses") or {}
    keys |= {doses["s"]} if doses.get("s") else set()
    keys |= {doses["ref"][2]} if doses.get("ref") and len(doses["ref"]) > 2 else set()
    return keys


def _text(value) -> list:
    if isinstance(value, str):
        return [value]
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [t for v in items for t in _text(v)]


@pytest.mark.parametrize("e", HELD["readouts"], ids=lambda e: f"{e['drug']} {e['stage']}")
def test_a_reading_is_sourced_and_reads_as_the_house_does(e):
    unsourced = [t for side in ("pro", "con") for t, s in e.get(side) or [] if not s and re.search(r"\d", t)]
    assert not unsourced, f"figures with no source: {unsourced}"
    missing = _cites(e) - set(HELD["sources"])
    assert not missing, f"sources cited and not listed: {missing}"
    assert e.get("done") or e["lean"] in (None, -2, -1, 0, 1, 2)
    assert e["say"] and (e.get("done") or (e["pro"] or e["con"])) and dt.date.fromisoformat(e["read_on"])
    said = " ".join(_text(e)).lower()
    assert "—" not in said
    for word in ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament"):
        assert word not in said
    assert not re.search(r"\d+% odds|odds of \d", said)     # the book's odds are put in on the day


def test_every_source_is_a_web_page_and_is_used():
    used = set().union(*(_cites(e) for e in HELD["readouts"]))
    text = json.dumps(HELD["readouts"])
    for key, (label, url) in HELD["sources"].items():
        assert label and url.startswith("https://"), key
        assert key in used or f'"{key}"' in text, f"{key} is cited by nothing"


def test_the_readings_sit_where_no_valuations_stamp_looks():
    root = pathlib.Path(CT.__file__).resolve().parent.parent
    assert not {"data", "backend"} & set(CT.EVIDENCE.relative_to(root).parts)
