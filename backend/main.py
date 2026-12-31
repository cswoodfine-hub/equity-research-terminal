"""FastAPI app: health, company list, price history, and refresh.

The frontend is a thin client over these JSON endpoints. Phase 2 wires the prices
source end to end for one company; the refresh endpoint runs the real fetcher.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import env  # noqa: F401  loads the .env from the repo root, before any module reads it
import annotations as annotations_module
import allocation as allocation_module
import asof as asof_module
import assumption_log
import landed_readouts as landed_readouts_module
import breakpoints
import fair_value
import backtest as backtest_module
import base_rates as base_rates_module
import comparable_readouts as comparable_readouts_module
import gate_calibration as gate_calibration_module
import ask_board
import desk_chat
import chart_drawings
import chart_reads
import desk_layout
import event_calendar as event_calendar_module
import recent_news as recent_news_module
import footprint as footprint_module
import holders as holders_module
import insiders as insiders_module
import positioning as positioning_module
import thesis_log
import event_signal as event_signal_module
import signal_test
import gate_cockpit as gate_cockpit_module
import gate_odds as gate_odds_module
import comparator_link as comparator_link_module
import refusal_calendar as refusal_calendar_module
import catalyst_outcomes as catalyst_outcomes_module
import street as street_module
import book_data as book_data_module
import completeness as completeness_module
import shelf as shelf_module
import valuation_history as valuation_history_module
import asset_revenue as asset_revenue_module
import catalyst_grid as catalyst_grid_module
import company_lines as company_lines_module
import catalysts as catalysts_module
import cashflow as cashflow_module
import earnings_report as earnings_report_module
import comps as comps_module
import catalysts_command as catalysts_command_module
import catalysts_tab as catalysts_tab_module
import comps_context as comps_context_module
import comps_valuation as comps_valuation_module
import company_score as company_score_module
import db
import deals as deals_module
import demand as demand_module
import demand_split as demand_split_module
import filing_diff as filing_diff_module
import consensus as consensus_module
import forecast_note
import pending_acquisitions
import strategy as strategy_module
import lab as lab_module
import forecast_history as forecast_history_module
import forecast_view as forecast_view_module
import trial_readouts as trial_readouts_module
import trial_report as trial_report_module
import universe_command as universe_command_module
import class_view as class_view_module
import valuation as valuation_module
import financials_tab as financials_tab_module
import financials_view as financials_view_module
import insights as insights_module
import ira
import markets as markets_module
import themes_view as themes_view_module
import brief as brief_module
import runway as runway_module
import productivity as productivity_module
import engines as engines_module
import headlines as headlines_module
import marketmap as marketmap_module
import labels as labels_module
import launch_timing
import cash_profile
import development
import competitors
import forecast_board
import disease_areas
import call_log
import my_portfolio
import portfolio_history
import reliability
import landscape as landscape_module
import drug_card
import drug_cards
import landscape_overview
import landscape_score
import fx as fx_module
import loe as loe_module
import product_areas
import therapeutic_areas
import payer_access as payer_access_module
import pipeline as pipeline_module
import product_profile as product_profile_module
import refresh as refresh_module
import response_cache
import regulatory as regulatory_module
import screen as screen_module
import opportunities as opportunities_module
import trading_universe as trading_universe_module
import slippage as slippage_module
import tearsheet as tearsheet_module
import whatchanged as whatchanged_module
import why_moved as why_moved_module


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the schema exists so a fresh checkout can serve immediately.
    db.init()
    # The calls are recorded by the scheduled run alone and reach this book through
    # data/history, so a book that only ever refreshes from the terminal would go on
    # showing the gate odds of the day it was restored (call_sync.py). Soft: a book that
    # cannot be brought up to date still serves.
    try:
        import call_sync
        print("call log: " + call_sync.sentence(call_sync.catch_up()), flush=True)
    except Exception as exc:
        print(f"call log not synced: {type(exc).__name__}: {exc}", flush=True)
    # The look between refreshes: press feeds and filing lists, asked on a timer while
    # the API is up, so a result announced at seven in New York is on the calendar within
    # the hour and not at the next day's refresh (watch.py). Off at ER_TOOL_WATCH_MINUTES=0.
    try:
        import watch
        if watch.start():
            print(f"watch: every {watch.minutes()} minutes", flush=True)
    except Exception as exc:
        print(f"watch not started: {type(exc).__name__}: {exc}", flush=True)
    yield


app = FastAPI(title="Pharma equity research terminal", version="0.2.0", lifespan=lifespan)

BOOK_BUSY = "the book is busy, try again in a minute"


@app.exception_handler(sqlite3.OperationalError)
async def book_busy(request: Request, exc: sqlite3.OperationalError):
    """A write that waited the whole busy timeout for another writer's lock answers 503
    and says so, rather than 500. The book is one SQLite file with one write lock, shared
    with the watch; on 2026-12-25 the editor's save met a watch pass holding it and
    answered "Internal Server Error". Nothing was written: the transaction that waited
    is rolled back. Any other database error is raised on, a 500 with its traceback."""
    if not db.busy(exc):
        raise exc
    print(f"book busy: {request.method} {request.url.path} answered 503 after waiting "
          f"{db.BUSY_TIMEOUT_MS / 1000:g}s for the write lock", flush=True)
    return JSONResponse({"detail": BOOK_BUSY}, status_code=503,
                        headers={"Retry-After": "60"})


@app.middleware("http")
async def serve_reads_from_cache(request, call_next):
    """Reads are served from their last computation until the book changes, and the slow
    ones are computed ahead of the page (backend/response_cache.py)."""
    response_cache.start_warming(str(request.base_url))
    return await response_cache.handle(request, call_next)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/runs/latest")
def latest_run() -> dict:
    """The most recent refresh run, for the top bar's freshness readout."""
    conn = db.get_connection()
    try:
        row = conn.execute(
            "SELECT id, started_at, finished_at, status FROM refresh_runs"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return {"id": None, "started_at": None, "finished_at": None, "status": None}
    return dict(row)


@app.get("/companies")
def list_companies() -> list[dict]:
    conn = db.get_connection()
    try:
        rows = conn.execute(
            """
            SELECT ticker, name, primary_exchange, country, reporting_currency,
                   cik, lei, is_sec_filer, is_foreign_private_issuer
              FROM companies
             ORDER BY ticker
            """
        ).fetchall()
        # Two facts the company page needs before it can decide what to show. Stage is
        # whether the company sells anything, read from inventory and cost of revenue.
        # Engine is which of the three cohorts it is read on, which decides the tabs: a
        # 6m-revenue gene therapy developer and AbbVie cannot answer the same questions,
        # and offering both the same tabs is what left them half empty.
        homes = engines_module.home()
        out = []
        for row in rows:
            entry = dict(row)
            company = conn.execute(
                "SELECT id FROM companies WHERE ticker = ?", (entry["ticker"],)).fetchone()
            entry["stage"] = runway_module.stage(conn, company["id"])
            entry["engine"] = homes.get(entry["ticker"])
            out.append(entry)
    finally:
        conn.close()
    return out


@app.get("/companies/{ticker}/prices")
def company_prices(ticker: str, interval: str = Query(default="1d")) -> dict:
    """Daily OHLC by default, or an intraday bar size for the trading chart. 5m and 60m
    read the intraday_bars cache (a rolling window); anything else is the 5y daily series.
    The 15m/30m and 4H views are resampled on the frontend from the 5m and 60m bases."""
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")

        if interval in ("5m", "60m"):
            points = [
                dict(r)
                for r in conn.execute(
                    "SELECT as_of, open, high, low, close, volume FROM intraday_bars"
                    " WHERE company_id = ? AND interval = ? ORDER BY as_of",
                    (company["id"], interval),
                )
            ]
        else:
            interval = "1d"
            points = [
                dict(r)
                for r in conn.execute(
                    "SELECT as_of, open, high, low, close, volume FROM prices"
                    " WHERE company_id = ? AND interval = '1d' ORDER BY as_of",
                    (company["id"],),
                )
            ]
        snap = conn.execute(
            """
            SELECT payload FROM snapshots
             WHERE source = 'prices' AND entity_key = ?
               AND json_extract(payload, '$.currency') IS NOT NULL
             ORDER BY captured_at DESC LIMIT 1
            """,
            (ticker,),
        ).fetchone()
        last_fetch_at = conn.execute(
            """
            SELECT MAX(captured_at) FROM snapshots
             WHERE source = 'prices' AND entity_key = ?
               AND json_extract(payload, '$.fetch_kind') = 'live'
            """,
            (ticker,),
        ).fetchone()[0]
    finally:
        conn.close()

    meta = json.loads(snap["payload"]) if snap else {}
    latest = None
    if points:
        latest = {
            "as_of": points[-1]["as_of"],
            "close": points[-1]["close"],
            "market_cap": meta.get("market_cap"),  # null this phase
        }
    return {
        "ticker": ticker,
        "interval": interval,
        "currency": meta.get("currency"),
        "latest": latest,
        "points": points,
        "last_fetch_at": last_fetch_at,
    }


@app.get("/companies/{ticker}/intraday")
def company_intraday(ticker: str) -> dict:
    """Fifteen minute bars over the last five sessions.

    Separate from /prices because they are different series, not a subset: the daily
    endpoint must never return an intraday bar as its latest close.
    """
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        points = [
            dict(r)
            for r in conn.execute(
                "SELECT as_of, close FROM prices WHERE company_id = ? AND interval = '15m'"
                " ORDER BY as_of",
                (company["id"],),
            )
        ]
    finally:
        conn.close()
    sessions = sorted({p["as_of"][:10] for p in points})
    return {"ticker": ticker, "interval": "15m", "sessions": sessions, "points": points}


@app.get("/companies/{ticker}/prices/live")
def company_prices_live(ticker: str, fresh: int = Query(default=0)) -> dict:
    """Yahoo's recent five minute and hourly bars as they stand now, with the current
    session as one daily bar and what Yahoo says of the market's hours.

    A read of the source and not of the book. Nothing it returns is written anywhere:
    no bar, no snapshot, no ``refresh_runs`` row, so calling it during a session cannot
    file an intraday price as a close and cannot move the stamp the response cache
    keeps every valuation against (see prices_live.py). The page lays these bars over
    the stored series; the stored series is still what /prices returns.

    The answer is held for about a minute in this process and ``fresh=1`` asks again
    regardless. A Yahoo failure is ``ok: false`` with the reason, never a 500.
    """
    import prices_live
    from fetchers.prices import yahoo_symbol

    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
    finally:
        conn.close()
    if company is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return prices_live.read(ticker, yahoo_symbol(ticker), fresh=bool(fresh))


@app.get("/companies/{ticker}/price-events")
def company_price_events(ticker: str) -> dict:
    """What the price chart marks: approvals, refusals, readouts, deals, results and lapsed
    exclusivity, each dated and with the words behind it (chart_reads.py)."""
    found = chart_reads.events(None, ticker)
    if found is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return found


@app.get("/companies/{ticker}/sales-to-date")
def company_sales_to_date(ticker: str) -> dict:
    """The newest quarters of each product with no recent full year on file, added up."""
    found = chart_reads.sales_to_date(None, ticker)
    if found is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return found


@app.get("/benchmarks/{symbol}/closes")
def benchmark_closes(symbol: str) -> dict:
    """A benchmark's daily closing price, for a line beside a share price."""
    found = chart_reads.closes(None, symbol)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no closes on file for {symbol}")
    return found


@app.get("/companies/{ticker}/financials")
def company_financials(ticker: str) -> dict:
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT metric, period_end, period_type, value, unit, fiscal_year
                  FROM financials
                 WHERE company_id = ?
                 ORDER BY metric, period_end
                """,
                (company["id"],),
            )
        ]
    finally:
        conn.close()
    return {"ticker": ticker, "rows": rows}


@app.get("/companies/{ticker}/cashflow")
def company_cashflow(ticker: str) -> dict:
    """Cash generation and leverage: free cash flow and its margin, cash conversion,
    net debt and net debt to EBITDA, each null when one of its inputs is missing."""
    built = cashflow_module.build_cashflow(None, ticker)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/allocation")
def company_allocation(
    ticker: str,
    years: int = Query(default=allocation_module.DEFAULT_YEARS),
) -> dict:
    """Where the money went by year: research, plant, acquisitions, buybacks, dividends."""
    built = allocation_module.build(None, ticker, years=max(1, min(years, 20)))
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker: {ticker}")
    return built


@app.get("/companies/{ticker}/report")
def company_report(ticker: str) -> dict:
    """The latest earnings report as one reading: the quarter against the street, each
    guided figure against the reading before, the first close that could react, this
    book's value before and after, the products that made the quarter and the last four
    reports. A part with no data is null and carries its reason; the verdict is built by
    rule from the parts that are there."""
    built = earnings_report_module.build(None, ticker)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/statements")
def company_statements(
    ticker: str,
    basis: str = Query(default=financials_view_module.QUARTERLY),
    periods: int = Query(default=financials_view_module.DEFAULT_PERIODS),
) -> dict:
    """The income statement, balance sheet, and cash flow for one company.

    ``basis=annual`` gives fiscal years, ``quarterly`` gives the interim periods. All
    three statements come back together so switching between them costs no round trip.
    """
    built = financials_view_module.build_statements(
        None, ticker, basis=basis, limit=max(1, min(periods, 12)))
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/financials-tab")
def company_financials_tab(ticker: str) -> dict:
    """What the Financials tab draws beside the statements: products by period, the year so
    far, the filing behind each period, the guidance readings and the company's group."""
    built = financials_tab_module.build(None, ticker)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/comps")
def comps() -> list[dict]:
    return comps_module.build_comps()


@app.get("/comps/trend")
def comps_trend() -> dict:
    """Per-company revenue growth and net margin over the last few fiscal years, on one
    shared set of year labels, for the multi-company comparison chart."""
    return comps_module.comps_trend()


@app.get("/comps/valuation")
def comps_valuation_view():
    """Every company's valuation record for the Comps tab's Valuation view: components,
    not multiples, each null with its reason (backend/comps_valuation.py), and the company
    scorecard built from them (backend/company_score.py) under ``scorecard``. A body built
    before the model reads are warm, or whose scorecard failed, is marked incomplete and is
    never cached."""
    payload = comps_valuation_module.build()
    payload["scorecard"] = company_score_module.build(payload)
    ok = payload["complete"] and not payload["scorecard"].get("error")
    headers = {} if ok else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/universe/command")
def universe_command(ticker: str = Query(default="AZN"),
                     window: str = Query(default=universe_command_module.DEFAULT_WINDOW),
                     part: str = Query(default="all")):
    """The Universe tab's command centre for one company in focus (backend/
    universe_command.py): the cohort's rankings, the price against value map, the board
    of the next 90 days, the week ranked, rates, exposure, approvals and readouts, a year
    of prices and the policy calendar, in one read. ``part=focal`` returns only what the
    company dialog draws. A body built before the valuation it embeds was warm is marked
    incomplete and is never cached."""
    payload = universe_command_module.build(
        ticker, window, part="focal" if part == "focal" else "all")
    if payload is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    headers = {} if payload["complete"] else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/companies/{ticker}/comps-context")
def company_comps_context(ticker: str):
    """What stands behind one company's valuation in the Comps tab: its dated catalysts of
    the next 12 months and the competition in its most valuable indications
    (backend/comps_context.py). The verdict is read from the response cache only, so a
    body built before it is warm is marked incomplete and is never cached."""
    payload = comps_context_module.build(ticker)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    headers = {} if payload["complete"] else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/pipeline")
def pipeline() -> list[dict]:
    return pipeline_module.build_pipeline()


@app.get("/companies/{ticker}/trials")
def company_trials(ticker: str, phase: Optional[str] = Query(default=None)) -> dict:
    rows = pipeline_module.trials_for(None, ticker, phase)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "phase": phase, "trials": rows}


@app.get("/companies/{ticker}/post-approval")
def post_approval(ticker: str) -> dict:
    """Trials still running on drugs this company already sells."""
    return {"ticker": ticker.upper(),
            "studies": pipeline_module.post_approval_studies(ticker=ticker)}


@app.get("/companies/{ticker}/completed-trials")
def company_completed_trials(ticker: str) -> dict:
    """The company's completed studies, by asset, newest first, with whether results are
    posted: what a click on a completed study opens the report of."""
    rows = trial_report_module.completed(None, ticker)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "trials": rows}


@app.get("/trials/{nct_id}/report")
def trial_report(nct_id: str) -> dict:
    """One study read from what its sponsor posted: a scorecard of five reading rules, the
    results in words, and the points to weigh, with every arm, the safety table and the
    company's own words on it. Nothing is estimated."""
    got = trial_report_module.report(None, nct_id)
    if got is None:
        raise HTTPException(status_code=404, detail=f"no study {nct_id}")
    return got


@app.get("/companies/{ticker}/programmes")
def company_programmes(ticker: str) -> dict:
    """Compounds the company is trialling but does not yet sell, each with the studies
    behind it, the furthest phase reached and the next readout due."""
    rows = pipeline_module.programmes(None, ticker)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "programmes": rows}


@app.get("/companies/{ticker}/drugs")
def company_drugs(ticker: str) -> dict:
    """What is on file about each of a company's drugs, as the drug card on Key insights
    shows it: label, studies, results, rivals, the inputs behind our value, protection,
    Medicare and news."""
    found = drug_cards.cards(None, ticker)
    if found is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return found


@app.get("/loe")
def loe() -> dict:
    return loe_module.build_loe()


@app.get("/companies/{ticker}/exclusivities")
def company_exclusivities(ticker: str) -> dict:
    rows = loe_module.loe_detail(None, ticker)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    # The area travels here too: a CBER cell or gene therapy has no drugsfda approval,
    # so this list is the only place the portfolio view meets it.
    areas = product_areas.areas_for(None, [r.get("asset_id") for r in rows])
    for row in rows:
        row["area"] = areas.get(row.get("asset_id"))
    return {"ticker": ticker.upper(), "assets": rows}


@app.get("/companies/{ticker}/patent-stack")
def company_patent_stack(ticker: str, horizon_years: int = 10) -> dict:
    """The stack behind each LOE date in the window, one row a product, for the LOE view."""
    rows = product_profile_module.company_stack(None, ticker, horizon_years)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "horizon_years": horizon_years, "products": rows}


@app.get("/companies/{ticker}/filing-text")
def company_filing_text(ticker: str) -> dict:
    """Risk factors and MD&A of the latest filings, diffed against the prior of the same
    form, with the passages that were added. Empty until a filing has a prior to compare
    against, which for a foreign 20-F filer is never, since their layout differs."""
    rows = filing_diff_module.company_filing_diff(None, ticker)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "sections": rows}


@app.get("/companies/{ticker}/valuation")
def company_valuation(ticker: str, rate: float = Query(default=valuation_module.DISCOUNT_RATE)) -> dict:
    """A protected-revenue NPV per marketed product and a company total.

    Each product's latest reported revenue is held flat and discounted over the years
    left to its LOE. A scaffold, not a model: post-LOE generic revenue is zero, the rate
    is one number, and a product missing revenue or an LOE date is listed unvalued."""
    built = valuation_module.company_valuation(None, ticker, rate)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/deals")
def company_deals(ticker: str) -> dict:
    """Recent M&A, licensing and collaboration deals read from the filings that announced
    them, one per counterparty with the value where the filing stated it and the area."""
    return {"ticker": ticker.upper(), "deals": deals_module.recent(None, ticker)}


@app.get("/companies/{ticker}/acquisitions")
def company_acquisitions(ticker: str) -> dict:
    """The company's acquisitions from the ledger, newest first, each with its terms and
    their source, the tranches of its contingent part, whether it has closed, the assets
    that came with it and whether the book models them. Reads and joins; values nothing."""
    import deal_dossier
    got = deal_dossier.for_company(None, ticker)
    if got is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return got


@app.get("/companies/{ticker}/readouts")
def company_readouts(ticker: str) -> dict:
    """Signed Phase 2 and Phase 3 trial readouts classified from the filings that
    announced them: the drug, the phase, the sign, and the sentence that carried it."""
    return {"ticker": ticker.upper(), "readouts": trial_readouts_module.recent(None, ticker)}


@app.get("/companies/{ticker}/demand")
def company_demand(ticker: str) -> dict:
    """Medicare Part D and Part B demand per marketed drug, matched by brand.

    Real-world US volume the revenue line cannot show: spending, claims and distinct
    beneficiaries, latest year with the year before for direction. Sorted by spending."""
    rows = demand_module.company_demand(None, ticker)
    if rows is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return {"ticker": ticker.upper(), "drugs": rows}


@app.get("/companies/{ticker}/demand/split")
def company_demand_split(ticker: str) -> dict:
    """Each brand's Medicare spend growth split into patients, use per patient and
    price, one row per brand and part, sorted by latest spend, beside the model's growth
    rate and the tracked-brand median. A read-only lens: Medicare only, Part D gross of
    rebates (docs/design/medicare-demand-split.md)."""
    out = demand_split_module.company_split(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return out


@app.get("/companies/{ticker}/payer-access")
def company_payer_access(ticker: str) -> dict:
    """Each marketed brand's Medicare Part D prescribing, Part D plan coverage and
    Medicaid prescriptions, one row per brand and never totalled: a co-marketed brand
    shows whole on both owners' pages. Display only; nothing valued reads it
    (backend/payer_access.py)."""
    out = payer_access_module.company_view(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return out


@app.get("/companies/{ticker}/approvals")
def company_approvals(ticker: str) -> dict:
    """Approved products, with the protection and revenue known for each.

    The exclusivity join is on the asset, not on the application number: one asset can
    carry several approvals and they all share its protection. Latest expiry wins,
    which is the same definition the LOE cliff uses.
    """
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT a.id AS asset_id, ap.approval_date, ap.application_number,
                       a.brand_name, a.generic_name, a.modality,
                       (SELECT MAX(e.expiry_date) FROM exclusivities e
                         WHERE e.asset_id = a.id) AS loe_max,
                       (SELECT MIN(e.expiry_date) FROM exclusivities e
                         WHERE e.asset_id = a.id) AS loe_earliest,
                       (SELECT MAX(e.expiry_date) FROM exclusivities e
                         WHERE e.asset_id = a.id AND e.patent_kind = 'substance')
                         AS substance_max,
                       (SELECT MIN(e.expiry_date) FROM exclusivities e
                         WHERE e.asset_id = a.id AND e.patent_kind = 'substance')
                         AS substance_earliest,
                       (SELECT MAX(e.expiry_date) FROM exclusivities e
                         WHERE e.asset_id = a.id AND e.patent_kind = 'use')
                         AS use_max,
                       (SELECT e2.protection_type FROM exclusivities e2
                         WHERE e2.asset_id = a.id
                         ORDER BY e2.expiry_date DESC LIMIT 1) AS loe_basis,
                       (SELECT b.floor_year FROM biologic_loe b
                         WHERE b.asset_id = a.id) AS bio_floor_year,
                       (SELECT b.loe_date FROM biologic_loe b
                         WHERE b.asset_id = a.id AND b.disclosed_year IS NOT NULL)
                         AS bio_disclosed_date,
                       (SELECT b.basis FROM biologic_loe b
                         WHERE b.asset_id = a.id AND b.disclosed_year IS NOT NULL)
                         AS bio_disclosed_basis,
                       (SELECT r.value FROM asset_revenue r
                         WHERE r.asset_id = a.id AND r.period = 'FY'
                         ORDER BY r.fiscal_year DESC LIMIT 1) AS revenue,
                       (SELECT r.unit FROM asset_revenue r
                         WHERE r.asset_id = a.id AND r.period = 'FY'
                         ORDER BY r.fiscal_year DESC LIMIT 1) AS revenue_unit,
                       (SELECT r.fiscal_year FROM asset_revenue r
                         WHERE r.asset_id = a.id AND r.period = 'FY'
                         ORDER BY r.fiscal_year DESC LIMIT 1) AS revenue_year
                  FROM assets a LEFT JOIN approvals ap ON ap.asset_id = a.id
                 WHERE a.owner_company_id = ?
                   AND (ap.id IS NOT NULL OR a.is_marketed = 1)
                 ORDER BY ap.approval_date DESC
                """,
                (company["id"],),
            )
        ]
        # One rule for every view: the compound patent where the book flags a
        # drug substance, the filer's own biosimilar date where it states one, the
        # statutory floor under both. Resolved once for the page, not per row.
        resolved = loe_module.for_assets(conn, [r["asset_id"] for r in rows])
        # And the date the valuation runs on, which leaves orphan exclusivity out: it
        # covers one orphan indication and holds off no generic or biosimilar. The LOE
        # cliff counts on this one, so the chart and the value agree.
        valued = loe_module.for_assets(conn, [r["asset_id"] for r in rows],
                                       exclude_orphan=True)
        # Where each product stands: selling and protected, selling off patent,
        # withdrawn in the US, or one of the two unknowns. The card reads it beside the
        # revenue, because a blank revenue column meant both "the company stopped
        # selling it" and "no free source breaks it out" and they need opposite
        # responses (backend/shelf.py).
        standing = shelf_module.states_for(conn, [r["asset_id"] for r in rows])
        # A product the filer prints only by region carries the sum of its regions
        # where the quoted table line prints it, so its card is not left blank.
        summed = asset_revenue_module.regional_totals(conn, [r["asset_id"] for r in rows])
    finally:
        conn.close()
    for r in rows:
        later = max(((year, t) for (aid, year), t in summed.items()
                     if aid == r["asset_id"]), default=None, key=lambda yt: yt[0])
        if later and (r.get("revenue_year") is None or later[0] > r["revenue_year"]):
            r["revenue"], r["revenue_unit"] = later[1]["value"], later[1]["unit"]
            r["revenue_year"] = later[0]
    # Merge the biologic 12-year floor into the latest expiry, the same rule loe_detail
    # uses, so the two views agree; keep the earliest expiry for the patent range.
    rates = fx_module.latest_usd_rates(None)
    # The disease each product treats, resolved from the label that states it, in one
    # place for every view that shows an area.
    areas = product_areas.areas_for(None, [r["asset_id"] for r in rows])
    for r in rows:
        r["area"] = areas.get(r["asset_id"])
        stands = standing.get(r["asset_id"]) or {}
        r["marketing_status"] = stands.get("marketing_status")
        r["shelf_state"] = stands.get("state")
        r["approval_status"] = ("recorded" if r.get("application_number")
                                else "missing_record")
        # The filer's own biosimilar date sets the LOE where the 10-K states one; the
        # statutory floor is a floor. Same rule as the forecast, so the two views agree.
        r.pop("bio_disclosed_date", None)
        r.pop("bio_disclosed_basis", None)
        r.pop("bio_floor_year", None)
        found = resolved.get(r["asset_id"]) or {}
        r["loe"], r["loe_basis"] = found.get("date"), found.get("basis")
        r["loe_past"] = bool(found.get("past"))
        r["loe_identifier"] = found.get("identifier")
        worth = valued.get(r["asset_id"]) or {}
        r["valued_loe"], r["valued_loe_basis"] = worth.get("date"), worth.get("basis")
        r["valued_loe_past"] = bool(worth.get("past"))
        # The window opens at the compound patent, which is what a generic waits out.
        r["loe_earliest"] = r.pop("substance_earliest") or r["loe_earliest"]
        # Reported beside the date and never as it. A use patent covers one indication
        # and a later substance patent claims a salt or a form; neither holds the market
        # once the molecule is open. Farxiga's run to 2041 and 2029 against a compound
        # patent that went in April 2026.
        use_max = r.pop("use_max", None)
        r["use_patent_year"] = int(use_max[:4]) if use_max else None
        substance_max = r.pop("substance_max", None)
        r["later_substance_year"] = (
            int(substance_max[:4]) if substance_max and
            (not r["loe"] or substance_max > r["loe"]) else None)
        last = r.pop("loe_max", None)
        r["last_listed_year"] = int(last[:4]) if last else None
        # Same rule as the mix: a card's revenue is shown in dollars whatever the filer
        # reports in, with the filed figure kept beside it.
        r["reported_revenue"], r["reported_unit"] = r.get("revenue"), r.get("revenue_unit")
        if r.get("revenue_unit") and r["revenue_unit"] != "USD":
            r["revenue"] = fx_module.to_usd(r.get("revenue"), r["revenue_unit"], rates)
            r["revenue_unit"] = "USD" if r["revenue"] is not None else r["reported_unit"]
    return {"ticker": ticker, "approvals": rows}


@app.get("/companies/{ticker}/product/{asset_id}")
def company_product_profile(ticker: str, asset_id: int) -> dict:
    """One product's fact profile: approval, revenue, LOE, CMS demand, labels and patent
    challenges from the sourced tables, plus the curated market-size, peak-sales and
    competitor fields the analyst keeps by hand."""
    profile = product_profile_module.product_profile(None, ticker, asset_id)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail=f"no product {asset_id} for {ticker.upper()}")
    return profile


class ProductNotesIn(BaseModel):
    market_size: Optional[str] = None
    peak_sales: Optional[str] = None
    competitors: Optional[str] = None
    thesis: Optional[str] = None


@app.post("/companies/{ticker}/product/{asset_id}/notes")
def save_product_notes(ticker: str, asset_id: int, body: ProductNotesIn) -> dict:
    """Store the curated fields for one product. The ticker scopes the asset so a note
    cannot be written against another company's product by id alone."""
    if product_profile_module.product_profile(None, ticker, asset_id) is None:
        raise HTTPException(
            status_code=404,
            detail=f"no product {asset_id} for {ticker.upper()}")
    product_profile_module.save_notes(None, asset_id, body.model_dump())
    return {"asset_id": asset_id, "saved": True}


@app.get("/companies/{ticker}/forecast")
def company_forecast(ticker: str) -> dict:
    """Every forecast this company has economics in, summed against reported revenue."""
    rollup = forecast_view_module.company_rollup(None, ticker)
    if rollup is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    assets = forecast_view_module.assets_for(None, ticker)
    return {**rollup, "pickable": assets["assets"], "partnered": assets["partnered"]}


@app.get("/companies/{ticker}/forecast/{asset_id}")
def company_asset_forecast(ticker: str, asset_id: int,
                           scenario: str = Query(default="base")) -> dict:
    """One asset's forecast, or the named gaps that stop it."""
    state = forecast_view_module.asset_forecast(None, ticker, asset_id, scenario)
    if state is None:
        raise HTTPException(status_code=404,
                            detail=f"no forecastable asset {asset_id} for {ticker.upper()}")
    return state


class AssumptionRowIn(BaseModel):
    key: str
    indication_id: Optional[int] = None
    region: str = "US"
    scenario: str = "base"
    year: Optional[int] = None
    value: Optional[float] = None
    text_value: Optional[str] = None
    unit: Optional[str] = None
    source: Optional[str] = None
    note: Optional[str] = None
    as_of: Optional[str] = None


class AssumptionsIn(BaseModel):
    rows: list[AssumptionRowIn]
    scenario: str = "base"
    # Why the numbers moved. Required where the row is a judgement rather than evidence;
    # the vocabulary is assumption_log.REASONS and anything outside it is refused.
    reason: Optional[str] = None
    rationale: Optional[str] = None
    trigger_ref: Optional[str] = None
    changed_by: Optional[str] = None


@app.get("/companies/{ticker}/forecast/{asset_id}/demand")
def forecast_demand_split(ticker: str, asset_id: int) -> dict:
    """One asset's Medicare growth split, every year pair, with the flags, the tracked
    median and the model and reported growth beside it. ok False with a reason when CMS
    has no series for the brand."""
    out = demand_split_module.for_asset(None, ticker, asset_id)
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no asset {asset_id} for {ticker.upper()}")
    return out


@app.post("/companies/{ticker}/forecast/{asset_id}/assumptions")
def save_forecast_assumptions(ticker: str, asset_id: int, body: AssumptionsIn) -> dict:
    """Write the editor's rows. The ticker scopes the asset, so an assumption cannot be
    written against another company's product by id alone. The resulting forecast is
    snapshotted, so history is never overwritten, and the change set goes in the ledger
    with the valuation on either side of it. 400 where a judgement moves without a
    reason."""
    try:
        out = forecast_view_module.save_assumptions(
            None, ticker, asset_id, [row.model_dump() for row in body.rows],
            body.scenario, reason=body.reason, rationale=body.rationale,
            trigger_ref=body.trigger_ref, changed_by=body.changed_by)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no forecastable asset {asset_id} for {ticker.upper()}")
    return out


# Not /forecast/verdict: that collides with /forecast/{asset_id}, which FastAPI matches
# first and then fails to cast "verdict" to an int. A distinct path beats relying on
# declaration order for correctness.
@app.get("/companies/{ticker}/forecast-verdict")
def company_forecast_verdict(ticker: str) -> dict:
    """Every modelled asset in one name, per share, against what the share costs."""
    out = forecast_view_module.company_verdict(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    out = {**out, "pending_acquisitions": pending_acquisitions.lines_for_company(ticker)}
    return {**out, "note": forecast_note.write_company(out)}


# Not /forecast/board, for the same reason as /forecast-verdict: /forecast/{asset_id} would
# match first and fail to cast "board" to an int.
@app.get("/companies/{ticker}/competitors")
def company_competitors(ticker: str) -> dict:
    """Whether a generic or biosimilar is on the market against each marketed product:
    what the FDA's registers and the filers' own reports support, kept apart. A view
    beside the valuation."""
    conn = db.get_connection()
    try:
        row = conn.execute("SELECT 1 FROM companies WHERE ticker = ?",
                           (ticker.upper(),)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        return {"ticker": ticker.upper(), "products": competitors.record(conn, ticker)}
    finally:
        conn.close()


@app.get("/companies/{ticker}/forecast-board")
def company_forecast_board(ticker: str) -> dict:
    """The company and its assets as yearly series the Forecast tab switches between:
    revenue, profit, cash flow, each cost line and capex, reported years joined to the
    forecast. Adds up what the verdict already holds; it values nothing."""
    verdict = forecast_view_module.company_verdict(None, ticker)
    if verdict is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    conn = db.get_connection()
    try:
        return forecast_board.build(conn, None, ticker, verdict)
    finally:
        conn.close()


@app.get("/companies/{ticker}/launch-timing")
def company_launch_timing(ticker: str) -> dict:
    """The earliest approval the evidence allows for every unmarketed asset with a seeded
    start year, against that start, red flags first. A flag for checking: it moves no
    value."""
    conn = db.get_connection()
    try:
        company = conn.execute("SELECT id, ticker FROM companies WHERE ticker = ?",
                               (ticker.upper(),)).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        assets = launch_timing.for_company(conn, company["id"])
    finally:
        conn.close()
    return {"ticker": company["ticker"], "assets": assets}


# Not /forecast/development, for the same reason as /forecast-verdict: /forecast/{asset_id}
# would match first and fail to cast "development" to an int.
@app.get("/companies/{ticker}/development")
def company_development(ticker: str) -> dict:
    """Every counted pipeline line's next gate: what reaching it costs from published trial
    costs, what passing it is worth, failing gates first, and the named trials' spend
    against the R&D the book charges. A view: the R&D ratio already pays for these trials,
    so it moves no value."""
    out = development.for_company(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return out


@app.get("/companies/{ticker}/breakpoints")
def company_breakpoints(ticker: str) -> dict:
    """For every assumption the company's value rests on, the value at which it meets
    the price, with the evidence grade of the row it rests on."""
    out = breakpoints.company(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return out


@app.get("/indications")
def indications_list(limit: int = 250) -> list:
    """The indications a landscape can be drawn for, most contested first: every one
    with a big pharma candidate that is marketed or in Phase 2 and later."""
    return landscape_module.indications(None, limit=limit)


@app.get("/indications/{indication_id}/class")
def indication_class(indication_id: int) -> dict:
    """The class the indication's population belongs to, against that population
    (backend/class_view.py): its revenue by year, the share of the population on drug,
    and outside forecasts drawn beside it as a cross-check that never binds (roadmap R5,
    audit W3-05). The Comps tab's indication landscape draws it as its Class view. 404
    where the population has no class (only obesity has one)."""
    out = class_view_module.for_indication(None, indication_id)
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no class for indication {indication_id}")
    return out


@app.get("/indications/{indication_id}/landscape")
def indication_landscape(indication_id: int) -> dict:
    """Every big pharma candidate for one indication, whatever its modality: what it is,
    what its trials posted against placebo, its safety record and what the model says it
    is worth, with the patient pool the modelled ones share."""
    out = landscape_module.landscape(
        None, indication_id,
        verdict_for=lambda t: response_cache.cached_json(f"/companies/{t}/forecast-verdict"))
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown indication {indication_id}")
    return out


@app.get("/indications/{indication_id}/overview")
def indication_overview(indication_id: int, endpoint: Optional[str] = None) -> dict:
    """The landscape read for you: each drug's best result on one measure, its cost in
    people stopping for side effects, and a verdict in plain words."""
    land = landscape_module.landscape(
        None, indication_id,
        verdict_for=lambda t: response_cache.cached_json(f"/companies/{t}/forecast-verdict"))
    if land is None:
        raise HTTPException(status_code=404, detail=f"unknown indication {indication_id}")
    return {"indication": land["indication"], **landscape_overview.overview(land, endpoint),
            "scorecard": landscape_score.scorecard(land)}


@app.get("/indications/{indication_id}/drug/{asset_id}")
def indication_drug(indication_id: int, asset_id: int) -> dict:
    """One drug's card in one indication: what it is, its scorecard place and the results,
    safety and trials behind it, the patient pool and the build it is valued on, its value
    and next gate, and for a marketed product its revenue and Medicare use. Assembled from
    the landscape, the scorecard, the forecast and the product profile; nothing new."""
    verdict_for = lambda t: response_cache.cached_json(f"/companies/{t}/forecast-verdict")
    land = landscape_module.landscape(None, indication_id, verdict_for=verdict_for)
    if land is None:
        raise HTTPException(status_code=404, detail=f"unknown indication {indication_id}")
    # The overview the page has just drawn carries the scorecard; computed only when it
    # has not been read yet.
    scorecard = (response_cache.cached_json(f"/indications/{indication_id}/overview")
                 or {}).get("scorecard") or landscape_score.scorecard(land)
    out = drug_card.card(
        None, land, asset_id, scorecard=scorecard, verdict_for=verdict_for,
        verdict_of=lambda t, a: (
            response_cache.cached_json(f"/companies/{t}/forecast/{a}/verdict")
            or forecast_view_module.verdict(None, t, a)),
        stakes_for=lambda t: response_cache.cached_json(f"/companies/{t}/catalysts/stakes"),
        forecast_of=lambda t, a: (
            response_cache.cached_json(f"/companies/{t}/forecast/{a}")
            or forecast_view_module.asset_forecast(None, t, a)))
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no candidate {asset_id} in indication {indication_id}")
    return out


@app.get("/areas")
def areas_list() -> list:
    """The disease areas the big pharma cohort is present in, most companies first, with
    the tickers present in each."""
    return disease_areas.index(None)


@app.get("/areas/{area_slug}")
def area_detail(area_slug: str) -> dict:
    """One disease area: every big pharma company present scored on value today,
    pipeline, durability and clinical quality, the area's figures and its findings."""
    def scorecard_for(indication_id):
        ov = response_cache.cached_json(f"/indications/{indication_id}/overview")
        return (ov or {}).get("scorecard")
    out = disease_areas.area(
        None, area_slug,
        verdict_for=lambda t: response_cache.cached_json(f"/companies/{t}/forecast-verdict"),
        stakes_for=lambda t: response_cache.cached_json(f"/companies/{t}/catalysts/stakes"),
        scorecard_for=scorecard_for)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown disease area {area_slug}")
    return out


@app.get("/companies/{ticker}/fair-value")
def company_fair_value(ticker: str, rating_only: bool = False) -> dict:
    """The company's value across lenses, each a range with its basis, against the
    price, and the modelled revenue against guidance with the value it explains."""
    out = fair_value.company(None, ticker, rating_only=rating_only)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    # What made the figure: the code, the engine and the inputs, the same three a recorded
    # row carries, so the page and the record can be set side by side (fingerprint.py).
    import fingerprint
    return {**out, "made_by": fingerprint.made_by(None, ticker)}


@app.get("/companies/{ticker}/forecast/{asset_id}/verdict")
def forecast_verdict(ticker: str, asset_id: int, scenario: str = "base") -> dict:
    """The forecast as a view: per share, against the market, ranked, and written."""
    out = forecast_view_module.verdict(None, ticker, asset_id, scenario)
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no asset {asset_id} for {ticker}")
    out = {**out, "pending_acquisitions":
           pending_acquisitions.lines_for_asset(ticker, out.get("name"))}
    return {**out, "note": forecast_note.write(out)}


@app.get("/companies/{ticker}/forecast/{asset_id}/development")
def forecast_development(ticker: str, asset_id: int) -> dict:
    """What reaching the asset's next gate costs, beside what passing it is worth, and the
    ladder to approval after later trial costs. A refusal comes back as {ok: false,
    reason, why}. A view beside the value: it moves no rNPV, sum of the parts or rating."""
    out = development.for_asset(None, ticker, asset_id)
    if out is None:
        raise HTTPException(status_code=404, detail=f"no asset {asset_id} for {ticker}")
    return out


@app.get("/companies/{ticker}/forecast/{asset_id}/cash-profile")
def forecast_cash_profile(ticker: str, asset_id: int, scenario: str = "base") -> dict:
    """The asset's cash flows by calendar year beside the cost still to reach the market:
    the cumulative curve, the internal rate of return and the payback year, if it
    succeeds and weighted by its chances. A view beside the value: it moves no rNPV."""
    out = cash_profile.for_asset(None, ticker, asset_id, scenario)
    if out is None:
        raise HTTPException(status_code=404, detail=f"no asset {asset_id} for {ticker}")
    return out


@app.get("/companies/{ticker}/forecast/{asset_id}/shape")
def forecast_shape(ticker: str, asset_id: int, scenario: str = "base",
                   peak: Optional[float] = None,
                   midpoint: Optional[float] = None,
                   plateau: Optional[float] = None) -> dict:
    """The uptake curve under a proposed ceiling and midpoint, saving neither.

    The numbers no source settles, given something to be judged against: a ceiling and a
    midpoint for a curve built from patients, and the settling share for a product taking
    a franchise off another.
    """
    out = forecast_view_module.shape_curve(None, ticker, asset_id, scenario,
                                           peak=peak, midpoint=midpoint,
                                           plateau=plateau)
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no asset {asset_id} for {ticker}")
    return out


@app.get("/companies/{ticker}/street")
def company_street(ticker: str) -> dict:
    """Reported, guidance, street and mine, side by side, newest revision of each."""
    out = consensus_module.street_view(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return out


@app.get("/portfolio/mine")
def portfolio_mine() -> dict:
    """The user's own Trading 212 holdings, read live and never cached, each beside the
    model's latest call and next catalyst where the book covers the company."""
    return my_portfolio.mine(None)


@app.get("/portfolio/journal")
def portfolio_journal() -> dict:
    """The analyst's trade journal (backend/trade_journal.py): trades placed on the
    terminal's reads with the reason written at the time, and trades wanted and not
    placed, each with its move since its own price. Kept on this machine; never cached."""
    import trade_journal
    return trade_journal.build()


@app.get("/portfolio/history")
def portfolio_history_view() -> dict:
    """The user's Trading 212 account valued every trading day since its first deposit,
    rebuilt from its fills and cash (backend/portfolio_history.py), beside the money put in
    and the same money in the S&P 500. Never cached."""
    return portfolio_history.build()


@app.get("/portfolio/board")
def portfolio_board() -> dict:
    """The Holdings tab in one read (backend/holdings_board.py): the account, its holdings
    with their daily prices, the trades from the terminal and the model's view of each.
    Read live, never cached or stored."""
    import holdings_board
    return holdings_board.build()


@app.get("/portfolio/performance")
def portfolio_performance() -> dict:
    """How the user's Trading 212 account has done: the money-weighted return from its
    deposits and withdrawals, beside the same cash in the S&P 500 and PPH, and the gain
    split into realised, unrealised price, currency and dividends. Never cached."""
    return my_portfolio.performance(None)


@app.get("/calls/scores")
def calls_scores(cohort: Optional[str] = None) -> dict:
    """The model's recorded calls scored against what followed (backend/call_log.py): its
    12-month upside against the return over PPH at 1, 3, 6 and 12 months, beside the
    analysts' targets on the same days, and the gate odds against the readouts, with the
    calibration report (``odds_calibration``) under ``odds_calibration``."""
    return call_log.score(None, cohort=cohort)


@app.get("/calls/calibration")
def calls_calibration() -> dict:
    """Whether the book's gate odds are calibrated (backend/odds_calibration.py): each
    resolved gate on the last call before its event, attributed by catalyst or study, the
    Brier score of the book's odds against a constant and the published table, the AUC,
    bootstrap intervals, ``edge_shown`` and the line a page shows beside a stake.
    Computed on read."""
    import odds_calibration
    return odds_calibration.report(None)


@app.get("/calls/{ticker}")
def calls_for(ticker: str) -> list:
    """Every call recorded for one company, oldest first. ``rating`` is the model's own
    call as recorded; beside it, the company's audit tier and the call a page shows for
    the recorded one under it (reliability.py, R11a). The record itself is untouched."""
    tag = reliability.grade(ticker)
    return [{**row, "tier": tag["tier"], "tier_label": tag["label"],
             "rating_shown": reliability.shown_call(row.get("rating"), row.get("fair_value"),
                                                    row.get("price"), ticker,
                                                    c_share=row.get("c_share"))}
            for row in call_log.history(None, ticker)]


@app.get("/companies/{ticker}/catalysts/stakes")
def company_catalyst_stakes(ticker: str) -> dict:
    """The catalyst calendar ranked by dollars at stake rather than by date, with the
    line that says a stake is the model's arithmetic until the gate odds are shown
    calibrated (``calibration``, odds_calibration.summary)."""
    import odds_calibration
    out = forecast_view_module.catalyst_stakes(None, ticker)
    if out is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return {**out, "calibration": odds_calibration.summary(None)}


@app.get("/companies/{ticker}/catalysts/view")
def company_catalysts_view(ticker: str):
    """The redesigned Catalysts tab in one read (backend/catalysts_command.py): every
    pipeline line at its next gate with its legs, cost and launch floor, the dated events
    by therapy area, the exclusivity losses, slips, crowding, the readout record and why
    the rest carry no price. A body built before the scorecard it reads was warm is marked
    incomplete and is never cached."""
    payload = catalysts_command_module.build(ticker)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    headers = {} if payload["complete"] else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/companies/{ticker}/catalysts/tab")
def company_catalysts_tab(ticker: str):
    """What the Catalysts tab draws beside the view (backend/catalysts_tab.py): the study
    behind each readout, the drug's earlier trials, the same disease at other companies,
    results with the share's move, held reports and the evidence read by hand. The book is
    read and nothing is worked out, so it is never cached: a new reading shows at once."""
    payload = catalysts_tab_module.build(ticker)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return payload


@app.get("/companies/{ticker}/readout-reports")
@app.get("/companies/{ticker}/resolve-proposals")
def company_readout_reports(ticker: str, days: int = Query(default=45)) -> dict:
    """What has landed for this company, and what was reported and is held.

    Two lists and never one. ``landed`` is every readout resolved met or missed in the
    window, with the sentence and the page it was read from and what it did to the gate.
    ``reported`` is what a source carried that the rules would not record: a study that
    is certain with its outcome not stated in words a rule reads, or a result that names
    no study the book holds. Nothing here is matched by an asset's name alone.
    """
    return landed_readouts_module.block(None, ticker, days=days)


@app.get("/readout-reports")
@app.get("/resolve-proposals")
def universe_readout_reports(days: int = Query(default=45)) -> dict:
    """The same, across every company the book holds."""
    return landed_readouts_module.block(None, None, days=days)


class ReportIn(BaseModel):
    outcome: str    # met | missed


@app.post("/readout-reports/{report_id}/record")
def record_readout_report(report_id: int, body: ReportIn) -> dict:
    """A person says the outcome of a report the rules held with its study certain. It is
    recorded as a hand-entered result is, on the day the report carries."""
    try:
        out = landed_readouts_module.record_report(None, report_id, body.outcome)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if out is None:
        raise HTTPException(status_code=404, detail=f"no report {report_id}")
    return out


class ResolveIn(BaseModel):
    outcome: str    # met | missed


@app.post("/companies/{ticker}/catalysts/{catalyst_id}/resolve")
def resolve_company_catalyst(ticker: str, catalyst_id: int, body: ResolveIn) -> dict:
    """One click after the readout: pre-event snapshot, PoS steps to the leg that
    happened, and the catalyst leaves the calendar with the outcome on its row."""
    try:
        out = forecast_view_module.resolve_catalyst(None, ticker, catalyst_id,
                                                    body.outcome)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no catalyst {catalyst_id} for {ticker.upper()}")
    return out


@app.get("/companies/{ticker}/forecast/{asset_id}/whatif")
def forecast_whatif(ticker: str, asset_id: int,
                    scenario: str = Query(default="base"),
                    volume: Optional[float] = Query(default=None),
                    price: Optional[float] = Query(default=None),
                    wacc: Optional[float] = Query(default=None),
                    pos: Optional[float] = Query(default=None),
                    growth: Optional[float] = Query(default=None),
                    terminal_growth: Optional[float] = Query(default=None),
                    loe_year: Optional[int] = Query(default=None),
                    erosion: Optional[float] = Query(default=None)) -> dict:
    """The sliders: base and variation from the same engine, side by side."""
    out = forecast_view_module.whatif(None, ticker, asset_id, scenario,
                                      volume=volume, price=price, wacc=wacc, pos=pos,
                                      growth=growth, terminal_growth=terminal_growth,
                                      loe_year=loe_year, erosion=erosion)
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no forecastable asset {asset_id} for {ticker.upper()}")
    return out


@app.get("/companies/{ticker}/forecast/{asset_id}/sensitivity")
def forecast_sensitivity(ticker: str, asset_id: int,
                         scenario: str = Query(default="base"),
                         preset: str = Query(default="price")) -> dict:
    """The two grids: WACC x the input the asset's mode builds revenue from (growth,
    pool growth, published peak or net price), and LOE year x year-one erosion."""
    grid = forecast_view_module.sensitivity(None, ticker, asset_id, scenario, preset)
    if grid is None:
        raise HTTPException(status_code=404,
                            detail=f"no forecastable asset {asset_id} for {ticker.upper()}")
    return grid


@app.get("/companies/{ticker}/forecast/{asset_id}/export.xlsx")
def forecast_export(ticker: str, asset_id: int,
                    scenario: str = Query(default="base")):
    """The canonical two-sheet workbook, for vetting in Excel."""
    from fastapi.responses import Response

    import assumptions as assumptions_module
    import forecast as forecast_engine
    state = forecast_view_module.asset_forecast(None, ticker, asset_id, scenario)
    if state is None:
        raise HTTPException(status_code=404,
                            detail=f"no forecastable asset {asset_id} for {ticker.upper()}")
    conn = db.get_connection()
    try:
        blob = assumptions_module.export_xlsx(
            conn, asset_id, scenario, state.get("result"))
    finally:
        conn.close()
    name = (state.get("name") or str(asset_id)).lower().replace(" ", "_")
    return Response(
        content=blob,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f'attachment; filename="{name}_forecast.xlsx"'})


@app.get("/companies/{ticker}/revenue")
def company_asset_revenue(ticker: str) -> dict:
    """Product revenue, with the company total the products sit inside.

    The total is what lets the mix show what it cannot attribute. Lilly's tagged
    products come to 50.07bn against 65.18bn reported, and a chart that drew only the
    50.07 would imply the rest does not exist.
    """
    ticker = ticker.upper()
    rows = asset_revenue_module.list_revenue(None, ticker)
    # The area travels with the revenue, so the mix can be cut by disease without
    # depending on the approvals list: Jardiance earns revenue under Lilly and is
    # approved to Boehringer, so it appears here and not there.
    areas = product_areas.areas_for(None, [r.get("asset_id") for r in rows])
    for row in rows:
        row["area"] = areas.get(row.get("asset_id"))
    totals = {}
    conn = db.get_connection()
    try:
        for row in conn.execute(
            """
            SELECT f.fiscal_year, f.value, f.unit FROM financials f
              JOIN companies c ON c.id = f.company_id
             WHERE c.ticker = ? AND f.metric = 'Revenues' AND f.period_type = 'FY'
            """,
            (ticker,),
        ):
            totals[row["fiscal_year"]] = {"value": row["value"], "unit": row["unit"]}
    finally:
        conn.close()
    # Product revenue is filed in the company's own currency, so Novo's Ozempic reads
    # 127bn against a Lilly product's 22bn and the mix is drawn on two scales at once.
    # Converted here, at the read, so every view of a product's revenue is in dollars
    # and the filed figure stays beside it. No rate means no converted value, never a
    # figure counted at par.
    rates = fx_module.latest_usd_rates(None)
    for row in rows:
        row["reported_value"], row["reported_unit"] = row.get("value"), row.get("unit")
        if row.get("unit") and row["unit"] != "USD":
            row["value"] = fx_module.to_usd(row.get("value"), row["unit"], rates)
            row["unit"] = "USD" if row["value"] is not None else row["reported_unit"]
    for year, total in totals.items():
        total["reported_value"], total["reported_unit"] = total["value"], total["unit"]
        if total.get("unit") and total["unit"] != "USD":
            total["value"] = fx_module.to_usd(total["value"], total["unit"], rates)
            total["unit"] = "USD" if total["value"] is not None else total["reported_unit"]
    # The lines the company reports that no product carries, so the mix can name the
    # money instead of drawing one anonymous wedge for it. Read straight from the table,
    # not through the forecast engine: this is reported revenue, not a valuation.
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
        lines = (company_lines_module.reported(conn, company["id"]) if company else [])
    finally:
        conn.close()
    # A line is seeded in millions of the filing's own currency ("mm GBP"), and the
    # products beside it are absolute and converted. Put the two on one scale here, by
    # the same rule the rows above follow: no rate means no converted value.
    for line in lines:
        line["reported_value"], line["reported_unit"] = line["base_revenue"], line["unit"]
        currency = (line["unit"] or "").split()[-1].upper() if line["unit"] else "USD"
        absolute = line["base_revenue"] * 1e6
        line["value"] = (absolute if currency == "USD"
                         else fx_module.to_usd(absolute, currency, rates))
        line["unit"] = "USD" if line["value"] is not None else line["reported_unit"]
    return {"ticker": ticker, "rows": rows, "company_revenue": totals,
            "lines": lines, "fx_as_of": rates.get("as_of")}


class AssetRevenueIn(BaseModel):
    application_number: str
    fiscal_year: int
    value: float
    unit: str = "USD"
    source: Optional[str] = ""
    note: Optional[str] = ""


@app.post("/companies/{ticker}/revenue")
def set_asset_revenue(ticker: str, body: AssetRevenueIn) -> dict:
    try:
        revenue_id = asset_revenue_module.set_revenue(
            None, ticker, body.application_number, body.fiscal_year, body.value,
            body.unit, body.source or "", body.note or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"id": revenue_id}


@app.delete("/revenue/{revenue_id}")
def remove_asset_revenue(revenue_id: int) -> dict:
    if not asset_revenue_module.delete_revenue(None, revenue_id):
        raise HTTPException(status_code=404, detail=f"revenue {revenue_id} not found")
    return {"deleted": revenue_id}


@app.get("/companies/{ticker}/exposure")
def company_exposure(ticker: str) -> dict:
    """What falls off protection each year, and how much of it carries a revenue figure."""
    built = asset_revenue_module.build_exposure(None, ticker)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/revenue-at-risk")
def company_revenue_at_risk(ticker: str) -> dict:
    """The exposure cliff as shares of tagged product revenue, with the unpriced
    band carried as counts rather than imputed values."""
    built = asset_revenue_module.build_revenue_at_risk(None, ticker)
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/revenue-at-risk")
def universe_revenue_at_risk() -> dict:
    """Universe view, in shares only: no FX source exists here, so absolute
    figures in mixed currencies are never stacked."""
    return asset_revenue_module.build_universe_at_risk()


@app.get("/slippage")
def slippage(ticker: Optional[str] = Query(default=None)) -> dict:
    """Per-trial completion-date moves accumulated from our own snapshot history."""
    return slippage_module.build(ticker=ticker)


@app.get("/label-changes")
def label_changes(ticker: Optional[str] = Query(default=None),
                  days: int = Query(default=365)) -> dict:
    """Detected label revisions across the universe, or one company: new
    indications and widened populations from DailyMed, ranked to the top of the feed."""
    return {"changes": labels_module.list_label_changes(None, ticker, days),
            "current": labels_module.current_labels(None, ticker)}


@app.get("/companies/{ticker}/label-changes")
def company_label_changes(ticker: str, days: int = Query(default=365)) -> dict:
    ticker = ticker.upper()
    return {"ticker": ticker,
            "changes": labels_module.list_label_changes(None, ticker, days),
            "current": labels_module.current_labels(None, ticker),
            "supplements": labels_module.list_supplements(None, ticker)}


@app.get("/companies/{ticker}/supplements")
def company_supplements(ticker: str) -> dict:
    """Approved efficacy supplements for one company, US CDER only."""
    return {"ticker": ticker.upper(),
            "supplements": labels_module.list_supplements(None, ticker.upper())}


@app.get("/catalyst-grid")
def catalyst_grid(months: int = Query(default=18)) -> dict:
    """Every company against the coming months; uncurated PDUFA cells flagged."""
    return catalyst_grid_module.build(months=max(1, min(months, 36)))


@app.get("/screen")
def screen() -> list[dict]:
    """The comps universe with derived analyst columns; missing inputs are null."""
    return screen_module.build_screen()


@app.get("/price-grid")
def price_grid(days: int = Query(default=90)) -> list[dict]:
    """Recent closes for all companies in one payload, for the universe grid."""
    return comps_module.price_grid(days=max(5, min(days, 1900)))


@app.get("/companies/{ticker}/china-bd")
def company_china_bd(ticker: str) -> dict:
    """China-linked business development from the stored deals. Direction not asserted."""
    conn = db.get_connection()
    try:
        return deals_module.china_linked(conn, ticker)
    finally:
        conn.close()


@app.get("/policy")
def policy(days: int = Query(default=365), lane: Optional[str] = None) -> dict:
    """Dated policy context. No modelled number, by construction of the route."""
    from fetchers import policy_fedreg
    return {"days": days, "lane": lane,
            "items": policy_fedreg.recent(days=days, lane=lane),
            "lanes": {k: v["about"] for k, v in policy_fedreg.LANES.items()}}


@app.get("/companies/{ticker}/ira")
def company_ira(ticker: str) -> dict:
    """Medicare price negotiation for one company: what CMS selected, when, at what."""
    conn = db.get_connection()
    try:
        return ira.company_view(conn, ticker)
    finally:
        conn.close()


@app.get("/companies/{ticker}/relative")
def company_relative(ticker: str) -> dict:
    """Price move against the sector over each window, on the dates both traded."""
    return {"ticker": ticker.upper(), "benchmark": comps_module.RELATIVE_BENCHMARK,
            "windows": comps_module.relative_performance(None, ticker)}


@app.get("/markets")
def markets(days: int = Query(default=markets_module.DEFAULT_DAYS)) -> dict:
    """Rates, FX and benchmark closes, each cell with the day it was published."""
    return markets_module.build(days=days)


@app.get("/as-of")
def as_of(date: str = Query(...)) -> dict:
    """Read-only reconstruction of tracked state at a past date, from snapshots."""
    built = asof_module.state_at(None, date)
    if built is None:
        raise HTTPException(status_code=400, detail=f"not an ISO date: {date}")
    return built


class AnnotationIn(BaseModel):
    ticker: str
    entity_type: str
    entity_id: Optional[str] = None
    body: str


@app.get("/annotations")
def list_annotations(ticker: Optional[str] = Query(default=None),
                     entity_type: Optional[str] = Query(default=None),
                     entity_id: Optional[str] = Query(default=None)) -> list[dict]:
    return annotations_module.list_annotations(None, ticker, entity_type, entity_id)


@app.post("/annotations")
def create_annotation(body: AnnotationIn) -> dict:
    try:
        annotation_id = annotations_module.add(
            None, body.ticker, body.entity_type, body.entity_id, body.body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"id": annotation_id}


@app.delete("/annotations/{annotation_id}")
def remove_annotation(annotation_id: int) -> dict:
    if not annotations_module.delete(None, annotation_id):
        raise HTTPException(status_code=404,
                            detail=f"annotation {annotation_id} not found")
    return {"deleted": annotation_id}


def _company_rows(ticker, query):
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        company = conn.execute(
            "SELECT id FROM companies WHERE ticker = ?", (ticker,)
        ).fetchone()
        if company is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
        return ticker, [dict(r) for r in conn.execute(query, (company["id"],))]
    finally:
        conn.close()


@app.get("/engines")
def engines_board() -> dict:
    """The three engines, each with the live headline and distribution from its cohort."""
    return engines_module.build()


@app.get("/approvals")
def universe_approvals(since: str = Query(default="")) -> dict:
    """Every FDA approval across the universe on or after ``since``, oldest first.

    The universe tape used to read the change feed, which is bounded by how far back the
    diff engine looks and so gave a window that moved with the refresh rather than one a
    reader chose. This reads the approvals themselves, so a caller asks for the span it
    means to draw.
    """
    conn = db.get_connection()
    try:
        rows = conn.execute(
            """
            SELECT c.ticker, a.brand_name, a.generic_name, ap.approval_date,
                   ap.application_number, ap.indication_text
              FROM approvals ap
              JOIN assets a ON a.id = ap.asset_id
              JOIN companies c ON c.id = a.owner_company_id
             WHERE ap.approval_date IS NOT NULL AND ap.approval_date >= ?
             ORDER BY ap.approval_date
            """, (since or "0001-01-01",)).fetchall()
    finally:
        conn.close()
    return {"since": since, "approvals": [
        {"ticker": r["ticker"],
         "label": r["brand_name"] or r["generic_name"] or "",
         "date": r["approval_date"],
         "application_number": r["application_number"],
         "indication": r["indication_text"]} for r in rows]}


@app.get("/engines/catalogue")
def engines_catalogue() -> dict:
    """The three engines by name. What the front door needs and nothing else."""
    return {"engines": engines_module.catalogue()}


@app.get("/engines/{engine}/tickers")
def engine_tickers(engine: str) -> list[str]:
    """The companies one engine covers. An unknown engine returns the whole universe."""
    return engines_module.tickers_for(engine=engine)


@app.get("/headlines")
def headline_items(engine: Optional[str] = None, days: int = headlines_module.LOOKBACK_DAYS,
                   limit: int = headlines_module.LIMIT) -> list[dict]:
    """The few things worth knowing on an engine, ranked by materiality not recency."""
    tickers = (engines_module.tickers_for(engine=engine)
               if engine in engines_module.ENGINES else None)
    return headlines_module.build(tickers=tickers, days=days, limit=limit)


@app.get("/marketmap")
def market_map(engine: Optional[str] = None,
               days: int = marketmap_module.WINDOW_DAYS) -> dict:
    """Every company on an engine as a box, sized by what that engine runs on."""
    return marketmap_module.build(engine=engine, days=days)


@app.get("/lookahead")
def lookahead_items(engine: Optional[str] = None,
                    days: int = headlines_module.AHEAD_DAYS) -> list[dict]:
    """What is dated inside the window on an engine, soonest first."""
    tickers = (engines_module.tickers_for(engine=engine)
               if engine in engines_module.ENGINES else None)
    return headlines_module.ahead(tickers=tickers, days=days)


@app.get("/engines/home")
def engine_home() -> dict:
    """{ticker: engine} for every company, so a caller can place one without the cards."""
    return engines_module.home()


@app.get("/productivity/scorecard")
def productivity_scorecard() -> dict:
    """Each company on a research axis and a commercial one, plus who cannot be placed.

    Both axes are weighted z-scores against the companies on the chart, so zero is the
    average of those peers rather than any absolute standard.
    """
    return {"placed": productivity_module.scorecard(),
            "gaps": productivity_module.scorecard_gaps()}


@app.get("/productivity")
def productivity_panel() -> list[dict]:
    """R&D productivity for the commercial-stage names.

    Portfolio freshness leads: the share of product revenue from drugs approved in the
    last five years. Spend per approval is reported beside it as the reference point
    rather than the answer, since the research in the window did not buy the approvals
    in it. Where the revenue behind a company cannot be attributed to dated drugs the
    share is refused and the reason is given.
    """
    return productivity_module.build()


@app.get("/runway")
def runway_all(stage: Optional[str] = Query(default="clinical")) -> list[dict]:
    """Cash runway for the clinical-stage cohort, shortest first.

    Months at the current burn, which is what the filings support. It is not a forecast:
    companies raise, cut and partner, and the number moves the day they do.
    """
    return runway_module.build(stage_filter=stage or None)


@app.get("/companies/{ticker}/runway")
def runway_one(ticker: str) -> dict:
    row = runway_module.for_company(ticker=ticker.upper())
    if row is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    return row


@app.get("/themes")
def themes_overview(days: int = Query(default=90)) -> dict:
    """The universe along the modality axis, with how far that axis reaches.

    Coverage travels with the counts on purpose. The counts are floors: an asset named
    only by a code number states nothing about itself in any free source, so a company
    can run programmes in a theme without appearing in its count.
    """
    return {"themes": themes_view_module.build(days=days),
            "coverage": themes_view_module.coverage()}


@app.get("/themes/{theme}")
def theme_detail(theme: str, days: int = Query(default=90)) -> dict:
    """Every programme carrying one theme, with the phrase each tag was read from."""
    return themes_view_module.detail(theme, days=days)


@app.get("/themes/{theme}/brief")
def theme_brief(theme: str) -> dict:
    """The stored thematic brief, or an empty body when none has been written."""
    return brief_module.latest(theme=theme) or {"theme": theme, "body": "", "model": None}


@app.post("/themes/{theme}/brief")
def write_theme_brief(theme: str, days: int = Query(default=90)) -> dict:
    """Write a brief for one theme. Without a model key this is the rules layer, and
    ``model`` says which it was."""
    return brief_module.generate(theme=theme, days=days)


@app.get("/changes")
def changes(days: int = Query(default=30),
            ticker: Optional[str] = Query(default=None)) -> list[dict]:
    """The ranked feed, with what happened at the companies' plants and sites. Pass
    ``ticker`` to narrow it to one company."""
    feed = whatchanged_module.build_feed(days=days, ticker=ticker)
    try:
        # Added here and not in build_feed, which valuations and notes read too: nothing a
        # value is made from reads the site records.
        feed += footprint_module.for_feed(None, max(days, footprint_module.FEED_DAYS), ticker)
    except Exception as exc:  # noqa: BLE001  a fault in the records costs their lines alone
        print(f"site changes left out of the feed: {type(exc).__name__}: {exc}", flush=True)
    return whatchanged_module.ranked(feed)


class ConfirmGradeIn(BaseModel):
    source: str
    evidence: str                 # convention | judgement
    changed_by: Optional[str] = None
    rationale: Optional[str] = None


@app.get("/model-changes")
def model_changes(ticker: Optional[str] = Query(default=None),
                  asset_id: Optional[int] = Query(default=None),
                  since: Optional[str] = Query(default=None),
                  reason: Optional[str] = Query(default=None),
                  limit: int = Query(default=200, le=2000)) -> dict:
    """What the analyst changed in the model, newest first: the value before and after,
    who moved it, why, and what the valuation did.

    /changes is the world changing. This is the book changing, which is the half a reader
    of someone else's model cannot see from the outside and has to be told.
    """
    conn = db.get_connection()
    try:
        rows = assumption_log.log(conn, asset_id=asset_id, ticker=ticker, since=since,
                                  reason=reason, limit=limit)
    finally:
        conn.close()
    return {"reasons": list(assumption_log.REASONS), "count": len(rows), "changes": rows}


@app.get("/companies/{ticker}/why-moved")
def why_moved(ticker: str, start: str = Query(...), end: str = Query(...)) -> dict:
    """Why this company's value moved between two days.

    The three histories the terminal keeps, read together: what the market did, what the
    analyst changed and why, what the data underneath did, and whether the engine itself
    changed. It states what provably held still, which is what lets the market be ruled
    out, and it leaves a residual as a residual rather than dividing a move into shares
    it cannot defend.
    """
    return why_moved_module.between(None, ticker, start, end)


@app.get("/companies/{ticker}/forecast-history")
def forecast_history(ticker: str, since: Optional[str] = Query(default=None),
                     days: int = Query(default=180)) -> dict:
    """The fair value this book stated, day by day, against the close, with the events on
    the line.

    A day the refresh did not run carries the last stated value flat and is marked
    carried: the model did not change its mind on a day nobody asked it. Nothing is
    carried backwards and no carried point is ever written down, so the record stays what
    was said on the day.
    """
    return forecast_history_module.series(None, ticker, since=since, days=days)


class BriefIn(BaseModel):
    facts: str


@app.get("/companies/{ticker}/brief")
def company_brief(ticker: str, hash: str = Query(default="")) -> dict:
    """The model's rewrite of the Key insights briefing, if one was written from exactly
    the facts whose hash is given; otherwise no body, and the page shows its own."""
    found = insights_module.latest_brief(ticker=ticker, facts_hash=hash)
    return found or {"ticker": ticker.upper(), "body": None, "model": None,
                     "generated_at": None}


@app.post("/companies/{ticker}/brief")
def write_company_brief(ticker: str, body: BriefIn) -> dict:
    """Rewrite the Key insights briefing with the note model, from the page's own facts."""
    out = insights_module.write_brief(ticker=ticker, facts=body.facts)
    out["hash"] = insights_module.brief_hash(body.facts)
    return out


@app.get("/companies/{ticker}/note")
def company_note(ticker: str, days: int = Query(default=30),
                 refresh: bool = Query(default=False)) -> dict:
    """The morning note for one company.

    Returns the stored note by default; ``refresh=true`` generates a new one. Without
    an ANTHROPIC_API_KEY the note is the rules layer, and ``model`` says so.
    """
    ticker = ticker.upper()
    conn = db.get_connection()
    try:
        if conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone() is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker}")
    finally:
        conn.close()

    if refresh:
        return insights_module.generate_note(ticker=ticker, days=days)
    note = insights_module.latest_note(ticker=ticker)
    if note is None:
        return {"ticker": ticker, "body": None, "model": None, "generated_at": None,
                "error": None}
    note["error"] = None
    return note


@app.get("/companies/{ticker}/filings")
def company_filings(ticker: str) -> dict:
    ticker, rows = _company_rows(
        ticker,
        """
        SELECT form_type, filed_date, accession, title, url FROM filings
         WHERE company_id = ? ORDER BY filed_date DESC LIMIT 60
        """,
    )
    return {"ticker": ticker, "filings": rows}


@app.get("/companies/{ticker}/news")
def company_news(ticker: str) -> dict:
    ticker, rows = _company_rows(
        ticker,
        """
        SELECT source, title, url, published_at FROM news
         WHERE company_id = ?1
        UNION
        -- A daily pulse item naming this company and another is stored once in news,
        -- under the first, so the second reads it from the items.
        SELECT 'pulse', p.headline, p.url, COALESCE(p.published_at, p.pulse_date)
          FROM pulse_items p JOIN pulse_item_companies pc ON pc.item_id = p.id
         WHERE pc.company_id = ?1
           AND p.url NOT IN (SELECT url FROM news WHERE company_id = ?1)
         ORDER BY published_at DESC LIMIT 60
        """,
    )
    return {"ticker": ticker, "news": rows}


@app.get("/pulse")
def pulse_feed(days: int = Query(default=14)) -> dict:
    """The daily biopharma pulse's items across the whole sector, newest briefing first
    and by tier within it, with each briefing's opening read.

    An AI-written summary of the trade press, labelled as one wherever it is shown. Every
    item is kept, so private rounds and companies outside the universe are here too;
    ``tickers`` names the universe companies among those it mentions."""
    conn = db.get_connection()
    try:
        since = f"-{int(days)} days"
        reads = [dict(r) for r in conn.execute(
            "SELECT pulse_date, read, items FROM pulse_reads"
            " WHERE pulse_date >= date('now', ?) ORDER BY pulse_date DESC", (since,))]
        items = []
        for r in conn.execute(
                "SELECT pulse_date, tier, kind, headline, detail, url, published_at,"
                " companies, tickers FROM pulse_items WHERE pulse_date >= date('now', ?)"
                " ORDER BY pulse_date DESC, COALESCE(tier, 4), id", (since,)):
            row = dict(r)
            try:
                row["companies"] = json.loads(row["companies"] or "[]")
            except ValueError:
                row["companies"] = []
            row["tickers"] = [t for t in (row["tickers"] or "").split(",") if t]
            items.append(row)
    finally:
        conn.close()
    return {"label": "Daily pulse (AI summary)", "reads": reads, "items": items}


@app.get("/regulatory-news")
def regulatory_news(days: int = Query(default=120)) -> dict:
    """Recent FDA announcement items across the universe, matched company first.

    From the FDA press, drug and safety feeds. An item that named no tracked company
    is kept too, so the announcement layer is complete rather than pre-filtered."""
    conn = db.get_connection()
    try:
        rows = [dict(r) for r in conn.execute(
            """
            SELECT n.source, n.title, n.url, n.published_at, c.ticker
              FROM news n LEFT JOIN companies c ON c.id = n.company_id
             WHERE n.source LIKE 'fda_%'
               AND (n.published_at IS NULL OR n.published_at >= date('now', ?))
             ORDER BY n.published_at DESC, n.id DESC LIMIT 80
            """,
            (f"-{int(days)} days",),
        )]
    finally:
        conn.close()
    return {"news": rows}


@app.get("/regulatory")
def regulatory_stream(days: int = Query(default=120)) -> dict:
    """Advisory committee meetings and FDA announcement feeds as one timeline: scheduled
    panel votes ahead, announcements behind, each tagged by kind and by company where the
    item names a covered one."""
    return regulatory_module.build(None, days=days)


@app.get("/companies/{ticker}/shelf")
def company_shelf(ticker: str) -> dict:
    """Every marketed product of one company by where it stands: selling and protected,
    selling off patent, withdrawn in the US, or unknown. The reading is American, from
    openFDA's marketing status and the book's own exclusivity, and it says so: a product
    the FDA calls discontinued that still files revenue gets its own state rather than
    being filed under either, because the status is American and the revenue is not."""
    out = shelf_module.for_company(None, ticker)
    if not out.get("rows"):
        raise HTTPException(status_code=404,
                            detail=f"no marketed products on file for {ticker}")
    return out


@app.get("/book/data")
def book_data_view() -> dict:
    """Book and data: the last full refresh's sources in lineage order, and every check the
    book runs as a count over its whole with the list behind it. Company reads come from
    the response cache, so a tile not computed yet says so."""
    return book_data_module.build(None)


@app.get("/book/unreviewed")
def book_unreviewed() -> dict:
    """Every automatic close or step no person has marked yet, and each rule's record of
    reversals (review.py). The list a person reads after the watch has written."""
    import review
    conn = db.get_connection()
    try:
        return {"items": review.unreviewed(conn), "rules": review.record(conn)}
    finally:
        conn.close()


@app.post("/book/unreviewed")
def book_review(body: dict) -> dict:
    """Mark one automatic write read: ``{"key", "verdict": "stands" or "reversed",
    "note"}``. A reversal of a close is still made by reopening the catalyst."""
    import review
    conn = db.get_connection()
    try:
        review.mark(conn, str(body.get("key") or ""), str(body.get("verdict") or ""),
                    body.get("by"), body.get("note"))
        conn.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()
    return {"ok": True}


@app.post("/book/carry")
def book_carry(body: dict, request: Request) -> dict:
    """The daily sync's carry, run here because the sync's background job may not read
    the backend inside iCloud Drive (local_edits.carry_asked). From this Mac only, and
    only onto book files in the book folder."""
    import local_edits
    if (request.client.host if request.client else "") not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="the carry is asked from this Mac only")
    try:
        return local_edits.carry_asked(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/news/value")
def news_value_feed(days: int = 14) -> dict:
    """Each event the watch read in the last ``days``: what it moved and by how much a
    share, or why nothing; each automatic write with whether a person has read it
    (news_value.py). Never cached: it is the page a person acts on."""
    import news_value
    conn = db.get_connection()
    try:
        return news_value.feed(conn, max(1, min(int(days), 90)))
    finally:
        conn.close()


@app.post("/news/value")
def news_value_act(body: dict) -> dict:
    """One answer to one automatic write: ``{"key", "action": "stands" or "reverse",
    "note"}``. A reversal undoes the write (news_value.act)."""
    import news_value
    try:
        return news_value.act(str(body.get("key") or ""), str(body.get("action") or ""),
                              str(body.get("by") or "analyst"), body.get("note"))
    except news_value.Refused as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@app.get("/book/revision")
def book_revision() -> dict:
    """A short token that changes whenever any cached read would: the page caches key on
    it, so a write by the watch reaches the page at once instead of after its hold
    (stage 4 of docs/plans/2026-12-08-backend-for-news-pipeline.md). Never cached."""
    import hashlib
    import response_cache
    return {"revision": hashlib.sha1(repr(response_cache.stamp()).encode()).hexdigest()[:12]}


@app.get("/book/registers")
def book_registers() -> dict:
    """The curated balance sheet rows a new quarter has overtaken: companies whose
    no-borrowings row has lapsed, with the filing to read, and claims dated before their
    company's balance sheet. Reads only."""
    import register_renewal
    return register_renewal.worklist(None)


@app.get("/completeness")
def completeness_board() -> dict:
    """How complete the book is, company by company: coverage, whether it reaches a
    value and why not, the gap to guidance and how old that guidance is, and the revenue
    carried at nothing. Served from a fifteen-minute cache: it values the whole book to
    build itself and is a status board, not a figure to trade on."""
    return completeness_module.build(None, use_cache=True)


@app.get("/valuation-backtest")
def valuation_backtest() -> dict:
    """Did the book's own upside rank what the price did next.

    Reads the calls the refresh has been keeping (valuation_snapshots) against the price
    series, each company's forward return less the universe's over the same window. It
    reports that there is not enough history until there is, which for a twelve-month
    window means twelve months.
    """
    return valuation_history_module.build()


@app.get("/catalyst-resolutions")
def catalyst_resolutions_view(limit: int = Query(default=200)) -> dict:
    """What became of each catalyst whose date has passed: met or missed from the
    approvals table and the announced readouts, slipped where a successor row or the
    registry moved it, unknown where a window closed with nothing found. The resolver
    runs inside the refresh before the derivation that would otherwise delete the
    evidence, and this is its ledger, dated by the market's event rather than the run."""
    rows = catalyst_outcomes_module.ledger(None, limit=limit)
    counts: dict = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    return {"rows": rows, "counts": counts}


@app.get("/street")
def street_view() -> dict:
    """The book against the street, company by company, today: the newest consensus
    target with its range and analyst count beside the book's value from the same day's
    call, and the street's FY2026 revenue beside the book's where both exist. Agreement,
    not accuracy; call_log.score measures accuracy as the horizons close."""
    return street_module.build(None)


@app.get("/trading/opportunities")
def trading_opportunities_view():
    """The Trading tab's funnel for every covered company (backend/opportunities.py): a big
    move on news, a value that can be rated, a price 15% from it, and a move larger than
    the book carries for the drug in the news. A body built before every value it reads was
    warm is marked incomplete and is never cached."""
    payload = opportunities_module.build()
    headers = {} if payload["complete"] else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/trading/record")
def trading_record_view() -> dict:
    """How big moves on news have gone since 2021, by the harness every signal goes through:
    against XBI and beside other shares on the same day. A backtest, and it says so."""
    return opportunities_module.record()


@app.get("/trading/universe")
def trading_universe_view():
    """A year of closes for every covered company with the figures the Compare board sets
    beside them. Never cached before the comps valuation it reads is warm."""
    payload = trading_universe_module.build()
    headers = {} if payload["complete"] else {response_cache.SKIP: "1"}
    return JSONResponse(payload, headers=headers)


@app.get("/refusal-calendar")
def refusal_calendar_view() -> dict:
    """The products the book refused to value, each with the condition that would make
    it value them, kept verbatim, and the filing window where that condition names a
    reporting year. Each is a moment the book is forced to reprice."""
    return refusal_calendar_module.build()


@app.get("/comparator-links")
def comparator_links_view() -> dict:
    """Which marketed drug each pipeline price and peak uptake was borrowed from, read
    out of the assumption's own source, and how far that drug has since moved in CMS.

    A link is taken only where the source says it borrowed, and a comparator is matched
    to a brand the book holds rather than inferred; a row naming a class is reported as
    unresolved. The drift is the comparator's realised spending per beneficiary and
    beneficiaries in the latest CMS year against the year the seed cites.
    """
    return comparator_link_module.build(None)


@app.get("/gate-odds")
def gate_odds_view() -> dict:
    """The probability the price pays for on each readout that carries its company,
    against the probability the book holds, and whether the disagreement is about the
    odds or about the payoff.

    The rest of the company is taken out before the gate is inverted, and a gate is
    reported only where its swing is a fifth or more of the book's value. An implied
    probability above one is not a mispriced coin: the market disagrees about what the
    asset is worth if it works, which the readout cannot settle, and the row says so.
    """
    return gate_odds_module.build(None)


@app.get("/signals")
def signals_view() -> dict:
    """Every signal in data/signals.csv, kept or dropped, measured the one way
    (backend/signal_test.py): entry at the next session's close, against XBI and a
    same-day placebo, after one spread a round trip, counted by month and by company.
    A result here is a backtest on the book's own names and says so."""
    return signal_test.build(None)


@app.get("/event-signal")
def event_signal_view(benchmark: str = Query(default=event_signal_module.DEFAULT_BENCHMARK)) -> dict:
    """Which detected changes precede a move, measured forward from the day the book
    recorded them against XBI and a date-matched placebo.

    The complement of /backtest, which measures around real event dates and finds the
    move is already in the price. This measures from detection time, which is the day the
    book could first have acted. It reports not enough history until the change feed has
    accrued the company-months a result needs, and says so.
    """
    if benchmark not in (*event_signal_module.BENCHMARKS, "universe"):
        raise HTTPException(status_code=400,
                            detail=f"benchmark must be one of {event_signal_module.BENCHMARKS} or universe")
    return event_signal_module.build(None, benchmark=benchmark)


@app.get("/backtest")
def backtest() -> dict:
    """Whether the change signals led price moves: abnormal forward return and hit rate
    by change type, over the stored history. Small by construction on a young install."""
    return backtest_module.build()


@app.get("/adcomm-calendar")
def adcomm_calendar(days: int = Query(default=270)) -> dict:
    """Upcoming FDA advisory committee meetings, matched company first.

    The whole scheduled calendar across sponsors, from the Federal Register. A meeting
    that binds to a tracked company carries its ticker and is also a catalyst; the rest
    are agency context, kept rather than dropped."""
    conn = db.get_connection()
    try:
        rows = [dict(r) for r in conn.execute(
            """
            SELECT m.meeting_date, m.committee, m.application_label, m.sponsor,
                   m.product, m.url, c.ticker
              FROM adcomm_meetings m LEFT JOIN companies c ON c.id = m.company_id
             WHERE m.meeting_date >= date('now')
               AND m.meeting_date <= date('now', ?)
             ORDER BY (c.ticker IS NULL), m.meeting_date
            """,
            (f"+{int(days)} days",),
        )]
    finally:
        conn.close()
    return {"meetings": rows}


@app.get("/catalysts")
def catalysts(within_days: int = Query(default=90),
              ticker: Optional[str] = Query(default=None)) -> list[dict]:
    return catalysts_module.list_catalysts(within_days=within_days, ticker=ticker)


class CatalystIn(BaseModel):
    ticker: str
    catalyst_type: str
    expected_date: str
    title: str
    description: Optional[str] = None


@app.post("/catalysts")
def create_catalyst(body: CatalystIn) -> dict:
    try:
        catalyst_id = catalysts_module.add_catalyst(
            None, body.ticker, body.catalyst_type, body.expected_date, body.title,
            body.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"id": catalyst_id}


@app.delete("/catalysts/{catalyst_id}")
def remove_catalyst(catalyst_id: int) -> dict:
    if not catalysts_module.delete_catalyst(None, catalyst_id):
        raise HTTPException(status_code=404, detail=f"catalyst {catalyst_id} not found")
    return {"deleted": catalyst_id}


@app.post("/catalysts/{catalyst_id}/accept")
def accept_catalyst(catalyst_id: int) -> dict:
    """Promote a pending derived catalyst to curated, so a later refresh cannot withdraw
    it. A resolved one is history and is refused."""
    if not catalysts_module.accept_catalyst(None, catalyst_id):
        raise HTTPException(
            status_code=404,
            detail=f"catalyst {catalyst_id} not found, already curated, or already "
                   f"resolved")
    return {"accepted": catalyst_id}


# --- the reads behind the desk tools (mcp_tools.py) ------------------------------------
@app.get("/base-rates")
def base_rates(transition: Optional[str] = Query(default=None),
               cut: Optional[str] = Query(default=None),
               group: Optional[str] = Query(default=None)) -> dict:
    """The published phase transition rates a gate's odds are built from, each with the
    number of transitions it was measured on and the figure it was transcribed from."""
    return base_rates_module.table(transition, cut, group)


@app.get("/base-rates/record")
def base_rates_record() -> dict:
    """How the catalysts this book has tracked resolved: counts, not a success rate."""
    return base_rates_module.record(None)


@app.get("/base-rates/asset/{asset_id}")
def base_rates_asset(asset_id: int) -> dict:
    """One asset's placement at its gate: the chain, the cuts it qualified for, and the
    legs either side of its next readout."""
    got = base_rates_module.for_asset(None, asset_id)
    if got is None:
        raise HTTPException(status_code=404, detail=f"no asset {asset_id}")
    return got


@app.get("/comparable-readouts")
def comparable_readouts(ticker: Optional[str] = Query(default=None),
                        phase: Optional[int] = Query(default=None),
                        outcome: Optional[str] = Query(default=None),
                        engine: Optional[str] = Query(default=None),
                        limit: int = Query(default=comparable_readouts_module.DEFAULT_LIMIT,
                                           le=comparable_readouts_module.MAX_LIMIT)) -> dict:
    """Past readouts one row each, with the share price's move around them against XBI."""
    return comparable_readouts_module.build(None, ticker=ticker, phase=phase,
                                            outcome=outcome, engine=engine, limit=limit)


@app.get("/companies/{ticker}/calendar")
def company_calendar(ticker: str,
                     days: int = Query(default=event_calendar_module.DEFAULT_DAYS)):
    """Every dated event of one company: ahead in date order, then due, reported and
    landed. Catalysts with the registry and guided dates side by side, a partner's
    readouts, panel votes, exclusivity losses, the cash-out day, deals, officers, the 13F
    deadline and policy dates. Answered before the stakes were warm, it is not cached."""
    got = event_calendar_module.for_company(None, ticker, days, stakes_for=_cached_stakes)
    if got is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return _unless_cold(got)


@app.get("/calendar")
def universe_calendar(days: int = Query(default=event_calendar_module.UNIVERSE_DAYS)):
    """The nearest dated events across every covered company, one row an event."""
    return _unless_cold(event_calendar_module.for_universe(None, days,
                                                           stakes_for=_cached_stakes))


@app.get("/news/recent")
def recent_news(days: int = Query(default=recent_news_module.DAYS)) -> dict:
    """Every covered company's headlines of the last ``days`` days, with each one's daily
    moves, for the Universe tab's day list (recent_news.py)."""
    return recent_news_module.build(None, days)


def _cached_stakes(ticker: str):
    return response_cache.cached_json(f"/companies/{ticker}/catalysts/stakes")


def _unless_cold(got: dict) -> JSONResponse:
    return JSONResponse(got, headers={} if got["complete"] else {response_cache.SKIP: "1"})


@app.get("/companies/{ticker}/readout-ranges")
def company_readout_ranges(ticker: str) -> dict:
    """How far the share is likely to move on a Phase 2 or 3 result, one range if it passes
    and one if it misses, from past results at similar companies (readout_moves.py), with
    those results, the inputs and how the method has tested. Reads no valuation."""
    import readout_moves
    conn = db.get_connection()
    try:
        got = readout_moves.for_company(conn, ticker.strip())
    finally:
        conn.close()
    if got is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return got


@app.get("/companies/{ticker}/implied")
def company_implied(ticker: str) -> dict:
    """The move the options priced for each of a company's events, by the day it was
    read: the daily record (implied_record.py) as a series. Reads the book and asks no
    source."""
    import implied_record
    conn = db.get_connection()
    try:
        known = conn.execute("SELECT ticker FROM companies WHERE ticker = ?",
                             (ticker.strip().upper(),)).fetchone()
        if known is None:
            raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
        events = implied_record.series(conn, known["ticker"])
    finally:
        conn.close()
    return {"ticker": known["ticker"], "events": events,
            "note": ("One standard deviation to the first expiry on or after the event, "
                     "as quoted on each day: the share's whole priced move to that expiry, "
                     "not the event's alone. Read by turns, so the days are not evenly "
                     "spaced.")}


@app.get("/companies/{ticker}/positioning")
def company_positioning(ticker: str, parts: Optional[str] = Query(default=None)) -> dict:
    """Short interest, the move the options price, insider dealing and institutional
    holders, side by side and not scored. ``parts`` is a comma-separated subset."""
    wanted = tuple(p.strip() for p in parts.split(",") if p.strip()) if parts else None
    got = positioning_module.for_company(None, ticker, wanted)
    if got is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return got


@app.get("/companies/{ticker}/insiders")
def company_insiders(ticker: str, days: int = Query(default=insiders_module.DEFAULT_DAYS),
                     as_of: Optional[str] = Query(default=None)) -> dict:
    """Form 4 dealing by the company's officers and directors: open market purchases and
    sales apart from awards, exercises and tax withholding, sales on a plan flagged.
    ``as_of`` reads the record as it stood on a past day, by filing date."""
    try:
        built = insiders_module.for_company(None, ticker, days=max(1, min(days, 730)),
                                            as_of=as_of)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"not an ISO date: {as_of}")
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/companies/{ticker}/holders")
def company_holders(ticker: str, top: int = Query(default=15, ge=1, le=50)) -> dict:
    """Who held the company's shares at the last 13F quarter end and how that changed.
    A company with no CUSIP on the register answers with the reason, not a 404: Roche
    and Bayer trade over the counter in the US and are not 13(f) securities."""
    out = holders_module.for_company(None, ticker, top=top)
    if not out["available"] and out["reason"] == holders_module.NOT_IN_UNIVERSE:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return out


@app.get("/companies/{ticker}/footprint")
def company_footprint(ticker: str, as_of: Optional[str] = Query(default=None)) -> dict:
    """Where the company's medicines are made and what rests on each place, every fact with
    its sources and a rating (backend/footprint.py). Display only: the value beside a
    product is the last valuation computed, and none is computed here. ``as_of`` reads the
    registers as they stood on a past day."""
    verdict = response_cache.cached_json(f"/companies/{ticker.upper()}/forecast-verdict")
    try:
        built = footprint_module.for_company(None, ticker, as_of=as_of, verdict=verdict)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"not an ISO date: {as_of}")
    if built is None:
        raise HTTPException(status_code=404, detail=f"unknown ticker {ticker.upper()}")
    return built


@app.get("/sites/{site_id}")
def footprint_site(site_id: str, as_of: Optional[str] = Query(default=None)) -> dict:
    """One plant, laboratory or office with every covered company and product tied to it."""
    try:
        built = footprint_module.for_site(None, site_id, as_of=as_of)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"not an ISO date: {as_of}")
    if built is None:
        raise HTTPException(status_code=404, detail=f"no site {site_id} on file")
    return built


@app.get("/strategy")
def strategy_view(horizon: str = Query(default="swing"), risk: Optional[str] = None,
                  engine: Optional[str] = None, ticker: Optional[str] = None) -> dict:
    """The Strategy page: growth, catalysts and volatility, and buyouts at one horizon
    (day, swing or growth), each row carrying its risk from stated facts, filtered by
    risk and engine (backend/strategy.py). The book's reads framed, not advice, and it
    carries the register's verdict that no signal has passed."""
    try:
        return strategy_module.build(horizon=horizon, risk=risk or None,
                                     engine=engine or None,
                                     ticker=(ticker or "").upper() or None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/strategy/size")
def strategy_size(catalyst_id: int, size: float = Query(default=10000.0),
                  exit_by: Optional[str] = None) -> dict:
    """The book's arithmetic for a sum entered against one priced gate: shares at the
    recorded price, the change in the book's value of them if the gate passes or fails,
    and whether the gate falls before an exit date. Not a price forecast, not advice."""
    return strategy_module.size_view(catalyst_id=catalyst_id, size=size, exit_by=exit_by)


@app.get("/strategy/lab")
def strategy_lab(target: Optional[str] = None, acquirer: Optional[str] = None,
                 max_cap_bn: float = Query(default=strategy_module.SME_CAP / 1e9)) -> dict:
    """The procurement lab: small and mid-cap targets against big pharma acquirers, each
    pair with which of six stated conditions hold (aligned area, shared platform, bought
    in the area, exclusivity need, affordable, late stage). A count of conditions, not a
    probability; the rule is registered as takeover_fit and not yet measured."""
    return strategy_module.lab(target=target or None, acquirer=acquirer or None,
                               max_cap=max(0.1, min(max_cap_bn, 1000.0)) * 1e9)


class LabRuleIn(BaseModel):
    spec: dict
    note: Optional[str] = None


class LabDraftIn(BaseModel):
    draft: dict


@app.get("/lab/blocks")
def lab_blocks_view() -> dict:
    """What a rule in the Strategy lab can be built from: the event blocks, the dated
    filters, the sides and horizons, and the bar a rule must clear (backend/lab_blocks.py)."""
    return lab_module.catalogue()


@app.post("/lab/test")
def lab_test(body: LabRuleIn) -> dict:
    """Measure one rule through signal_test, against XBI and a same-day placebo after
    costs, and keep the try in ledger/lab_tries.ndjson. A rule not on the register counts
    as searched. 400 for a rule that cannot be measured."""
    try:
        return lab_module.run_test(body.spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/lab/register")
def lab_register(body: LabRuleIn) -> dict:
    """Put a rule on the register (data/signals.csv): written first if it was never
    tested, searched if it was. 409 for a rule already there."""
    try:
        return lab_module.register_rule(body.spec, note=body.note or "")
    except ValueError as exc:
        status = 409 if "already on the register" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc))


@app.get("/lab/portfolio")
def lab_portfolio() -> dict:
    """The Investment Portfolio's newest build (research/edge/portfolio.py, registered as P1):
    the holdings with their weights and signals, the names just outside, and the record."""
    return lab_module.investment_portfolio()


@app.get("/lab/firing")
def lab_firing(days: int = Query(default=lab_module.FIRING_DAYS, ge=1, le=365)) -> dict:
    """Where each live rule on the register, and each forward-only block, fired in the
    last ``days`` days, newest first. Never ordered by a backtest."""
    return lab_module.firing(days=days)


@app.get("/lab/marks/{ticker}")
def lab_marks(ticker: str) -> dict:
    """Every day each rule on the register fired on one company, for the strip under its
    price chart."""
    try:
        return lab_module.marks(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/lab/gates")
def lab_gates() -> dict:
    """The gates that carry a fifth of their company, soonest first, each with the odds
    the price pays for and the book's."""
    return gate_cockpit_module.gates(None)


@app.get("/lab/gates/calibration")
def lab_gates_calibration(since: str = Query(default=gate_calibration_module.SINCE)) -> dict:
    """Every signed readout with the share's reaction and the stake the book had recorded
    for it beforehand: how far apart they are, and whether the legs or the asset's size
    is the reason."""
    return gate_calibration_module.build(None, since=since)


@app.get("/lab/readout-ranges/score")
def lab_readout_ranges_score() -> dict:
    """Each result since the call log began beside what was on file before it: the pass or
    miss range, the options' price of the event, and the change in the model's own value."""
    import readout_range_log
    return readout_range_log.score()


@app.get("/lab/gates/{ticker}/{asset_id}")
def lab_gate(ticker: str, asset_id: int,
             peak: Optional[float] = Query(default=None),
             price: Optional[float] = Query(default=None),
             launch: Optional[int] = Query(default=None),
             wacc: Optional[float] = Query(default=None)) -> dict:
    """One gate in the cockpit: the breakeven odds against the book's, what the price
    needs where it sits outside the legs, and which input moves the breakeven most.
    Re-runs the asset's forecast; saves nothing."""
    try:
        out = gate_cockpit_module.cockpit(None, ticker, asset_id, {
            "peak": peak, "price": price, "launch": launch, "wacc": wacc})
    except gate_cockpit_module.CockpitError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if out is None:
        raise HTTPException(status_code=404,
                            detail=f"no gate on asset {asset_id} carries {ticker.upper()}")
    return out


@app.get("/lab/tries")
def lab_tries() -> dict:
    """How many tests the lab has run and on how many distinct rules: what a surviving
    rule is weighed against."""
    rows = lab_module.tries()
    return {"tests": len(rows), "rules": len({r["hash"] for r in rows}),
            "recent": rows[-20:][::-1]}


@app.get("/lab/drafts")
def lab_drafts() -> dict:
    """The analyst's drafts, newest first: rules and reads not yet written down, each rule
    with whether it is on the register and how many times it has been tested."""
    return {"drafts": lab_module.drafts_view()}


@app.put("/lab/drafts")
def lab_save_draft(body: LabDraftIn) -> dict:
    """Save one draft, kept in backend/cache, outside the book: a save moves no stamp."""
    try:
        return lab_module.save_draft(body.draft)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/lab/drafts/{draft_id}")
def lab_remove_draft(draft_id: str) -> dict:
    if not lab_module.remove_draft(draft_id):
        raise HTTPException(status_code=404, detail="no such draft")
    return {"removed": draft_id}


@app.get("/watch")
def watch_status() -> dict:
    """The watch's timer and what its last pass found: the look at press feeds and
    filing lists that runs between refreshes."""
    import watch
    return watch.status()


@app.post("/watch")
def watch_now() -> dict:
    """Look now. One pass over the press feeds and filing lists, and the readers and
    resolver over anything new. Stands aside while a refresh is running."""
    import watch
    result = watch.run_once()
    return {**result, "sentence": watch.sentence(result)}


class AskIn(BaseModel):
    question: str
    history: Optional[list] = None
    ticker: Optional[str] = None
    name: Optional[str] = None
    # The panels open on the Trading tab's board, as {"panel", "ticker"} pairs. Names
    # only: desk_chat.on_screen keeps the known ones and drops the rest.
    showing: Optional[list] = None
    # The Strategy page's horizon, risk and engine, when asked from there. Words only:
    # desk_chat.lab_line keeps the known values and drops the rest.
    strategy: Optional[dict] = None
    # "ask" from the Ask tab's own page, which draws the answer with its figures traced and
    # a picture beside it, and the opening question it was picked from (ask_board.CARDS).
    page: Optional[str] = None
    card: Optional[str] = None


@app.get("/ask/board")
def ask_board_read(ticker: str, request: Request) -> dict:
    """The Ask tab's opening screen for one company: the questions it offers, each with a
    figure and a small picture, and how much the reads hold (ask_board.py). No model."""
    return ask_board.board(ticker, desk_chat.api_fetch(str(request.base_url)),
                           holdings=os.getenv("CHAT_ALLOW_PORTFOLIO") == "1")


@app.get("/ask/status")
def ask_status() -> dict:
    """Whether the Ask box can answer, and on which model."""
    return desk_chat.status()


@app.post("/ask")
def ask(body: AskIn, request: Request) -> dict:
    """One question about the book, answered by a model that may only read it through
    the desk tools (desk_chat.py). The answer carries every read it was made from. A
    question it cannot answer comes back with ``ok`` false and the reason, not an error:
    no model key, a provider that failed, or nothing asked."""
    return desk_chat.answer(
        body.question, history=body.history,
        context={"ticker": body.ticker, "name": body.name, "showing": body.showing,
                 "strategy": body.strategy, "page": body.page, "card": body.card},
        fetch=desk_chat.api_fetch(str(request.base_url)))


class BoardIn(BaseModel):
    name: str
    layout: dict


@app.get("/desk/layouts")
def desk_layouts() -> dict:
    """The Trading tab's saved boards, and which one opens. Kept on this machine, beside
    the book and not in it (desk_layout.py)."""
    return desk_layout.load()


@app.put("/desk/layouts")
def desk_layouts_save(body: BoardIn) -> dict:
    """Keep a board under a name. Changes nothing the book computes, so it clears no
    held read (response_cache.QUIET_WRITES)."""
    out = desk_layout.save(body.name, body.layout)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out["reason"])
    return out


@app.delete("/desk/layouts/{name}")
def desk_layouts_delete(name: str) -> dict:
    out = desk_layout.remove(name)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out["reason"])
    return out


class DrawingsIn(BaseModel):
    drawings: list


@app.get("/desk/drawings/{ticker}")
def desk_drawings(ticker: str) -> dict:
    """What the reader has drawn on a company's price chart. Kept on this machine, beside
    the book and not in it (chart_drawings.py)."""
    return chart_drawings.load(ticker)


@app.put("/desk/drawings/{ticker}")
def desk_drawings_save(ticker: str, body: DrawingsIn) -> dict:
    """Keep one company's drawings. Changes nothing the book computes, so it clears no held
    read (response_cache.QUIET_WRITES)."""
    out = chart_drawings.save(ticker, body.drawings)
    if not out["ok"]:
        raise HTTPException(status_code=422, detail=out["reason"])
    return out


class ThesisIn(BaseModel):
    ticker: str
    side: str
    horizon_days: int
    claim: str
    rests_on: str
    wrong_if: str
    asset_id: Optional[int] = None
    catalyst_id: Optional[int] = None
    supersedes: Optional[int] = None
    author: Optional[str] = None


@app.get("/theses")
def theses(ticker: Optional[str] = Query(default=None)) -> dict:
    """The thesis log, each thesis marked against XBI where its horizon has traded."""
    return thesis_log.score(None, ticker=ticker)


@app.post("/theses")
def log_thesis(body: ThesisIn) -> dict:
    """Append one thesis to the ledger. 422 with the reason where it could not later be
    marked: no price on file, no side, nothing that would show it wrong."""
    try:
        return thesis_log.record(None, **body.dict())
    except thesis_log.Refused as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/companies/{ticker}/tearsheet")
def make_tearsheet(ticker: str) -> dict:
    """Write a one-page print-styled tearsheet to exports/ and return its path."""
    try:
        path = tearsheet_module.build(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"ticker": ticker.upper(), "path": str(path), "filename": path.name}


@app.post("/refresh")
def refresh(
    ticker: str = Query(default=refresh_module.DEFAULT_TICKER),
    scope: Optional[str] = Query(default=None),
) -> dict:
    """Refresh one company, or the whole universe with ?scope=all.

    409 where one is already going, rather than starting a second. The caller gets the
    run that is already in flight and when it started, so the UI can say so instead of
    the reader pressing the button again and wondering why the app stopped responding.
    """
    try:
        if scope == "all":
            return refresh_module.run_refresh_all()
        return refresh_module.run_refresh(ticker=ticker)
    except refresh_module.RefreshInFlight as exc:
        raise HTTPException(
            status_code=409,
            detail={"error": "a refresh is already running", "run_id": exc.run_id,
                    "started_at": exc.started_at})
