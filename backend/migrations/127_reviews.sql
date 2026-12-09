-- A person's reading of each automatic write (stage 5 of
-- docs/plans/2026-12-08-backend-for-news-pipeline.md). The one automatic odds step on
-- record before this was wrong and stood 14 days with nothing flagging it. Every
-- automatic close or step is unreviewed until a person marks it read (it stands) or
-- reverses it; reversals are each rule's error count, and a rule with too many is held.
CREATE TABLE IF NOT EXISTS reviews (
    item_key     TEXT PRIMARY KEY,      -- 'change:<change_key>' or 'resolution:<id>'
    verdict      TEXT NOT NULL,         -- stands, reversed
    reviewed_at  TEXT NOT NULL,
    reviewed_by  TEXT,
    note         TEXT
);
