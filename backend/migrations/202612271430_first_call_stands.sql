-- The first call made under a price date stands (valuation_history.py; accuracy plan S1,
-- finding SM-3 of the 2026-12-26 swarm).
--
-- valuation_snapshots was written INSERT ... ON CONFLICT (company_id, as_of) DO UPDATE,
-- with as_of the price date. Every run until the next close has the same price date, so
-- the Saturday, Sunday and Monday morning runs each replaced the call made on Friday's
-- close, its code fingerprint with it: 1,129 rows replaced over 12 price dates between
-- 2026-11-20 and 2026-12-26, and all 76 calls of 2026-12-24 rewritten on 2026-12-26 by
-- other code (17 of them moved more than 5%). A call scored against the return from a
-- close must have been made on that close's information, by the code of that morning.
--
-- first_call  1 on a row written under the new rule: the first call recorded for its
--             company and price date, never replaced. NULL on every row written before
--             this migration. Such a row holds the last run's figure under its price
--             date, which may be a later day's and other code's, and nothing is
--             backfilled: which run wrote it first cannot be read from the row.
--             valuation_history.build scores only rows where it is 1.
--
-- valuation_snapshot_revisions  what a later run made of a price date that already has
--             its call: the same columns, one row a run, never replaced either. So a
--             rerun is kept beside the call instead of in its place, and the two can be
--             compared (the same code on a later day's inputs, or other code).
--
-- call_refusals  the companies a day's call log could not value, with the reason
--             (call_log.record). model_calls holds a valued call and nothing else, and
--             20 modules read it that way, so a refusal is a row here, not a row there
--             with no value. A day's record is its calls and its refusals together: a
--             company in neither was missed by the run, and that is now visible.
--
-- None of the three is part of what makes an older row the same row (history.SAME_ROW
-- keys valuation_snapshots on company and price date, as before). All travel through the
-- export and the rebuild.
ALTER TABLE valuation_snapshots ADD COLUMN first_call INTEGER;

CREATE TABLE IF NOT EXISTS valuation_snapshot_revisions (
    id                        INTEGER PRIMARY KEY,
    company_id                INTEGER NOT NULL REFERENCES companies(id),
    as_of                     TEXT NOT NULL,     -- the price date, as on the call
    captured_at               TEXT NOT NULL,     -- when this run valued it
    close                     REAL,
    equity_per_share          REAL,
    upside                    REAL,
    coverage_share            REAL,
    marketed_per_share        REAL,
    pipeline_per_share        REAL,
    future_per_share          REAL,
    refused                   TEXT,
    refresh_run_id            INTEGER REFERENCES refresh_runs(id),
    acquired_per_share        REAL,
    paid_after_per_share      REAL,
    owed_on_deals_per_share   REAL,
    pending_price_per_share   REAL,
    without_pending_per_share REAL,
    research_per_share        REAL,
    g_and_a_per_share         REAL,
    financing_per_share       REAL,
    tax_adjustment_per_share  REAL,
    development_per_share     REAL,
    code_fingerprint          TEXT,
    inputs_fingerprint        TEXT,
    UNIQUE (company_id, as_of, captured_at)
);
CREATE INDEX IF NOT EXISTS idx_valuation_snapshot_revisions_as_of
    ON valuation_snapshot_revisions (as_of);

CREATE TABLE IF NOT EXISTS call_refusals (
    id                 INTEGER PRIMARY KEY,
    as_of              TEXT NOT NULL,     -- the day the call would have been made
    ticker             TEXT NOT NULL,
    reason             TEXT NOT NULL,     -- the page's own words for showing no value
    price              REAL,              -- the close, where the refusal carries one
    price_date         TEXT,
    code_version       TEXT,
    refresh_run_id     INTEGER,
    source             TEXT,
    code_fingerprint   TEXT,
    inputs_fingerprint TEXT,
    recorded_at        TEXT DEFAULT (datetime('now')),
    UNIQUE (as_of, ticker)
);
