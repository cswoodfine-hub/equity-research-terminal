# CLAUDE.md

## What this is

An equity research terminal for biopharma: large-cap pharma, biotech, and cell and gene. One refresh action pulls live and near-live data for a fixed universe of companies (`data/companies_seed.csv`), stores a timestamped snapshot, computes what changed since the last snapshot, and renders charts plus a short written note per company. On top of that sits a valuation: each asset forecast from patients and price to risk-adjusted value (`forecast.py`), from curated assumptions (`data/assumptions/`), and each company read as a range across lenses (`fair_value.py`). The universe is read on three engines: big pharma, biotech, and cell and gene (`engines.py`). The differentiator is change detection and synthesis over free data sources, not raw data breadth.

## Tech stack

- Backend: Python 3.11+, FastAPI, SQLite via `sqlite3`. Keep SQL portable.
- Frontend: Streamlit (`frontend/streamlit_app.py`), a thin client over the JSON API. Every chart is hand-built SVG from `frontend/components/charts.py`; there are no native Streamlit or Altair charts. A few views are iframe components under `frontend/components/`; the largest, the Comps frame (`compsval/`), is plain JavaScript with its own `node --test` suite. The React port the first plan allowed for was never made.
- Jobs: plain functions triggered by the refresh endpoint or by `backend/scheduled_refresh.py`. No Celery or queue. The schedule is a GitHub Actions workflow.
- LLM: confined to the generated notes (`insights.py`, `brief.py`), to the extractors that read filing, label and press text (`pdufa.py`, `trial_readouts.py`, `press_readouts.py`, `study_outcomes.py`, `guidance.py`, `biologic_loe.py`, `deals.py`, `dailymed.py`, `readout_timing.py`), to the second read of evidence grades (`grade_review.py`), and to the Ask tab (`desk_chat.py`), where it answers a question from the desk tools' reads and nothing else. Never a value, a forecast or a rule, with one exception the analyst decided on 2026-12-08: the model sets the size of the move a piece of news makes to an asset's inputs (`sizer.py`), and reads regulatory decisions (`regulatory_events.py`) and company financings and deals (`company_events.py`) into the book, all written without waiting for a person and reviewed after (`review.py`, `/book/unreviewed`). The code bounds and checks every such write: every figure the model cites must be in the source or the book (no basis is a nil, never an estimate), a second read by a different model must agree, each kind of event has a largest automatic step, the analyst's stated legs and later edits take precedence, and only the analyst's Mac writes (`docs/plans/2026-12-08-news-to-valuation.md`). A second exception, decided on 2026-12-10: the asset of an acquisition a covered company has agreed is modelled automatically (`acquired_models.py`). A scheduled Claude Code task on the Mac drafts the product's inputs from cited sources with a second, independent read (`deploy/acquired_models_task.md`); code copies the company's own rows from its seeds, checks every input and that the odds are a row of the published table, values it on a copy of the book, and holds it for a person where the modelled value is outside a quarter to four times the price agreed. Written, it is a seed file outside the repository that travels with the Mac's decisions, and Reverse on the review list withdraws it from both books. Every call goes through one seam, `backend/llm.py`. The extractors run on Anthropic's Haiku model and on no other provider (`READER_LLM_PROVIDER`): with no `ANTHROPIC_API_KEY` they read nothing and the run's health summary says so. The notes default to Gemini (`NOTE_LLM_PROVIDER`) and the Ask tab likewise; where their provider has no key, `LLM_PROVIDER` pins one, or else the first key present wins, Groq, then Gemini, then Anthropic. The app must function without a key and degrade to rules-only output.

## Repo structure

A map, not an inventory: the backend has about 190 modules and 40 fetchers. `ls` is the truth.

```
ER Tool/
  CLAUDE.md
  README.md
  Makefile                  # dev, test, verify, slot, hooks, refresh, history-export, history-rebuild
  run.sh                    # venv, schema, seed, then the API on 8000 and the UI on 8501
  .env.example
  streamlit_cloud_app.py    # the API and the UI in one process, for Streamlit Cloud
  githooks/pre-push         # runs make verify, in the suite slot, before anything leaves the machine
  .github/workflows/refresh.yml   # the daily refresh, the weekday pulse pass and the news passes
  .github/workflows/ci.yml  # the suite for every pull request and train, on GitHub's machines
  tools/                    # the shared Mac: slot (one suite at a time), verify (behind make
                            # verify), wt (a worktree outside iCloud with its own book),
                            # live_update.py (main taken live as one job)
  deploy/                   # trigger_refresh.py starts the GitHub refresh on time from the Mac;
                            # install_trigger.sh installs it. The older local-refresh plist is unused
  backend/
    main.py                 # FastAPI app, routes
    db.py                   # connection, schema init, migrations
    schema.sql
    migrations/             # numbered, each applied once
    seed.py                 # load the universe, resolve CIKs
    refresh.py              # orchestrates fetchers, writes refresh_runs
    run_health.py           # one summary a run: start hour, sources erred or quiet, readers the model failed
    scheduled_refresh.py    # the whole-universe refresh with no server, for a schedule
    pulse_refresh.py        # reads the daily pulse; opens no refresh_runs row
    watch.py                # press feeds and filing lists between refreshes; writes only what is new
    event_calendar.py       # What to watch: one list of dated events, by company and for the universe
    recent_news.py          # the fortnight's headlines for every company, for the Universe day strip
    watch_dates.py          # the dates no catalyst row holds: partners, deals, officers, results, 13F, policy
    watch_events.py         # checks and writes the weekly task's rows for events no feed carries
    history.py              # export and rebuild data/history/*.ndjson
    diff.py                 # snapshot -> changes engine
    insights.py             # rules layer + note generation
    llm.py                  # the one seam in front of the model providers
    contact.py              # the User-Agent identity, read from .env
    market_session.py       # whether a daily bar is a finished session or one still trading
    price_record.py         # recorded prices that were not closes, corrected beside the record
    signal_test.py          # the one measurement every signal goes through; data/signals.csv
    dated_inputs.py         # what was known about a drug or study on a past day, for the odds
    loe.py                  # effective LOE: molecule patent over longest listed
    regional_loe.py         # LOE by region
    competitors.py          # who is selling against a product: three registers kept apart
    assumptions.py          # the curated seeds behind each asset's forecast
    forecast.py             # patients x price to revenue, revenue to FCFF, FCFF to rNPV
    fair_value.py           # a company's fair value as a range across lenses
    provenance.py           # what sets each part of a line's revenue, A to E (R5)
    currency_rates.py       # a product's sales abroad at the rate their currency gives
    cost_of_debt.py         # an issuer's own cost of debt, where above single-A
    engines.py              # three engines over one universe, and which one a company is on
    future_pipeline.py      # the research programme: launches the research budget buys
    cost_structure.py       # each company's cost stack and its filed costs in dollars
    dev_costs.py            # a pipeline asset's remaining development, by stage and odds
    company_lines.py        # revenue a company reports that no asset carries
    forecast_board.py       # the Forecast tab's payload
    comps_valuation.py      # the Comps tab's payload
    company_score.py        # the company scorecard
    landscape_score.py      # the clinical scorecard
    product_areas.py        # a product's disease area, from its label
    asset_merge.py          # fold a derived compound into the product it is
    brand_split.py          # route a study to the brand whose label covers it
    trial_mapping.py        # interventions -> assets, pipeline asset derivation
    payer_access.py         # Part D prescribing, plan coverage, Medicaid: display only
    mcp_tools.py            # the desk tools: the book's reads shaped for a model to call
    thesis_log.py           # dated, falsifiable reads, appended to ledger/theses.ndjson
    desk_chat.py            # the Ask tab: a question answered from the desk tools' reads
    desk_layout.py          # the Trading tab's saved boards, kept on this machine
    strategy.py             # the Strategy lab's leads by horizon, risk, the procurement lab
    lab.py, lab_blocks.py   # the Strategy lab: drafts, tries, the register write; the event blocks
    gate_cockpit.py         # the lab's gate cockpit: breakeven odds and what moves them
    gate_calibration.py     # each signed readout against the stake recorded before it
    implied_record.py       # the options' priced move for each event ahead, kept by day
    options_marketdata.py   # the documented options source the record reads, by token
    book_data.py            # Book and data: sources in lineage order, the checks as tiles
    register_renewal.py     # curated balance sheet rows a new quarter has overtaken
    call_sync.py            # append the call log's missing days from data/history
    fingerprint.py          # what made each recorded value: the code, edits included, and its inputs
    random_audit.py         # the month's random audit: three companies drawn by a hash of the month
    revisits.py             # each revisit of a company's inputs, with the gap when it began
    insiders.py, holders.py # Form 4 dealing and 13F holders, read from the book
    positioning.py          # short interest, options, insiders, holders: side by side
    companyfacts.py         # the XBRL parser EDGAR and ESEF data share
    roche.py, bayer.py      # the two non-SEC filers' own workbooks
    cms_catalogue.py        # the data.cms.gov catalogue, cached on disk
    fetchers/
      base.py               # Fetcher protocol, RefreshResult
      prices.py, benchmarks.py, fx_ecb.py, rates_fred.py
      financials_edgar.py, financials_esef.py, financials_ir.py
      filings_edgar.py, filing_text_edgar.py, product_revenue_sec.py
      trials_ctgov.py       # active studies: the pipeline
      trials_completed.py   # completed studies with results: the record
      trial_results.py
      approvals_openfda.py, approvals_pmda.py, eu_medicines_ema.py
      labels_dailymed.py, pharmacology.py, ndc_marketing.py, brand_lookup_openfda.py
      exclusivity_orangebook.py, exclusivity_purplebook.py
      paragraph_iv_fda.py, pte_uspto.py, use_codes_ob.py
      deals_news.py         # business development from headlines
      press_ir.py, press_page.py, news_fda.py
      news_pulse.py         # the daily pulse's briefings, from claude/pulse-feed
      adcomm_fedreg.py, policy_fedreg.py
      consensus_fmp.py, consensus_nasdaq.py
      results_dates_nasdaq.py  # the day each company reports next, projected or not
      codes_rxnav.py        # RxCUIs and NDC product codes per marketed asset
      prescribers_cms.py    # Medicare Part D Prescribers, per brand
      formulary_cms.py      # Part D formulary, read from the ZIP by HTTP Range
      demand_cms.py, negotiated_prices_cms.py
      utilization_medicaid.py  # Medicaid State Drug Utilization Data, national rows
      broker_t212.py        # the user's own Trading 212 account, read only
      insiders_edgar.py     # Form 4, per company, capped per run
      holders_13f.py        # the SEC's quarterly Form 13F data sets, by CUSIP
    tools/
    tests/
      fixtures/             # saved sample payloads
      test_*.py
  frontend/
    streamlit_app.py        # the app: the top bar, the tabs, every page
    theme.py                # the page's CSS
    *_view.py               # pure builders for a page's HTML and SVG
    *_page.py               # a tab's Streamlit side, kept out of streamlit_app.py
    components/
      charts.py             # the SVG chart layer
      tokens.py             # colour, type and spacing, mirrored in assets/tokens.css
      compsval/             # the Comps frame: core.js, shell.js, table.js, figures.js, ...
      <name>/               # the smaller iframe components
    assets/                 # stylesheets, fonts
    tests/compsval/         # node --test, run by backend/tests/test_comps_js.py
  data/
    companies_seed.csv
    *.csv                   # curated registers, each row with its source
    assumptions/            # one seed file an asset or a layer
    history/                # the snapshot history as NDJSON, committed by the workflow
    company_lines/, consensus/
  mcp_server/
    lens_mcp.py             # the MCP server: the protocol only, run with uv
  ledger/
    theses.ndjson           # the thesis log; beside data/ so a line does not move the cache
    revisits/               # the revisit log, one file a revisit (revisits.py)
  docs/
    design/                 # the contract for each tab, with "as built" notes
    research/               # dated research notes and the draft rows they produced
    ROADMAP.md, ACTION_PLAN.md
  work/                     # finished working papers; no code reads it, data files cite it
  archive/                  # superseded documents, kept for the record: the v1 PRD, the July tour and logs
```

## Core concepts (read before writing code)

1. The unit of analysis is the asset-indication pair, not the company. A drug in three indications is three rows in `asset_indications`, each with its own phase and catalyst. Every pipeline view builds off this table.
2. Snapshots are the product. On every refresh, write the tracked fields of each entity to `snapshots` as JSON. The diff between the last two snapshots of an entity produces rows in `changes`. Over months this becomes a proprietary time series you cannot buy. Never overwrite history.
3. Migrations run once. ``db.init()`` records every applied file in
   ``schema_migrations``, so a migration may change shape or data exactly once. That is
   what makes ``ALTER TABLE`` usable, since SQLite has no ``IF NOT EXISTS`` for it.
4. Freshness is per source. Prices refresh on demand and expire in 15 minutes. Trials, filings, and approvals refresh daily. Orange Book and Purple Book refresh weekly. Store last-fetched per source and skip fetches inside the TTL. Write snapshots on every refresh regardless, so the change history has no gaps.

## Data source rules

Confirm every endpoint against its live docs before relying on it. The specifics below can drift.

### SEC EDGAR (financials, filings)

- Send a real `User-Agent` on every request, for example `Novatalis Research contact@example.com`. Requests without it are blocked.
- Stay under 10 requests per second. Sleep between calls.
- Resolve CIKs once from `https://www.sec.gov/files/company_tickers.json`, the official ticker-to-CIK map. Do not hand-key CIKs.
- Reported financials: `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json`, cik zero-padded to 10 digits. Pull us-gaap tags Revenues, NetIncomeLoss, ResearchAndDevelopmentExpense, and IFRS tags for foreign filers.
- Recent filings: `https://data.sec.gov/submissions/CIK{cik}.json` returns the recent filings list with form types, accession numbers, and dates. Use this for the filings table and 8-K / 6-K monitoring.
- European filers submit 20-F and 6-K, not 10-K and 8-K. Handle both. Roche and Bayer are not SEC registrants at all (see the seed CSV `is_sec_filer` flag). Both publish a workbook of their own and that is the route (`fetchers/financials_ir.py`): Roche's Finance Information Tool, read by `roche.py`, and every table of Bayer's online annual report, read by `bayer.py`.

### Product revenue quarters: a year to date is never a quarter

- Quarterly product revenue comes from the results releases (`revenue_earnings.py`, 8-K and 6-K exhibits and 6-K bodies) and from the quoted hand rows in `data/product_revenue.csv`. `fetchers/product_revenue_sec.py` writes full years only.
- A cumulative label on a line of its own ("9M 2026", "H1 2026", "FY 2025") heads its own table, so a quarter's heading never reaches into the year to date below it. Nine months to September is read as a year to date (`NINE_MONTHS`) and never stored as a period.
- The reader does not replace a figure it has stored on a plain re-read, because a reader that misreads a figure it once read right must not undo it. A stored reader row is corrected only where the release's own arithmetic proves another figure: the quarter read, plus the quarters on file before it, equals the year to date the same release prints, within the rounding of each printed figure.
- A product a release states for the year to date and not for the quarter gets its quarter as the year to date less the quarters on file. Every part must be on file, in the same unit. A hand row, another source and another release are never touched.
- A half or nine months is held to the company's own year to date (`financials` YTD), never to the quarter ending the same day.
- Before calling a stored quarter right or wrong, set it against the year to date its release prints (`AUDIT-2026-12-18/outputs/revenue_quarters_2026-12-26/audit_ytd.py`).

### ESEF (financials for an EU filer outside the SEC)

- EU-listed companies file their annual report in the European Single Electronic Format: inline XBRL in the `ifrs-full` taxonomy, the one IFRS 20-F filers use. filings.xbrl.org indexes the reports and serves each as xBRL-JSON: `https://filings.xbrl.org/api/filings?filter[entity.identifier]={LEI}&include=entity`, then each filing's `json_url`.
- Keyed by LEI, carried on the seed CSV and check-digit validated on load. Annual reports only, from fiscal 2020 (with the 2019 comparative). Facts are converted to the company-facts shape and parsed by `companyfacts.py`, the same parser EDGAR data uses.
- The index carries no German filer (none for country DE on 2026-09-25), so it cannot reach Bayer, which reads its annual report workbook instead. The route stands for an EU filer the index does carry and that publishes no workbook.

### ClinicalTrials.gov (pipeline)

- API v2 base: `https://clinicaltrials.gov/api/v2/studies`. Query by sponsor with `query.spons`, select fields with `fields=`, page with `pageSize` and `pageToken`.
- Store nct_id, phase, overallStatus, primaryCompletionDate, lastUpdatePosted. A change in overallStatus or a slip in primaryCompletionDate is a real signal; the diff engine must track both.
- Mapping trials to assets is the hard part. Match on intervention name against asset generic, brand, and code. Keep the `trial_asset_map` override table for misses.

### openFDA (approvals, labels, safety)

- Endpoints under `https://api.fda.gov/drug/` (drugsfda, label, event). A free key raises the limit to about 1000 requests per minute; register and set `OPENFDA_API_KEY`.

### Prices and estimates

- yfinance is free but unofficial and can break or get rate-limited without warning. Wrap it in retries and treat failures as a soft, reported error, not a crash.
- FMP's paid tier is the stable fallback for quotes and the one genuinely useful cheap dataset, consensus EPS and revenue. Everything else has a free route.
- The Prices tab reads Yahoo for itself, apart from the refresh: `/companies/{ticker}/prices/live` (`backend/prices_live.py`) asks the same chart endpoint for five sessions of 5 minute bars and a month of hourly ones, holds the answer in the API's memory for about a minute and writes nothing. No bar, no snapshot, no `refresh_runs` row: a path that cannot write cannot file an intraday price as a close, and a write a minute would move the stamp `response_cache` keeps every valuation against. The page lays the live bars over the stored series (`price_chart.merge_live`) and re-reads each minute while the regular session is open.
- The chart endpoint's `meta` carries no market state and no stated delay (read 2026-11-23). It carries `currentTradingPeriod`, the hours of the pre, regular and post sessions, and `regularMarketTime`, the last trade; whether a session is open is worked out from those. While one is open the last element of an intraday series is the last trade, stamped to the second with a volume of nought, not a bar. `parse_chart` stamps every bar with the one `gmtoffset` in the meta, so bars from the other side of a clock change come out an hour off; each entry of `tradingPeriods` carries its own offset, and the live read drops the sessions that differ.

### Options (the implied move before an event)

- Cboe's delayed chain (`cdn-api.cboe.com/api/global/delayed_quotes/options/{symbol}.json`)
  was the source until 2026-11-30, when it began answering 403 with Cloudflare's "you have
  been blocked" page to every symbol. It is behind bot protection: do not vary headers to
  get past it. The Universe tab still asks it and falls back to the recorded figure.
- Nasdaq's quote endpoints (`api.nasdaq.com`: short interest in `market_reads.py`, the
  next results date in `event_moves.py`) stopped answering this machine around
  2026-12-16: a request connects and nothing comes back until the timeout. Until
  2026-12-22 the biotech and cell and gene overviews asked each company of the cohort in
  turn on every load and waited out the timeout each time: argenx's overview took 230
  seconds, 221 of them on 14 short interest reads. A read that comes back with nothing is
  now kept for two hours (`market_reads.MISS_HOURS`), and a host that times out or drops
  the connection is left alone for as long (`host_breaker.py`, the API's own memory), so
  the same overview takes 25 seconds cold and 4 after. A 403 is an answer and marks no
  host: Cboe refuses an over-the-counter ADR that way.
- MarketData.app is the source the daily record reads (`options_marketdata.py`):
  `https://api.marketdata.app/v1/options/expirations/{symbol}/` and
  `.../options/chain/{symbol}/?expiration=&strikeLimit=2`, token as
  `Authorization: Bearer` from `MARKETDATA_TOKEN`, never in the address. Free plan, read
  2026-12-01: 100 credits a day, a quote one credit a contract, options a day delayed,
  internal use only. So the record asks for four contracts an event, stops at its budget
  and counts what it did not reach. 203 is the provider's cached tier and reads as 200.
  With no token it reads nothing and the run's log line says so.
- The budget reaches about a tenth of the calendar a day (2026-12-01: 179 reads wanted,
  about 19 afforded), so `implied_record.order` says whose turn it is: half the credits
  to the events nearest their date, soonest first, and half to whichever is most overdue,
  where an event wants reading once for each seventh of the time left to it. Read soonest
  first, 116 of the 179 were not read once in 45 days. `implied_asks` (migration 123) is
  the ledger of what was asked for each day, figure or none: an event already asked for
  today is not paid for again by a second run, and one whose chain gave nothing has had
  its turn. It is a working table and does not travel with `data/history`.
- The delay is a full day, not a session. Read on Tuesday 2026-12-01 between
  13:14 and 13:55 UTC, before New York opened, a chain was quoted at Friday's close, not
  Monday's: a morning run records the close of two sessions back, and `quoted_at` on each
  row says which. That is one reading.
- The token is read from `.env` by `python-dotenv`, which only the project's `.venv`
  has. Under the system `python3` the file is skipped without a word and the provider
  answers 401.
- Where the record is read. The cockpit's "Sized by the market" list, with each move's
  path by the day it was read (`GET /companies/{ticker}/implied`,
  `implied_record.series`, `lab_view.history_svg`) and every signed readout beside the
  stake and the move priced before it (`lab_view.calibration_html`). The Universe tab's
  event items, where the live chain gives nothing, for a row read in the last 45 days
  (`universe_command.RECORDED_DAYS`: it was 3 while the same events were read daily, and
  a turn can now take five weeks to come round). `/companies/{ticker}/positioning`, as
  `options.recorded`, where the live chain is refused. And a tile on Book and data:
  events ahead with a figure on file, amber when no read has been made in three days.
  Every one of them prints the day the figure was quoted.
- Only the scheduled run should spend the token's credits: the same account's budget is
  shared by every machine that holds it.
- The recorded move runs to the first expiry after the event, so it carries the share's
  ordinary days as well as the event: over 202 past readouts (research/lse_readouts,
  study 5) it read 2.7 times its eve value 60 sessions out. Every view that compares
  events therefore leads with the event's own move (`implied_record.event_only`): the
  expiry's variance less the share's ordinary variance to it, ordinary being the plain
  spread of its last 130 daily log returns in the book. Chosen on that history: it holds
  flat from 60 sessions out to the eve and ranks reactions as the raw move does; a robust
  or trimmed spread drifts back to the raw shape. Where the options price no more than
  the ordinary days the event's move is nil, and is said to be (38 of 96 events on
  2026-12-05). The cockpit's "Sized by the market" list is ordered by it, its ratio is
  the event's move over the book's larger leg, and the move's history and the Universe
  tab's readout items show both figures.

### LOE and patents

- FDA Orange Book (small molecules) and Purple Book (biologics) publish downloadable data files with exclusivity and expiry dates. Download and refresh weekly. These power the LOE cliff chart.
- A cliff is placed on its day and a value moves with its date rather than jumping
  (`forecast.cliff_instant`, `kept`, `follow`; roadmap R6a, 2026-12-22). The LOE year
  takes the year-one level from the date on; a bare year, and a filer's year alone stored
  as 31 December, fall at the middle. The erosion shapes are measured by year after the
  launch year, so every later year keeps the level the shape gives it. A line whose loss
  is behind its base goes on down the same curve a cliff ahead runs on, from where the
  months since leave it (the base read as carrying that much of the fall), where a
  generic or biosimilar is selling (the competitor record or a recorded launch, dated by
  the later of the launch and the record), or where nothing is on file as copying it but
  the reported revenue has fallen since. Such a line takes the
  steeper of the reported fall and the curve each year, never both. Without a copy it
  hands over to holding across the year either side of the end of the curve's steep
  years (`_still_falling`); so does a region past its own date. A line nothing copies,
  with no fall on file or too little on file to show one, is held: it is not cut, and it
  is not flat for ever either. From its date its growth fades to the long-run change such
  lines show on the book's own revenue in dollars, -1.3% a year revenue-weighted and
  -1.4% the median (`data/held_lines.csv`), in place of the terminal growth, over the
  years growth fades over, and its terminal value goes on at that rate
  (`forecast.held_step`; R6b part 2, audit W3-11). The same holds for a region past its
  date, the share of a line that stays once the curve's steep years are over, and a
  copied line held for want of a US share, so a copy on file never raises a value. A
  lower terminal growth stated stands.
  A biologic of that kind waits on a copy (R6b, 2026-12-22): a biosimilar licensed and
  not yet selling (`competitors.licensed`) lands the cliff the year after the licence, on
  the US share where one is on file and not at all where none is; with none licensed, a
  biosimilar comes with the chance a year the book's own biologics of its size show
  (`data/copy_entry.csv`: from two years on to ten years past the date, none after,
  rising from nil at a largest year of 0.5bn to 9.8% a year at 4bn and over, the size in
  dollars at the book's stored ECB rate, `forecast._peak`), and the
  line is the expectation over the year it comes (`forecast._awaiting`), falling as a
  held line does until a copy comes and down the curve from there. A floor still ahead
  is waited on the same way from the floor (R6b part 2): a 12-year floor is not a date a
  copy is known to come on. A vaccine or a cell or gene therapy has never been copied,
  and its floor stands for obsolescence the book does not model, so it keeps the cliff
  at its floor (`assumptions._copied_as`, which reads the modality the engine reads and
  the label the curated modality file quotes: Gardasil and Prevnar are vaccines by it).
  The book keeps a filer's figures in its own currency, so anything set against a
  threshold measured in dollars converts first: Novo's kroner read as dollars made its
  products seven times their size. A small molecule keeps the convention that
  its cliff lands on the base, generics launching at the patent date.
- A product with nothing on file is given what the records show, not the statute (R6b
  part 3, audit W3-13). A small molecule waits on its first generic with the chance the
  FDA's own records show by year since
  approval (`data/generic_entry.csv`: 216 challenged new molecular entities approved
  2000-2012, median 13.7 years, a quarter by year ten, seven in ten by fifteen), the
  line the expectation over the year it comes and still under its patents until then;
  fourteen years is the middle of that spread and stays the date shown. A stated year
  moves the whole schedule, and a product selling with no generic on file is read from
  where it stands. A biologic still to launch waits on a biosimilar from its twelve-year
  floor as one selling does, sized by its forecast's own peak where nothing is stated. A
  gene or cell therapy by modality keeps the certain cliff, and so does a product whose
  modality is not on file, a gene therapy as often as a tablet. A product that is itself a
  biosimilar, licensed under 351(k) (`loe.licensed_as_biosimilar`) or marked not a
  reference product in `data/loe_link.csv`, has no exclusivity of its own: its record is
  a loss already past, where dropping the floor alone let the default put the twelve
  years back, and the Purple Book parser writes no floor for it.
- From 2026-12-13 fda.gov answers the scheduled run's Orange Book request with HTTP 404 and serves the same address, with the same header, to the Mac and to other servers. So the Mac carries the file: `one_writer.carry_orange_book` reads it at most daily into a copy beside the watch's log and puts it in the folder the mac-edits branch travels in, and the fetcher reads that copy where fda.gov refuses the run, saying so in the run's notes with the file's own date. Do not vary headers to get past the refusal.
- FDA's three press feeds go the same way (`fetchers/news_fda.py`). From 2026-12-10 fda.gov answers the scheduled run's requests for them at once with nothing a feed parses (each run's read of the three took 0.25 s to 1.2 s, against 1.1 s to 2.3 s for three feeds downloaded and parsed before) while the Mac reads them (one news pass, at 01:48Z on 2026-12-26, was answered), and the fetcher passed over each failure, so 17 runs to 2026-12-26 stored no item and snapshotted a live read of nothing. Each feed's answer is now in the snapshot (`feeds`: the HTTP status, fda.gov's words, the items taken and, where it stood in, the Mac's copy's time; `fetch_kind` is `copy` where no feed answered), a refused feed is named in the run's notes, and a run that reads no feed with nothing to stand in records an error naming each (`FeedsUnread`) rather than going quiet. A page sent with a 200 that is not a feed counts as a refusal. The Mac keeps what it reads from each feed beside the watch's log (`fda_feeds.json`, `news_fda.keep`), rewritten only where the feed's items changed, since two reads eight minutes apart on 2026-12-26 gave the press and drugs feeds byte for byte under new ETags and MedWatch's items in another order; `one_writer.carry_fda_feeds` puts it in the travelling folder; where fda.gov refuses the run a feed, the fetcher reads the Mac's copy of it and says so with the copy's read time. Do not vary headers here either.

### Medicare negotiated prices are in the base case

- A drug CMS has selected for Medicare price negotiation takes a cut on its US line from
  1 January of the year its price applies (`ira.price_step`, which `assumptions.load` puts
  on every scenario as the engine's `price_step`; roadmap R8 of the 2026-12-18 audit,
  2026-12-24). Until then the price was a bear case beside the value (`ira_bear.py`, now
  the product page's view of what the base takes off).
- The cut is the cycle's net cut times the drug's Medicare share. The net cut is CMS's
  own aggregate figure from its fact sheets (`data/ira_cohorts.csv`): 22% for 2026, 36%
  for 2027 and 33% for 2028, the last two with the manufacturer's discount programme
  counted (44% and 45% without it), because a company's net revenue is net of that
  discount and a selected drug stops paying it. The discount on list CMS prints for each
  drug is not used. The Medicare share is Medicare's gross spending on the drug
  (`drug_demand`, Part B as well from the 2028 cycle) at the cycle's own ratio of net to
  gross spending, against the product's US revenue that year. Where that comes to more
  than the whole line (a drug rebated more deeply than its cycle, or a partner's share of
  an alliance), the whole line is taken and `share_default` says so. A brand on two
  companies' books is measured against the larger US line: Eliquis against Bristol
  Myers', Enbrel against Amgen's.
- The cut runs until the line's loss of exclusivity and not after it
  (`forecast.negotiated_keep`): a marketed generic or biosimilar ends the selection and
  the erosion curve, measured on net revenue, carries the line from there. A line with a
  copy on the US market takes none, nor does a line with no US share on file. Past the
  horizon the terminal value lifts the cut at the cliff (`lift`). A base that runs past
  the day the price started already carries it for those months, and the forecast is
  charged the rest.
- The book's copy of the CMS file is CMS's file of 2026-09-21: the fetcher's address
  still serves it, while CMS put newer files (2026-11-25, 2026-12-21) at other addresses.
  `data/ira_no_price.csv` carries what the 2028 fact sheet says that file does not: Botox
  is not treated as selected (a court order), and Xeljanz and Xolair take no price.
- Not modelled: a drug not yet selected that will become eligible (Neurocrine's Ingrezza,
  Praxis's relutrigine). Nothing in the book says which drugs CMS will choose.
- A price per patient is held flat in nominal terms against a nominal discount rate,
  which is a real fall of about the expected inflation a year (2.2% on 2026-12-23, FRED's
  ten-year breakeven); the forecast's notes say so wherever a price builds the revenue.

### Deals

- Filings name a counterparty only when the deal is material enough to require it, which
  catches acquisitions and misses licensing. Google News RSS
  (`https://news.google.com/rss/search`) is free and keyless and carries the rest.
  Extraction is rules-only: a deal is taken only when a headline states one plainly, and
  the headline is stored verbatim as the quote.
- A deal value is announced consideration, milestones included. It is never the cash in
  the cash flow statement, which is why the column is `announced_value`.
- An acquisition agreed and not completed is held in the acquirer's name by rows in
  `data/pending_acquisitions.csv`, one an asset, each citing the Item 1.01. A row does
  two things. It puts the sentence on the asset's and the company's forecast notes that
  the deal is pending and the price paid is not in the valuation. And it tells the trial
  and approval fetchers to read the target as the acquirer's
  (`acquired_sponsors.for_company`), because the deals table cannot always vouch for a
  deal: for Sanofi and Insmed it held a rumour and a headline whose counterparty parsed
  as "Is Just What". Name the target as it registers its studies. Each approved product
  also needs its application in `data/loe_link.csv`, since the Orange Book attaches
  patents by applicant, and a seed file under `data/assumptions/` to be valued. The rows
  come out when the target files its Item 2.01, or when the deal breaks.
- A pending deal counts in the headline (`forecast_view._pending_deals`, decided by the
  analyst on 2026-12-04): its assets are valued as the acquirer's and drawn in the
  bridge's acquired bar, and the ledger's price, in the reporting currency, comes off the
  equity as a step of its own after net cash (`pending_price_per_share`, "price agreed").
  Counting the assets without the price would value a free purchase, so a deal with no
  price on the ledger, or none that can be turned into the reporting currency, is left
  out altogether (`pending.left_out`). The value without the deal is stated beside it
  (`without_pending_per_share`): the whole sum run again with the assets out, because
  the assets also size the future pipeline and the growth charge. On 2026-12-04 Sanofi
  reads €55.72 with Insmed and €65.56 without; Insmed's assets are €5.21 a share at their
  rNPV and €6.97 of the sum, against a €16.81 price. The target's own net cash is not
  added. The deal page shows both.
- The price a pending deal deducts is its upfront. A contingent part (a CVR, a milestone)
  is listed with the deal as `contingent_musd` and not taken off, as a closed deal's
  tranche on an event the model does not place is listed in `deal_owed.py`: the ledger
  cannot say whether the book values the event it pays on. Decided 2026-12-22 for
  AstraZeneca's $1.1bn Rhythm CVR, which pays on an approval in Prader-Willi syndrome the
  book does not model (audit W6-10). A contingent the book can place belongs in
  `data/deal_payments.csv` as a tranche.
- A product bought in the last two years that is on sale and refused by the engine is
  named in the company's `missing` list and in `bought_not_valued`: its price is out of net
  cash and nothing it bought is in the value (Vertex's Palsonify, audit W6-08).
- `assumptions.reconcile_seeds` returns, as `withheld`, every row a seed file now states
  differently that the book keeps although nobody owns it: no ledger entry, or a seed
  entry the row no longer matches. Rows a named writer owns (an analyst's edit, the
  revenue re-base, a readout's correction) are that writer's and are not listed. Praxis's
  relutrigine price waited a month that way (audit W5-11); a row the file should have is
  handed back with a line in `data/seed_row_adoptions.csv`. On 2026-12-22 seven such rows
  remained, on two assets, for the analyst to settle.
- A company in the book that has agreed to be bought for cash is the other side, held in
  `data/pending_takeovers.csv` (`backend/pending_takeovers.py`), one row a target quoting
  the Item 1.01: the cash a share, a contingent value right at its most, and the expected
  closing. The verdict carries it as `takeover_bid`, the company note leads with it, and
  fair value shows it as a lens ("agreed cash bid"), the right at the high end only. The
  company's own value is still worked out: it is what a holder keeps if the deal breaks,
  and the price is the bid less that chance, not a read on the drugs. Added 2026-12-06 for
  Curium's bid for Lantheus. The row comes out on the target's Item 2.01 or a break.
- The closing watcher (`deal_closings.py`) reads each pending target's EDGAR filing list
  by `target_cik` in the register, once an hour from the watch and once from the full
  refresh before the snapshots, and records the first 8-K with Item 2.01 filed on or
  after the announcement in `deal_closings`. From then the register leaves the deal out
  (its price stops being a pending step) and the ledger reads it completed on that
  day (its upfront comes off net cash as paid since, until a later balance sheet).
  Nothing is written on a quiet pass. The suite sets `ER_TOOL_DEAL_CLOSINGS=0`, so only a test that passes a reader asks.
  `valuation_snapshots` keeps `acquired_per_share`, `paid_after_per_share`,
  `owed_on_deals_per_share`, `pending_price_per_share` and
  `without_pending_per_share` (migration 124).
- A bought product carries the acquirer's cost stack, like every product in that
  company's book, and the seed says what that costs. Decided on 2026-11-26 for Insmed:
  no filer publishes a margin for the combination, the target's own ratios describe a
  company spending ahead of a launch, and the acquirer's are re-struck from its filed
  lines each year. Since 2026-12-23 the stack carries no R&D: the acquirer's R&D is a
  company cost in dollars, and the bought asset's own remaining development is charged on
  its line (see the company's own costs, below).

### Orange Book patents

- Each listed patent is flagged drug substance, drug product, or neither, with a use code
  when it claims a method of use. The molecule patent gates a generic; a method-of-use
  patent covers one indication and can be carved out of a generic label. Store the flags
  and let the substance patent set the LOE.

### Daily pulse (sector news)

- A scheduled Claude run ("Daily biopharma pulse", weekdays 07:45 London) on the machine
  that holds the clone emails a ranked briefing and commits its items as
  `data/pulse/YYYY-MM-DD.json` to the `claude/pulse-feed` branch, never to main. It
  publishes to git itself; there is no file store in between.
- The pulse is read by a pass of its own, not by the daily refresh. The two want times
  that cannot be reconciled. The refresh is scheduled for 06:00 UTC, before any market
  the book quotes has opened, because from the opening bell Yahoo's daily chart carries
  a bar for today whose close is the last trade. The schedule does not hold: every
  refresh in the committed run log from 2026-10-10 to 2026-11-23 began between 10:26 and
  18:14 UTC. So the price and benchmark fetchers hold back a bar whose session has not
  closed (`backend/market_session.py`), whatever the hour, and the run snapshots the
  last finished close under its own date. The pulse wants the opposite of an early run, since
  its value is the European morning, so `refresh.yml` runs a second schedule at 10:00
  UTC on weekdays that restores, reads the branch into `ER_PULSE_DIR`, runs
  `backend/pulse_refresh.py` and publishes, fetching no source. The 06:00 run still
  reads the whole pulse folder, so a missed pass costs a day, not a file.
- GitHub creates scheduled runs late: over the two weeks to 2026-11-24 the 06:00 UTC
  refresh was created between 12:45 and 18:00 UTC and the 10:00 pulse pass between 17:35
  and 21:57, each starting the minute it was created. So the analyst's Mac starts both on
  time with `workflow_dispatch` (`deploy/trigger_refresh.py`, launchd at 06:00 and 10:00
  London time, token in the login keychain under `novatalis-lens-dispatch`), and the
  schedule (now `17 4 * * *` and `17 9 * * 1-5`) is the backup. The workflow's gate job
  skips a scheduled run whose kind has already run that day, and the trigger sends nothing
  where GitHub has.
- A clone of `main` has no `data/pulse` folder, so on the analyst's machine the fetcher
  copies the files from `origin/claude/pulse-feed` into `backend/cache/pulse` before
  reading (`news_pulse.from_branch`: one `git fetch`, soft; the copy last fetched is read
  when it fails). `make pulse` runs the pulse pass alone, at any hour, touching no price.
- That pass opens no `refresh_runs` row on purpose: `/runs/latest` is what the top bar
  reads for "last refresh", and a pulse pass that opened one would have the terminal
  date the universe to the morning's briefing.
- It is an AI-written summary of the trade press, not a registry. An item is kept only
  with the link it summarises, every view labels it "Daily pulse (AI summary)", and it
  reaches news, the change feed and the Sector news panel only: never a value, a deal
  term or a catalyst. Items outside the universe (private rounds, other biotechs) are
  kept, with no company attached.
- It is a tripwire for the watch (`pulse_tripwire.py`, 2026-12-09): a recent pulse item
  naming a covered company's readout, approval or rejection that none of its own sources
  carried (`results_check.unconfirmed`) starts a full look for that company at once, and
  the regulators' feeds for a decision. The look reads only primary documents; the pulse
  item is never read for a value.

### Catalysts

- No free PDUFA calendar API exists. Catalysts are a curated table edited in the UI. Supplement with extraction: when a new 8-K or 6-K reports FDA acceptance of a filing, call the model (through `backend/llm.py`) to pull the PDUFA date and write a catalyst row with `is_curated = 0` for review.

- A regulator's decision reaches the odds the same pass (roadmap R7, 2026-12-24;
  `asset_rules.crl_branch`, `approval_step`, `approval_tree.py`). Relutrigine's
  complete response letter closed its PDUFA gate within the hour on 2026-12-16 and its
  odds stayed at the filing's 0.867 for three days: the stepper looked only at pending
  rows, so it never stepped a catalyst another reader had closed (254 nils, no write);
  the legs written for the decision were tied to a readout dated "2026-12", which sorted
  before "2026-12-27" as text; no rule knew what a letter does; and the sizer's step to
  0.46 was held for being 0.007 past its cap. Now a letter on an unlaunched drug moves
  its odds to the chance of approval after one, p(1 - s)/(1 - ps) with s the first
  cycle's share of eventual approvals, 193 of 238 of CDER's novel approvals 2021-2025
  (`data/first_cycle_approvals.csv`, FDA's annual reports; chosen with the analyst over
  Sacks 2014's 0.68), and its launch a year later (a median 1.28 years, Dilek et al.
  2026), by rule on both books; the sizer then reads what the letter
  adds, from the rule's value. An approval closing the gate takes the odds to one: Novo's
  Glemway (CagriSema), approved 2026-12-17, had stayed at its derived 0.894. A nil
  failure leg on a decision gate is the old convention and is not applied: legs whose
  success leg is one price a decision and nothing else, and readout legs never price a
  decision. Nothing is stepped where a person or a seed restated the odds after the news,
  and no letter before 2026-12-24 (each was answered by hand). Any decision more than a
  day old that the odds have not caught up with is a tile on Book and data and makes the
  run abnormal (`stale_decisions`).
- A result is read the hour it is announced, not at the next refresh. The refresh runs once a day before any market opens and a company announces when it chooses, usually an hour later, so a readout sat unread for most of a day. `backend/watch.py` is the look in between: the API runs it on a timer (every 60 minutes, first look five minutes after start; `ER_TOOL_WATCH_MINUTES` sets the interval and 0 turns it off, which the test suite does). It asks each company's press feed and each SEC filer's filing list and nothing else, so it goes nowhere near a price and is safe during a session.
- **Nothing new, nothing written.** Each answer is compared with the book (a filing by accession, a release by url and then by the headline test `press_releases.record` applies), and only a company with something new is written to. A fetcher's `run` snapshots whether or not anything changed and `response_cache` stamps every valuation with the database's modification time, so the fetchers on a short timer would revalue every company every hour. Keep it that way: a pass that finds nothing must leave the database file and its log untouched, and `tests/test_watch.py` holds that. What the book holds includes what the Mac's watch read before the morning swap: the scheduled run's own read of FDA's feeds stored no item on any of its 17 runs from 2026-12-10, so each published book lacked the FDA items the watch had read, and the first pass after each of the nine swaps from 2026-12-21 to 2026-12-25 found 29 of them new and ran every reader (714 s and 686 s on 2026-12-25). The swap now carries the news rows of FDA's and EMA's feeds the new book lacks (`news_fda.carry_feeds`, called by `local_edits.carry`), and the sync's line in `trigger.log` counts them. A company's release is not carried that way: its write path also files the change and any dated catalyst, which only the watch's own write puts on the new book.
- Where something new arrived, the refresh's own readers run over it in the refresh's order (`trial_readouts`, `press_readouts`, `study_outcomes`, `landed_readouts`, `catalyst_outcomes`, `pdufa`, `applications`, the resolver again, `submissions`), each soft. The resolver runs twice because an acceptance closes a filing gate and is on file only after `pdufa` has read the filing. It opens no `refresh_runs` row, stands aside while a refresh is running, and leaves the registry, the change feed's row for a new filing and everything about prices to the refresh. `GET /watch` says what the last pass found and `POST /watch` runs one now; `backend/.venv/bin/python backend/watch.py` runs one with no server.
- The watch only runs while the API is up. A machine that is asleep or an API that is stopped looks at nothing, and the next refresh catches up.
- A result that names its study closes it whatever the registry's date (`catalyst_outcomes._named_results`, 2026-12-04). Registry dates are estimates: RECHARGE-2 read out six months before its date and EMPASSION two months after, and the window rule (120 days before to 45 after) never looked. Each result of the last 60 days is read from the other side: naming exactly one study of its own drug at its phase or above, by NCT number or acronym (in capitals or as registered), it closes that study. A release that names several studies of the drug, counting a numbered sibling the book does not register (RECHARGE-1), is read study by study (`study_outcomes.py`, migration 134, 2026-12-11; the reader records one outcome a release, and Biogen's carried a win and two misses): for each named study the reader model says positive, negative, mixed or not stated and quotes the sentence, and a different model (`llm.SIZER_CHECK_MODEL`) reads the release for that study alone. A study closes only where the sentence is in the release word for word, states a result, names the study (not by an acronym that spells the disease, as Summit's "NSCLC" does), is not a restatement, both reads agree on positive or negative, and the tie a single result passes holds nothing (`catalyst_outcomes._settle_several`, `study_tie`). Not stated or restated closes nothing and is held for no one; anything else is held for a person, study by study, with its reason. A release not yet read that way is held whole, as before. The reader runs after `press_readouts` in the refresh and the watch; `reader_eval.py` and `replay.py` read the same path. Held also where a Phase 2 result comes from a Phase 2/3 study, whose Phase 3 part goes on (ICONIC-CD). By name only: matching a release's words to a study outside the window closed four studies wrongly when tried (a kidney result closed a myasthenia gravis study). Never before the study started, never more than a year after its window.
- A readout carries the best date anyone has stated, and says whose (`readout_timing.py`, `readout_dates.py`, migration 132; phase 2 of `docs/plans/2026-12-09-nothing-unaccounted.md`). The registry's primary completion is when the last patient's primary measure is taken, not when the result is public, and runs a median 46 days ahead of it, so it is never shown as a day: it is a window from that date to 120 days after. A company's stated period ("topline in the second half of 2027") is read from its results releases, 10-Q MD&A, pipeline tables and trials appendices by the reader model, which only quotes; the date is made from the words by rule (`readout_dates.parse_period`: the period's last day and its width). A statement is written only where the sentence is in the document word for word, the period parses to one period that had not ended, the sentence (or the block heading or bullet above it) names the study, the event is the result (an interim is held, a congress counts only on a day inside `data/congress_dates.csv`), and a second read by a different model states the same period. Written rows are appended to `data/readout_timing.csv`, the register, which every book applies (`apply_register`, after the curated catalysts and again after the readouts are derived); a study `data/curated_catalysts.csv` guides keeps that date; the newest statement wins; a `none` row records documents read with no timing, and the gate reads "no timing given, checked on" that day. A study whose primary completion is actual carries `result_due_by` (120 days on) and the watch reads its company first. The Mac reads; the scheduled run only applies the register, and the Mac's rows travel with its other registers (`one_writer.py`). Each document is read once on the Mac, not once a book: the morning swap carries the documents read and the statements, and puts the Mac's register back on the new book (`readout_timing.carry`). Every gate's date carries its basis (`readout_dates.basis`: agency, company or registry). New rules pass `readout_timing_eval.py evaluate` and `replay` before they write; a batch goes through `tools/readout_timing_apply.py` (dry run on a copy with each company valued before and after, then the write, read back and valued again). Both reads' prompts are the same words for the same document and studies in every process (each study's drug names in one order, never a set's), because the model cache (`read_log`) answers only a prompt it has seen: two runs of the evaluation on one book then read the same replies.
- A wrong readout resolution is overturned from the repo in `data/readout_corrections.csv` (`backend/readout_corrections.py`, 2026-12-10), applied by every refresh after the hand-entered results. One row is one wrong resolution: the study by NCT number, the outcome the book holds, the outcome the source states (blank where the study has not read out), the day of the misread result, and the sentence and page that settle it. The ledger is appended, never edited: a `reopened` row, the odds step undone, then the stated outcome by hand. A row acts only on a resolution dated its day, so a later result of the same study stands. The first rows are Bristol's release of 2026-11-25. The reader quoted POETYK SLE-1's hit and the headline names SLE-2 too, so SLE-2 landed met. It missed. The window rule also closed POETYK SjS-1, the Sjögren's study, on the same release. The guards of 2026-12-08 and 2026-12-09 now hold such a release for a person. A resolution carried from the Mac (`local_resolutions.csv`) is matched by its registry number as well as title and date, because the two lupus studies share both.
- The readout timing reader holds two ties that both model reads once passed (`readout_timing.check`, 2026-12-26). A sentence that names only the drug of several pending studies, tied by the reader's choice, is held where it names another study of that drug or points back ("this study") to the one its paragraph last named, pending or read out (`company_studies`). AbbVie's release of 30 October 2026 gave INTREPID's top-line and then "Additional data from this study ... are expected next year"; INTREPID had read out, so the reader chose the HS Phase 2. A study named only in the sentences before is not enough: Incyte's bullet on its asthma study follows one on STOP-PN1 and STOP-PN2. A line tied by its study's block is held for a cohort, part or update as a named line is (PepGen's 12.5 mg/kg cohort of FREEDOM2, Allogene's ALPHA3 "Clinical Data Update"); only its clause need not name the study, as the heading does. A result named for one dose level is a cohort too ("1H 2027: FREEDOM2 12.5 mg/kg clinical results expected", Wave's "3-month 400 mg data"); a dose that only describes the study ("the RECLAIM Phase 2 trial evaluating the 2.4 mg dose") is not held.
- The results check (`results_check.py`, four tiles on Book and data) names every result that moved nothing, the day it happens: results of the last 30 days that no resolution cites, each with why (several studies named, a Phase 2 part, a drug no asset goes by, no study on the calendar); pulse readouts and decisions led by a covered company's name that none of its own sources carried within three days (the pulse is a lead here, never evidence); and companies whose own press feed has said nothing in 45 days or has none. On 2026-12-04 the last held 22 of 75, Novartis's feed last delivered in 2021, and the pulse leads held Leqvio's ORION-4 and three FDA approvals the book had not seen. Repaired 2026-12-05: four Equisolve feeds (Abeona, Atara, Cabaletta, Capricor) dated every item with a two-digit year that `press_releases._as_date` did not read; ten companies with no feed had one on their own investor host (`/rss/news-releases.xml` on the Q4 and gcs-web sites); Johnson & Johnson's page links its own `press-releases.rss`; Novartis's feed host stopped in 2021 and its own news page (`novartis.com/news`) is read by `press_page`, daily rather than hourly; Moderna, Alnylam, Summit, Novo Nordisk, Sanofi and Bayer (as BAYRY) read StockTitan, their own feeds being stale or absent. Adaptimmune and Sangamo are quiet in fact, and say so in `data/quiet_feeds.csv` (why, the filing, a day to look again). Since 2026-12-11 a result is accounted for where every study its release names is on the record by its day: a standing met or missed resolution of the study's readout, a result entered by hand in `data/announced_readouts.csv` (which holds a study the calendar does not gate too, dated by its first announcement), or a person's reading in `data/settled_results.csv` (named without a result, told before, or a study the calendar's rules do not gate). An approval or congress release restating an old topline is then cited by the topline's own resolution, not closed twice. A lead is answered by the company's own release or filing within three days whose headline names a drug the lead names, or by a study the headline names whose result was on the record already; a pulse item that is not a result is dismissed in `data/pulse_leads_settled.csv`.
- A result the company's own filing states is a lead too (`filed_results.py`, the fourth tile, 2026-12-26). AbbVie's AFFIRM (met 2026-03-02) and CERVINO (met 2026-09-03) sat pending for months: both results were on AbbVie's newsroom only, with no 8-K, while its 10-Qs said each plainly ("In September 2026, AbbVie announced positive topline results from the Phase 3 CERVINO trial"), and nothing read a 10-Q for results. The check reads the MD&A on file of each filer's newest 10-K and every 10-Q filed after it (Bristol's first-quarter 10-Q alone carried its alpha-thalassemia result of February), keeps the sentences that say in the past tense that a result was announced, reported or presented, or that a study met or did not meet its primary endpoint, and names the studies they name the way the resolver does (`catalyst_outcomes.studies_named`; in the sentence before, where the sentence points back). It lists each pending readout of such a study with no standing met or missed resolution, no row in `data/announced_readouts.csv` and no reading on `data/settled_results.csv` that answers the filing (the filing as the release, or the sentence as the quote, so the next 10-Q repeating it stays answered; a row about another release answers nothing here, since the study may have read out since it was read). It closes nothing: it points to the filing's sentence and the month of the company's own release, which is what a result is entered from. A sentence about part of a study (an interim look, a cohort, a dose-escalation portion) is named and says so, and a readout entered by hand shows its own title. On the book of 2026-12-26, with the registers as they stood before PR #76 entered AFFIRM and CERVINO, it named ten readouts: those two, AbbVie's VERONA (missed 2025-06-16), Bristol's Reblozyl alpha-thalassemia study (met 2026-02-23) and Gilead's ASCENT-07 (missed 2025-11-07), ASCENT-03 (met 2025-05-23) and ASCENT-04 (met 2025-04-21), all true, and three that were not results of the readout (Allogene's ALPHA3 futility look, Caribou's dose escalation, Dyne's MAD data against its expansion-cohort readout), answered on the settled register. Foreign filers' 20-F and 6-K are not read. `backend/.venv/bin/python backend/filed_results.py [--all] [TICKER ...]` prints the leads, or every result the filings state with what the book holds.

### Pharmacology (ChEMBL), and where a refresh is

- **The pharmacology fetch has a time budget** (`backend/fetchers/pharmacology.py`,
  `SLOW_CALL_S` 10 s, `SLOW_BUDGET_S` 300 s).
  - Three rules, each on what one run has spent asking the source, summed over its companies:
    300 seconds in lookups of 10 seconds or more (`SLOW_BUDGET_S`); a mean of 3 seconds or
    more once 40 lookups are in (`SLOW_MEAN_S`, `MEAN_AFTER`); 9,000 seconds in all
    (`RUN_BUDGET_S`, about 37 minutes on four workers against 26 on an ordinary Sunday).
  - Once any rule is met the source is not asked again on that run. Each later company's fetch is recorded as a failed fetch
    (`SourceTooSlow`), with the reason in the run's source errors and on the company's snapshot
    (`fetch_kind: error`).
  - Nothing of a company cut short is replaced, so its drugs keep the rows of their last fetch.
    A failed fetch is not a live one, so the 7-day TTL has still lapsed and the next run asks
    again.
  - Why: on Sunday 2026-12-27 ChEMBL took 18 to 48 seconds a request and answered 504 to
    others. The fetch carries on drug by drug, and the weekly every-source run (#280) was still
    in its fetch stage three and a half hours in, heading for GitHub's six-hour kill with
    nothing published. Sunday is the only day this source runs
    (`scheduled_refresh.force_mode`), so a weekday never shows it.
  - Measured that day against the real ChEMBL, on a clone: Regeneron's fetch (28 drugs) stopped
    after 5 lookups and 312 seconds, its 85 rows untouched. On a run's four workers that is
    about three minutes of wall time.
  - Not covered: the two Nasdaq sources still time out for all 76 companies on every run (about
    59 minutes). They fail fast enough per call to need a different rule, which is S6's next
    piece.
- **A universe refresh says where it is every five minutes** (`refresh._Progress`,
  `HEARTBEAT_S`, env `ER_TOOL_REFRESH_HEARTBEAT_S`, 0 turns it off).
  - While fetching: how many companies are done, and what each worker is on and for how long,
    longest first. Example: `refresh: 62 min in; 41 of 76 companies fetched; in flight: AZN
    pharmacology 512 s, BMY consensus_nasdaq 88 s`.
  - After the fetch: which reader is running and for how long, or "between readers".
  - Each line carries a UTC time in the shape `scheduled_refresh._log` uses, so the job's page
    reads as one log. A run under five minutes prints nothing new.
  - Why: the scheduled run printed "fetch mode" when it began and nothing more until it ended,
    so a stuck source had to be found from outside.

### What to watch (the dated events on three pages)

- One list (`backend/event_calendar.py`, `/companies/{ticker}/calendar`,
  `/calendar?days=`), turned into rows by `frontend/watch_view.py` and drawn by three
  frames: "What to watch" on the Universe board, "What else to watch" on Key insights and
  Catalysts, which leave out what those pages list already. The contract is
  `docs/design/what-to-watch.md`. A row has a
  date, how firm the date is, a signal (Data, Management, Ownership, Deals and policy), a
  status (ahead, due, reported, landed) and its source. Display only: nothing on it
  writes a value, an outcome or a catalyst. A new kind of date is a reader in
  `watch_dates.py`, never a second calendar.
- A date says no more than its source: a firm day, a company period, a registry estimate, a
  rule (a filing deadline or a statute), projected, a patent or exclusivity, or stated. The
  pulse marks a row "reported" and never "landed".
- `pdufa.py` reads a company's own releases as well as its 8-Ks and 6-Ks
  (`press_candidates`, 2026-12-23), where the headline names an acceptance, a priority
  review or a goal date. Large filers announce it that way and file nothing: the book held no
  date for Gilead's weekly Yeztugo or Merck's intismeran. A release that gives a quarter and
  no day (AstraZeneca's all do) writes nothing. Valued on a copy of 2026-12-22 with nine such
  dates in, none of the 76 companies moved. Those dates have since been entered by hand, and
  a date already on file is not written again.
- A results day is the one the company's headline gives (`watch_dates.results_days`), else
  Nasdaq's, read daily into `results_dates` (migration 202612311200) and marked projected where
  Nasdaq's asterisk says so. Nasdaq times out on the
  scheduled run, so the source is muted to 2027-01-31 with the other two of that host and
  the fetcher has been tested on a saved payload only.
- `data/event_partners.csv` names a covered company that watches another's study (Bristol
  Myers Squibb and J&J's milvexian). It moves no share, odds or economics.
- `data/watch_events.csv` holds events no feed carries, each with its source, the day it was
  checked and the day to check it again by. It is only added to: the last row written for a
  company and its words is the one that stands. A weekly task on the Mac drafts rows with a
  second, independent read (`deploy/watch_events_task.md`) and `watch_events.py add` writes
  one only where its quoted sentence is on the page; it shows at once, marked unreviewed, and
  Reverse on News to value takes it out.

- The Universe tab's day strip reads `/news/recent` (`backend/recent_news.py`), and
  `universe_board_view.news_days` tells each story once with Key insights' own rules. FDA's
  drug news feed (`fda_drugs`) dates a page by its last edit, so it is left out there.

### RxNav (drug codes for the payer files)

- `https://rxnav.nlm.nih.gov/REST/`: keyless. `rxcui.json?idtype=NDA|BLA|ANDA&id=` by
  the prefixed application number, plus the brand concept (`rxcui.json?name=&search=2`,
  kept only when `tty` is BN and the name is the brand, then `related.json?tty=SBD+BPCK`).
  NDC history from `allhistoricalndcs`. Only SBD and BPCK codes are brand-specific;
  an unbranded concept keeps only the active NDCs filed under the asset's own application.
- Terms: at most 20 requests per second per IP (the fetcher paces 10), results cached
  12 to 24 hours (the guard re-looks an asset after 30 days or when its application
  numbers change), and NLM's attribution statement on every view built on it. The
  statement is `fetchers.codes_rxnav.ATTRIBUTION`; the fact profile's byline carries it.

### CMS Part D Prescribers and the Part D formulary (data.cms.gov)

- Keyless, US government works. Resolve each dataset's id from
  `https://data.cms.gov/data.json` by title, never hand-keyed; the catalogue is 17.7 MB,
  so it is cached on disk for 7 days (`backend/cms_catalogue.py`).
- Prescribers: `https://data.cms.gov/data-api/v1/dataset/{uuid}/data`, `size` at most
  5000, `column=` to select, `filter[col]=` exact and case-insensitive, `/data/stats` for
  `found_rows` and `total_rows`. Read the Geography and Drug national rows for every year
  from 2020 and the Provider and Drug file for the newest year only, reduced in memory: no
  NPI or prescriber name is stored. A new year is noticed by a change in the series'
  `total_rows`, one stats call a run. The provider file leaves out any NPI and drug with
  fewer than 11 claims, so its figures describe that file population and say so;
  `Tot_Benes` is blank under 11. Volume deciles stay null until CMS says whether its
  national prescriber count includes prescribers under 11 claims.
- Formulary: the monthly "Prescription Drug Plan Formulary and Pharmacy Network
  Information" ZIP (2.3 GB). Read only five small members by HTTP Range requests (about
  9 MB): the basic formulary, plan information and beneficiary cost files are parsed, the
  excluded drugs and indication based coverage files only counted. A server that answers
  a range with the whole file is refused before its body is read. A release already in
  `partd_formulary_releases` is never read again. From October the file describes the
  next contract year, so label by `CONTRACT_YEAR`, never by the release month. The
  Agreement for Use is a disclaimer, not a login: present the data accurately.
- Labelling: every view says "Medicare Part D only" with its year or release. The
  formulary excludes employer, PACE and demonstration plans, counts formularies and plans
  rather than people, and a plan's tiers are its own. Part D cost is gross of rebates and
  is never revenue. The Prescribers patient count and the Spending by Drug one differ
  (Eliquis 2024: 4,423,497 and 4,424,796) and are never put in one figure.

### Medicaid State Drug Utilization Data (data.medicaid.gov)

- Keyless, US public domain. Each year is its own dataset: find the ids by title
  (`State Drug Utilization Data YYYY`) in
  `https://data.medicaid.gov/api/1/metastore/schemas/dataset/items`, then query
  `https://data.medicaid.gov/api/1/datastore/query/{id}/0` with `state = 'XX'` (the
  national rows), at most 8000 rows a page, sorted on ndc, quarter and utilization type.
  `properties[]` column selection is ignored.
- Hold the two newest full years (a year is full when national fourth-quarter rows
  exist). A year is read again only when its dataset id or modified date moves.
- Amounts are before Medicaid rebates, so the figures are volume, never revenue, and every
  view says "Medicaid only, before rebates". CMS suppresses small package rows and the
  dictionary gives no threshold: never write one. A product code is matched through
  `drug_codes` at read time, and a code CMS lists under another drug's name in months
  RxNorm does not list it for the brand is left out.

## Desk tools (MCP)

The book's reads are exposed to a language model as tools, so a model can connect things
no single page connects and every figure it uses is one the book computed.

- `backend/mcp_tools.py` is the catalogue: what each tool asks the API and how the answer
  is cut to size. It is plain standard library and imports nothing from the backend,
  because it also runs inside the server process on a different interpreter.
- `mcp_server/lens_mcp.py` is the protocol and nothing else. The SDK needs Python 3.10 or
  later and the backend runs on 3.9, so it is a separate process that reaches the API
  over HTTP. Run it with `uv run mcp_server/lens_mcp.py` (stdio) or `--http PORT`. The API
  must be up. It binds to 127.0.0.1 and has no authentication: one analyst's own machine.
- The tools read. One writes: `lens_log_thesis` appends to `ledger/theses.ndjson`
  (`thesis_log.py`), append-only, marked against XBI on its due date. No tool changes a
  value, an assumption or a catalyst, and the what-if tool saves nothing.
- The model is still confined as the LLM rule above says: never a value, a forecast or a
  rule. A read made through the tools is commentary until it is logged as a thesis and
  marked.
- A new tool is a new entry in `mcp_tools.TOOLS` over an API route. Give it a route first
  if the read does not exist; do not compute in the tool.
- The Ask tab is the same tools inside the app (`desk_chat.py`, `POST /ask`). The model is
  pinned with `CHAT_LLM_PROVIDER` (Gemini by default, like the notes) and reached through
  `llm.conversation`, the tool-using side of the one seam. An answer comes back with every
  read it was made from. The reader's own holdings are not offered to it unless
  `CHAT_ALLOW_PORTFOLIO=1`, because what a tool returns is sent to the model's provider.
  With no key the tab says so and the rest of the app is unaffected.
- The Trading tab is a board of panels beside the same Ask box (`frontend/trading_view.py`
  the pure half, `frontend/trading_page.py` the Streamlit half,
  `docs/design/trading-tab.md` the contract). A panel is a registry entry over a read the
  API already has. Asked from beside the board, a question goes with the kind and company
  of each open panel and never with what a panel shows; `desk_chat.ON_SCREEN` is the list
  the model is named them from, and a panel built on the reader's holdings is not in it.
  The board reads only: no order, no broker action, no write to the book. Its one
  write is its own arrangement, saved by name through `/desk/layouts` to
  `backend/cache/trading_layouts.json` (`desk_layout.py`), outside `data/` and the
  database so that a save moves no stamp, and `/desk/` is in the cache's `QUIET_WRITES`.
  A panel leads with a figure and folds its list under it; `charts.unit_lanes` is the
  primitive for dated events on a time grid.
  The board is a twelve-column grid: a panel has a place and a size in cells, is moved by
  its heading and sized by its corners through `components/boardgrid`, a frame that
  draws its handles in a layer of its own and sends the drop to `trading_view.place`.
- The Strategy lab is the middle of the engine dial (`?engine=strategy`, the hub of
  `components/enginepick`, drawn blue; big pharma's wedge is green): a place to draft ideas
  and test them, with five tabs, Hunt, Draft, Gate cockpit, Record and M&A lab (`backend/lab.py`, `backend/lab_blocks.py`,
  `frontend/strategy_page.py`, `frontend/lab_view.py`, `docs/design/strategy.md`). A rule
  is one event block from `lab_blocks` (8-K items, trial results, approvals, deals, price
  moves, drawdowns, runway), dated filters, a side and a horizon, measured only through
  `signal_test`. Every test is appended to `ledger/lab_tries.ndjson`; a rule tested before
  it is written down enters the register as searched; nothing is ranked by its backtest.
  A registered rule is a row in `data/signals.csv` with its `spec` as JSON. A read on one
  company goes to the thesis log. The model writes no rule or claim: `desk_chat.lab_line`
  tells it the tab and the idea as words, and `lens_lab` reads the register without
  running a test. The leads (`backend/strategy.py`) and the procurement lab
  (`takeover_fit`, registered and not measured) stay, and the three themes are also
  panels on the Trading board.
  The Gate cockpit (`backend/gate_cockpit.py`, `/lab/gates`) opens one gate that carries a
  fifth of its company: the breakeven odds (the odds the price pays for, one number under
  both names), the book's, what the price needs where it sits outside the legs, and a
  tornado of which input moves the breakeven, each re-running the asset's forecast with
  the rest of the company and the odds at each leg held. It saves nothing.
  Above its own list the cockpit draws the events ahead by what the options market
  prices (`gate_calibration.market`, from `implied_moves`, which the scheduled run
  appends each day through `implied_record.py`), because a gate the book sizes under a
  fifth of its company never reaches that list and a company the book does not value has
  no gate at all. `/lab/gates/calibration` sets every signed readout beside the gate call
  recorded before it: the stake, the ceiling the odds could reach, and whether the share
  moved beyond it. Read on 2026-11-30: 39 signed readouts since the call log began, 8
  with a gate priced on the drug, and 4 of the 6 measured moved further than any odds
  could carry the asset as the book sizes it. The cause that day was coverage before
  legs: 32 of 75 companies were refused a value because their row in
  `data/no_borrowings.csv` is dated to one balance sheet and expires when the next
  quarter is filed.
- Book and data is a view of the Universe tab (`backend/book_data.py`, `/book/data`,
  `frontend/book_data_view.py`): the last full refresh's sources in lineage order, then
  each check as a count over its whole (companies valued, asset models that build,
  catalysts priced, revenue carried at nothing, sources read cleanly, prices that were not
  closes, history tables in step, call tables current), the list behind each a click
  away. Company reads come from the response cache, so a tile says what it has not read.
  `/book/data` is never cached.

### The balance sheet registers are renewed each quarter

- `data/no_borrowings.csv` is dated to one balance sheet on purpose: a row answers only
  for the date it quotes, so when the next quarter's figures arrive the company is refused
  a value until someone reads the new filing. On 2026-11-30 that had left 32 of 75
  companies unvalued for weeks without a word. Now `backend/register_renewal.py` lists
  every company in that state with the report to read, `GET /book/registers` serves the
  list, and the daily run's health summary counts the lapsed rows and is abnormal on the
  day a row newly lapses.
- Renewing a row is reading the filing, never copying the last row forward: Viking and
  Autolus had borrowed by the third quarter of 2026. A liability that is not a loan but
  stands ahead of shareholders (warrants at fair value, sold royalties, a financing
  arrangement) is a claim in `data/other_claims.csv` at the filer's carrying amount, and
  the register row says so.
- An issue that closes after the newest balance sheet and share count is in neither.
  `data/issued_after_balance_sheet.csv` (`backend/issued_after.py`) carries it in one row,
  cash and shares together, quoted from the filing: the proceeds are added to net cash
  until a balance sheet dated on or after the closing arrives, and the shares to the
  divisor until the count in use ends on or after `in_count_from`. A security that is
  common stock in all but name and has not converted leaves that date blank, because a
  loss-making filer keeps it out of its diluted count for as long as it stands; enter the
  date when the filer reports the conversion. Summit's $2.0bn from AstraZeneca on
  2026-10-05 (108,955,369 shares as converted) is the first row. Only a security that
  shares with the common as if converted belongs there; one with a claim of its own ahead
  of the common is a row in `other_claims.csv`. Read the terms before choosing.
- The same gap runs the other way for a deal. A completed row in `data/acquisitions.csv`
  dated after the acquirer's balance sheet has its `upfront_musd` taken off net cash
  (`acquisitions.paid_after`, `forecast_view._paid_after`) until a balance sheet dated on
  or after the closing arrives; net cash only, since a deal paid with new borrowing
  leaves cash alone and adds debt the filing does not show yet. A euro or sterling
  filer's is turned into its own currency at the rate its per-share figure is read back
  at, so the dollar price comes off the dollar value exactly. No upfront on the ledger,
  nothing netted: the price is not guessed. The company sum carries
  `paid_after_balance_sheet` and `paid_after_rows`, and the deal page says which way
  each closed deal stands. Contingent payments are not netted here.
- A deal's contingent payments are broken into tranches in `data/deal_payments.csv`
  (`backend/deal_payments.py`), one row a tranche with the filing's words. Each row says
  what it waits on in a form a forecast can place: `asset_id` (the book's asset it rides
  on; empty for a programme the book does not hold, which is listed and never valued),
  `event` (`phase_start`, `approval`, `first_sale`, `sales`, or `unstated` where the
  filing gives the money and not the event), `phase`, `region`, `sales_musd` and
  `deadline` where the filing names them. A CVR stated by the share keeps
  `amount_musd` empty. As of 2026-12-03 the eight deals with a modelled asset and a
  contingent total ($5.26bn) are filled; Gracell, HI-Bio, Vega and TJ Bio's thresholds
  are not stated in any filing read. Since 2026-12-22 every completed deal since 2022
  whose ledger holds contingent money has its tranches (35 more, $22.2bn at face; audit
  W7-15, `tests/test_contingent_register.py`). Most filings state only a total with no
  event, and most of the programmes are not in the book, so all 48 of those tranches are
  listed and none is valued. `kind` `milestone` is a payment whose kind the filing does
  not state. A ceiling "inclusive of an upfront payment" (four Lilly deals) keeps its
  words and no amount: the ledger's contingent figure for those is the ceiling less the
  charge, a subtraction no filing states. Paid, lapsed and expired tranches stay, their
  notes leading with PAID, LAPSED or EXPIRED.
- A company's own costs are charged in dollars, not as ratios of its products' revenue
  (roadmap R2 to R4 of the 2026-12-18 audit, one change on 2026-12-23;
  `forecast_view.company_bridge`, `cost_structure.py`, `dev_costs.py`). A product carries
  its cost of goods, its selling cost (a variable share of revenue and a fixed amount held
  in real terms to its loss of exclusivity, halving each year after, so a launch year
  shows a loss), any royalty it pays (`royalty_pct`), its own plug and tax, and no R&D. A
  pipeline product carries its remaining development: the stages left, placed back from
  its own launch year at the area's published durations and costs (Sertkaya 2024 in 2018
  dollars, carried to 2025 by the CPI; DiMasi is the high lens), each year weighted by the
  chance the programme is still alive, and a year of its fixed selling cost before launch.
  rNPV is the odds times the NPV less that (`forecast.leg_value` keeps the gate legs
  exact). The company carries general and administrative cost (a share of its filed SG&A,
  `data/cost_structure.csv`) and an R&D envelope: the filed trailing twelve months of R&D
  less the acquired in-process R&D expensed inside them, built from the year-to-date spans
  the filer tags it for (`ResearchLessExpensedIprd`, since 2026-12-26: Merck's Cidara and
  Terns charges were in its run-rate), else as before the anchor year net of it where it
  carried any (`cost_structure.company`), held in real terms for five years, then over
  five to the company's own R&D share of
  revenue. What the named pipeline does not spend of the envelope is the research budget
  (below). A line that is not a medicine (Bayer's Crop Science, J&J's MedTech) keeps its
  own stack, so its SG&A and R&D come out of both first. Both are scaled by the share of
  revenue the book models (the larger of the tagged product rows' share and the book's own
  anchor-year revenue against the filed twelve months) and by the chance anything modelled
  is still alive or selling, so a clinical-stage company winds down with its pipeline. A
  comparator stack (`data/cost_stacks.csv`) never uses its donor's plug, tax or R&D: cost
  of goods by modality (`data/cogs_by_modality.csv`, measured on the book's specialty
  filers), statutory tax by domicile (`data/statutory_tax.csv`), and its own filed selling
  ratio only where its filings show a business at scale, else the launch analogue struck on
  each product's own peak.
- What the expected cash path runs short of is raised at `ISSUE_COST` (7.1% direct costs
  and a 3.2% offer discount, both published and old, so a floor), discounted at the cost
  of equity from the year it is raised (`forecast_view._financing`, `financing` on the
  company sum). The path starts from net cash and adds the company's whole free cash
  flow: the assets at their odds, development, G&A, research and its launches, growth
  capital and the tax on the whole profit. That tax is a line of its own: the company's
  rate on its whole operating result, losses carried forward at the 80% limit from the
  filed `OperatingLossCarryforwards` (nil until a refresh stores it), against the taxes
  the parts carry. Until 2026-12-23 a clinical-stage company's spend was one trailing burn
  to its first unrisked launch (`_burn_to_launch`): a part with no chance could set it, it
  vanished when nothing launched, and a what-if held it fixed. `breakpoints.Book` now
  calls the same `company_bridge`, so every trial recomputes the company's costs, its
  research and its financing.
- The first forecast year is set beside the filed trailing twelve months (`year_one` on
  the company sum): revenue, cost of goods, selling and G&A, R&D and the operating result,
  flagged beyond 5% on revenue and 25% on the result. It is shown, not charged.
- What a closed deal still owes is taken off equity as a claim of its own
  (`deal_owed.py`, `forecast_view._owed_on_deals`, `owed_on_deals` on the company sum).
  Each tranche is valued on the bought asset's line: an approval or first sale at the
  asset's probability in the first year the model has it selling, and nothing where the
  deadline falls first; a sales threshold in the first year the product's modelled
  revenue (the US part, for a US threshold) passes it; a deferred payment at face.
  Discounted at the asset's rate to the valuation anchor and carried to the price date
  with the enterprise value. Beside the engine, not in it: the asset's rNPV and gate do
  not move. Listed and not deducted: a phase start (approval odds are the wrong odds),
  an unstated event, a programme the book does not hold, a tranche stated by the share,
  another region's approval, an asset already selling. A pending deal owes nothing until
  it closes. On 2026-12-04 only Lilly's Centessa CVR is valued: $1,542mm at 17.6% in
  2029, $225mm at the price date, $0.25 a share.
- The value bridge shows the deals apart (`forecast_view._acquired`, `ACQUIRED_MONTHS`):
  an asset whose first closed deal is within 24 months of the price date leaves the
  marketed or pipeline bar for an "acquired" one (`acquired` on the company sum, a
  part of those two sums, never added to them); the upfront on a deal closed after
  the balance sheet is a "paid since" step after net cash as filed
  (`net_cash_filed_per_share` plus `paid_after_per_share` is `net_cash_per_share`);
  and what is owed on deals is its own step. Both bridges still end on the equity to
  the cent. On 2026-12-04: Novartis acquired $1.43 (Avidity) against $8.12 paid since,
  Lilly acquired $1.92 across six bought pipeline assets, GSK paid $5.33 since and
  shows no acquired bar because none of Nuvalent's assets is modelled.
- The sum of the parts is dated at the balance sheet (`forecast_view._redated`, R1 of
  the 2026-12-18 audit, 2026-12-22). Every rNPV stands at the valuation anchor and
  counts every year's cash flow after it, while net cash is the latest balance sheet's,
  usually a later one. So each part rolls to the close at its own rate, and the model's
  own risked cash flow between the anchor and that balance sheet, which its net cash
  already holds, comes off ("in the balance sheet", `realised_since_anchor`). The
  dividends paid between the balance sheet and the close come off the equity at the last
  full year's rate (`paid_out_since_balance_sheet`). A trailing four-quarter base is
  grown into the first forecast year only from where it stands
  (`forecast.first_growth_step`), a company line is discounted from the anchor like an
  asset, and a deferred deal payment from its year. On the 2026-12-18 book 59 of 76
  values moved, 27 by more than 2% (Bristol Myers -14.4%, Pfizer -11.1%, Merck -10.8%),
  and the cash counted twice matched the audit's own estimates (Neurocrine 3.47 a
  share, AbbVie 8.79, AstraZeneca's 2026 dividends 3.04). Asset pages and gate swings
  still stand at the anchor. `breakpoints.Book` scales the roll and takes the realised
  cash off as a fixed claim, so a what-if with nothing changed lands on the headline.
- Cash is discounted in the currency it is earned in, not the one it is reported in
  (roadmap R9 of the 2026-12-18 audit, 2026-12-24; `currency_rates.py`,
  `forecast.by_currency`). Every rate is a dollar CAPM. A product's share of revenue sold
  in Europe or Japan (its split in `asset_revenue_regions`, through
  `regional_loe.for_asset`) is discounted at that rate carried across by interest parity,
  (1 + r) x (1 + i_c) / (1 + i_USD) - 1, which is what turning its cash into dollars at
  forward rates and discounting at the dollar rate gives. The ten-years are the OECD's
  monthly averages on FRED (`rates_fred.TEN_YEAR`; Germany's for the euro), both sides read
  on one month. The US share stays at the dollar rate, and so does every region no one
  currency describes (INTL, ROW, EM, APAC, CN), every product with no split (every
  pipeline product among them) and every line. Of the 2025 revenue the book splits, Novo
  sold 56% in the United States, Roche 55%, GSK 59%, Sanofi 61%; discounting all of a
  filer's cash at its home ten-year read Roche at 2.5 times its value. The forecast's
  growth is in the currency of the sale and its inflation items run at the US breakeven,
  which the IMF's October 2026 projections put within 0.1 point of the euro's and the
  yen's, so no growth is moved. A product's rate is its currencies' rates weighted by
  revenue, a little below valuing each part apart (1.6% of GSK's equity a share at most);
  the company's cost of equity is read over its revenue mix
  (`forecast_view._currency_mix`). On the 2026-12-24 book: GSK +9.2%, Roche +6.5%, Novo
  +4.6%, Sanofi +3.5%, AstraZeneca +3.3%, Gilead +2.4%. Nothing moves until a refresh
  stores the six ten-year series.
- An issuer that pays more than single-A on its own debt carries that rate
  (`cost_of_debt.py`, R9, audit W1-09): interest paid over average debt in its newest
  full year, put in dollars at the gap between the two ten-years, never below the
  single-A yield (book rates carry old coupons: Pfizer paid 4.24% on its 2025 debt against
  5.80% single-A), never above the issuer's cost of equity, and only at a debt weight of
  5% or more. On the 2026-12-24 book only Bayer is raised: 4.33% in euros, 6.02% in
  dollars, its value -2.5%.
- The divisor is the newest weighted average diluted count filed, the quarter's or the
  year's, whichever period ended later (`forecast_view.share_count_pick`). Until
  2026-12-01 it was the last full year's, against the newest quarter's cash.
- A loss-maker's diluted count is its basic count: in a loss every option and unit is
  anti-dilutive and the filer leaves it out. So where the count's own period is a loss,
  the awards are counted from the filed options, their average strike and the unvested
  units (`forecast_view.award_overhang`, three memo lines in `statements.py`, read from
  XBRL since 2026-12-22): by the treasury method at the model's own value, in closed
  form (`value_per_share`), the divisor reported being the one that puts the headline
  there (`diluted_shares`, with `diluted_shares_filed` beside it). Dollar filers whose
  price is a share only, and awards dated within 400 days of the count. The company facts
  API carries no fact with a dimension, so a filer that tags its restricted and
  performance units by award type alone has its units uncounted (audit W1-15, W5-14).
- A claim does not lapse, so the same list names every curated claim dated before its
  company's balance sheet: read it again, because the newer sheet may have moved the
  amount or taken it in (cash from a sale that has since closed is counted twice).

### The Mac's book follows the published one, and its hand work goes up

- The scheduled run publishes its whole database as a release asset (`data-latest`,
  `er_tool.db.gz`). The Mac's launchd jobs (06:00 refresh, 10:00 pulse) wait for their run
  and swap that book in (`deploy/sync_book.py`). The book lives outside iCloud, in
  `~/Library/Application Support/NovatalisLens/book/`, as dated files with `current.db`
  pointing at one; `backend/er_tool.db` links to `current.db`.
- A swap is refused while the Mac holds a hand edit whose value the published book lacks.
  Hand edits (any assumption write but a seed load) and readout resolutions go up as
  `data/local_edits.csv` and `data/local_resolutions.csv` (`make export-edits`, then commit
  and push); the refresh applies them after the seeds load (`local_edits.apply`), only where
  the published value differs or the catalyst is still pending. A slip is not carried.
- The Mac's decisions also travel by the hour (`one_writer.py`, switched on with
  `bash deploy/install_app.sh travel on`). The watch pushes one folder to the `mac-edits`
  branch as `data/mac/`, a subfolder as a tree of its own: its edits, resolutions,
  sightings, decisions, register rows and reviews, the press it read, the Orange Book file,
  FDA's press feeds as it last read them (`fda_feeds.json`) and the acquired models' seeds
  (`assumptions/`). Every scheduled run applies it before it decides
  anything. A failed push writes git's own words to the app's log
  (`~/Library/Logs/NovatalisLens/app.log`, `travel: not pushed: git push exited 1: ...`).
  53 pushes failed from 2026-12-21 to 2026-12-24 on `assumptions/`, hashed as a file, and
  the branch stood at 2026-12-18 13:13 UTC. A swap carries hand edits, resolutions,
  sightings, reviews and models, not the book's `input_changes` or `company_events` rows,
  so while travel is down each swap drops the Mac's records of what it decided; the values
  it stepped still go up as hand edits. Look at `git log -1 origin/mac-edits` before
  trusting that the two books agree.
- The travel push builds on the branch the remote holds (2026-12-27). It asks the remote
  first whether `mac-edits` exists (`git ls-remote`): no answer is no push, the hour is
  skipped and the watch's line says why. It fetches the branch into its own tracking ref
  with `--no-write-fetch-head`, reads the parent from that ref and pushes with
  `--force-with-lease` naming it, so a branch that moved in between is refused by the
  remote and never overwritten. Until then it read its parent from `FETCH_HEAD`, which
  every fetch in the checkout rewrites: on 2026-12-26 at 20:33 UTC another fetch landed in
  between, the commit was built on main, git refused it before the hook ran, and the hook,
  handed no ref, ran the whole suite inside the watch for 27 minutes. Nothing the app runs
  reads `FETCH_HEAD` in the live checkout now (the pulse fetch at each start writes none
  either), and the hook runs nothing for a push with no ref to send. git 2.54 has no
  setting that stops a fetch writing it, so the rule stands: never fetch in the live
  checkout.
- A swap also carries what the Mac read, which the published book never holds: the
  scheduled run reads no timing and logs only its own model calls (`local_edits.carry`
  calls `readout_timing.carry` and `read_log.carry`, 2026-12-26). Readout timing's
  documents read and the statements read from them go across by key, so the first reading
  pass after a swap reads only what is new. Until then it read again what the Mac had
  read the day before: on 2026-12-25, ABBV's 27 documents and ALLO's 13, about 20 model
  calls, while every company after them waited for later passes. The statements are what
  travel sends up (`one_writer.registers`), and the push after the swap of 2026-12-26
  carried none. The Mac's timing register is then put back on the new book, as a reading
  pass ends, so its stated dates do not wait for a pass, which runs only when something
  new arrives (four were off the book on 2026-12-26). The Mac's own model reads go across
  matched by the call, never by id: both books number theirs from the same published
  book. The sync's line in `trigger.log` says how many of each were kept.

### A probability is shown with its precision, and a stake is not an edge

- Every probability a page or a desk tool prints is two significant figures with the
  sampling interval its published table makes (`odds_display.py`, `frontend/odds_text.py`;
  roadmap R7, audit W2-10): each transition of `data/pos_transitions.csv` a Jeffreys Beta on
  its n, a likelihood from a phase their product, its 95% interval by seeded draws.
  Neurology from Phase 3 prints "46% (40-52%)". An interpolated row and a figure an
  analyst stated or judged carry no interval and say so. The floats in the payloads keep
  their full precision; only the printing rounds.
- The gate odds have not beaten a constant on the book's own readouts (audit W2-09), so a
  stake is the model's arithmetic and never an edge (`odds_calibration.py`, served with
  `/calls/scores` and `lens_track_record`). Each resolved gate is scored on its own study,
  by catalyst id or the gate's own registry number, dated by the event (audit W7-04:
  `call_log` had credited gates with another study's readout of the same drug). On the
  2026-12-24 book: 13 gates, Brier 0.203 for the book against 0.178 for a constant and
  0.279 for the published table, AUC 0.58. `edge_shown` turns true only where the book
  beats the constant with the 95% interval of the difference below nought and at least 20
  gates behind it. Until then no list is ordered by the gap between the book's odds and the
  price's (`gate_odds`, `lens_gates`), "price against the book" is shown as sizes, and every
  page that shows a stake carries the record's own line. The headline odds are not
  recalibrated: announced readouts are positively selected (audit W7-21).
- The fair value range's recalibration lens recalibrates a Phase 3 line's readout odds
  and chains the rest (audit W2-11): rnpv_failure + recal(p_gate) x swing. A line past its
  readout (at the FDA step) or with no gate is left as it stands. Outside the headline and
  the rating, as before.

### The call log follows the committed record

- Only the scheduled run records calls (`model_calls`, `gate_calls`), so the dated record
  has one writer. A book refreshed from the terminal gets them from `data/history`:
  `call_sync.py` appends the days the history files hold beyond the book at API start,
  changes nothing already there, and refuses where the book and the file disagree. Pull
  `main`, restart the API, and the gate odds are current.
- A number is not a row. The scheduled book and a book refreshed on a machine both take
  the next number in every history table, so after one refresh each the same number is
  two rows. `history.py` says what makes a row the same row (`history.SAME_ROW`) and
  merges nothing with another book: `rebuild` loads nothing, `export` writes nothing and
  `restore-check` turns the database away. A table added to `HISTORY_TABLES` needs its
  entry there. `python backend/history.py parted` says where a book and the record differ.
- Each recorded value says what made it (`fingerprint.py`, migration 136, audit R12):
  `code_fingerprint` is the commit, then `+` and a hash of the uncommitted changes under
  `backend/` and `data/` where there are any, as the checkout stood when the run began
  (`refresh.run_refresh_all` reads it before it writes anything), and
  `inputs_fingerprint` is `own.book`, a hash of the company's own rows the sum of the
  parts reads and one of every table the call reads, whole, with the files under
  `data/`. A row a reader appends to a register during the run is an input, not code:
  read at the recording instead, the two readout timing rows `one_writer.apply` carries
  from the Mac into `data/readout_timing.csv` stamped all 76 values of 2026-12-24 as an
  edited checkout. The run's health holds the stamp, the paths that made it dirty and
  the paths the checkout changed since, names only (`health.code`, printed on a line of
  its own in the job log). Both sit on `model_calls` and
  `valuation_snapshots`, null on rows written before them and never backfilled, and
  neither is in `SAME_ROW`, so a book and the record that differ only there are one
  record. The tables are listed (`fingerprint.BOOK_TABLES`): a read of another fails
  `tests/test_fingerprint.py` where its book reaches it, and
  `python backend/fingerprint.py check` looks on a real book.

### A rating is the one the audit's tier allows

- The model audit of 2026-12-18 graded each company's value (`data/company_reliability.csv`,
  read by `backend/reliability.py`; roadmap R11a): Tier 1 (4 companies), Tier 2 (25) and
  Tier 3 (47, every clinical-stage name and 11 commercial ones). A Tier 3 company, and one
  the register does not carry, is not rated: its value and range are shown with the tier
  and the audit's reasons, and no Strong buy, Buy, Hold or Sell. On Tier 1 and Tier 2 a call
  other than Hold needs the close at least 15% from the value either way (`TIERS`). No
  value moves: on the 2026-12-23 book 40 shown calls changed and every value was identical.
- `fair_value.rating` is still the model's own call, read off its lenses, and
  `reliability.shown` makes it the shown one: `rating` is the shown call and `model_rating`
  the model's. `call_log` records `model_rating`, so `model_calls.rating` means what it meant
  before. A page reading the record shows `reliability.shown_call` of a row's value and price.
- Every page that shows a value labels it with its tier, from the payload's `tier`. Revisit
  the register as remediation lands; change a tier only on a measurement.

### A value resting on the street's figures is not a view

- Every part of every line's revenue carries what sets its level (`backend/provenance.py`,
  roadmap R5, audit W3-01, W3-02, W5-02): A built bottom-up from patients and price, B the
  company's own guidance, C a broker's, an aggregator's or the consensus's figure (taken,
  or solved to, directly or through an analogue so solved), D reported revenue grown at a
  reported or conventional rate, E a proxy (a placeholder, a judgement peak, a line the
  ceiling rule holds, the research programme). The rules read each driver row's source
  and note; `data/revenue_provenance.csv` holds the readings that override them, each with
  its reason and date, and a reading for an asset or part the book does not carry fails
  `tests/test_provenance.py`. When a seed's wording changes, read the B and C parts again.
- `forecast.build` returns `components`, each part's revenue before erosion, summing to
  `revenue` exactly (a stated price decline frozen at the cliff is frozen on every part).
  `forecast_view._sotp` divides each counted line's risked contribution (its rNPV with its
  own development added back) among its parts by the present value of each part's revenue,
  carried to the price date at the line's own rate like the line itself; with development,
  the company lines (D), the research programme (E) and the company's own costs it adds up
  to the enterprise value at the price date (`sotp.provenance`, checked in the tests).
- Above `provenance.GATE`, a quarter of the size of equity in C value, the company is not
  rated whatever its tier (`reliability.shown`, `model_rating` kept and recorded), the
  analysts' targets lens is kept in the payload with `comparison: false`, the street table
  reads the row as resting on the street's figures and leaves it out of its counts
  (`street.build`), and the book's revenue is not set against the street's
  (`consensus.street_view`). Below it, the C value pushed 40% either way is a lens in the
  rating's band (`sotp_borrowed`). `model_calls.c_share` (migration 137) records the share
  with each call, so a page reading the record applies the same gate; rows before it carry
  none and show as they did.
- The ceiling rule (`forecast.ceiling_rule`, audit W6-06): a growing marketed line with no
  `revenue_ceiling_musd` whose growth, faded, would carry its approved business past 2.5
  times its latest annualised quarter is held there until a sourced ceiling or a
  population build is entered, tagged E, with the unheld peak on the line
  (`ceiling_rule.implied_peak`). A latest period under half the one before reads as
  partial or mis-tagged and the one before is read (Kesimpta's Q3 2026 at $1mm).
  `revenue_ceiling_waived` on a seed, with its reason, exempts a line. Measured on the
  2026-12-26 book: Kerendia, Nubeqa, Winrevair, Camzyos and Xenpozyme held.
- Research to replace C levels is ordered by the gate's own measure, never by the gap to
  the price (audit LEAD-02, W5-17).
- Three companies a month are audited whatever their gap (`random_audit.py`, decided by the
  owner on 2026-12-26). The month's seed is the first 16 hex digits of SHA-256 of `YYYY-MM`
  and the three tickers of `data/companies_seed.csv` with the smallest SHA-256 of
  `seed:TICKER` are drawn; the draw reads nothing else. `python backend/random_audit.py draw`
  writes the month into `data/random_audits.csv`, a tile on Book and data shows each audit's
  status and `check` draws every month again. An audit reads every input of the company
  against its source and records each defect with the way it moves the value; its row is
  marked done in the change that carries the findings. The register is a record, left out of
  the cache's stamp and both fingerprints. Every revisit of a company's inputs, the audits'
  among them, is opened before anything changes with the gap the book's newest recorded call
  shows, and closed with the value before and after (`revisits.py`, `ledger/revisits/`).
  `python backend/revisits.py check` measures whether revisits open where the book sits below
  the price and move it towards the price, the random audits being the control. No rule, list
  or page acts on the gap.

### The research programme is an estimate

- `future_pipeline.programme` values the launches the research budget buys. Each year's
  budget (the R&D envelope less what the named pipeline spends) buys launches eight years
  on at the company's own rate blended with a pool of large filers by credibility, each
  earning a contribution only: cost of goods, selling, royalty, plug and tax, never R&D.
  Only research spent from the first forecast year buys a launch, so the first unnamed
  launch is 2034, and a programme that fails is not refilled. The line is net, launches
  less the budget after tax, both shown, and may be negative. Decided with the analyst on
  2026-12-23: research already spent buys no unnamed launch; the envelope is the filed
  run-rate before it is the company's own intensity; a negative programme is reported as
  measured; the constant blend stays in the headline. Until then the line was the gross
  return on an R&D ratio charged inside every asset, credited launches from 2026 out of
  R&D already spent, and was the largest single line for several companies (Bristol
  Myers: $60 of a $102 value on 2026-12-10).
- The launches are held to the book's best year in real terms (`future_pipeline.room`)
  only where the company's filings show a business at scale (`cost_structure.company`'s
  `mature`, the test that also decides whether its own R&D share of revenue is read).
  The cap's evidence is large-cap franchises (docs/perpetuity.md). A company whose book is
  its risked pipeline has a small expected figure for a best year. The cap threw away 53%
  to 93% of the launches its research bought while charging the spend in full, and on the
  2026-12-26 book that alone put 11 of the 17 values below nil. Decided with the analyst
  that day (`AUDIT-2026-12-18/outputs/research_line_2026-12-26/`): 11 below nil after it,
  the clinical-stage median value to price 0.19 to 0.51, no company at scale moving. The
  research that remains negative is measured: at the pool's rate, research about breaks
  even near a 7% discount rate and costs more than it returns at the 10% to 14% that
  clinical-stage names carry.
- It was tested on 2026-12-10 against what came next
  (`docs/research/2026-12-10-launch-productivity-test.md`), with the rules registered
  first. Neither the own record, nor an out-of-sample weight, nor a financial factor
  predicted later launches better than the blend, and no decline across cohorts cleared
  the rule. So the method stands. The fair value range carries the sum at the company's
  own record and at the pool's (`sotp_launch_record`), and with a 3.7% decline a year
  across cohorts and at DiMasi's development costs (`sotp_research_variants`), all outside
  `MODEL_LENSES`. Whether cash covers the spend is no longer a remark: a shortfall is
  raised and its cost charged (`financing`).
- A filer is pooled only where its product lines cover half its reported revenue, and a
  subtotal row is not a product (`approval_dates.is_product_line`).
- Rerun `research/launch_productivity/study.py --db <copy>` when more years of product
  lines are on file. Only six filers had lines in 2019. Register any change of rule in a
  new note before running it.

### An unlaunched drug is valued over its approval timing

- The probability from a filing is the published NDA/BLA-to-approval rate, an eventual
  rate: it counts approvals after a complete response letter. Until R7 (2026-12-24, audit
  W2-06) the launch beside it was the first cycle's. `forecast.build` now prices the
  approval tree (`approval_tree.py`, `forecast.approval_tree_branches`): the eventual odds
  unchanged, the NPV the expectation over approval on the first cycle, at the seeded
  launch, and after a letter, 1.28 years later (Dilek et al. 2026), the first cycle's share
  being CDER's novel approvals 2021-2025, 193 of 238 (`data/first_cycle_approvals.csv`,
  chosen with the analyst over Sacks 2014's 0.68). A fractional delay is read between the
  builds one and two whole years on (`forecast._build_one` is one launch path). A letter
  costs the review stage again (dev_costs) and the launch's fixed selling carried over the
  delay, at the chance of one (`extra_cycle_cost`).
- Where the launch waits on a readout (Phase 2 or later, no decision pending), the
  readout slips a year with chance 1 - exp(-rate x years to it), the rate measured on the
  book's own registry record (`data/readout_slips.csv`: Phase 3 0.067 a trial-year,
  Phase 2 0.079, five months of snapshots; re-measure with `tools/readout_slips.py`), the
  years from the book's own date (the newest refresh), never the clock.
- A branch build moves the start year, a ramp midpoint written as a calendar year and a
  layer's own launch together, so no later path is worth more than the first cycle's
  (audit W7-11; a book test holds it). A stated loss of exclusivity is a patent date and
  stays; a default one is counted from launch, as regulatory exclusivity runs from
  approval.
- An approved drug (a met decision gate) carries no tree, and one whose letter has come
  carries the delay in its launch (the decision rules move it) and no second letter.
  `first_cycle_pct` on a seed overrides the book's share for one drug.
- The revenue shown is the seeded path (`revenue_expected` beside it); the value and the
  cash flows the company's bridge reads (`pnl`) are the expectation.
- A regulator's decision gate is priced as one: success is approval on the first cycle
  at odds one and the seeded launch; failure is a letter, at the chance of approval after
  one, the delayed launch and the extra cycle (`forecast.leg_value(..., decision=True)`).
  They average back to the rNPV at the gate's own odds, pos x s. A stated nil failure leg
  on a decision gate is the old convention and gives way.
- An unlaunched drug starts no earlier than the earliest approval its filings and the
  registry allow (`assumptions.launch_floor`, `launch_timing.for_asset`; audit W7-16,
  decided with the analyst on 2026-12-24). Only a seed the floor puts before it (red)
  moves; a seed whose source cites a filing or readout the book does not hold yet
  (amber) keeps its year, and so does one stating `launch_floor_waived` with its reason.
  The floor is read in the loader only, dated by the book's own day.
- A pipeline layer (an indication the research marked with an overlap and its odds) is
  carried at its odds given the lead (`forecast.layer_odds`; R7, audit W2-08 and W5-10,
  decided with the analyst on 2026-12-24). `pos_given_lead` states that conditional
  outright (relutrigine's 1.0: EMERALD carries both). `layer_pos` is the layer's own
  published probability instead, read with the area's FDA step counted once (until R7
  the published rate stood for the conditional, so the step was risked twice, 6 to 15%
  of layer value) and `shared_evidence` (0, its own pivotal study; 1, the lead's study is
  its own) for how the clinical evidence moves together. Where the lead can fail on its
  own evidence, the layer is also approved without it at that chance, valued alone at
  its whole pool beside the asset's odds (`alone_value`, on both legs of the lead's
  gate). The rollup gate names it at the company's share (`alone_rnpv`, beside
  `linked_rnpv`). The cost view's commercial leg leaves it out, as it leaves out the
  combinations built on the molecule, since the lead's gate does not put it at stake;
  its book test takes it off the rollup's leg (sac-TMT, since the 2026-12-26 refresh
  first loaded its layers as `layer_pos`). The six published rows that were written as
  `pos_given_lead` are `layer_pos` now (KYV-101, VDPHL01, sac-TMT). A plain `pos` on a
  pipeline indication is still read as nothing, as before.
- A pipeline layer launches on its own readout and review (`layer_launch.for_layer`,
  dated by the book's own day), never before its lead; a layer whose ramp the analyst
  dated as a calendar year keeps that ramp (KYV-101's myasthenia gravis).
- An indication in an earlier phase than its asset is a layer at its own phase's
  published rate (audit W2-12): povorcitinib's Phase 2 asthma was priced at Phase 3 odds.
- A component's failure takes the unapproved combinations built on its molecule
  (`data/molecule_links.csv`, `molecule_links.py`; audit W7-19): breakpoints' "if it
  fails" and both legs of its gate (`linked_value`, in proportion to the odds). A
  combination's failure leaves its component.

### A crowded class is bounded by its population, never by a forecast of the class

Roadmap R5's class constraint (audit W3-05), obesity and the incretins first, decided by
the owner on 2026-12-26. The modelled class reached $314bn unrisked in 2035 with nothing
checking the total. The bound comes from the population: `pool_crowding.py` counts every
drug, marketed or in development, against one pool of 107.6mm US adults with obesity.

- The marketed incumbents are claimants (`data/pool_incumbents.csv`): each holds a stock
  of patients a year, its US revenue as its own forecast carries it (layers out: a layer on
  its own population is a claimant already) over a net price a patient-year from the
  register. Prices are a labelled year of CMS Part D 2025 spending a claim, net of each
  maker's own filed US gross-to-net (Lilly 58.83%, its 10-K; Novo 69.50%, annual report note
  2.1); Foundayo, which Part D excludes, at Lilly's $299 a month self-pay price. Saxenda and
  Victoza have no usable price and stay out of the pool, said so; Xultophy, an insulin
  combination, is out of the class. A diabetes brand counts at the share of diagnosed
  diabetics with obesity, 58.13% (NCHS Data Briefs 516 and 508), the `pool_share` column. The
  owner chose this fuller basis on 2026-12-26 over the CMS spend a beneficiary halved, which
  put 16.5% of US adults with obesity on drug in 2026. On this basis 5.9% are at the end of
  2025, against Morgan Stanley's 6% of the obese or diabetic treated in 2025, and 7.9% in
  2026. An incumbent is cut only in a year the pool runs short, by the same
  factor as every claimant (`incumbent_kept`, `forecast.pool_kept`); no book has had one.
- The factor a pipeline claimant keeps is its crowded starts over its uncrowded, year by
  year, weighted by its own discount rate (`ratio`; the old crowded peak over uncrowded
  peak is `peak_ratio`). The obesity pipeline peaks after tirzepatide and semaglutide lose
  US exclusivity, so a peak ratio never saw the years they crowd.
- In a pool with an exit (a carryover between nought and one) the treated leave the
  population at its own exit rate, as the untreated do: the untreated pool is the
  population less everyone on drug. Lines of therapy and closed pools are unchanged.
- Zepbound's capture anchor is measured against the same pool (`capture_anchor`, default
  `pool="shared"`): 3.3944% where it read 3.2576% with the other incumbents' patients
  counted as untreated (3.5629% on the first basis). The 23 obesity penetrations written as
  multiples of it are rebased in their seeds, each from its value before R5 (the note's
  "was"); 19 had no ledger entry and are named in `data/seed_row_adoptions.csv`. A change
  to an incumbent's price or share moves the anchor: re-measure it and rebase the 23.
- The Comps tab's indication landscape draws the class as a Class view, offered where the
  population has one (obesity): the class by year and the share of the population on drug
  (`class_view.py`, `GET /indications/{id}/class`, `frontend/class_panel_view.py`). It sat
  under the Universe tab's front page until the owner moved it on 2026-12-26. Beside it, outside
  forecasts (`data/class_outside_forecasts.csv`: Morgan Stanley's and Goldman Sachs's
  public summaries). They are a cross-check and never bind: as the bound they would make
  every member's revenue provenance C.
- The rule changes reach every crowded group, so lung cancer, Lp(a), ATTR, Alzheimer's,
  the inflammatory pools and the rest move with obesity; measure all 76 for any change here.

### Form 4 (insider transactions)

- An issuer's `submissions` list on EDGAR carries its Form 4s beside the ones it filed as
  a shareholder of somebody else, and only the document's `issuerCik` separates them.
  The rendered path (`xslF345X06/...`) is the raw XML without its first directory; the
  number follows the schema version.
- Codes P and S are the decisions; everything else (awards, exercises, tax withholding,
  gifts) is counted apart and never netted in. The Rule 10b5-1 box is one for the whole
  form and dates from April 2023. A foreign private issuer may show no forms at all.

### Form 13F (institutional holders)

- The SEC's Form 13F data sets, one ZIP of tab-separated tables a quarter, about 100 MB
  each. A download address is read off the listing page and never built from a pattern:
  the newest file and the older ones sit under different paths. INFOTABLE is 3.8 million
  lines and is read row by row out of the ZIP, never unpacked.
- A release is cut by filing date, not by quarter, and holds late reports for many
  earlier periods. The quarter is taken from each filing, not from the file name.
- Filtered by the CUSIPs in `data/cusips.csv`, each confirmed against the SEC's Official
  List of Section 13(f) Securities and check-digit validated. A company whose US line
  trades over the counter (Roche, Bayer) is not a 13(f) security: it is left out with
  the reason in `data/cusips_left_out.csv`, and the reader answers with that reason.
- VALUE is in dollars from 2023 and some filers still report thousands; such a value is
  left null and never scaled. The readme says nothing on amendments: the cover page boxes
  decide, and a "new holdings" amendment at least half the size of the report it amends
  is read as a restatement, which is a judgement and is documented in the fetcher.
- Long positions of managers over the reporting threshold only, filed up to 45 days
  after the quarter end, options held apart. Lent shares are reported twice, so reported
  holdings can exceed the shares outstanding.

## Fetcher contract

Every source implements the same interface.

```python
from typing import Protocol

class RefreshResult:
    source: str
    rows_fetched: int
    errors: list[str]
    skipped_ttl: bool
    elapsed_ms: int

class Fetcher(Protocol):
    source: str
    ttl_seconds: int

    def fetch(self) -> list[dict]: ...          # raw payload from the source
    def normalise(self, raw: list[dict]) -> list[dict]: ...  # to table shape
    def snapshot(self, rows: list[dict]) -> None: ...        # write to snapshots
    def upsert(self, rows: list[dict]) -> RefreshResult: ... # update current-state tables
```

## Conventions

- One fetcher module per source under `backend/fetchers/`. No cross-imports between fetchers.
- Every parser has a unit test with a saved sample payload in `tests/fixtures/`. EDGAR and ClinicalTrials payloads are messy and change; tests catch drift.
- Never fabricate a value. If a source has no data for a field, store null and let the UI show "no free data" rather than an estimate. This rule is absolute.
- Secrets live in `.env` and are never committed. `SEC_USER_AGENT` is the one the core needs: EDGAR blocks requests without it and `seed.py` uses it to resolve CIKs. Optional: `GROQ_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `FMP_API_KEY`, `OPENFDA_API_KEY`, `MARKETDATA_TOKEN`, `CONTACT_EMAIL`, `T212_API_KEY` and `T212_API_SECRET`. `.env.example` lists them.
- Small commits, one concern each. Conventional commit messages.

## Running

```bash
./run.sh                 # or: make dev. Venv, schema, seed, then the API on 8000 and the UI on 8501
make verify              # the suite, with a real exit code, one at a time on this Mac (tools/verify)
make slot                # who holds this Mac's suite slot
make hooks               # install the pre-push hook, which runs make verify
make refresh             # pull every source for the universe (needs the API up)
make refresh-daily       # the same with no server, logged to logs/
make pulse               # read the daily pulse from its branch into the book; no prices
make history-rebuild     # rebuild the database from data/history/*.ndjson
```

By hand:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -c "import db; db.init()"          # schema and migrations, idempotent
python seed.py                            # the universe, CIKs resolved
uvicorn main:app --reload                 # API on 8000
# in another shell, from the repo root:
streamlit run frontend/streamlit_app.py   # UI on 8501
```

- The app tests skip when the API is not on 8000, and the JavaScript tests skip when `node` is not installed. A green run with either missing has not tested that part.
- One full suite runs at a time on this Mac. `make verify` and the pre-push hook take the suite slot themselves (`tools/slot`, a lockf lock on `~/Library/Application Support/NovatalisLens/locks/suite.lock` that goes when its process ends, so there is no stale lock to clear). `tools/slot git push origin claude/<branch>` queues before git connects, and `tools/slot --status` says who holds it. A command under a lockf of the slot's own lock goes straight on, as with `ER_SUITE_SLOT` set, so a push wrapped by hand cannot wait on itself. To stop a suite, stop pytest, not lockf. On 2026-12-26 this Mac ran 21 hook suites, two at once taking 21 to 27 minutes each against 13 to 16 alone.
- `make verify` refuses to run in the checkout the app runs from, and in a worktree whose `backend/er_tool.db` links to the live book: the suite opens that book for writing. Its log is `<the worktree's git folder>/er_verify.log`, one for each worktree. Until 2026-12-27 every worktree wrote `/tmp/er_verify.log`, and two suites at once left one file holding parts of both.
- Work in a worktree of your own. `tools/wt new <stream> <task> [<base>]` makes one outside iCloud Drive (`~/Library/Application Support/NovatalisLens/streams/<stream>/wt-<task>`), fetched inside itself, on a branch that tracks nothing, with the app's venv linked and `backend/er_tool.db` a clone of the day's shared, read-only book copy (`tools/wt book`). Never install into that venv: it is the live app's. `tools/wt list` says which worktrees sit at a commit already in main.
- The suite also runs on GitHub for every pull request into main and every `train/**` branch (`.github/workflows/ci.yml`): on the book the last scheduled run published, with the pull request's seeds loaded and its own API started, once on the Mac's environment (`backend/requirements-mac.lock`, Python 3.9, Streamlit 1.50) and once on the scheduled run's (Python 3.11, Streamlit 1.68). It reads no secret and writes nothing. It does not gate a merge yet: it runs beside the hook until the two have agreed for a week. The repository is public, so standard runners cost nothing.
- A refresh while a market is open no longer files an intraday price as that day's close: the daily price and benchmark fetchers hold back the bar of a session still trading (`backend/market_session.py`). Until 2026-11-23 they did not. Measured that day, 28 days of snapshots from 2026-07-24 to 2026-11-20 carry a mid-session price under the name of a close (1,232 company-days, median 1.2% from the settled close), and 382 of the 1,542 model calls were priced off one. That record is left as it was written. The scheduled run appends each such price and the close it settled at to `price_corrections` (`backend/price_record.py`), and `call_log.score` reports every horizon from the recorded price and from the settled close, side by side. The Refresh button on the Prices tab is not that refresh: it is the live read, which writes nothing and is safe at any hour.
- `uvicorn --reload` restarts the API on any edit under `backend/`, which empties its caches; the first page after that is slow.

## Rules for you, Claude Code

- Work one piece of work per session. Use plan mode, get the plan agreed, then implement. (The build phases this rule was written for are in `archive/PRD.md` and ended in July 2026.)
- One session, the integrator, merges to `main`, takes main live and loads seeds onto the live book, each on the owner's word. Every other session pushes only its own branch and hands its pull request to the integrator's train. A pull request that conflicts in the train goes back to its owner; nobody merges main into a branch to catch up unless the integrator asks.
- Main goes live with `tools/live_update.py`, run from a clean worktree at the commit. `check <sha>` is read-only. `run <sha> --prs ... --go "<the owner's words>"` takes the suite slot and the watch's lock, fast-forwards the live checkout by commit (never `origin/main`), loads the seed rows that were reviewed and no others, restarts the app, recomputes the 76 values, compares them with the clean tree on a copy of the live book, and appends one line to `AUDIT-2026-12-18/LIVE_UPDATES.md`. A register row a pull request added (`announced_readouts.csv`, `curated_catalysts.csv`) reaches the live book at the next refresh and swap, not at the live update.
- Never fetch, run a suite or run a script in the checkout the app runs from. Fetch in your own worktree: the object store is shared, so the live checkout can still fast-forward to the commit.
- A pull request does not edit `CLAUDE.md`. It writes `docs/changes/<branch>.md`, and the integrator folds those in once a train. It opens with a label, `facts` or `model`, and measures all 76 companies before and after.
- Snapshot before you mutate current-state tables, so a diff is always possible.
- Before you change a company's inputs (a seed file, a register row, an edit), open a revisit
  with `backend/revisits.py open TICKER --trigger ... --by <session> --db <the live book>`,
  and close it with the company's value a share before and after as you measured them, or
  `--unchanged`. Commit its file with the change.
- When a source's real payload differs from these notes, trust the payload, update the fetcher, and update the fixture. Report the discrepancy in your summary.
- Do not add data sources that need a paid subscription.
- A source that needs a login is allowed. It is not free in the way a registry is, so it
  carries conditions: the session belongs to a throwaway account rather than a personal
  one, credentials live in `.env` and never in the repo or the database, the fetcher
  reports a soft error rather than crashing when the session expires, and any view built
  on one says so. Expect these to break more often than the registries and to break
  silently. A cookie is a session, not an API, and the account carrying it can be
  rate-limited or closed by the platform.

## Change notes kept by train

Each pull request writes its notes for this file as `docs/changes/<branch>.md`. Where the
integrator does not fold one into the sections above, it is kept whole here, by the day its
train merged. Read the ones for the code you touch.
- 2026-12-27: [A rate struck on the forecast year's own periods implies that year (audit FC-4)](docs/changes/folded/2026-12-27/claude-growth-own-year.md)
- 2026-12-27: [A December the filer states is December, not the year (audit FC-5)](docs/changes/folded/2026-12-27/claude-loe-december.md)
- 2026-12-27: [A first forecast year struck on its own periods is charged once (audit FC-3)](docs/changes/folded/2026-12-27/claude-overlays-carried.md)
- 2026-12-27: [Rows a parser derived are derived again when the parser is newer (audit FR-6)](docs/changes/folded/2026-12-27/claude-rederive.md)
- 2026-12-27: [The first call under a price date stands (branch `claude/s1-first-write-wins`)](docs/changes/folded/2026-12-27/s1-first-write-wins.md)
- 2026-12-27: [The year-one check reads the same year, like for like (branch `claude/s1-year-one-like-for-like`)](docs/changes/folded/2026-12-27/s1-year-one-like-for-like.md)
- 2026-12-27: [Cash, three claims and two registers read as filed (stream S2, audit BS-4, BS-7, BS-8, 2026-12-27)](docs/changes/folded/2026-12-27/s2-cash-claims.md)
- 2026-12-27: [Total debt is the filer's own borrowings lines (stream S2, audit BS-1, 2026-12-27)](docs/changes/folded/2026-12-27/s2-debt.md)
- 2026-12-27: [Dividends paid are read for every IFRS filer and for Roche (stream S2, audit BS-2, 2026-12-27)](docs/changes/folded/2026-12-27/s2-dividends.md)
- 2026-12-27: [SG&A from its two halves, and the filer's own G&A line (stream S2, critic CR-6, 2026-12-27)](docs/changes/folded/2026-12-27/s2-sga.md)
- 2026-12-28: [Botox's base is dated (audit FR-1, S3 task 8, first of the products with no revenue row)](docs/changes/folded/2026-12-28/claude-dated-bases.md)
- 2026-12-28: [Product quarters: Johnson & Johnson read, five quarters of releases, Roche's own workbook, and a check (audit FR-1)](docs/changes/folded/2026-12-28/claude-quarter-coverage.md)
- 2026-12-28: [claude/freshness-sheets](docs/changes/folded/2026-12-28/freshness-sheets.md)
- 2026-12-28: [claude/freshness](docs/changes/folded/2026-12-28/freshness.md)
- 2026-12-28: [claude/hand-seed-carry](docs/changes/folded/2026-12-28/hand-seed-carry.md)
- 2026-12-28: [One identity for a model version (branch `claude/s1-engine-identity`)](docs/changes/folded/2026-12-28/s1-engine-identity.md)
- 2026-12-28: [The research scorers cut at the day of the event (branch `claude/s1-event-day-cut`)](docs/changes/folded/2026-12-28/s1-event-day-cut.md)
- 2026-12-28: [A half-year filer's trailing twelve months run to its June report (stream S2, 2026-12-27)](docs/changes/folded/2026-12-28/s2-interim-income.md)
- 2026-12-28: [Interim balance sheets, IFRS diluted counts and the dividends after a half year (stream S2, audit BS-3, BS-5, FR-2, 2026-12-27)](docs/changes/folded/2026-12-28/s2-interim.md)
- 2026-12-28: [claude/seed-visibility](docs/changes/folded/2026-12-28/seed-visibility.md)
- 2026-12-28: [claude/sync-on-state](docs/changes/folded/2026-12-28/sync-on-state.md)
- 2026-12-28: [claude/writers-converge](docs/changes/folded/2026-12-28/writers-converge.md)
- 2026-12-28: [A study that is not registrational is never the gate](docs/changes/folded/2026-12-28/claude-gate-studies.md)
- 2026-12-28: [-kibart is an antibody stem](docs/changes/folded/2026-12-28/claude-kibart-stem.md)
- 2026-12-28: [A layer gate stakes what the value holds, at the odds the value holds it (audit OG-3)](docs/changes/folded/2026-12-28/claude-layer-gate-odds.md)
- 2026-12-28: [A result on a layer's own study steps that layer's odds (audit OG-4)](docs/changes/folded/2026-12-28/claude-layer-step.md)
- 2026-12-28: [The calibration report says what it rests on and what it leaves out (audit OG-5)](docs/changes/folded/2026-12-28/claude-odds-calibration.md)
- 2026-12-28: [A readout window that closes with nothing seen asks a person (audit FR-8)](docs/changes/folded/2026-12-28/claude-silent-windows.md)
- 2026-12-28: [claude/freshness-quarters](docs/changes/folded/2026-12-28/freshness-quarters.md)
- 2026-12-28: [claude/growth-rebase (S3 task 7, FC-1; model, on the owner's "4 ship now")](docs/changes/folded/2026-12-28/claude-growth-rebase.md)
- 2026-12-28: [claude/qlex-share (S7, facts)](docs/changes/folded/2026-12-28/qlex-share.md)
- 2026-12-28: [The value call's amendment (branch `claude/s1-prereg-amendment`)](docs/changes/folded/2026-12-28/s1-prereg-amendment.md)
- 2026-12-28: [claude/seed-triage (S7, facts)](docs/changes/folded/2026-12-28/seed-triage.md)
- 2026-12-28: [claude/project-thread-966gy7: Key insights and Price, each one screen](docs/changes/folded/2026-12-28/claude-project-thread-966gy7.md)
- 2026-12-28: [claude/project-thread-odby22](docs/changes/folded/2026-12-28/claude-project-thread-odby22.md)
- 2026-12-28: [claude/project-thread-tt0rmu](docs/changes/folded/2026-12-28/claude-project-thread-tt0rmu.md)
- 2026-12-28: [claude/s4-record-coverage-guards](docs/changes/folded/2026-12-28/claude-s4-record-coverage-guards.md)
- 2026-12-28: [claude/s4-tax-forward](docs/changes/folded/2026-12-28/claude-s4-tax-forward.md)
- 2026-12-28: [claude/s4b-overhead](docs/changes/folded/2026-12-28/claude-s4b-overhead.md)
- 2026-12-28: [claude/s4b-record-coverage-guards](docs/changes/folded/2026-12-28/claude-s4b-record-coverage-guards.md)
- 2026-12-28: [claude/s4b-tax-forward](docs/changes/folded/2026-12-28/claude-s4b-tax-forward.md)
- 2026-12-28: [claude/s4c-after-close](docs/changes/folded/2026-12-28/claude-s4c-after-close.md)
- 2026-12-28: [claude/s4c-cash-charge](docs/changes/folded/2026-12-28/claude-s4c-cash-charge.md)
- 2026-12-28: [claude/s4c-line-growth](docs/changes/folded/2026-12-28/claude-s4c-line-growth.md)
- 2026-12-28: [claude/s4c-own-overhead](docs/changes/folded/2026-12-28/claude-s4c-own-overhead.md)
- 2026-12-28: [claude/s4c-pending-at-price](docs/changes/folded/2026-12-28/claude-s4c-pending-at-price.md)
- 2026-12-28: [claude/dupixent-cap (model)](docs/changes/folded/2026-12-28/dupixent-cap.md)
- 2026-12-28: [The live update reads its own book copies as immutable files](docs/changes/folded/2026-12-28/live-update-wal.md)
- 2026-12-28: [claude/s4c-accrued-costs](docs/changes/folded/2026-12-28/claude-s4c-accrued-costs.md)
- 2026-12-28: [s1-prereg-registers.md](docs/changes/folded/2026-12-28/s1-prereg-registers.md)
- 2026-12-28: [claude/project-thread-966gy7: Key insights at the original's density](docs/changes/folded/2026-12-28/claude-project-thread-966gy7-2.md)
- 2026-12-28: [claude/project-thread-nw47rn: the Universe tab on one screen, and a company card over it](docs/changes/folded/2026-12-28/claude-project-thread-nw47rn.md)
- 2026-12-29: [claude/amg-883-name](docs/changes/folded/2026-12-29/amg-883-name.md)
- 2026-12-29: [claude/project-thread-52w2wz: the top bar on one line](docs/changes/folded/2026-12-29/claude-project-thread-52w2wz.md)
- 2026-12-29: [claude/project-thread-odby22, the second round](docs/changes/folded/2026-12-29/claude-footprint-views.md)
- 2026-12-29: [claude/project-thread-966gy7: each readout says how big an event it is, and Key insights fills in by itself after a restart](docs/changes/folded/2026-12-29/claude-project-thread-966gy7.md)
- 2026-12-29: [claude/project-thread-g2jakx: the 14 fixes of the Sanofi audit](docs/changes/folded/2026-12-29/claude-project-thread-g2jakx.md)
- 2026-12-29: [claude/project-thread-j4zvas: the Financials tab on one screen](docs/changes/folded/2026-12-29/claude-project-thread-j4zvas.md)
- 2026-12-29: [claude/project-thread-pzx6rl: a passcode in front of the Holdings tab](docs/changes/folded/2026-12-29/claude-project-thread-pzx6rl.md)
- 2026-12-29: [Stakes, outside owners and Bayer after tax (stream S2, task 5, the owner's decisions of 2026-12-27)](docs/changes/folded/2026-12-29/s2-claims-method.md)
- 2026-12-29: [claude/project-thread-8033o6: the Catalysts tab on one screen](docs/changes/folded/2026-12-29/claude-project-thread-8033o6.md)
- 2026-12-29: [claude/project-thread-966gy7: Key insights reads in full with the sidebar open](docs/changes/folded/2026-12-29/claude-project-thread-966gy7-2.md)
- 2026-12-29: [claude/project-thread-abag4y: the Ask tab on one screen, each figure traced to its read](docs/changes/folded/2026-12-29/claude-project-thread-abag4y.md)
- 2026-12-29: [claude/project-thread-pzx6rl: the Holdings tab on one screen](docs/changes/folded/2026-12-29/claude-project-thread-pzx6rl-2.md)
- 2026-12-29: [claude/project-thread-0ai8bg: the clinical scorecard ranks treatments on the disease](docs/changes/folded/2026-12-29/claude-project-thread-0ai8bg.md)
- 2026-12-29: [claude/project-thread-3dygc0: a drug card from every drug named on Key insights](docs/changes/folded/2026-12-29/claude-project-thread-3dygc0.md)
- 2026-12-29: [claude/project-thread-966gy7: no page moves](docs/changes/folded/2026-12-29/claude-project-thread-966gy7-3.md)
- 2026-12-29: [claude/project-thread-abag4y: an answer's figures are rounded](docs/changes/folded/2026-12-29/claude-project-thread-abag4y-2.md)
- 2026-12-29: [claude/project-thread-cj1e5t: the Trading tab opens on opportunities](docs/changes/folded/2026-12-29/claude-project-thread-cj1e5t.md)
- 2026-12-29: [claude/project-thread-fckzlr: the Universe tab is the overview alone](docs/changes/folded/2026-12-29/claude-project-thread-fckzlr.md)
- 2026-12-29: [claude/project-thread-g1l1nk: the Portfolio tab on one screen](docs/changes/folded/2026-12-29/claude-project-thread-g1l1nk.md)
- 2026-12-29: [claude/project-thread-r6uygs: the Comps tab, four pages of one screen each](docs/changes/folded/2026-12-29/claude-project-thread-r6uygs.md)
- 2026-12-29: [claude/project-thread-x8ui7y: the Forecast tab on one screen, and an asset card over it](docs/changes/folded/2026-12-29/claude-project-thread-x8ui7y.md)
- 2026-12-30: [claude/project-thread-odby22, the third round: site records, sales and staff](docs/changes/folded/2026-12-30/claude-footprint-sites.md)
- 2026-12-30: [FDA decision dates the calendar lacked (claude/project-thread-odby22)](docs/changes/folded/2026-12-30/claude-fda-decision-dates.md)
- 2026-12-30: [claude/project-thread-xfdqww: the fix list of 29 December 2026](docs/changes/folded/2026-12-30/claude-project-thread-xfdqww.md)
- 2026-12-30: [claude/project-thread-odby22, the fifth round: the Footprint tab's new layout and each medicine's supply chain](docs/changes/folded/2026-12-30/claude-footprint-layout.md)
- 2026-12-30: [claude/project-thread-odby22, the fourth round: keeping the site records current](docs/changes/folded/2026-12-30/claude-footprint-upkeep.md)
- 2026-12-31: [claude/project-thread-odby22, the sixth round: the plants behind the medicines FDA decides on next](docs/changes/folded/2026-12-31/claude-footprint-decision-plants.md)
- 2026-12-31: [claude/project-thread-odby22, the seventh round: who makes the active ingredient](docs/changes/folded/2026-12-31/claude-footprint-ingredient-makers.md)
- 2026-12-31: [claude/project-thread-5wsxom: stop losing news, and keep the watch running](docs/changes/folded/2026-12-31/claude-project-thread-5wsxom.md)

## House style for generated text and UI copy

Applies to the note-generation prompt and any UI microcopy.

- Sentence-case headings.
- No em dashes.
- Banned words: additionally, highlight, underscore, pivotal, showcase, testament.
- Direct and unhedged. Specific over abstract. Lead with the number or the change.
