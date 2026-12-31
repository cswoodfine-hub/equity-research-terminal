-- The morning note of each company and the morning read of the universe (morning.py, 2026-12-31).
--
-- One row a note, appended and never edited; the newest row of a subject is the one shown.
--
-- subject    a ticker, or '@read' for the morning read on the Universe tab
-- note_date  the day it speaks for
-- body       {"lead": text, "rows": [[label, text], ...], "sources": {...}}: the bottom line, then
--            the rows as the page draws them
-- facts      the evidence it was written from, each fact with its source, address and date, so a
--            figure in a note is checked against what it cites long after the news has moved
-- written_by the model that wrote it, or 'rules' where the code did
-- basis      {"value", "close"} it was written on: a page whose value has since moved says so by
--            showing the rules version instead
-- tokens_in, tokens_out, cost_usd   what it cost, nought for the rules
-- problem    why the model's own version was not used, where it was asked for and refused
--
-- Words about the valuation and never an input to it: nothing in the model reads this table.
CREATE TABLE IF NOT EXISTS morning_notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject     TEXT NOT NULL,
    note_date   TEXT NOT NULL,
    body        TEXT NOT NULL,
    facts       TEXT NOT NULL,
    written_by  TEXT NOT NULL,
    basis       TEXT,
    tokens_in   INTEGER NOT NULL DEFAULT 0,
    tokens_out  INTEGER NOT NULL DEFAULT 0,
    cost_usd    REAL NOT NULL DEFAULT 0,
    problem     TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS morning_notes_subject ON morning_notes (subject, id);
