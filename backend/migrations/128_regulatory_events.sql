-- Regulatory decisions read the hour they are announced, from the company's own release
-- or filing, and the regulator's own letters as the confirmation (regulatory_events.py).
-- Until now an approval reached the model through openFDA days later, a complete
-- response letter had no reader at all, and neither moved stated odds.
CREATE TABLE IF NOT EXISTS regulatory_events (
    event_key      TEXT PRIMARY KEY,      -- news_events key of the release or filing, or openfda-crl:<file>
    source         TEXT NOT NULL,         -- company, openfda_crl
    company_id     INTEGER,
    ticker         TEXT,
    asset_id       INTEGER,
    asset_match    TEXT,
    kind           TEXT NOT NULL,         -- approval, crl, filing_accepted, refuse_to_file, clinical_hold, boxed_warning, label_expansion, none
    drug           TEXT,
    indication     TEXT,
    event_date     TEXT,
    decision_date  TEXT,
    quote          TEXT,
    url            TEXT,
    application    TEXT,
    catalyst_id    INTEGER,               -- the catalyst it closed, where it closed one
    read_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_regulatory_events_asset ON regulatory_events (asset_id, event_date);
