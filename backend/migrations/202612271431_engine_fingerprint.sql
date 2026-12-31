-- The identity of the model version that made each recorded value (fingerprint.py; accuracy
-- plan S1 task 6, swarm findings SC-1, SC-7 and SM-1 of 2026-12-26).
--
-- code_version and code_fingerprint are the commit, and the commit moves every day: the
-- scheduled refresh and the news passes commit the day's data/history to main. So the
-- record read as 79 versions of the code in 78 call days where 44 engines had run, and 11
-- of the 26 pairs of days since 30 November differed in nothing but the history files. A
-- day on which only the market moved could not be told from a day the model changed.
--
-- engine_fingerprint  'backend.data': a hash of git's blob ids for every file the commit
--                     holds under backend/, and one for data/, less the tests, the history
--                     and the random audit register, then '+' and the hash of uncommitted
--                     changes where there are any, as code_fingerprint carries it:
--                     '3f9a0c1d2b4e.77aa01bc93de'. The same string, the same code on the
--                     same data files, whatever the commit; the side of the dot that moved
--                     says whether it was the program or a seed or register.
--
-- NULL on every row written before this migration, and never backfilled: for those rows
-- code_version names the commit, and the engine it held can be read from git. Not part of
-- what makes a row the same row (history.SAME_ROW). It travels through the export and the
-- rebuild, since history.py exports SELECT *.
ALTER TABLE model_calls ADD COLUMN engine_fingerprint TEXT;
ALTER TABLE valuation_snapshots ADD COLUMN engine_fingerprint TEXT;
ALTER TABLE valuation_snapshot_revisions ADD COLUMN engine_fingerprint TEXT;
ALTER TABLE call_refusals ADD COLUMN engine_fingerprint TEXT;
