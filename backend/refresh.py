"""Refresh orchestration.

Creates a refresh_runs row, runs the fetchers for one company or the whole universe,
aggregates their per-source results into the run's detail JSON, and marks the run
complete or partial. Prices run for every company; EDGAR financials run for SEC
filers that have a resolved CIK. Each source honours its own TTL.

A universe refresh runs companies in parallel (fetchers stay sequential within a
company), which is what keeps a full ``scope=all`` to minutes rather than tens of them.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import traceback
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

import env  # noqa: F401  loads the .env before any module reads it

import asset_identity
import asset_merge
import other_claims
import rd_backfill
import asset_revenue
import balance_updates
import financings
import assumptions as assumptions_module
import regional_loe
import acquired_sponsors
import acquisitions
import book_gaps
import retained_programmes
import company_lines
import indication_mapping
import molecules
import vouchers
import pipeline_filing
import brand_split
import biologic_loe
import catalysts
import consensus as consensus_module
import announced_readouts
import readout_corrections
import landed_readouts
import curated_catalysts
import curated_register
import local_edits
import discontinued
import db
import deals
import diff
import evidence
import fingerprint
import guidance as guidance_module
import valuation_history
import leadership
import llm
import applications
import pdufa
import relink
import run_health
import submissions
import readout_timing
import revenue_earnings
import revenue_mdna
import themes
import trial_mapping
import trial_readouts
import press_readouts
import registry_readouts
import study_outcomes
import catalyst_outcomes
import asset_rules
import company_events
import drugsfda_confirm
import ema_events
import regulatory_events
import sizer
import stepper
from fetchers import brand_lookup_openfda
from fetchers import product_revenue_sec
from fetchers.adcomm_fedreg import AdCommFetcher
from fetchers.approvals_openfda import ApprovalsOpenFdaFetcher
from fetchers.consensus_fmp import ConsensusFmpFetcher, api_key as fmp_key
from fetchers.consensus_nasdaq import ConsensusNasdaqFetcher
from fetchers.results_dates_nasdaq import ResultsDatesNasdaqFetcher
from fetchers.earnings_nasdaq import EarningsNasdaqFetcher
from fetchers.deals_news import DealsNewsFetcher
from fetchers.demand_cms import DemandCmsFetcher
from fetchers.filing_text_edgar import FilingTextEdgarFetcher
from fetchers.exclusivity_orangebook import OrangeBookFetcher
from fetchers.exclusivity_purplebook import PurpleBookFetcher
from fetchers.eu_medicines_ema import EuMedicinesFetcher
from fetchers.approvals_pmda import PmdaApprovalsFetcher
from fetchers.news_pulse import PulseNewsFetcher
from fetchers.filings_edgar import FilingsEdgarFetcher
from fetchers.insiders_edgar import InsidersEdgarFetcher
from fetchers.holders_13f import Holders13FFetcher
from fetchers.financials_edgar import FinancialsEdgarFetcher
from fetchers.financials_esef import FinancialsEsefFetcher
from fetchers.financials_ir import WORKBOOKS as IR_WORKBOOKS, FinancialsIrFetcher
from fetchers.fx_ecb import FxEcbFetcher
from fetchers.labels_dailymed import LabelsDailyMedFetcher
from fetchers.ndc_marketing import NdcMarketingFetcher
from fetchers.negotiated_prices_cms import NegotiatedPricesCmsFetcher
from fetchers.benchmarks import BenchmarksFetcher
from fetchers.codes_rxnav import DrugCodesRxNavFetcher
from fetchers.formulary_cms import PartDFormularyFetcher
from fetchers.prescribers_cms import PartDPrescribersFetcher
from fetchers.utilization_medicaid import MedicaidSdudFetcher
from fetchers.policy_fedreg import PolicyFedRegFetcher
from fetchers.rates_fred import RatesFredFetcher
from fetchers.news_fda import NewsFdaFetcher
from fetchers.news_ema import NewsEmaFetcher
from fetchers.paragraph_iv_fda import ParagraphIvFetcher
from fetchers.pte_uspto import PteFetcher
from fetchers.use_codes_ob import UseCodesFetcher
from fetchers.press_ir import PressIrFetcher
from fetchers.press_page import PressPageFetcher
from fetchers.prices import (FiveMinuteBarsFetcher, HourlyBarsFetcher,
                             IntradayPricesFetcher, PricesFetcher)
from fetchers.product_revenue_sec import ProductRevenueFetcher, ProductRevenueHistoryFetcher
from fetchers.pharmacology import PharmacologyFetcher
from fetchers.trial_results import TrialResultsFetcher
from fetchers.trial_sites_ctgov import TrialSitesFetcher
from fetchers.trials_completed import TrialsCompletedFetcher
from fetchers.trials_ctgov import TrialsFetcher
from fetchers.base import RefreshResult

DEFAULT_TICKER = "LLY"

# One worker per company in a universe refresh. Fetchers stay sequential within a
# company, so this also caps concurrent requests per host: 4 workers keeps EDGAR well
# under its 10 requests/second limit.
MAX_WORKERS = int(os.getenv("ER_TOOL_REFRESH_WORKERS", "4"))

# How often a universe refresh says where it is, in seconds. The scheduled run printed
# one line when it began and nothing more until it ended. So on 2026-12-27 a fetch stage
# three and a half hours long (ChEMBL answering in 18 to 48 seconds a call) looked the
# same on the job's page as one about to finish, and the stuck source had to be found
# from outside. A run shorter than this prints nothing new. 0 turns it off.
HEARTBEAT_S = float(os.getenv("ER_TOOL_REFRESH_HEARTBEAT_S", "300"))


class _Progress:
    """Where a universe refresh is, for the line it prints every ``HEARTBEAT_S``."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._began = clock()
        self._fetched_at = None           # when the last company's fetchers finished
        self._reader = None               # (name, since) of the reader running now
        self._in_flight: dict = {}        # worker thread -> (label, source, since)
        self.companies = 0
        self.done = 0

    def fetching(self, companies: int) -> None:
        with self._lock:
            self.companies = companies

    def begin(self, label: str, source: str) -> None:
        """This thread starts one fetcher: ``label`` is the ticker, or what it is for."""
        with self._lock:
            self._in_flight[threading.get_ident()] = (label, source, self._clock())

    def end(self, company: bool = False) -> None:
        with self._lock:
            self._in_flight.pop(threading.get_ident(), None)
            self.done += 1 if company else 0

    def fetched(self) -> None:
        with self._lock:
            self._in_flight.clear()
            self._fetched_at = self._clock()

    def reading(self, name: str | None) -> None:
        with self._lock:
            self._reader = (name, self._clock()) if name else None

    def line(self) -> str:
        with self._lock:
            now = self._clock()
            head = f"refresh: {(now - self._began) / 60:.0f} min in"
            if self._fetched_at is None:
                busy = sorted(((now - since, label, source)
                               for label, source, since in self._in_flight.values()),
                              reverse=True)
                where = ", ".join(f"{label} {source} {secs:.0f} s"
                                  for secs, label, source in busy) or "nothing"
                return (f"{head}; {self.done} of {self.companies} companies fetched;"
                        f" in flight: {where}")
            after = f"{(now - self._fetched_at) / 60:.0f} min after the fetch"
            if self._reader:
                name, since = self._reader
                return (f"{head}; all {self.companies} companies fetched; {after}, in the"
                        f" reader {name} for {(now - since) / 60:.0f} min")
            return (f"{head}; all {self.companies} companies fetched; {after}, between"
                    " readers (mapping, seeds, valuations)")


def _say(line: str) -> None:
    """One line on stdout with the time on it, in ``scheduled_refresh._log``'s shape."""
    print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC  {line}", flush=True)


def _heartbeat(progress: _Progress, stop: threading.Event, every_s: float, say=_say) -> None:
    while not stop.wait(every_s):
        try:
            say(progress.line())
        except Exception:                 # a line that cannot be printed never costs the run
            pass


# How many companies a muted source is still asked for on each run. A source in
# data/muted_sources.csv is known to be dead, and asking it for every company costs the
# run its timeouts: from 2026-12-18 the two Nasdaq pages timed out for all 76 companies on
# every run, 96 seconds each, about 59 minutes of the run's wall time. So a run asks the
# first MUTED_PROBES companies. If none gets an answer the rest are not asked. If one
# does, the source is back: every company is asked as usual, and freshness asks for the
# mute to be taken out. A mute that has lapsed is no mute, and its source is asked in full.
MUTED_PROBES = 3
MUTED_WAIT_S = 900.0     # the longest a worker waits on the probes before leaving it alone


class _Muted:
    """A muted source on one run: asked for a few companies, then for all or for none."""

    def __init__(self, until, probes: int = MUTED_PROBES, wait_s: float = MUTED_WAIT_S):
        self.until = until
        self._probes, self._wait_s = probes, wait_s
        self._turn = threading.Condition()
        self._begun = self._ended = 0
        self._alive = False

    def ask(self) -> bool:
        """Whether this company's fetch should run. A worker that arrives while the
        probes are out waits for what they find."""
        deadline = time.monotonic() + self._wait_s
        with self._turn:
            while True:
                if self._alive:
                    return True
                if self._begun < self._probes:
                    self._begun += 1
                    return True
                if self._ended >= self._probes:
                    return False
                left = deadline - time.monotonic()
                if left <= 0 or not self._turn.wait(timeout=left):
                    return False

    def answered(self, result) -> None:
        """A fetch this run asked for has come back."""
        with self._turn:
            if result.skipped_ttl:
                self._begun -= 1        # it did not ask, so it proved nothing: the turn goes back
            else:
                self._ended += 1
                if result.rows_fetched > 0 or not result.errors:
                    self._alive = True
            self._turn.notify_all()

    def left_alone(self, fetcher) -> RefreshResult:
        """The record of a company that was not asked: a continuity snapshot, as a TTL
        skip writes, and a note that says why."""
        try:
            fetcher._snapshot_cache()
        except Exception:                                          # noqa: BLE001
            pass
        return RefreshResult(fetcher.source, 0, [], True, 0, notes=[
            f"not asked: muted until {self.until} and the {self._probes} companies asked"
            " on this run got no answer"])


def _muted_gates(day=None) -> dict:
    """{source: _Muted} for the mutes in force on ``day`` (data/muted_sources.csv)."""
    try:
        import freshness
        return {source: _Muted(mute["until"]) for source, mute in freshness.muted(day).items()
                if not mute["lapsed"]}
    except Exception:                                              # noqa: BLE001
        return {}


def _fetch(fetcher, gates: dict) -> RefreshResult:
    """Run one company's fetcher, unless its source is muted and this run's probes have
    found it still dead."""
    gate = gates.get(fetcher.source)
    if gate is None:
        return fetcher.run()
    if not gate.ask():
        return gate.left_alone(fetcher)
    result = fetcher.run()
    gate.answered(result)
    return result


# The progress of the universe refresh a thread is running, for ``_run_refresh_all`` and
# ``_read`` to find without a change to how either is called.
_beat = threading.local()


def _apply_mac(db_path=None) -> dict:
    """The Mac's decisions into this book, by content key (one_writer.apply)."""
    import one_writer
    conn = db.get_connection(db_path)
    try:
        got = one_writer.apply(conn)
        conn.commit()
        return got
    finally:
        conn.close()


def _big_pharma(company, db_path) -> bool:
    """Whether the company is read on the big pharma engine, by the same rule the
    universe split uses. False where it cannot be told, so an unplaced company does not
    run the heavier sources."""
    try:
        import pos_granular
        conn = db.get_connection(db_path)
        try:
            row = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (company["ticker"],)).fetchone()
            return bool(row) and pos_granular.big_pharma(conn, row["id"])
        finally:
            conn.close()
    except Exception:
        return False


def _company_fetchers(company, db_path):
    """Per-company sources: prices, trials, openFDA approvals for everyone; EDGAR
    financials and filings for SEC filers with a CIK; for a company outside the SEC, its
    own workbook where it publishes one (Roche, Bayer) or else its ESEF reports by LEI."""
    fetchers = [
        PricesFetcher(company["ticker"], db_path),
        IntradayPricesFetcher(company["ticker"], db_path),
        FiveMinuteBarsFetcher(company["ticker"], db_path),
        HourlyBarsFetcher(company["ticker"], db_path),
        TrialsFetcher(company["ticker"], db_path),
        TrialsCompletedFetcher(company["ticker"], db_path),
        ApprovalsOpenFdaFetcher(company["ticker"], db_path),
        # The marketed register, which is where a vaccine or a gene therapy is dated
        # from: drugsfda carries no CBER biologics at all.
        NdcMarketingFetcher(company["ticker"], db_path),
        LabelsDailyMedFetcher(company["ticker"], db_path),
    ]
    # What the company said about itself, for the ones whose IR feed answers. Gated on
    # the seeded url so the rest of the universe does not run a fetcher that can only
    # report having nothing to read.
    if (company["ir_rss_url"] or "").strip():
        fetchers.append(PressIrFetcher(company["ticker"], db_path))
    elif (company["ir_news_url"] or "").strip():
        # Only where there is no feed. A page read through Jina is the weaker route and
        # never runs beside the stronger one.
        fetchers.append(PressPageFetcher(company["ticker"], db_path))
    # Street estimates, only where a key exists: an unkeyed checkout should not run
    # seventy fetchers that can only report having nothing to read.
    if fmp_key():
        fetchers.append(ConsensusFmpFetcher(company["ticker"], db_path))
    # The keyless street feed: annual EPS and the price target, for every listed company.
    fetchers.append(ConsensusNasdaqFetcher(company["ticker"], db_path))
    # How each of the last four quarters landed against the street, from the page beside
    # that one. Also keyless, and also for every listed company.
    fetchers.append(EarningsNasdaqFetcher(company["ticker"], db_path))
    # And the day the next are due, for the watch list (watch_dates.py).
    fetchers.append(ResultsDatesNasdaqFetcher(company["ticker"], db_path))
    # What each drug is, for every company: class read-through (class_readthrough.py)
    # pairs drugs by the ChEMBL mechanism this holds, and read for big pharma only it
    # reached 5 of the 102 modelled pipeline drugs on 2026-12-09, 65 of them at other
    # companies. It reads only marketed and Phase 2 and later assets, a few calls each.
    # What their trials posted stays big pharma only, which is where the landscape is
    # read: the results fetch alone is some 4,800 studies there. Both run after the
    # trial fetchers above, whose asset mapping they read.
    fetchers.append(PharmacologyFetcher(company["ticker"], db_path))
    if _big_pharma(company, db_path):
        fetchers.append(TrialResultsFetcher(company["ticker"], db_path))
    if company["is_sec_filer"] and company["cik"]:
        fetchers.append(FinancialsEdgarFetcher(company["ticker"], db_path))
        fetchers.append(FilingsEdgarFetcher(company["ticker"], db_path))
        # Runs after the filings fetcher, which populates the 10-K/10-Q rows whose
        # documents this one reads for the risk factors and MD&A text.
        fetchers.append(FilingTextEdgarFetcher(company["ticker"], db_path))
        # Form 4: what the company's own officers and directors did with its shares.
        # Capped per run, so a first run reads the newest forms and the year behind
        # them fills in over the following days (fetchers/insiders_edgar.py).
        fetchers.append(InsidersEdgarFetcher(company["ticker"], db_path))
    elif company["ticker"] in IR_WORKBOOKS:
        # A company with no CIK cannot be reached through EDGAR at all, and two in this
        # universe have none. Both publish a machine-readable statement of their own, and
        # that is the route: Roche's investor Finance Information Tool carries a workbook
        # of group financial data, and Bayer's online annual report carries every table in
        # it as one workbook.
        fetchers.append(FinancialsIrFetcher(company["ticker"], db_path))
    elif (company["lei"] or "").strip():
        # An EU filer with no workbook would be found by its LEI in the index of ESEF
        # annual reports. Bayer was meant to be, but the index held no German filer at all
        # on 2026-09-25, so it reads its workbook above instead.
        fetchers.append(FinancialsEsefFetcher(company["ticker"], db_path))
    return fetchers


def _universe_fetchers(db_path):
    """Sources that download one file for the whole universe (LOE weekly, product
    revenue from the SEC bulk data sets which move quarterly, the ECB daily FX
    reference set that lets the universe view convert to one display currency, and the
    EMA's authorisations, which start each product's European data protection, the
    PMDA's approvals, which start each product's Japanese re-examination period, and the
    market rates every discount rate is built on, the index and sector closes a beta
    is measured against, the Medicare prices CMS has negotiated, and the USPTO's patent
    term extensions, which name the patent that holds each molecule, the
    wording of the Orange Book's patent use codes, and the daily pulse's briefings, read
    from the files its scheduled run commits, and the SEC's quarterly Form 13F data
    sets, which say who held each company's shares at the last quarter end)."""
    return [OrangeBookFetcher(db_path), PurpleBookFetcher(db_path),
            EuMedicinesFetcher(db_path), PmdaApprovalsFetcher(db_path),
            ProductRevenueFetcher(db_path), ProductRevenueHistoryFetcher(db_path),
            FxEcbFetcher(db_path),
            NewsFdaFetcher(db_path), NewsEmaFetcher(db_path),
            PulseNewsFetcher(db_path), AdCommFetcher(db_path),
            ParagraphIvFetcher(db_path), PteFetcher(db_path),
            UseCodesFetcher(db_path),
            DemandCmsFetcher(db_path),
            RatesFredFetcher(db_path), BenchmarksFetcher(db_path),
            PolicyFedRegFetcher(db_path),
            NegotiatedPricesCmsFetcher(db_path),
            Holders13FFetcher(db_path)]


def _payer_fetchers(db_path):
    """Medicare and Medicaid prescribing and plan coverage, keyed on drug codes.

    The codes come first: the Medicaid and formulary readers join what they store to
    ``drug_codes`` and never import the codes fetcher. None of the four is a universe
    download in the sense above, because they read the asset rows, so they run in a late
    stage of the universe refresh, once the merges and the brand split have settled the
    rows, and never in a single-company refresh. Each holds its own release guard against
    a forced run, so a daily run costs a few metadata calls on most days.
    """
    return [DrugCodesRxNavFetcher(db_path), PartDPrescribersFetcher(db_path),
            MedicaidSdudFetcher(db_path), PartDFormularyFetcher(db_path)]


def _footprint_fetchers(db_path):
    """Where the trials are run, for the Footprint tab. Late in the run, because it asks only
    for the trials whose records the run's own trials fetch has just found changed: a request
    or two on most days. Display only, and never in a single-company refresh."""
    return [TrialSitesFetcher(db_path)]


# How long a run may be in flight before a later one is allowed to assume it died. A
# full universe refresh takes about an hour against seventy companies and a dozen
# sources, so anything still open after this was left behind by a process that was
# killed, not by work still going on.
STALE_RUN_HOURS = 4


class RefreshInFlight(Exception):
    """Raised when a refresh is asked for while one is already running."""

    def __init__(self, run_id: int, started_at: str):
        self.run_id, self.started_at = run_id, started_at
        super().__init__(f"refresh {run_id} has been running since {started_at}")


def _in_flight(conn):
    """The run already going, or None. A run left open by a killed process is not one."""
    return conn.execute(
        "SELECT id, started_at FROM refresh_runs"
        " WHERE finished_at IS NULL AND status = 'running'"
        "   AND started_at >= datetime('now', ?)"
        " ORDER BY id DESC LIMIT 1", (f"-{STALE_RUN_HOURS} hours",)).fetchone()


def _start_run(db_path) -> int:
    """Open a run, or refuse because one is already going.

    Two refreshes at once is not twice the work, it is the same work twice over the same
    rows: pressing Refresh all a second time put two full universe runs inside one API
    process, took it to 99% of a core, and every request behind them queued for twenty
    seconds until the app stopped loading at all. Nothing checked.
    """
    conn = db.get_connection(db_path)
    try:
        running = _in_flight(conn)
        if running is not None:
            raise RefreshInFlight(running["id"], running["started_at"])
        cur = conn.execute(
            "INSERT INTO refresh_runs (started_at, status) VALUES (datetime('now'), 'running')"
        )
        run_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    return run_id


def _finish_run(db_path, run_id: int, status: str, detail: dict) -> dict:
    conn = db.get_connection(db_path)
    try:
        conn.execute(
            """
            UPDATE refresh_runs
               SET finished_at = datetime('now'), status = ?, detail = ?
             WHERE id = ?
            """,
            (status, json.dumps(detail), run_id),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, started_at, finished_at, status, detail FROM refresh_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
    finally:
        conn.close()
    out = dict(row)
    out["detail"] = detail
    return out


def _started_at(db_path, run_id: int) -> str | None:
    conn = db.get_connection(db_path)
    try:
        row = conn.execute("SELECT started_at FROM refresh_runs WHERE id = ?",
                           (run_id,)).fetchone()
    finally:
        conn.close()
    return row["started_at"] if row else None


def _read(calls: dict, name: str, reader, *args, **kwargs):
    """Run one reader with its model calls counted at the seam (``llm.counting``).

    The count is the reader's own only because the readers run one after another. What
    is asked of the model while the fetchers run in their pool is counted as one stage.
    """
    progress = getattr(_beat, "progress", None)
    if progress is not None:
        progress.reading(name)
    try:
        with llm.counting() as count:
            out = reader(*args, **kwargs)
    finally:
        if progress is not None:
            progress.reading(None)
    calls[name] = count.as_dict()
    return out


def _health(db_path, run_id: int, sources, quiet, calls: dict, outputs: dict,
            universe: bool = False, seeds: dict | None = None) -> dict:
    """The run's health summary (``run_health``), with each reader whose every model
    call failed marked on its own entry in the detail. A whole-universe run carries the
    freshness of its value inputs beside it (``freshness.document``)."""
    import freshness
    import register_renewal
    started_at = _started_at(db_path, run_id)
    # Only a source a value rests on makes a run abnormal by failing or going quiet
    # (freshness.counts: Tier A, or a mute that has lapsed). Where the registers cannot
    # be read every source counts, as it did before.
    try:
        day = (run_health.parse_utc(started_at) or dt.datetime.now(dt.timezone.utc)).date()
        tiers_, muted_ = freshness.tiers(), freshness.muted(day)
        counted = (lambda name: freshness.counts(name, day, tiers_, muted_)) if tiers_ else None
    except Exception:                                              # noqa: BLE001
        counted = None
    registers = _newly_stale(db_path, run_id, register_renewal.health(db_path))
    quarters = _quarters_behind(db_path, run_id, started_at)
    health = run_health.summarise(
        started_at, sources, quiet, calls, llm.provider(),
        job_started_at=os.getenv("ER_JOB_STARTED_AT"), no_model=llm.reader_gap(),
        registers=registers, decisions=_stale_decisions(db_path),
        counted=counted, seeds=seeds, quarters=quarters)
    run_health.mark_failed_readers(health, outputs)
    if universe:
        # A courtesy read, like the gaps below: a failure is noted and never fails the run.
        try:
            health["freshness"] = _freshness(db_path, run_id, started_at, sources,
                                             extra=freshness.sheet_checks(registers)
                                             + freshness.quarter_checks(
                                                 (quarters or {}).get("rows")))
        except Exception as exc:                                   # noqa: BLE001
            health["freshness_error"] = f"{type(exc).__name__}: {exc}"[:300]
    # What the book leaves unvalued, measured on every run (book_gaps): bought assets
    # with no forecast, late-stage assets the engine refuses, anchors behind the latest
    # filed quarter. A courtesy read: a failure here is noted and never fails the run.
    try:
        health = run_health.with_gaps(health, book_gaps.summary(db_path))
    except Exception as exc:                                       # noqa: BLE001
        health["gaps_error"] = f"{type(exc).__name__}: {exc}"[:300]
    return health


def _quarters_behind(db_path, run_id: int, started_at) -> dict | None:
    """The companies whose product quarters lag their filed results
    (``asset_revenue.quarters_behind``, S3), and which of the companies with no product at
    that quarter were not so on the last whole-universe run (``new``). The first run that
    carries the list finds nothing new. None where it cannot be worked out: a courtesy
    read, never a reason for the run to fail."""
    try:
        import asset_revenue
        day = (run_health.parse_utc(started_at) or dt.datetime.now(dt.timezone.utc)).date()
        conn = db.get_connection(db_path)
        try:
            rows = asset_revenue.quarters_behind(conn, day.isoformat())
            before = None
            for (detail,) in conn.execute(
                    "SELECT detail FROM refresh_runs WHERE id < ? AND detail IS NOT NULL"
                    " ORDER BY id DESC LIMIT 40", (run_id,)):
                try:
                    got = json.loads(detail) or {}
                except (TypeError, ValueError):
                    continue
                if got.get("scope") == "all":
                    before = (got.get("health") or {}).get("quarters")
                    break
        finally:
            conn.close()
    except Exception:                                              # noqa: BLE001
        return None
    whole = sorted(r["ticker"] for r in rows if r.get("company_behind"))
    new = ([] if not isinstance(before, dict) or "company_behind" not in before
           else sorted(set(whole) - set(before.get("company_behind") or [])))
    return {"company_behind": whole, "new": new, "rows": rows}


def _newly_stale(db_path, run_id: int, registers):
    """The balance sheets and debt lines gone stale since the last whole-universe run,
    added to ``register_renewal.health`` as ``sheets_new`` and ``debt_new``. Diffed
    against that run's health, since the register keeps no run state (S2). The first run
    that carries the lists finds nothing new, so the companies already known do not make
    it abnormal."""
    if not isinstance(registers, dict) or "stale_sheets" not in registers:
        return registers
    before = None
    conn = db.get_connection(db_path)
    try:
        for (detail,) in conn.execute(
                "SELECT detail FROM refresh_runs WHERE id < ? AND detail IS NOT NULL"
                " ORDER BY id DESC LIMIT 40", (run_id,)):
            try:
                got = json.loads(detail) or {}
            except (TypeError, ValueError):
                continue
            if got.get("scope") == "all":
                before = (got.get("health") or {}).get("registers")
                break
    finally:
        conn.close()
    out = dict(registers)
    if not isinstance(before, dict) or "stale_sheets" not in before:
        out["sheets_new"], out["debt_new"] = [], []
        return out
    out["sheets_new"] = sorted(set(registers.get("stale_sheets") or [])
                               - set(before.get("stale_sheets") or []))
    out["debt_new"] = sorted(set(registers.get("stale_debt") or [])
                             - set(before.get("stale_debt") or []))
    return out


def _freshness(db_path, run_id: int, started_at, sources, extra=None) -> dict:
    """Each value input against its limit as this run leaves the book (``freshness``):
    the spells of failed or empty runs with this run as the newest, the ages of the
    newest prices, rates and lists, and how old the Mac's decisions were when the run
    read them (``ER_MAC_EDITS_AT``, which the workflow sets). The checks inside their
    limits are counted, not listed."""
    import freshness
    conn = db.get_connection(db_path)
    try:
        runs = [r for r in freshness.runs_from(conn) if r["id"] != run_id]
        runs.append({"id": run_id, "started_at": started_at, "sources": sources})
        doc = freshness.document(runs, conn, now=run_health.parse_utc(started_at),
                                 mac_at=os.getenv("ER_MAC_EDITS_AT"), extra=extra)
    finally:
        conn.close()
    return {"line": doc["line"], "as_of": doc["as_of"], "breaches": doc["breaches"],
            "alerting": doc["alerting"],
            "inside": sum(1 for c in doc["checks"] if c["state"] == "ok"),
            "checks": [c for c in doc["checks"] if c["state"] != "ok"]}


def _seeds_found(conn, seeded: dict) -> dict:
    """The seed files that load nothing and the corrections withheld, against their
    registers (``seed_check``). A failure is noted and never fails the run."""
    try:
        import seed_check
        return seed_check.summary(seed_check.compare(conn, seeded))
    except Exception as exc:                                       # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"[:300]}


def _stale_decisions(db_path) -> list | None:
    """Regulators' decisions the odds have not caught up with (asset_rules); None where
    they cannot be read, which the summary leaves out rather than calling a fault."""
    try:
        conn = db.get_connection(db_path)
        try:
            return asset_rules.stale_decisions(conn)
        finally:
            conn.close()
    except Exception:                                              # noqa: BLE001
        return None


def _fail_run(db_path, run_id: int, exc: BaseException) -> None:
    """Close a run the code crashed out of, rather than leaving it open forever.

    A run row is opened before the work and closed after it. Nothing stood between the
    two, so an exception anywhere in the middle left ``status = 'running'`` and
    ``finished_at`` NULL for good: five days of daily runs died on the same foreign key
    and every one of them is still, on the record, in progress. The app reads that as a
    refresh underway, and ``_in_flight`` refuses to start another until the row ages out
    of the staleness window.

    The failure is written where the run history is read, so the tab that says a refresh
    is running says what happened to it instead.
    """
    detail = {"error": f"{type(exc).__name__}: {exc}",
              "traceback": traceback.format_exc()}
    try:
        detail["health"] = run_health.crashed(_started_at(db_path, run_id), exc)
    except Exception:            # the summary is a courtesy; the failure is the record
        pass
    try:
        _finish_run(db_path, run_id, "failed", detail)
    except Exception:            # a failure to record the failure is not the story
        pass


def run_refresh(db_path=None, ticker: str = DEFAULT_TICKER) -> dict:
    ticker = ticker.upper()
    db.init(db_path)
    run_id = _start_run(db_path)
    try:
        return _run_refresh(db_path, ticker, run_id)
    except Exception as exc:
        _fail_run(db_path, run_id, exc)
        raise


def _run_refresh(db_path, ticker: str, run_id: int) -> dict:
    conn = db.get_connection(db_path)
    try:
        company = conn.execute(
            "SELECT ticker, cik, lei, is_sec_filer, ir_rss_url, ir_news_url"
            " FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
    finally:
        conn.close()

    if company is None:
        detail = {"ticker": ticker, "sources": [], "errors": [f"unknown ticker {ticker}"]}
        return _finish_run(db_path, run_id, "partial", detail)

    fetchers = _company_fetchers(company, db_path)
    for fetcher in fetchers:
        fetcher.refresh_run_id = run_id
    # Model calls are counted reader by reader (``_read``); the label reader runs inside
    # its fetcher, so the fetch stage is counted as one.
    calls: dict = {}
    with llm.counting() as fetch_calls:
        results = [fetcher.run() for fetcher in fetchers]
    calls["labels"] = fetch_calls.as_dict()

    # Bind the trials just fetched to the assets they study, before anything reads the
    # pipeline by product. A compound a company trials but does not sell becomes an
    # unmarketed asset first, so the pipeline reads as programmes rather than loose
    # studies. Both are idempotent, and neither overwrites a curated mapping. A compound
    # the seller kept when the company was bought is released first, so it is never
    # derived as the acquirer's programme. A study filed here through an acquisition the
    # company never made (another company's headline, a place read as a name) goes back
    # to the company that did buy its sponsor, or to no one.
    acquired_sponsors.release(db_path)
    retained_programmes.release(db_path)
    pipeline_assets = trial_mapping.derive_pipeline_assets(db_path)
    # Which brands are one molecule, before the trials are matched: where two rows
    # answer to the same name the holder takes the study, rather than row order.
    molecules.assign(db_path)
    mapped = trial_mapping.map_trials(db_path)
    mapped["pipeline_assets"] = pipeline_assets["created"]
    # A derived compound can lose its own trials to a longer, more specific match; those
    # empty rows are cleared so nothing counts them as programmes.
    mapped["pruned"] = trial_mapping.prune_orphan_pipeline_assets(db_path)["pruned"]
    # Retire the rows the revenue fetcher created for members that turned out not to be
    # products, and rename the ones that are a brand behind a category prefix. Before the
    # merge, so a renamed row folds into the product it was always a second copy of.
    _pruned = product_revenue_sec.prune(db_path)
    mapped["revenue_members_retired"] = _pruned["retired"]
    # A compound the registry names by ingredient can be the product openFDA lists by
    # brand. Folding the two together keeps an approved drug out of the pipeline.
    mapped["merged"] = asset_merge.merge(db_path)["merged"]
    # The claims that sit between enterprise value and the shareholders, from the data
    # sets the revenue fetcher caches. Stored here rather than read at valuation time,
    # because a quarter's numeric file is hundreds of megabytes.
    _conn = db.get_connection(db_path)
    try:
        mapped["other_claims"] = other_claims.store(_conn)["written"]
    except Exception as exc:                      # a cache that is absent or half written
        mapped["other_claims_error"] = str(exc)
    finally:
        _conn.close()
    # R&D from before XBRL, so the productivity window can reach back towards the spend
    # that bought the launches. Insert-only: a year the filer has tagged is never
    # overwritten by one an analyst read out of a filing.
    _conn = db.get_connection(db_path)
    try:
        mapped["rd_backfill"] = rd_backfill.load(_conn)["written"]
    except Exception as exc:
        mapped["rd_backfill_error"] = str(exc)
    finally:
        _conn.close()
    # Whatever is left that names a study's arm rather than a compound: a strength
    # written as a ratio, a numbered dose regimen, a molecule named with the
    # chemotherapy beside it. After the merge, so an arm the alias map or the merge
    # can claim is folded into its product rather than retired away from it.
    _arms = trial_mapping.prune_arms(db_path)
    mapped["arms_retired"] = _arms["retired"]
    mapped["arms_merged"] = _arms["merged"]
    # A brand-only row left over from a partner's product gets the ingredient the
    # universe already names, so every rule that asks a row to prove it is a drug
    # can answer for it.
    mapped["identified"] = asset_identity.fill(db_path)["named"]
    # Asset-indication pairs, once the trials know which asset they belong to. Runs after
    # mapping and merging, since a pair is only as good as the asset behind it.
    # Again after the merges, so a row that only exists now is grouped too.
    mapped["molecules"] = molecules.assign(db_path)["groups_with_siblings"]
    # Studies go to the brand whose label covers them before the pairs are built, so a
    # pair is made on the product the study is about. Built first and split after, every
    # obesity study of semaglutide made its pairs on Ozempic and Wegovy held none, and
    # its readouts asked for an obesity layer the Wegovy model already carries. The split
    # runs again below for brands only identified later in the refresh.
    brand_split.split(db_path)
    mapped["asset_indications"] = indication_mapping.build(db_path)["pairs"]
    # The analyst's corrections to the marketed register: products licensed under a name
    # the maps do not know, and products withdrawn from sale. Before the seeds, so a
    # product added here can be seeded in the same run.
    _register = curated_register.apply(db_path)
    mapped["register_added"], mapped["register_retired"] = (_register["added"],
                                                            _register["retired"])
    # Programmes the company has stopped, retired after the merges so a retirement
    # lands on the row that survives them. Rebuilt from the file every run.
    mapped["programmes_retired"] = discontinued.apply(db_path)["retired"]
    # The curated assumption seeds, insert-only: a rebuilt database gets the layer back,
    # and an analyst's live edit is never overwritten by the file it started from.
    conn = db.get_connection(db_path)
    try:
        seeded = assumptions_module.load_seeds(conn)
        mapped["assumption_seeds"] = seeded["written"]
        # The files that load nothing and the corrections the book keeps, named against
        # their registers (seed_check.py). The written count alone hid them (SM-2).
        seeds_found = _seeds_found(conn, seeded)
        # The analyst's hand edits and readout resolutions from the Mac, which the seeds
        # do not carry (local_edits.py): written only where this book differs.
        mapped["local_edits"] = local_edits.apply(conn)
        mapped["line_seeds"] = company_lines.load_seeds(conn)["written"]
        mapped["consensus_seeds"] = consensus_module.load_seeds(conn)["written"]
        # Hand-entered catalysts from the repo, so a rebuilt book carries the FDA
        # decisions a person dated from a filing. After the seeds, so the assets exist.
        mapped["curated_catalysts"] = curated_catalysts.load(conn)["written"]
        # Results a company announced that no reader placed, entered by hand with their
        # source. Before the resolver, so it finds those readouts closed.
        mapped["announced_readouts"] = announced_readouts.load(conn)["resolved"]
        # Resolutions a person found wrong, overturned from the repo: appended, never
        # edited. After the hand results, before the resolver reads the calendar.
        got = readout_corrections.apply(conn)
        mapped["readout_corrections"] = got["corrected"] + got["reopened"]
        # A balance sheet the filer has published that companyfacts does not carry yet.
        # Insert-only, so the day EDGAR tags the period its own figure takes over.
        mapped["balance_updates"] = balance_updates.load(conn)["written"]
        # Regional sales a filer prints but does not tag. After the product revenue
        # fetcher, so the curated rows are written over the assets it resolved.
        mapped["region_revenue"] = regional_loe.load_curated_revenue(conn)
        mapped["product_revenue"] = asset_revenue.load_curated(conn)
        # Every unreviewed evidence grade re-read from its row's source text.
        mapped["evidence_graded"] = sum(evidence.backfill(conn).values())
        conn.commit()
    finally:
        conn.close()
    # Last resort for a brand nothing on file can identify, asked of openFDA by brand
    # rather than by sponsor. Soft: a failure here leaves a row unidentified, not a run
    # broken.
    try:
        mapped["identified"] += brand_lookup_openfda.resolve(db_path)["found"]
    except Exception as exc:                      # network, and never fatal
        mapped["brand_lookup_error"] = str(exc)
    # One molecule sold as two products: the registry names the ingredient, so the
    # label decides which brand a study belongs to.
    mapped["brand_split"] = brand_split.split(db_path)["moved"]
    # What each drug is, on the modality axis, once the asset rows are final. Reads
    # only text that refers to the asset itself, so it runs after the merge and split.
    mapped["themes"] = themes.derive(db_path)["tagged"]
    # The company axis, read from the filing sections stored above. It runs after the
    # filing text fetch, since it reads what that stored.
    mapped["company_themes"] = themes.derive_companies(db_path)["tagged"]
    # Programmes the filing describes and the registry has never seen: preclinical work
    # and anything with an IND and no study yet. Runs after the merge, so a code that
    # does have a trial is already on one asset row and gets skipped here.
    pipeline_filing.prune(db_path)
    mapped["filing_programmes"] = pipeline_filing.build(db_path)["created"]
    # Money raised after the last balance sheet date, read out of the same text. Runs
    # after the filing text fetch and before the runway is read anywhere, since it moves
    # the cash figure every downstream view divides by.
    mapped["financings"] = financings.build(db_path)["written"]
    # A voucher sold after the balance sheet date is the same gap and the larger
    # number, and no XBRL fact carries the sale until the next quarter closes.
    mapped["vouchers"] = vouchers.build(db_path)["written"]
    # What a deal pays, out of the press release furnished with the 8-K. A deal
    # caught from a news headline arrives with a counterparty and no size, and the
    # text that states the terms is already stored by the filing-text fetch.
    # A counterparty that is not a party puts another company's transaction on this
    # company's page, so the table is cleared of them before the terms are read.
    mapped["deal_parties"] = deals.prune_parties(db_path)["dropped"]
    mapped["deal_terms"] = _read(calls, "deal_terms", deals.enrich, db_path)["filled"]
    # The acquisition ledger, from the acquirer's own 10-Qs (data/acquisitions.csv):
    # after the parser, so the curated row is the one the duplicates fold into.
    _conn = db.get_connection(db_path)
    try:
        mapped["acquisitions"] = acquisitions.load(_conn)["written"]
    finally:
        _conn.close()
    # What became of the catalysts whose dates have passed, read back from the approvals
    # and the announced readouts, before the derivation below withdraws a derived row
    # whose date is behind it. Resolving first is what turns the calendar into a record.
    # The announced results, read before the resolver so a result found this run
    # closes its catalyst this run: the filings, the rows an earlier pass read from the
    # envelope, the companies' own releases, and the registry's record of the trials
    # that fell due.
    trial_reads = _read(calls, "trial_readouts", trial_readouts.extract, db_path)
    trial_reads["reread"] = _read(calls, "trial_readouts.reread",
                                  trial_readouts.reread, db_path)
    trial_reads["press"] = _read(calls, "press_readouts", press_readouts.extract,
                                 db_path)
    trial_reads["registry"] = registry_readouts.extract(db_path)
    # A posted result tied to its study by registry number or by the study's own name,
    # with the outcome in the source's words, is recorded here without a click; the rest
    # is kept on file with why. Before the resolver, so it finds those readouts closed.
    # The names come from the registry, asked once a study; a registry that does not
    # answer costs the names of that batch and nothing else.
    try:
        trial_reads["study_names"] = landed_readouts.fill_names(db_path)
    except Exception as exc:  # noqa: BLE001
        trial_reads["study_names"] = {"errors": [str(exc)]}
    # The opening of each release read before openings were kept, which names the study
    # the result is about; the page alone, no model.
    try:
        trial_reads["release_leads"] = press_readouts.fill_leads(db_path)
    except Exception as exc:  # noqa: BLE001
        trial_reads["release_leads"] = {"errors": [str(exc)]}
    # A release that names several studies of its drug, read study by study, so the
    # resolver can close each on its own sentence (study_outcomes.py).
    trial_reads["per_study"] = _read(calls, "study_outcomes", study_outcomes.extract,
                                     db_path)
    mapped["landed_readouts"] = landed_readouts.run(db_path, refresh_run_id=run_id)
    mapped["catalyst_outcomes"] = catalyst_outcomes.resolve(db_path)
    # Then the step each close owes the model, whoever closed it (stepper.py).
    mapped["stepper"] = _read(calls, "stepper", stepper.run, db_path)
    # The Mac's decisions first (one_writer.py): what it decided is not decided again.
    mapped["one_writer"] = _read(calls, "one_writer", _apply_mac, db_path)
    # The asset events sized by rule, before the model (asset_rules.py).
    mapped["asset_rules"] = _read(calls, "asset_rules", asset_rules.run, db_path)
    # And the model's size for what no stated legs priced (sizer.py).
    mapped["sizer"] = _read(calls, "sizer", sizer.run, db_path)
    # Derived readouts run after the trial fetch and before the diff, so a completion
    # date that moved this run is already a catalyst by the time changes are computed.
    readouts = catalysts.derive_readouts(db_path)
    # The company's own timing for each late-stage readout, read from the new results
    # releases and quarterly reports and put on the readouts just derived, with the
    # result window of each study that has completed (readout_timing.py). The Mac reads;
    # the scheduled run applies the register.
    mapped["readout_timing"] = _read(calls, "readout_timing", readout_timing.extract, db_path)
    goals = _read(calls, "pdufa", pdufa.extract, db_path)
    # The company's own regulatory decisions, and FDA's published refusal letters
    # (regulatory_events.py).
    mapped["regulatory_events"] = _read(calls, "regulatory_events", regulatory_events.extract,
                                        db_path)
    mapped["company_events"] = _read(calls, "company_events", company_events.extract, db_path)
    try:
        # EMA's opinions and decisions, from its own feed with no model (ema_events.py).
        mapped["ema_events"] = ema_events.read(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["ema_events"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    try:
        mapped["crl_letters"] = regulatory_events.confirm_letters(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["crl_letters"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    # And FDA's own record of approvals, the next morning (drugsfda_confirm.py).
    try:
        mapped["drugsfda"] = drugsfda_confirm.confirm_approvals(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["drugsfda"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    # Join what the extractor wrote to an asset and an indication. It writes a ticker and
    # a title and never an asset id, so without this the probability model cannot see a
    # filing at all. Runs after every extract, including one that found nothing, because
    # a row can also arrive by hand.
    _rc = db.get_connection(db_path)
    try:
        goals["resolved"] = applications.resolve(_rc)
    finally:
        _rc.close()
    # Management guidance out of the same filings, ledgered so the model spend is
    # bounded to sections not yet read.
    guided = _read(calls, "guidance", guidance_module.extract, db_path)
    # After the filing text is on file, derive a biologic LOE for the valuation from the
    # 12-year floor and any cliff year the 10-K discloses.
    bio_loe = _read(calls, "biologic_loe", biologic_loe.derive, db_path)
    # Product revenue the SEC data sets do not tag, read from the filing's own table.
    mdna_revenue = revenue_mdna.extract(db_path)["written"]
    # And the quarterly table in the earnings exhibit, which is the only place a product
    # acquired mid-year appears until the next 10-K.
    quarter_revenue = revenue_earnings.extract(db_path)["written"]
    deal_reads = _read(calls, "deals", deals.extract, db_path)
    # Who runs the company. Item 5.02 filings are already on file; this reads the
    # ones that report a senior change rather than a board rotation.
    leaders = leadership.detect(db_path, run_id)
    # Headlines run after the filings, so a deal the company has already described in
    # its own words is never restated from a news summary.
    news_deals = DealsNewsFetcher(db_path, ticker)
    news_deals.refresh_run_id = run_id
    results.append(news_deals.run())
    changes = diff.detect_changes(db_path, run_id)  # snapshot diff -> changes feed
    # The submission the press release announces, read after the diff has filed it. The
    # derivation reads the whole feed rather than this company's slice, which costs
    # nothing and keeps one refresh from leaving the calendar in a state another would
    # not have.
    filed = submissions.derive(db_path)
    # Re-point the history tables at the asset rows this build gave out. A rebuild
    # restores them before seed.py recreates the assets, so every id they carry was
    # issued by an earlier build: 545 of 1,815 gate_calls rows pointed at no asset at
    # all on 2026-10-26. Runs once the asset rows are settled, and never guesses.
    relinked = relink.run(db_path)
    status = "partial" if any(r.errors for r in results) else "complete"
    sources = [asdict(r) for r in results]
    health = _health(db_path, run_id, sources, [], calls, {
        "pdufa": goals, "guidance": guided, "biologic_loe": bio_loe,
        "trial_readouts": trial_reads, "trial_readouts.reread": trial_reads["reread"],
        "press_readouts": trial_reads["press"], "deals": deal_reads}, seeds=seeds_found)
    if health["readers_failed"]:
        status = "partial"             # a reader that read nothing is not a clean run
    detail = {"ticker": ticker, "health": health, "sources": sources,
              "readouts": readouts, "pdufa": goals, "submissions": filed,
              "relinked": relinked, "guidance": guided,
              "biologic_loe": bio_loe,
              "trial_mapping": mapped,
              "trial_readouts": trial_reads, "mdna_revenue": mdna_revenue,
              "quarter_revenue": quarter_revenue, "deals": deal_reads,
              "leadership": leaders, "changes": changes}
    return _finish_run(db_path, run_id, status, detail)


def run_refresh_all(db_path=None, force: bool = False) -> dict:
    """Refresh the whole universe: prices for all, financials for SEC filers.

    ``force`` ignores every TTL. The daily job sets it, because a scheduled run that
    skips is a run that did nothing, and on a database rebuilt from exported history
    every source looks freshly fetched while its data is absent. On a database restored
    whole it is ``fetchers.base.DAILY`` instead: every source due daily or faster still
    fetches, and the weekly and monthly ones skip inside their TTL, since their data is
    there.
    """
    # The code the run's values carry is the checkout as the run finds it, read before
    # anything here writes: the readers append rows to registers under data/, which are
    # inputs, not code (fingerprint.py). A failure leaves it to the recording to read.
    try:
        fingerprint.code()
    except Exception:                                              # noqa: BLE001
        pass
    db.init(db_path)
    run_id = _start_run(db_path)
    # Where the run is, said every HEARTBEAT_S for as long as it lasts (_Progress).
    progress, stop = _Progress(), threading.Event()
    _beat.progress = progress
    if HEARTBEAT_S > 0:
        threading.Thread(target=_heartbeat, args=(progress, stop, HEARTBEAT_S),
                         name="refresh-heartbeat", daemon=True).start()
    try:
        return _run_refresh_all(db_path, force, run_id)
    except Exception as exc:
        _fail_run(db_path, run_id, exc)
        raise
    finally:
        stop.set()
        _beat.progress = None


def went_quiet(db_path, by_source: dict, run_id: int | None = None) -> list[dict]:
    """Sources that fetched nothing this run after reaching rows on an earlier one.

    A run is marked partial by errors alone, so a source that answers cleanly and parses
    nothing finishes complete and says nothing. That is how the Purple Book fetcher ran
    blind: a date format changed, every row was dropped, no exception was raised, and the
    register it carries went unread for weeks while the runs reported success.

    Zero rows is not itself a failure. Most sources have quiet days and a status that
    says partial every day teaches the analyst to ignore the word. What is a failure is a
    source that used to return rows and now returns none, so the test is against this
    source's own last productive run rather than against zero.

    ``quiet_runs`` counts the runs in a row, this one included, in which the source was
    asked and returned nothing. One quiet run is usually a quiet day: in the committed
    log to 2026-11-23, 31 of the 33 spells that ended by themselves lasted one or two
    runs, and the other two were gaps in the pulse feed of three and five. The health
    summary (run_health) reads the count to tell a quiet day from a fault.
    """
    live = {name: agg for name, agg in by_source.items()
            if agg["rows_fetched"] == 0 and agg["ran"] > agg["skipped_ttl"]
            and not agg["errors"]}
    if not live:
        return []
    conn = db.get_connection(db_path)
    try:
        runs = conn.execute(
            "SELECT id, started_at, detail FROM refresh_runs"
            " WHERE detail IS NOT NULL AND id != IFNULL(?, -1)"
            " ORDER BY id DESC LIMIT 30", (run_id,)).fetchall()
    finally:
        conn.close()
    quiet = []
    for name in sorted(live):
        quiet_runs = 1
        for run in runs:
            try:
                sources = (json.loads(run["detail"]) or {}).get("sources") or []
            except (TypeError, ValueError):
                continue
            was = next((s for s in sources if s.get("source") == name), None)
            if not was:
                continue
            if not was.get("rows_fetched"):
                # A run that skipped it on the TTL did not ask, so it is not a quiet one.
                if was.get("ran", 1) > (was.get("skipped_ttl") or 0):
                    quiet_runs += 1
                continue
            quiet.append({"source": name, "last_rows": was["rows_fetched"],
                          "last_run": run["id"], "last_seen": run["started_at"],
                          "quiet_runs": quiet_runs})
            break
    return quiet


def _run_refresh_all(db_path, force: bool, run_id: int) -> dict:
    conn = db.get_connection(db_path)
    try:
        companies = conn.execute(
            "SELECT ticker, cik, lei, is_sec_filer, ir_rss_url, ir_news_url"
            " FROM companies ORDER BY ticker"
        ).fetchall()
    finally:
        conn.close()

    # Rows a parser derived before its code changed are derived again from the payloads
    # the book keeps, before anything is fetched: the run's record then shows what the
    # change of program moved apart from what the day's data moved, and a filer EDGAR
    # does not answer for today still gets the fix (rederive.py, audit FR-6). Soft.
    try:
        import rederive
        rederived = rederive.summary(rederive.run(db_path, apply=True, when="changed"))
    except Exception as exc:                                       # noqa: BLE001
        rederived = {"error": f"{type(exc).__name__}: {exc}"[:300]}

    by_source: dict[str, dict] = {}
    lock = threading.Lock()

    def record(result, label):
        with lock:
            _record_locked(result, label)

    def _record_locked(result, label):
        agg = by_source.setdefault(
            result.source,
            {"source": result.source, "rows_fetched": 0, "errors": [], "notes": [],
             "skipped_ttl": 0, "ran": 0, "elapsed_ms": 0},
        )
        agg["rows_fetched"] += result.rows_fetched
        agg["ran"] += 1
        agg["skipped_ttl"] += 1 if result.skipped_ttl else 0
        agg["elapsed_ms"] += result.elapsed_ms
        agg["errors"].extend(f"{label}: {e}" for e in result.errors)
        agg["notes"].extend(f"{label}: {n}" for n in result.notes)

    # Where the run is, for its heartbeat (run_refresh_all starts it and holds it here).
    progress = getattr(_beat, "progress", None) or _Progress()
    progress.fetching(len(companies))

    # Universe downloads (Orange/Purple Book) run once for the whole universe.
    for fetcher in _universe_fetchers(db_path):
        fetcher.refresh_run_id = run_id
        fetcher.force = force
        progress.begin("universe", fetcher.source)
        record(fetcher.run(), fetcher.entity_key)
    progress.end()

    # Companies run in parallel; each company's own fetchers stay sequential. A muted
    # source is asked for a few companies and then for all or for none (_Muted).
    gates = _muted_gates()

    def run_company(company):
        for fetcher in _company_fetchers(company, db_path):
            fetcher.refresh_run_id = run_id
            fetcher.force = force
            progress.begin(company["ticker"], fetcher.source)
            record(_fetch(fetcher, gates), company["ticker"])
        progress.end(company=True)

    # Model calls are counted reader by reader (``_read``); the label reader runs inside
    # its fetcher, on the pool's threads, so the fetch stage is counted as one.
    calls: dict = {}
    with llm.counting() as fetch_calls:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            list(pool.map(run_company, companies))
    progress.fetched()
    calls["labels"] = fetch_calls.as_dict()

    # Bind the trials just fetched to the assets they study, before anything reads the
    # pipeline by product. A compound a company trials but does not sell becomes an
    # unmarketed asset first, so the pipeline reads as programmes rather than loose
    # studies. Both are idempotent, and neither overwrites a curated mapping. A compound
    # the seller kept when the company was bought is released first, so it is never
    # derived as the acquirer's programme. A study filed here through an acquisition the
    # company never made (another company's headline, a place read as a name) goes back
    # to the company that did buy its sponsor, or to no one.
    acquired_sponsors.release(db_path)
    retained_programmes.release(db_path)
    pipeline_assets = trial_mapping.derive_pipeline_assets(db_path)
    # Which brands are one molecule, before the trials are matched: where two rows
    # answer to the same name the holder takes the study, rather than row order.
    molecules.assign(db_path)
    mapped = trial_mapping.map_trials(db_path)
    mapped["pipeline_assets"] = pipeline_assets["created"]
    # A derived compound can lose its own trials to a longer, more specific match; those
    # empty rows are cleared so nothing counts them as programmes.
    mapped["pruned"] = trial_mapping.prune_orphan_pipeline_assets(db_path)["pruned"]
    # Retire the rows the revenue fetcher created for members that turned out not to be
    # products, and rename the ones that are a brand behind a category prefix. Before the
    # merge, so a renamed row folds into the product it was always a second copy of.
    _pruned = product_revenue_sec.prune(db_path)
    mapped["revenue_members_retired"] = _pruned["retired"]
    # A compound the registry names by ingredient can be the product openFDA lists by
    # brand. Folding the two together keeps an approved drug out of the pipeline.
    mapped["merged"] = asset_merge.merge(db_path)["merged"]
    # The claims that sit between enterprise value and the shareholders, from the data
    # sets the revenue fetcher caches. Stored here rather than read at valuation time,
    # because a quarter's numeric file is hundreds of megabytes.
    _conn = db.get_connection(db_path)
    try:
        mapped["other_claims"] = other_claims.store(_conn)["written"]
    except Exception as exc:                      # a cache that is absent or half written
        mapped["other_claims_error"] = str(exc)
    finally:
        _conn.close()
    # R&D from before XBRL, so the productivity window can reach back towards the spend
    # that bought the launches. Insert-only: a year the filer has tagged is never
    # overwritten by one an analyst read out of a filing.
    _conn = db.get_connection(db_path)
    try:
        mapped["rd_backfill"] = rd_backfill.load(_conn)["written"]
    except Exception as exc:
        mapped["rd_backfill_error"] = str(exc)
    finally:
        _conn.close()
    # Whatever is left that names a study's arm rather than a compound: a strength
    # written as a ratio, a numbered dose regimen, a molecule named with the
    # chemotherapy beside it. After the merge, so an arm the alias map or the merge
    # can claim is folded into its product rather than retired away from it.
    _arms = trial_mapping.prune_arms(db_path)
    mapped["arms_retired"] = _arms["retired"]
    mapped["arms_merged"] = _arms["merged"]
    # A brand-only row left over from a partner's product gets the ingredient the
    # universe already names, so every rule that asks a row to prove it is a drug
    # can answer for it.
    mapped["identified"] = asset_identity.fill(db_path)["named"]
    # Asset-indication pairs, once the trials know which asset they belong to. Runs after
    # mapping and merging, since a pair is only as good as the asset behind it.
    # Again after the merges, so a row that only exists now is grouped too.
    mapped["molecules"] = molecules.assign(db_path)["groups_with_siblings"]
    # Studies go to the brand whose label covers them before the pairs are built, so a
    # pair is made on the product the study is about. Built first and split after, every
    # obesity study of semaglutide made its pairs on Ozempic and Wegovy held none, and
    # its readouts asked for an obesity layer the Wegovy model already carries. The split
    # runs again below for brands only identified later in the refresh.
    brand_split.split(db_path)
    mapped["asset_indications"] = indication_mapping.build(db_path)["pairs"]
    # The analyst's corrections to the marketed register: products licensed under a name
    # the maps do not know, and products withdrawn from sale. Before the seeds, so a
    # product added here can be seeded in the same run.
    _register = curated_register.apply(db_path)
    mapped["register_added"], mapped["register_retired"] = (_register["added"],
                                                            _register["retired"])
    # Programmes the company has stopped, retired after the merges so a retirement
    # lands on the row that survives them. Rebuilt from the file every run.
    mapped["programmes_retired"] = discontinued.apply(db_path)["retired"]
    # The curated assumption seeds, insert-only: a rebuilt database gets the layer back,
    # and an analyst's live edit is never overwritten by the file it started from.
    conn = db.get_connection(db_path)
    try:
        seeded = assumptions_module.load_seeds(conn)
        mapped["assumption_seeds"] = seeded["written"]
        # The files that load nothing and the corrections the book keeps, named against
        # their registers (seed_check.py). The written count alone hid them (SM-2).
        seeds_found = _seeds_found(conn, seeded)
        # The analyst's hand edits and readout resolutions from the Mac, which the seeds
        # do not carry (local_edits.py): written only where this book differs.
        mapped["local_edits"] = local_edits.apply(conn)
        mapped["line_seeds"] = company_lines.load_seeds(conn)["written"]
        mapped["consensus_seeds"] = consensus_module.load_seeds(conn)["written"]
        # Hand-entered catalysts from the repo, so a rebuilt book carries the FDA
        # decisions a person dated from a filing. After the seeds, so the assets exist.
        mapped["curated_catalysts"] = curated_catalysts.load(conn)["written"]
        # Results a company announced that no reader placed, entered by hand with their
        # source. Before the resolver, so it finds those readouts closed.
        mapped["announced_readouts"] = announced_readouts.load(conn)["resolved"]
        # Resolutions a person found wrong, overturned from the repo: appended, never
        # edited. After the hand results, before the resolver reads the calendar.
        got = readout_corrections.apply(conn)
        mapped["readout_corrections"] = got["corrected"] + got["reopened"]
        # A balance sheet the filer has published that companyfacts does not carry yet.
        # Insert-only, so the day EDGAR tags the period its own figure takes over.
        mapped["balance_updates"] = balance_updates.load(conn)["written"]
        # Regional sales a filer prints but does not tag. After the product revenue
        # fetcher, so the curated rows are written over the assets it resolved.
        mapped["region_revenue"] = regional_loe.load_curated_revenue(conn)
        mapped["product_revenue"] = asset_revenue.load_curated(conn)
        # Every unreviewed evidence grade re-read from its row's source text.
        mapped["evidence_graded"] = sum(evidence.backfill(conn).values())
        conn.commit()
    finally:
        conn.close()
    # Last resort for a brand nothing on file can identify, asked of openFDA by brand
    # rather than by sponsor. Soft: a failure here leaves a row unidentified, not a run
    # broken.
    try:
        mapped["identified"] += brand_lookup_openfda.resolve(db_path)["found"]
    except Exception as exc:                      # network, and never fatal
        mapped["brand_lookup_error"] = str(exc)
    # One molecule sold as two products: the registry names the ingredient, so the
    # label decides which brand a study belongs to.
    mapped["brand_split"] = brand_split.split(db_path)["moved"]
    # What each drug is, on the modality axis, once the asset rows are final. Reads
    # only text that refers to the asset itself, so it runs after the merge and split.
    mapped["themes"] = themes.derive(db_path)["tagged"]
    # The company axis, read from the filing sections stored above. It runs after the
    # filing text fetch, since it reads what that stored.
    mapped["company_themes"] = themes.derive_companies(db_path)["tagged"]
    # Programmes the filing describes and the registry has never seen: preclinical work
    # and anything with an IND and no study yet. Runs after the merge, so a code that
    # does have a trial is already on one asset row and gets skipped here.
    pipeline_filing.prune(db_path)
    mapped["filing_programmes"] = pipeline_filing.build(db_path)["created"]
    # Money raised after the last balance sheet date, read out of the same text. Runs
    # after the filing text fetch and before the runway is read anywhere, since it moves
    # the cash figure every downstream view divides by.
    mapped["financings"] = financings.build(db_path)["written"]
    # A voucher sold after the balance sheet date is the same gap and the larger
    # number, and no XBRL fact carries the sale until the next quarter closes.
    mapped["vouchers"] = vouchers.build(db_path)["written"]
    # What a deal pays, out of the press release furnished with the 8-K. A deal
    # caught from a news headline arrives with a counterparty and no size, and the
    # text that states the terms is already stored by the filing-text fetch.
    # A counterparty that is not a party puts another company's transaction on this
    # company's page, so the table is cleared of them before the terms are read.
    mapped["deal_parties"] = deals.prune_parties(db_path)["dropped"]
    mapped["deal_terms"] = _read(calls, "deal_terms", deals.enrich, db_path)["filled"]
    # The acquisition ledger, from the acquirer's own 10-Qs (data/acquisitions.csv):
    # after the parser, so the curated row is the one the duplicates fold into.
    _conn = db.get_connection(db_path)
    try:
        mapped["acquisitions"] = acquisitions.load(_conn)["written"]
    finally:
        _conn.close()
    trial_reads = _read(calls, "trial_readouts", trial_readouts.extract, db_path)
    trial_reads["reread"] = _read(calls, "trial_readouts.reread",
                                  trial_readouts.reread, db_path)
    trial_reads["press"] = _read(calls, "press_readouts", press_readouts.extract,
                                 db_path)
    trial_reads["registry"] = registry_readouts.extract(db_path)
    # A posted result tied to its study by registry number or by the study's own name,
    # with the outcome in the source's words, is recorded here without a click; the rest
    # is kept on file with why. Before the resolver, so it finds those readouts closed.
    # The names come from the registry, asked once a study; a registry that does not
    # answer costs the names of that batch and nothing else.
    try:
        trial_reads["study_names"] = landed_readouts.fill_names(db_path)
    except Exception as exc:  # noqa: BLE001
        trial_reads["study_names"] = {"errors": [str(exc)]}
    # The opening of each release read before openings were kept, which names the study
    # the result is about; the page alone, no model.
    try:
        trial_reads["release_leads"] = press_readouts.fill_leads(db_path)
    except Exception as exc:  # noqa: BLE001
        trial_reads["release_leads"] = {"errors": [str(exc)]}
    # A release that names several studies of its drug, read study by study, so the
    # resolver can close each on its own sentence (study_outcomes.py).
    trial_reads["per_study"] = _read(calls, "study_outcomes", study_outcomes.extract,
                                     db_path)
    mapped["landed_readouts"] = landed_readouts.run(db_path, refresh_run_id=run_id)
    mapped["catalyst_outcomes"] = catalyst_outcomes.resolve(db_path)
    # Then the step each close owes the model, whoever closed it (stepper.py).
    mapped["stepper"] = _read(calls, "stepper", stepper.run, db_path)
    # The Mac's decisions first (one_writer.py): what it decided is not decided again.
    mapped["one_writer"] = _read(calls, "one_writer", _apply_mac, db_path)
    # The asset events sized by rule, before the model (asset_rules.py).
    mapped["asset_rules"] = _read(calls, "asset_rules", asset_rules.run, db_path)
    # And the model's size for what no stated legs priced (sizer.py).
    mapped["sizer"] = _read(calls, "sizer", sizer.run, db_path)
    readouts = catalysts.derive_readouts(db_path)
    # The company's own timing for each late-stage readout, read from the new results
    # releases and quarterly reports and put on the readouts just derived, with the
    # result window of each study that has completed (readout_timing.py). The Mac reads;
    # the scheduled run applies the register.
    mapped["readout_timing"] = _read(calls, "readout_timing", readout_timing.extract, db_path)
    # PDUFA dates have no free calendar, so they are read out of the 8-K that announces
    # the acceptance. Without an Anthropic key this reports that it did nothing.
    goals = _read(calls, "pdufa", pdufa.extract, db_path)
    # The company's own regulatory decisions, and FDA's published refusal letters
    # (regulatory_events.py).
    mapped["regulatory_events"] = _read(calls, "regulatory_events", regulatory_events.extract,
                                        db_path)
    mapped["company_events"] = _read(calls, "company_events", company_events.extract, db_path)
    try:
        # EMA's opinions and decisions, from its own feed with no model (ema_events.py).
        mapped["ema_events"] = ema_events.read(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["ema_events"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    try:
        mapped["crl_letters"] = regulatory_events.confirm_letters(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["crl_letters"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    # And FDA's own record of approvals, the next morning (drugsfda_confirm.py).
    try:
        mapped["drugsfda"] = drugsfda_confirm.confirm_approvals(db_path)
    except Exception as exc:                                    # noqa: BLE001
        mapped["drugsfda"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    # Join what the extractor wrote to an asset and an indication. It writes a ticker and
    # a title and never an asset id, so without this the probability model cannot see a
    # filing at all. Runs after every extract, including one that found nothing, because
    # a row can also arrive by hand.
    _rc = db.get_connection(db_path)
    try:
        goals["resolved"] = applications.resolve(_rc)
    finally:
        _rc.close()
    # Management guidance out of the same filings, ledgered so the model spend is
    # bounded to sections not yet read.
    guided = _read(calls, "guidance", guidance_module.extract, db_path)
    bio_loe = _read(calls, "biologic_loe", biologic_loe.derive, db_path)
    # Product revenue the SEC data sets do not tag, read from the filing's own table.
    mdna_revenue = revenue_mdna.extract(db_path)["written"]
    # And the quarterly table in the earnings exhibit, which is the only place a product
    # acquired mid-year appears until the next 10-K.
    quarter_revenue = revenue_earnings.extract(db_path)["written"]
    deal_reads = _read(calls, "deals", deals.extract, db_path)
    # Who runs the company. Item 5.02 filings are already on file; this reads the
    # ones that report a senior change rather than a board rotation.
    leaders = leadership.detect(db_path, run_id)
    # Medicare and Medicaid prescribing and Part D plan coverage, read once the asset
    # rows are final and before the diff, which reads the coverage snapshots they write.
    for fetcher in _payer_fetchers(db_path) + _footprint_fetchers(db_path):
        fetcher.refresh_run_id = run_id
        fetcher.force = force
        record(fetcher.run(), fetcher.entity_key)
    # Headlines last, for the licensing deals the filings name only in aggregate.
    news_deals = DealsNewsFetcher(db_path)
    news_deals.refresh_run_id = run_id
    record(news_deals.run(), news_deals.entity_key)
    changes = diff.detect_changes(db_path, run_id)  # snapshot diff -> changes feed
    # The submission itself, from the press release that announces it. A readout and a
    # PDUFA date bracketed the moment an asset left Phase 3 and nothing recorded it, so
    # the event the whole p3_to_nda gate is about was the one the calendar could not
    # show. Runs after the diff has filed the press rows it reads.
    filed = submissions.derive(db_path)
    # Re-point the history tables at the asset rows this build gave out. A rebuild
    # restores them before seed.py recreates the assets, so every id they carry was
    # issued by an earlier build: 545 of 1,815 gate_calls rows pointed at no asset at
    # all on 2026-10-26. Runs once the asset rows are settled, and never guesses.
    relinked = relink.run(db_path)
    # A source that parsed nothing it used to parse is reported as an error, because that
    # is what it is: the only difference from one that raised is that nothing raised.
    quiet = went_quiet(db_path, by_source, run_id)
    for gone in quiet:
        by_source[gone["source"]]["errors"].append(
            f"returned no rows; the last run that reached it returned "
            f"{gone['last_rows']} ({str(gone['last_seen'])[:10]})")
    status = "partial" if any(s["errors"] for s in by_source.values()) else "complete"
    # One summary of whether the run was normal, at the head of its detail: the hour it
    # began, the sources that erred or went quiet, and the readers the model failed on
    # every call. Such a reader makes the run partial whatever the sources did, and its
    # own entry below stops saying "ok".
    health = _health(db_path, run_id, list(by_source.values()), quiet, calls, {
        "pdufa": goals, "guidance": guided, "biologic_loe": bio_loe,
        "trial_readouts": trial_reads, "trial_readouts.reread": trial_reads["reread"],
        "press_readouts": trial_reads["press"], "deals": deal_reads}, universe=True,
        seeds=seeds_found)
    if health["readers_failed"]:
        status = "partial"
    detail = {"scope": "all", "companies": len(companies), "health": health,
              "went_quiet": quiet,
              # Which TTLs held: True fetched everything, "daily" let slower sources
              # skip, False is an analyst's refresh.
              "force": force,
              "sources": list(by_source.values()), "readouts": readouts,
              "trial_mapping": mapped,
              "pdufa": goals, "submissions": filed, "relinked": relinked,
              "guidance": guided, "biologic_loe": bio_loe,
              "trial_readouts": trial_reads, "mdna_revenue": mdna_revenue,
              "quarter_revenue": quarter_revenue,
              "deals": deal_reads, "leadership": leaders, "changes": changes,
              # What was derived again from stored payloads before the fetch (rederive).
              "rederived": rederived}
    # Whether a pending acquisition closed, from the target's own 8-K (deal_closings.py).
    # Before the valuations, so a deal that completed counts in today's call. Soft.
    try:
        import deal_closings
        detail["deal_closings"] = deal_closings.check(db_path)
    except Exception as exc:                                       # noqa: BLE001
        detail["deal_closings"] = {"errors": [str(exc)[:200]]}
    # What the book now says each company is worth, kept so the call can be read back
    # against what the price did. Last, because it values the book this run just wrote,
    # and soft, because a valuation that cannot be computed must not fail a refresh that
    # has already done its work (valuation_history).
    try:
        detail["valuations"] = valuation_history.record(db_path, run_id=run_id)
    except Exception as exc:                                       # noqa: BLE001
        detail["valuations_error"] = str(exc)
    # The code those values carry, and what the run changed in the checkout meanwhile,
    # names only (fingerprint.report), beside the health. Never fatal.
    try:
        detail["health"] = run_health.with_code(health, fingerprint.report())
    except Exception as exc:                                       # noqa: BLE001
        health["code_error"] = f"{type(exc).__name__}: {exc}"[:300]
    return _finish_run(db_path, run_id, status, detail)


if __name__ == "__main__":
    import sys

    arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TICKER
    result = run_refresh_all() if arg == "all" else run_refresh(ticker=arg)
    print(json.dumps(result, indent=2))
