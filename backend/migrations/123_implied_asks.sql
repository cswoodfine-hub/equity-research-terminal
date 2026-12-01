-- The option reads that were asked for, by the day, whether or not a figure came back.
--
-- `implied_moves` (migration 119) keeps a row only where the chain gave a figure. The
-- documented source (options_marketdata.py) charges a credit a contract and its free
-- plan gives 100 a day against a calendar that wants about 750, so the record has to
-- choose which events to read each day, and two things it needs were written nowhere:
--
--   that an event was already asked for today, so a second run the same day does not
--   pay for the same chain again (the row in implied_moves is checked only after the
--   credits are spent, and an event with no chain leaves no row at all);
--
--   when each event was last asked for, so the day's credits can go to the event read
--   longest ago, counting one whose chain gave nothing as read and not as never tried.
--
-- One row an event a day it was asked for. `outcome` is 'move' where a figure was
-- written and 'none' where the source answered and had no chain late enough. An event
-- the budget or a refusal did not reach gets no row: it was not asked for.
--
-- Named as implied_moves names an event, by company, title and the day the options are
-- read from. This is a working ledger and not part of the record: it does not travel
-- with the history files, and a rebuilt book starts the rotation again from the days
-- implied_moves holds, which costs a few days of order and no figure.
CREATE TABLE IF NOT EXISTS implied_asks (
    id           INTEGER PRIMARY KEY,
    as_of        TEXT NOT NULL,          -- the day the read was asked for
    ticker       TEXT NOT NULL,
    symbol       TEXT NOT NULL,
    title        TEXT NOT NULL,
    options_from TEXT NOT NULL,
    source       TEXT,
    outcome      TEXT NOT NULL,          -- 'move' or 'none'
    asked_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (as_of, ticker, title, options_from)
);
