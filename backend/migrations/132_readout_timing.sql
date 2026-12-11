-- A stated date on every readout that matters (phase 2 of
-- docs/plans/2026-12-09-nothing-unaccounted.md; readout_timing.py, readout_dates.py).
--
-- On 2026-12-11, 437 pending readouts fell due inside a year and 14 carried a date a
-- company or an agency had given; the rest sat on the registry's primary completion,
-- which runs a median 46 days ahead of the result. The company states timing for most
-- late-stage studies every quarter ("topline in the second half of 2027"), and that is
-- now read (readout_timing.py) into the guided date migration 110 added.
--
-- guided_basis says who set guided_date: agency (an FDA action date, an advisory
-- committee), congress (a late-breaking session at ASCO, ESMO, ASH or AAN on a stated
-- day), or company (a period the company stated). Null on rows set before this, which
-- readout_dates.basis reads by their type and width.
--
-- timing_checked_on and timing_checked_note record a reader that looked and found no
-- timing: "no timing given, checked on" that day, with the documents read.
--
-- result_due_by is 120 days after a primary completion the registry marks as having
-- happened: the result is owed by then, and the watch reads that company first.
ALTER TABLE catalysts ADD COLUMN guided_basis TEXT;
ALTER TABLE catalysts ADD COLUMN timing_checked_on TEXT;
ALTER TABLE catalysts ADD COLUMN timing_checked_note TEXT;
ALTER TABLE catalysts ADD COLUMN result_due_by TEXT;

-- Each statement of timing read, whatever became of it: written to the register, held
-- for a person (with why), or read as nothing.
CREATE TABLE IF NOT EXISTS readout_timing (
    read_key     TEXT PRIMARY KEY,     -- document key and study
    ticker       TEXT,
    catalyst_id  INTEGER,
    nct_id       TEXT,
    doc_key      TEXT,
    source_url   TEXT,
    source_date  TEXT,
    event        TEXT,                 -- topline, results, interim, congress
    period       TEXT,                 -- the company's words for when
    quote        TEXT,                 -- the sentence, verbatim
    guided_date  TEXT,
    width        TEXT,
    basis        TEXT,                 -- company, congress
    second_period TEXT,                -- the independent second read's words
    status       TEXT NOT NULL,        -- written, held, nil
    reason       TEXT,
    row_json     TEXT,                 -- the register row written, which travels
    read_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_readout_timing_nct ON readout_timing (nct_id, status);

-- The documents read, so each is asked about once.
CREATE TABLE IF NOT EXISTS readout_timing_docs (
    doc_key      TEXT PRIMARY KEY,
    ticker       TEXT,
    source_url   TEXT,
    source_date  TEXT,
    kind         TEXT,
    items        INTEGER,
    read_at      TEXT NOT NULL
);

-- Who set the dates already on file: the curated rows a company dated, and the FDA
-- dates regulatory_events moved.
UPDATE catalysts SET guided_basis = 'agency'
 WHERE guided_date IS NOT NULL AND guided_confidence = 'confirmed'
   AND catalyst_type IN ('PDUFA', 'regulatory decision', 'AdCom');
UPDATE catalysts SET guided_basis = 'company'
 WHERE guided_date IS NOT NULL AND guided_basis IS NULL;
