-- Stage 2 of docs/plans/2026-12-08-backend-for-news-pipeline.md: every model read on
-- record, one place a result is tied to a study, and state kept in columns rather than
-- read out of prose.
--
-- model_reads: each call the readers make through llm.py, with what was asked and what
-- came back. Until now the seam returned the text and kept nothing: no reply, no model
-- id, no token count, so a reading could not be audited, a prompt change could not be
-- compared with the last, and the reader model is an undated alias whose silent change
-- could not be seen. The response's own model id is kept. It is also the reply cache:
-- the same model, prompt and document return the stored reply, so a replay, or the
-- second machine, reads for free and to the same answer.
CREATE TABLE IF NOT EXISTS model_reads (
    id             INTEGER PRIMARY KEY,
    at             TEXT NOT NULL,
    reader         TEXT,                  -- the calling module
    provider       TEXT,
    model_asked    TEXT,
    model_reported TEXT,                  -- what the response said it was
    prompt_hash    TEXT NOT NULL,         -- sha256 of the system prompt and schema
    doc_hash       TEXT NOT NULL,         -- sha256 of the user content
    reply          TEXT,
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    latency_ms     INTEGER,
    error          TEXT
);
CREATE INDEX IF NOT EXISTS idx_model_reads_key ON model_reads (model_asked, prompt_hash, doc_hash);
CREATE INDEX IF NOT EXISTS idx_model_reads_at ON model_reads (at);

-- What a result is, as the reader states it, and the asset it resolves to, resolved once
-- at read time instead of by substring in each consumer (four matchers did it four ways).
ALTER TABLE trial_readouts ADD COLUMN study_named TEXT;      -- as written, name or NCT
ALTER TABLE trial_readouts ADD COLUMN analysis TEXT;         -- final, interim, part, cohort, subgroup
ALTER TABLE trial_readouts ADD COLUMN endpoint_role TEXT;    -- primary, secondary, other
ALTER TABLE trial_readouts ADD COLUMN design TEXT;           -- superiority, non_inferiority, single_arm
ALTER TABLE trial_readouts ADD COLUMN asset_id INTEGER;
ALTER TABLE trial_readouts ADD COLUMN asset_match TEXT;      -- how, or why not

-- A catalyst's study and its decided day as columns. The study was the description,
-- which a resolve appends to; the day was updated_at, which other writes move.
ALTER TABLE catalysts ADD COLUMN nct_id TEXT;
ALTER TABLE catalysts ADD COLUMN resolved_event_date TEXT;
UPDATE catalysts SET nct_id = substr(description, 1, 11)
 WHERE description LIKE 'NCT________%' AND nct_id IS NULL;
UPDATE catalysts SET resolved_event_date = date(updated_at)
 WHERE status IN ('met', 'missed') AND resolved_event_date IS NULL;
