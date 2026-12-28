"""A run is abnormal only on a source a value rests on, and a whole-universe run carries
the freshness of its value inputs (freshness.py) beside its health."""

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
