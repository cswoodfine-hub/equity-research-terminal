-- Which source an implied move was read from, and when its quote was made.
--
-- Migration 119 assumed one source, Cboe's delayed chain, read the same day. From
-- 2026-11-30 that address is behind bot protection and refuses every script, so the
-- record reads MarketData.app's documented API instead (options_marketdata.py), whose
-- free plan serves options a day delayed. A row therefore says where its figure came
-- from and carries the quote's own time beside the day it was read: `as_of` is the day
-- the record was made, `quoted_at` the time the market quoted it, New York wall time.
-- Both are null on a row written before this migration (there were none on the day it
-- was written).
ALTER TABLE implied_moves ADD COLUMN source TEXT;
ALTER TABLE implied_moves ADD COLUMN quoted_at TEXT;
