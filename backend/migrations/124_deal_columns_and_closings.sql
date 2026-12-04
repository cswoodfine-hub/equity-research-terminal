-- Deal steps 5 and 7 (2026-12-04).
--
-- The daily valuation snapshot keeps how deals stand in each company's value, so the split
-- is a series and not only today's figure: the assets bought in the last two years
-- (forecast_view._acquired), the upfront on deals closed after the balance sheet, the
-- risk-weighted payments still owed (deal_owed.py), the price of deals agreed and not
-- completed, which equity_per_share counts (their assets in, their price off), and the
-- equity a share without those deals.
ALTER TABLE valuation_snapshots ADD COLUMN acquired_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN paid_after_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN owed_on_deals_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN pending_price_per_share REAL;
ALTER TABLE valuation_snapshots ADD COLUMN without_pending_per_share REAL;

-- A pending deal the watcher has found completed: the target's own 8-K with Item 2.01,
-- read from its EDGAR filing list (deal_closings.py). One row a deal; the acquisition
-- ledger and the pending register read it so the deal counts as closed from that day.
CREATE TABLE IF NOT EXISTS deal_closings (
    ticker      TEXT NOT NULL,
    target      TEXT NOT NULL,
    target_cik  INTEGER,
    closed_on   TEXT NOT NULL,
    accession   TEXT NOT NULL,
    items       TEXT,
    found_at    TEXT NOT NULL,
    PRIMARY KEY (ticker, target)
);
