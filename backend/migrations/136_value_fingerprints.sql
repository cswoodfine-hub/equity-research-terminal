-- What made each recorded value: the code that ran and the inputs it read (fingerprint.py,
-- roadmap R12 of the 2026-12-18 audit, finding W7-03).
--
-- model_calls has carried a different code_version nearly every day, 70 in 69 days, and
-- code_version is the commit alone, which cannot see an uncommitted edit. So a value
-- moved by a change of program reads the same as one moved by the market, and a value
-- computed by a checkout with edits reads as the commit's.
--
-- code_fingerprint    the commit's first 12 characters, followed by '+' and a hash of the
--                     uncommitted changes under backend/ and data/ where there are any:
--                     'f1e41ee83fb8' or 'f1e41ee83fb8+3f9a0c1d2b4e5f60'.
-- inputs_fingerprint  'own.book': a hash of the company's own rows the sum of the parts
--                     reads, and a hash of every table the call reads, whole, with every
--                     file under data/ but the history. The same rows and files, the same
--                     fingerprint.
--
-- NULL on every row written before this migration, and on a row whose fingerprint could
-- not be computed: what made those values was not written down, and nothing is
-- backfilled, because a fingerprint computed today would describe today's code and book.
-- Neither column is part of what makes a row the same row (history.SAME_ROW), so a book
-- and a history file that differ only here are the same record. Both travel through the
-- export and the rebuild, since history.py exports SELECT *.
ALTER TABLE model_calls ADD COLUMN code_fingerprint TEXT;
ALTER TABLE model_calls ADD COLUMN inputs_fingerprint TEXT;
ALTER TABLE valuation_snapshots ADD COLUMN code_fingerprint TEXT;
ALTER TABLE valuation_snapshots ADD COLUMN inputs_fingerprint TEXT;
