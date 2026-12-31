"""Book and data (book_data.py): the sources in lineage order and every check as a tile.

What can go wrong: a source dropped because no family names it, a quiet source read as
clean, a tile that counts reads it has not made as none, or a page that writes.
"""

import json

import pytest

import book_data as B
import db


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    for t in ("AAA", "BBB", "CCC"):
        conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)", (t, t))
    conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value) VALUES "
                 "('2026-11-24', 'AAA', 10.0), ('2026-11-24', 'BBB', 5.0), "
                 "('2026-11-20', 'CCC', 3.0)")
    detail = {"scope": "all", "went_quiet": [{"source": "pulse", "quiet_runs": 3}],
              "sources": [
                  {"source": "prices", "rows_fetched": 100, "errors": []},
                  {"source": "trials", "rows_fetched": 0, "errors": ["timeout"]},
                  {"source": "filings", "rows_fetched": 5, "errors": ["one 404"]},
                  {"source": "pulse", "rows_fetched": 0, "errors": ["quiet"]},
                  {"source": "brand_new_feed", "rows_fetched": 7, "errors": []}]}
    conn.execute("INSERT INTO refresh_runs (started_at, status, detail) VALUES (?, ?, ?)",
                 ("2026-11-21 16:20:46", "partial", json.dumps(detail)))
    # a later run of one company is not the last full refresh
    conn.execute("INSERT INTO refresh_runs (started_at, status, detail) VALUES (?, ?, ?)",
                 ("2026-11-23 14:00:00", "complete",
                  json.dumps({"ticker": "AAA", "sources": [{"source": "prices"}]})))
    conn.commit()
    conn.close()
    yield path


def _cached(table):
    return lambda path: table.get(path)


def test_sources_are_read_from_the_last_full_refresh_in_lineage_order(book):
    conn = db.get_connection(book)
    try:
        got = B.sources(conn)
    finally:
        conn.close()
    assert got["run"]["started_at"] == "2026-11-21 16:20:46"
    labels = [f["label"] for f in got["families"]]
    assert labels == ["Prices and markets", "Filings and financials", "Trials",
                      "News, deals and policy", "Other sources"]
    by = {f["key"]: f for f in got["families"]}
    assert by["markets"]["state"] == "ok"
    assert by["trials"]["state"] == "bad" and by["trials"]["sources"][0]["state"] == "failed"
    assert by["filings"]["sources"][0]["state"] == "erred"
    assert by["news"]["sources"][0]["state"] == "quiet"
    assert by["other"]["sources"][0]["source"] == "brand_new_feed"


def test_a_tile_counts_over_its_whole_and_says_what_it_has_not_read(book, tmp_path):
    verdict = {"modelled": [{"name": "A1", "counted": True},
                            {"name": "A2", "counted": False}],
               "refused": [{"name": "A3", "missing": ["wacc"]}],
               "sotp": {"not_valued": [{"name": "Old drug", "revenue": 1500.0}]}}
    stakes = {"priced": [{"id": 1}], "unpriced": [
        {"asset_name": "A1", "reason": "past_gate", "why": "Its gate has passed."}]}
    cached = _cached({"/companies/AAA/forecast-verdict": verdict,
                      "/companies/AAA/catalysts/stakes": stakes})
    got = {t["key"]: t for t in B.build(book, cached=cached, history_dir=tmp_path)["tiles"]}
    valued = got["valued"]
    assert (valued["count"], valued["whole"], valued["state"]) == (2, 3, "warn")
    assert [i["ticker"] for i in valued["items"]] == ["CCC"]
    assets = got["assets"]
    assert (assets["count"], assets["whole"]) == (1, 3)
    assert assets["not_computed"] == 2 and assets["state"] == "pending"
    assert {i["name"] for i in assets["items"]} == {"A2", "A3"}
    assert got["catalysts"]["count"] == 1 and got["catalysts"]["whole"] == 2
    assert "past gate" in got["catalysts"]["note"]
    assert got["unmodelled"]["value"] == 1500.0 and got["unmodelled"]["state"] == "pending"
    sources = got["sources"]
    assert (sources["count"], sources["whole"]) == (2, 5)
    assert {i["source"] for i in sources["items"]} == {"trials", "filings", "pulse"}


def test_with_every_read_made_a_clean_check_is_complete(book, tmp_path):
    clean = {"modelled": [{"name": "A1"}], "refused": [], "sotp": {"not_valued": []}}
    table = {}
    for t in ("AAA", "BBB", "CCC"):
        table[f"/companies/{t}/forecast-verdict"] = clean
        table[f"/companies/{t}/catalysts/stakes"] = {"priced": [{"id": 1}], "unpriced": []}
    got = {t["key"]: t for t in B.build(book, cached=_cached(table),
                                        history_dir=tmp_path)["tiles"]}
    for key in ("assets", "catalysts", "unmodelled"):
        assert got[key]["state"] == "ok", key
    assert got["prices"]["state"] == "ok"


def test_the_call_tables_are_read_against_the_record_file(book, tmp_path):
    (tmp_path / "model_calls.ndjson").write_text(
        json.dumps({"as_of": "2026-11-23"}) + "\n" + json.dumps({"as_of": "2026-11-25"}) + "\n")
    got = {t["key"]: t for t in B.build(book, cached=_cached({}),
                                        history_dir=tmp_path)["tiles"]}
    calls = {i["name"]: i for i in got["calls"]["items"]}
    assert calls["model_calls"]["record"] == "2026-11-25"
    assert calls["model_calls"]["why"].startswith("the record runs to 2026-11-25")
    assert got["calls"]["state"] == "warn"


def test_a_broker_target_that_mixes_share_units_is_named(book, tmp_path):
    conn = db.get_connection(book)
    conn.execute("INSERT INTO adr_ratios (ticker, ordinary_per_adr) VALUES ('AAA', 2.0)")
    for ticker, mean, low, high in (("AAA", 44.0, 25.0004, 55.9), ("BBB", 12.5, 10.0, 15.0)):
        conn.execute(
            """INSERT INTO consensus_estimates (company_id, metric, period, value, low, high,
                   source, as_of) SELECT id, 'PriceTarget', '12M', ?, ?, ?, 'nasdaq',
                   '2026-12-17' FROM companies WHERE ticker = ?""", (mean, low, high, ticker))
    conn.commit()
    conn.close()
    got = {t["key"]: t for t in B.build(book, cached=_cached({}),
                                        history_dir=tmp_path)["tiles"]}["targets"]
    assert (got["count"], got["whole"], got["state"]) == (1, 2, "warn")
    assert [i["ticker"] for i in got["items"]] == ["AAA"]


def test_the_page_reads_and_never_writes(book, tmp_path):
    import os
    before = os.stat(book).st_mtime_ns
    B.build(book, cached=_cached({}), history_dir=tmp_path)
    assert os.stat(book).st_mtime_ns == before


def test_the_watch_tile_goes_amber_past_two_intervals():
    import book_data as BD
    fresh = BD._watch_tile({"every_minutes": 60, "minutes_since_last": 30,
                            "last_sentence": "watch asked 142 sources"})
    late = BD._watch_tile({"every_minutes": 60, "minutes_since_last": 180})
    never = BD._watch_tile({"every_minutes": 60, "minutes_since_last": None})
    assert fresh["state"] == "ok" and late["state"] == "warn" and never["state"] == "warn"
    assert "overdue" in late["note"] and "run.sh" in never["note"]


def test_the_sync_tile_reads_the_last_attempt(tmp_path):
    import json
    import book_data as BD
    path = tmp_path / "sync_last.json"
    path.write_text(json.dumps({"at": "2026-12-08T06:50:00Z", "kind": "refresh", "code": 7,
                                "swapped": False, "line": "not swapped: 2 hand edit(s)"}))
    assert BD._sync_tile(path)["state"] == "warn"
    path.write_text(json.dumps({"at": "2026-12-08T13:06:53Z", "kind": "refresh", "code": 0,
                                "swapped": True, "line": "now on the book published x"}))
    assert BD._sync_tile(path)["state"] == "ok"
    assert BD._sync_tile(tmp_path / "none.json")["whole"] is None
