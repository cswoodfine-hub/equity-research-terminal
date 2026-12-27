-- What a parser read, kept so its rows can be derived again when the parser changes
-- (rederive.py, finding FR-6 of the accuracy plan, 2026-12-27).
--
-- A fetched payload was parsed and thrown away, so a merged fix to a parser reached the
-- book only at the next fetch: PR #62 took acquired in-process R&D out of the R&D run-rate
-- on 2026-12-26, Merck's value on the new code was $135 against the $93 the book showed,
-- and it stayed $93 until EDGAR was asked again.
--
-- source_payloads   one row a payload: the source and its key (EDGAR company facts by
--                   ticker), the bytes as they came (zlib), their hash and size, and the
--                   version and code of the reader that last derived rows from them
--                   (rederive.READERS; derived_sha is a hash of the reader's own source
--                   files). The newest fetch replaces the row. 73 filers' company facts
--                   are 142 MB as fetched and 9.9 MB here.
-- rederivations     what a re-derivation changed, row by row: the reader, the versions it
--                   went from and to, the table and the row's key, new or changed, and the
--                   figures before and after. A run that changed more rows than
--                   rederive.DETAIL_CAP records the rest as one count.
--
-- Neither is exported with the history (history.HISTORY_TABLES): the payloads are fetched
-- again every day, and the published database carries both tables whole. No valuation
-- reads either (fingerprint.BOOK_TABLES).
CREATE TABLE IF NOT EXISTS source_payloads (
    source          TEXT NOT NULL,
    key             TEXT NOT NULL,
    fetched_at      TEXT NOT NULL DEFAULT (datetime('now')),
    sha256          TEXT NOT NULL,
    bytes           INTEGER NOT NULL,
    body            BLOB NOT NULL,
    derived_version TEXT,
    derived_sha     TEXT,
    derived_at      TEXT,
    PRIMARY KEY (source, key)
);

CREATE TABLE IF NOT EXISTS rederivations (
    id           INTEGER PRIMARY KEY,
    reader       TEXT NOT NULL,
    from_version TEXT,
    to_version   TEXT NOT NULL,
    at           TEXT NOT NULL DEFAULT (datetime('now')),
    table_name   TEXT NOT NULL,
    row_key      TEXT NOT NULL,
    change       TEXT NOT NULL,
    old_value    TEXT,
    new_value    TEXT
);
CREATE INDEX IF NOT EXISTS idx_rederivations_reader ON rederivations(reader, at);
