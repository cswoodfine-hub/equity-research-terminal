-- The day each company is expected to report next, as Nasdaq's page gives it, read daily
-- (fetchers/results_dates_nasdaq.py). Nasdaq marks a date worked out from past reports with
-- an asterisk: ``projected`` holds that, and the watch list prints it. A date the company
-- announces in its own release is read from the release (watch_dates.announced) and
-- stands ahead of this one.
--
-- A changed date is a new row, so a slip in the results day is kept.
CREATE TABLE IF NOT EXISTS results_dates (
    id           INTEGER PRIMARY KEY,
    company_id   INTEGER NOT NULL REFERENCES companies(id),
    results_date TEXT NOT NULL,
    projected    INTEGER NOT NULL DEFAULT 1,
    said         TEXT,                          -- the page's own words
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    UNIQUE (company_id, results_date, projected)
);
