"""Refresh pipeline test with the Yahoo fetch monkeypatched to a fixture. No network."""

import json
import sqlite3
from pathlib import Path

import db
import refresh
import seed
import fetchers.consensus_nasdaq as consensus_nasdaq
import fetchers.earnings_nasdaq as earnings_nasdaq
from fetchers.approvals_openfda import ApprovalsOpenFdaFetcher
from fetchers.deals_news import DealsNewsFetcher
from fetchers.exclusivity_orangebook import OrangeBookFetcher
from fetchers.exclusivity_purplebook import PurpleBookFetcher
from fetchers.prices import IntradayPricesFetcher, PricesFetcher
from fetchers.press_ir import PressIrFetcher
from fetchers.ndc_marketing import NdcMarketingFetcher
from fetchers.trials_ctgov import TrialsFetcher
from fetchers.results_dates_nasdaq import ResultsDatesNasdaqFetcher
from fetchers.use_codes_ob import UseCodesFetcher
from fetchers.approvals_pmda import PmdaApprovalsFetcher

FIXTURE = Path(__file__).parent / "fixtures" / "yahoo_chart_lly.json"


def _prices_source(run):
    return next(s for s in run["detail"]["sources"] if s["source"] == "prices")


def _snapshot_kind_counts(conn, ticker):
    rows = conn.execute(
        """
        SELECT json_extract(payload, '$.fetch_kind') AS kind, COUNT(*) AS n
          FROM snapshots
         WHERE source = 'prices' AND entity_key = ?
         GROUP BY kind
        """,
        (ticker,),
    ).fetchall()
    return {r["kind"]: r["n"] for r in rows}


def _ir_pages_without_the_network(self):
    """What PressIrFetcher.fetch returns for a company with no feed seeded, which is the
    path it already treats as nothing to report rather than something to fix."""
    conn = db.get_connection(self.db_path)
    try:
        company = conn.execute(
            "SELECT id, ticker, name, ir_rss_url FROM companies WHERE ticker = ?",
            (self.ticker,)).fetchone()
    finally:
        conn.close()
    return {"company": dict(company), "xml": None}


def test_refresh_populates_then_skips_within_ttl(tmp_path, monkeypatch):
    payload = json.loads(FIXTURE.read_text())
    # Return fixtures instead of hitting the network; keeps the test offline. The
    # refresh also runs the trials fetcher, so stub it with an empty result.
    monkeypatch.setattr(PricesFetcher, "fetch", lambda self: payload)
    monkeypatch.setattr(IntradayPricesFetcher, "fetch", lambda self: payload)
    monkeypatch.setattr(TrialsFetcher, "fetch", lambda self: {"studies": []})
    monkeypatch.setattr(ApprovalsOpenFdaFetcher, "fetch", lambda self: {"results": []})
    monkeypatch.setattr(DealsNewsFetcher, "fetch",
                        lambda self: {"feeds": {}, "companies": [], "errors": []})
    # The NDC register is the one fetcher this test still reached the network for, and
    # openFDA rate-limits it: the run came back partial on an HTTP 429 that has nothing
    # to do with what the test asserts.
    monkeypatch.setattr(NdcMarketingFetcher, "fetch", lambda self: {"results": []})
    # The same, for the investor relations pages: Lilly's answers a scripted client with
    # an HTTP 403 and the run goes partial on it. The docstring says no network and means
    # it; every fetcher a refresh reaches has to be stubbed for that to hold. This takes
    # the fetcher's own no-feed path, so everything but the HTTP call still runs.
    monkeypatch.setattr(PressIrFetcher, "fetch", _ir_pages_without_the_network)
    # Nasdaq's consensus pages too: a proxy that refuses the host turned the run partial.
    # No payload is the path the parser already reads as no rows.
    monkeypatch.setattr(consensus_nasdaq, "_get", lambda symbol, kind: None)
    monkeypatch.setattr(earnings_nasdaq, "_get", lambda symbol: None)
    # And the page that says when the next results are due.
    monkeypatch.setattr(ResultsDatesNasdaqFetcher, "fetch",
                        lambda self: {"company_id": 0, "payload": {"data": None}})
    # And FDA's patent pages, which the use-code reader asks for any code the run's
    # Orange Book rows carry without a definition.
    monkeypatch.setattr(UseCodesFetcher, "fetch", lambda self: [])
    # And the PMDA's list of approvals: a release already read is the path that reads
    # no rows.
    monkeypatch.setattr(PmdaApprovalsFetcher, "fetch", lambda self: {"text": None})

    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)

    # First refresh: live fetch populates prices and writes a live snapshot.
    first = refresh.run_refresh(db_file, "LLY")
    assert first["status"] == "complete"
    src = _prices_source(first)
    assert src["rows_fetched"] == 124
    assert src["skipped_ttl"] is False

    conn = db.get_connection(db_file)
    try:
        # Scoped to the daily series: the intraday fetcher writes its own bars,
        # and the two must never be counted or charted together.
        assert conn.execute(
            "SELECT COUNT(*) FROM prices WHERE interval = '1d'"
        ).fetchone()[0] == 124
        assert _snapshot_kind_counts(conn, "LLY") == {"live": 1}
    finally:
        conn.close()

    # Second refresh within the TTL: skipped, no new rows, a cache snapshot added.
    second = refresh.run_refresh(db_file, "LLY")
    src2 = _prices_source(second)
    assert src2["skipped_ttl"] is True
    assert src2["rows_fetched"] == 0

    conn = db.get_connection(db_file)
    try:
        # Scoped to the daily series: the intraday fetcher writes its own bars,
        # and the two must never be counted or charted together.
        assert conn.execute(
            "SELECT COUNT(*) FROM prices WHERE interval = '1d'"
        ).fetchone()[0] == 124
        assert _snapshot_kind_counts(conn, "LLY") == {"live": 1, "cache": 1}
    finally:
        conn.close()


def test_refresh_all_runs_companies_in_parallel_without_losing_results(tmp_path,
                                                                      monkeypatch):
    """The thread pool must aggregate exactly once per company, not lose or double."""
    payload = json.loads(FIXTURE.read_text())
    monkeypatch.setattr(PricesFetcher, "fetch", lambda self: payload)
    monkeypatch.setattr(IntradayPricesFetcher, "fetch", lambda self: payload)
    monkeypatch.setattr(TrialsFetcher, "fetch", lambda self: {"studies": []})
    monkeypatch.setattr(ApprovalsOpenFdaFetcher, "fetch", lambda self: {"results": []})
    monkeypatch.setattr(DealsNewsFetcher, "fetch",
                        lambda self: {"feeds": {}, "companies": [], "errors": []})
    monkeypatch.setattr(OrangeBookFetcher, "fetch",
                        lambda self: {"products": "", "patents": "", "exclusivity": ""})
    monkeypatch.setattr(PurpleBookFetcher, "fetch", lambda self: {"csvs": []})
    # The payer stage reads CMS and Medicaid at volume; tests/test_refresh_payer.py
    # covers its wiring without the network.
    monkeypatch.setattr(refresh, "_payer_fetchers", lambda db_path: [])

    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)

    conn = db.get_connection(db_file)
    try:
        n_companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    finally:
        conn.close()

    run = refresh.run_refresh_all(db_file)
    prices = _prices_source(run)
    # Every company ran exactly once and every row landed.
    assert prices["ran"] == n_companies
    assert prices["rows_fetched"] == 124 * n_companies
    assert prices["errors"] == []

    conn = db.get_connection(db_file)
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM prices WHERE interval = '1d'"
        ).fetchone()[0] == 124 * n_companies
    finally:
        conn.close()


def test_a_forced_run_ignores_the_ttl(tmp_path):
    """A rebuilt database carries snapshots saying every source was fetched today,
    while the data those fetches produced is not in the export. A scheduled run that
    honoured that would publish a database with almost nothing in it, which is what
    happened: five runs finished 'complete' in forty seconds each."""
    from fetchers.base import BaseFetcher

    class Probe(BaseFetcher):
        source = "probe"
        ttl_seconds = 86_400

        @property
        def entity_key(self):
            return "universe"

        def fetch(self):
            return []

        def normalise(self, raw):
            return []

        def snapshot(self, rows):
            pass

        def upsert(self, rows):
            pass

        def _snapshot_cache(self):
            pass

        def _last_live_fetch_at(self):        # as if history had just been restored
            import datetime as dt
            return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    probe = Probe(str(tmp_path / "t.db"))
    assert probe._within_ttl() is True         # an ordinary run would skip
    probe.force = True
    assert probe._within_ttl() is False        # a scheduled run fetches


def test_the_scheduled_job_runs_with_no_arguments(monkeypatch):
    """The default refresh callable is invoked with no arguments when the database is
    the default one, which is every scheduled run. A callable that required a path
    raised TypeError inside the catch-all and the job exited 2 in eighteen seconds."""
    import refresh as refresh_module
    import scheduled_refresh

    seen = {}

    def fake_run_refresh_all(db_path=None, force=False):
        seen["db_path"], seen["force"] = db_path, force
        return {"id": 1, "status": "complete", "detail": {"changes": {}}}

    monkeypatch.setattr(refresh_module, "run_refresh_all", fake_run_refresh_all)
    monkeypatch.setattr(scheduled_refresh, "LOCK_FILE",
                        scheduled_refresh.LOCK_FILE.parent / "test.lock")
    assert scheduled_refresh.run() == 0
    assert seen == {"db_path": None, "force": True}


def test_a_second_refresh_will_not_start_on_top_of_a_running_one(tmp_path):
    """Pressing Refresh all twice put two full universe runs inside one API process,
    took it to 99% of a core, and every request behind them queued for twenty seconds
    until the app stopped loading. Nothing checked that one was already going."""
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    first = refresh_module._start_run(path)
    try:
        refresh_module._start_run(path)
    except refresh_module.RefreshInFlight as exc:
        assert exc.run_id == first
    else:
        raise AssertionError("a second run was allowed to start")


def test_a_run_left_open_by_a_killed_process_does_not_block_forever(tmp_path):
    """A process killed mid-refresh leaves its row open. Later runs must not be refused
    by a run that is no longer happening."""
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute(
        "INSERT INTO refresh_runs (started_at, status)"
        " VALUES (datetime('now', '-%d hours'), 'running')"
        % (refresh_module.STALE_RUN_HOURS + 1))
    conn.commit(); conn.close()
    assert refresh_module._start_run(path)      # allowed, the old one is abandoned


def test_a_finished_run_never_blocks(tmp_path):
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO refresh_runs (started_at, finished_at, status)"
                 " VALUES (datetime('now'), datetime('now'), 'complete')")
    conn.commit(); conn.close()
    assert refresh_module._start_run(path)


# --- a run the code crashes out of -----------------------------------------
# The row is opened before the work and closed after it, and for five days nothing
# stood between the two: every scheduled run died on the same foreign key and stayed
# on the record as still running, which is what the app went on showing.

def _crash(*_args, **_kwargs):
    raise sqlite3.IntegrityError("FOREIGN KEY constraint failed")


def test_a_crash_marks_the_run_failed_rather_than_leaving_it_open(tmp_path,
                                                                  monkeypatch):
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    monkeypatch.setattr(refresh_module, "_run_refresh_all", _crash)

    try:
        refresh_module.run_refresh_all(path)
    except sqlite3.IntegrityError:
        pass                      # the caller still hears about it
    else:
        raise AssertionError("the failure was swallowed")

    conn = db.get_connection(path)
    row = conn.execute("SELECT status, finished_at, detail FROM refresh_runs"
                       " ORDER BY id DESC LIMIT 1").fetchone()
    assert row["status"] == "failed"
    assert row["finished_at"] is not None
    # The reason is written where the run history is read.
    detail = json.loads(row["detail"])
    assert "FOREIGN KEY constraint failed" in detail["error"]
    assert "Traceback" in detail["traceback"]
    conn.close()


def test_a_failed_run_does_not_block_the_next_one(tmp_path, monkeypatch):
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    monkeypatch.setattr(refresh_module, "_run_refresh_all", _crash)
    try:
        refresh_module.run_refresh_all(path)
    except sqlite3.IntegrityError:
        pass
    # Five crashed runs in a row used to mean five open rows, and _in_flight refused
    # every manual refresh until each aged out of the staleness window.
    assert refresh_module._start_run(path)


def test_a_single_company_refresh_closes_its_run_on_a_crash(tmp_path, monkeypatch):
    import refresh as refresh_module
    path = tmp_path / "t.db"
    db.init(path)
    monkeypatch.setattr(refresh_module, "_run_refresh", _crash)
    try:
        refresh_module.run_refresh(path, "LLY")
    except sqlite3.IntegrityError:
        pass
    conn = db.get_connection(path)
    assert conn.execute("SELECT status FROM refresh_runs ORDER BY id DESC"
                        " LIMIT 1").fetchone()["status"] == "failed"
    conn.close()
