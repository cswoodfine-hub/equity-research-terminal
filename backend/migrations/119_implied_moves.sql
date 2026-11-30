-- The move the options market priced for each event ahead, on the day it was read.
--
-- A gate's stake says what the book thinks a readout is worth. The options market says
-- what the share is priced to move by the first expiry after it, and the page already
-- read that figure live (market_reads.implied_moves) and kept it nowhere. On 2026-11-30
-- Summit's HARMONi-3 result moved the share 91.5% against a stake of 2.9% of the price,
-- and there was no record of what the market had expected the day before, so no way to
-- say whether the book or the market had the size wrong beforehand.
--
-- One row an event a day: the at-the-money implied volatility of the first expiry on or
-- after the event, the time to it and the one standard deviation move the two give
-- (iv * sqrt(years)), with the spot the chain carried. It is the share's whole priced
-- move to that expiry, not the event's alone: an expiry weeks past a readout carries
-- those weeks too, and the row keeps the expiry so a reader can see how far past it is.
--
-- An event is named by its company, its title and the day the options are read from,
-- never by the catalyst's number, because the local book and the committed record
-- number catalysts apart. Append-only: a day already recorded is never rewritten.
CREATE TABLE IF NOT EXISTS implied_moves (
    id            INTEGER PRIMARY KEY,
    as_of         TEXT NOT NULL,          -- the day the chain was read
    ticker        TEXT NOT NULL,
    symbol        TEXT NOT NULL,          -- the US line the options trade on
    catalyst_id   INTEGER,                -- this book's number for the event, for joins here
    title         TEXT NOT NULL,
    catalyst_type TEXT,
    expected_date TEXT,                   -- the event's date as the calendar holds it
    options_from  TEXT NOT NULL,          -- the day from which an expiry covers the event
    expiry        TEXT NOT NULL,
    iv            REAL NOT NULL,
    years         REAL NOT NULL,
    move          REAL NOT NULL,          -- iv * sqrt(years), a share of the price
    spot          REAL,
    recorded_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (as_of, ticker, title, options_from)
);
CREATE INDEX IF NOT EXISTS idx_implied_moves_ticker ON implied_moves (ticker, as_of);
