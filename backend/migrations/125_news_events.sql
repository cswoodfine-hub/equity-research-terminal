-- One identity for each piece of news, and the times it was published and first seen.
--
-- Stage 1 of docs/plans/2026-12-08-backend-for-news-pipeline.md. Until now a release
-- read by the press reader was keyed news:N, where N is the news row's number, and each
-- book hands out its own numbers, so the same N is a different release on the Mac and in
-- the published book. A filing's fetched_at was rewritten on every pass, a release kept
-- only its day, and a swap of the book dropped whatever the watch had seen first. Nothing
-- could say how long a story took to reach the model.
--
-- news_events: one row a document, keyed by its content (the accession for a filing, a
-- hash of the canonical address for a release), never by a row number. Natural
-- references ride along (ticker, accession, url), so a rebuild or another book can
-- re-point it. The four times are written once and never updated: published_at as the
-- source states it, first_seen_at with the machine that saw it, read_at when a reader
-- first read it, applied_at when it first moved an input.
CREATE TABLE IF NOT EXISTS news_events (
    event_id       TEXT PRIMARY KEY,          -- 'filing:<accession>' or 'url:<sha1 of url>'
    kind           TEXT NOT NULL,             -- filing, release
    source         TEXT,                      -- edgar, press_ir, press_page, fda, ...
    ticker         TEXT,
    accession      TEXT,
    url            TEXT,
    title          TEXT,
    form_type      TEXT,
    published_at   TEXT,                      -- as the source gives it, with its zone
    first_seen_at  TEXT NOT NULL,             -- UTC, insert once
    seen_by        TEXT,                      -- watch, refresh, pulse, carry
    read_at        TEXT,                      -- set once
    applied_at     TEXT                       -- set once
);
CREATE INDEX IF NOT EXISTS idx_news_events_ticker ON news_events (ticker, first_seen_at);
CREATE INDEX IF NOT EXISTS idx_news_events_accession ON news_events (accession);

-- The exact text a reader handed the model, keyed by its hash, so a reading can be
-- checked and replayed after the page changes or goes.
CREATE TABLE IF NOT EXISTS documents (
    doc_hash     TEXT PRIMARY KEY,            -- sha256 of text
    event_id     TEXT,
    url          TEXT,
    fetched_at   TEXT NOT NULL,
    chars        INTEGER,
    text         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_event ON documents (event_id);

-- Each change a rule proposes, and what became of it. Keyed by its content: the event,
-- the rule and the input it would move, so two books proposing the same step meet as one
-- row.
CREATE TABLE IF NOT EXISTS input_changes (
    change_key     TEXT PRIMARY KEY,          -- event_id|rule_id|ticker|asset|key
    event_id       TEXT NOT NULL,
    rule_id        TEXT NOT NULL,
    rule_version   TEXT,
    ticker         TEXT,
    asset_name     TEXT,
    catalyst_id    INTEGER,
    key            TEXT NOT NULL,
    old_value      REAL,
    new_value      REAL,
    effect_per_share REAL,
    status         TEXT NOT NULL,             -- shadow, held, applied, reversed
    reason         TEXT,
    reverses       TEXT,                      -- the change_key this one undoes
    created_at     TEXT NOT NULL,
    decided_at     TEXT,
    decided_by     TEXT
);
CREATE INDEX IF NOT EXISTS idx_input_changes_event ON input_changes (event_id);

-- Who moved an input, and on what: a person, a rule (with its id) or a seed load. A
-- rule's write was filed under the analyst's name once it crossed the swap.
ALTER TABLE assumption_edits ADD COLUMN origin TEXT;
ALTER TABLE assumption_edits ADD COLUMN event_id TEXT;
ALTER TABLE assumption_edits ADD COLUMN rule_id TEXT;
ALTER TABLE catalyst_resolutions ADD COLUMN event_id TEXT;

-- First sight, kept apart from fetched_at, which the filing upsert rewrites each pass.
ALTER TABLE filings ADD COLUMN first_seen_at TEXT;
-- A release's time of day, where the feed states one; published_at keeps the day.
ALTER TABLE news ADD COLUMN published_ts TEXT;
