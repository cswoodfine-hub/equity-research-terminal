-- Company events read and written to the book's registers without a person, decided by
-- the analyst on 2026-12-08 (company_events.py): offerings, acquisitions, licences.
CREATE TABLE IF NOT EXISTS company_events (
    event_key   TEXT PRIMARY KEY,
    ticker      TEXT,
    kind        TEXT NOT NULL,        -- offering, acquisition, takeover, licence, none
    register    TEXT,                 -- the data/ file written, where one was
    row_json    TEXT,                 -- the row as written or as held
    status      TEXT NOT NULL,        -- written, held, nil
    reason      TEXT,
    url         TEXT,
    read_at     TEXT NOT NULL
);
