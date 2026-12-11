-- Adaptimmune's ADS is six ordinary shares.
--
-- The price on file for ADAPY is what the American depositary share trades at, and the
-- share count the book divides by is of ordinary shares (1,590,309,546 in issue at
-- 31 December 2025, note 20 of the group accounts at Companies House). With no ratio
-- here every per-share figure was a sixth of what the price can be read against. The
-- 8-K of 2025-10-20 (0001104659-25-100618, Exhibit 99.1) says the board resolved to
-- delist "its American Depositary Shares (“ADSs”), each representing six ordinary
-- shares".
--
-- INSERT OR IGNORE, as in 015, so a ratio corrected by hand later is never overwritten.

INSERT OR IGNORE INTO adr_ratios (ticker, ordinary_per_adr, note) VALUES
    ('ADAPY', 6.0, '1 ADS = 6 ordinary shares: "American Depositary Shares (“ADSs”), each representing six ordinary shares" (8-K 0001104659-25-100618, Exhibit 99.1, 2025-10-20)');
