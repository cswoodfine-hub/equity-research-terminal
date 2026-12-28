-- The range the record gave for a readout before it came (readout_moves.py,
-- readout_range_log.py): how far the share was expected to move if the study passed and if it
-- missed, kept by the day it was worked out, so each result is scored against what was said
-- before it and never against a range worked out afterwards.
--
-- One row a company and phase, not a catalyst: the range is read from the company (its size,
-- volatility, pipeline and sales) and the study's phase, so two Phase 3 results at one
-- company have the same one. A row is written where none is on file, where the newest is a
-- week old, or where a bound has moved by two points of the share price (readout_range_log.
-- due). Append-only.
--
-- method         the version of the method that made it (readout_moves.METHOD)
-- pass_*, miss_* the 10th percentile, the middle and the 90th, as shares of the price, net of
--                the sector fund over two sessions
-- typical        the middle size of the move whichever way the study goes
CREATE TABLE IF NOT EXISTS readout_range_calls (
    id              INTEGER PRIMARY KEY,
    as_of           TEXT NOT NULL,
    ticker          TEXT NOT NULL,
    phase           INTEGER NOT NULL,       -- 2 or 3; a Phase 2/3 is read as a Phase 3
    method          TEXT NOT NULL,
    close_date      TEXT,                   -- the newest close the inputs were read at
    market_cap_musd REAL NOT NULL,
    vol_21d         REAL NOT NULL,
    drugs_in_trials INTEGER,
    sales_to_cap    REAL,
    pass_low        REAL NOT NULL,
    pass_mid        REAL NOT NULL,
    pass_high       REAL NOT NULL,
    miss_low        REAL NOT NULL,
    miss_mid        REAL NOT NULL,
    miss_high       REAL NOT NULL,
    typical         REAL NOT NULL,
    recorded_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (as_of, ticker, phase)
);
