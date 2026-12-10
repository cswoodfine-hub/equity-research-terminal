-- The primary completion date of a completed study (fetchers/trials_completed.py).
--
-- A company announces a result weeks after the primary completion, while the registry's
-- completion date can be a year later, after follow-up. The readout of a study that has
-- completed is gated on the primary completion (catalysts.derive_readouts), so the date
-- the announcement follows is kept beside the one the registry closes the study on.
ALTER TABLE completed_trials ADD COLUMN primary_completion_date TEXT;
