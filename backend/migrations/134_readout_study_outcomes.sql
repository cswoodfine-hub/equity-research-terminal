-- One outcome per study, not per release (Phase 3 item 4 of
-- docs/plans/2026-12-09-nothing-unaccounted.md; study_outcomes.py).
--
-- The readers record one outcome a release (trial_readouts), so a release that names
-- several studies of its drug was held whole for a person: on 2026-12-11, 20 gates
-- waited on releases such as AstraZeneca's Baxfendy opinion (five studies named) and
-- Summit's HARMONi-GI1 presentation (six). Each such release is now read study by
-- study: what the release states about each named study's primary result, the sentence
-- that states it, and a second read by a different model. The resolver
-- (catalyst_outcomes._named_results) closes a study only on a row here with status
-- 'stated', and holds a 'held' one for a person with its reason.
CREATE TABLE IF NOT EXISTS readout_study_outcomes (
    id             INTEGER PRIMARY KEY,
    accession      TEXT NOT NULL,        -- the trial_readouts row the release is
    company_id     INTEGER,
    nct_id         TEXT,                 -- null for a numbered sibling the book does not hold
    study          TEXT NOT NULL,        -- the name the release uses, or the NCT number
    outcome        TEXT,                 -- positive, negative, mixed, not_stated
    quote          TEXT,                 -- the sentence, verbatim; null when not stated
    analysis       TEXT,                 -- final, interim, part, cohort, subgroup
    endpoint_role  TEXT,                 -- primary, secondary, other
    design         TEXT,                 -- superiority, non_inferiority, single_arm
    second_outcome TEXT,                 -- the second read's outcome
    second_quote   TEXT,
    status         TEXT NOT NULL,        -- stated, not_stated, restated, held
    reason         TEXT,                 -- why held, or why it closes nothing
    read_at        TEXT,
    UNIQUE (accession, study)
);
CREATE INDEX IF NOT EXISTS idx_study_outcomes_nct ON readout_study_outcomes (nct_id);
