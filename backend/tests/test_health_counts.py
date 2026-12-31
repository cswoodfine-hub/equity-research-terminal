"""A run is abnormal only on a source a value rests on, and a whole-universe run carries
the freshness of its value inputs (freshness.py) beside its health."""

import json

import db
import refresh
import run_health


def _source(name, rows=0, errors=0, ran=76):
    return {"source": name, "rows_fetched": rows, "errors": ["boom"] * errors, "ran": ran,
            "skipped_ttl": 0}


def test_a_display_source_that_fails_is_in_the_line_and_is_not_a_reason():
    sources = [_source("prices", rows=9000), _source("consensus_nasdaq", errors=76)]
    counted = lambda name: name != "consensus_nasdaq"                                # noqa: E731
    health = run_health.summarise("2026-12-26 06:01:36", sources, [], {}, "anthropic",
                                  counted=counted)
    assert health["abnormal"] is False and health["reasons"] == []
    assert health["line"].startswith("normal: ")
    assert health["line"].endswith("; not counted (display only or muted): consensus_nasdaq")
    assert health["sources_failed"] == ["consensus_nasdaq"]
    assert health["sources_not_counted"] == ["consensus_nasdaq"]
    # Left out, every source counts, as it did before.
    assert run_health.summarise("2026-12-26 06:01:36", sources, [], {}, "anthropic")["abnormal"]


def test_a_value_input_that_fails_still_makes_the_run_abnormal():
    sources = [_source("paragraph_iv", errors=1, ran=1), _source("consensus_nasdaq", errors=76)]
    health = run_health.summarise("2026-12-26 06:01:36", sources, [], {}, "anthropic",
                                  counted=lambda name: name == "paragraph_iv")
    assert health["abnormal"] is True
    assert health["reasons"] == ["1 source fetched nothing and erred: paragraph_iv"]


def test_a_whole_universe_run_carries_the_freshness_of_its_inputs(tmp_path, monkeypatch):
    path = str(tmp_path / "health.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO refresh_runs (id, started_at, status) VALUES"
                 " (7, '2026-12-20 10:08:04', 'running')")
    conn.commit()
    conn.close()
    monkeypatch.setenv("ER_MAC_EDITS_AT", "2026-12-18T13:13:12Z")
    sources = [_source("consensus_nasdaq", errors=76), _source("prices", rows=9000)]
    health = refresh._health(path, 7, sources, [], {}, {}, universe=True)
    fresh = health["freshness"]
    assert fresh["line"].startswith("freshness: ")
    # The Mac's decisions were 45 hours old when this run read them.
    assert "travel" in fresh["breaches"]
    assert all(check["state"] != "ok" for check in fresh["checks"])
    # The muted Nasdaq page is in the line, and is not why the run is abnormal.
    assert "consensus_nasdaq" in health["line"].split("not counted")[-1]
    assert not any("consensus_nasdaq" in reason for reason in health["reasons"])
    # One company's refresh carries none.
    assert "freshness" not in refresh._health(path, 7, sources, [], {}, {})


def _run_with_registers(conn, run_id, registers):
    conn.execute("INSERT INTO refresh_runs (id, started_at, status, detail) VALUES (?,"
                 " '2026-12-26 06:01:36', 'partial', ?)",
                 (run_id, json.dumps({"scope": "all", "health": {"registers": registers}})))
    conn.commit()


def test_a_sheet_gone_stale_since_the_last_run_makes_this_one_abnormal(tmp_path):
    path = str(tmp_path / "stale.db")
    db.init(path)
    conn = db.get_connection(path)
    now = {"lapsed": [], "new": [], "stale_sheets": ["AZN", "NVO"], "stale_debt": ["NVS"]}
    # The first run that carries the lists finds nothing new: the known ones are known.
    first = refresh._newly_stale(path, 7, now)
    assert first["sheets_new"] == [] and first["debt_new"] == []
    _run_with_registers(conn, 6, {"lapsed": [], "stale_sheets": ["AZN"], "stale_debt": []})
    later = refresh._newly_stale(path, 7, now)
    conn.close()
    assert later["sheets_new"] == ["NVO"] and later["debt_new"] == ["NVS"]
    health = run_health.summarise("2026-12-27 06:01:13", [], [], {}, "anthropic", registers=later)
    assert health["abnormal"] is True
    assert health["reasons"] == [
        "1 company is newly valued on a balance sheet a filed report has overtaken (python"
        " backend/register_renewal.py lists the filings): NVO",
        "1 company newly nets debt from a report more than 100 days older than the cash: NVS"]
    # Nothing new, nothing abnormal: the stale ones stay in the freshness block, not the reasons.
    same = dict(now, sheets_new=[], debt_new=[])
    assert run_health.summarise("2026-12-27 06:01:13", [], [], {}, "anthropic",
                                registers=same)["abnormal"] is False


def test_a_register_without_the_lists_is_passed_through_untouched(tmp_path):
    path = str(tmp_path / "old.db")
    db.init(path)
    assert refresh._newly_stale(path, 1, {"lapsed": [], "new": []}) == {"lapsed": [], "new": []}
    assert refresh._newly_stale(path, 1, None) is None


def test_a_company_newly_behind_its_filed_quarter_makes_the_run_abnormal(tmp_path, monkeypatch):
    import asset_revenue
    path = str(tmp_path / "quarters.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO refresh_runs (id, started_at, status) VALUES (7,"
                 " '2026-12-29 06:01:00', 'running')")
    conn.commit()
    rows = [{"ticker": "JNJ", "company_behind": True}, {"ticker": "LLY", "company_behind": False}]
    monkeypatch.setattr(asset_revenue, "quarters_behind", lambda conn, today=None: rows)
    # The first run that carries the list finds nothing new.
    first = refresh._quarters_behind(path, 7, "2026-12-29 06:01:00")
    assert first["company_behind"] == ["JNJ"] and first["new"] == []
    conn.execute("INSERT INTO refresh_runs (id, started_at, status, detail) VALUES (6,"
                 " '2026-12-28 06:01:00', 'partial', ?)",
                 (json.dumps({"scope": "all", "health": {"quarters": {"company_behind": []}}}),))
    conn.commit()
    conn.close()
    later = refresh._quarters_behind(path, 7, "2026-12-29 06:01:00")
    assert later["new"] == ["JNJ"]
    health = run_health.summarise("2026-12-29 06:01:00", [], [], {}, "anthropic", quarters=later)
    assert health["abnormal"] is True
    assert health["reasons"] == ["1 company has newly no product at the quarter their filed"
                                 " results cover: JNJ"]
    assert health["quarters"] == {"company_behind": ["JNJ"], "new": ["JNJ"]}
    # A read that fails is no reason and no block.
    monkeypatch.setattr(asset_revenue, "quarters_behind",
                        lambda conn, today=None: (_ for _ in ()).throw(RuntimeError("x")))
    assert refresh._quarters_behind(path, 7, "2026-12-29 06:01:00") is None
