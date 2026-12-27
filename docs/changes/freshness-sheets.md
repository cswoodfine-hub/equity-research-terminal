# claude/freshness-sheets

For `CLAUDE.md`, with the freshness notes. Label: facts. No value moves.

- **Balance-sheet age is a freshness check** (`freshness.sheet_checks`, accuracy swarm FR-2).
  - It reads `register_renewal.health`'s `stale_sheets` (S2): a company valued on a balance sheet that a
    filed 10-Q, 10-K, 20-F or 40-F has overtaken, or a sheet over 240 days old.
  - It shows as the Tier A check `balance_sheet` in the run's freshness block and the job log. Its alert
    row is in `data/freshness_alerts.csv`, off.
  - It is not a reason for an abnormal run: the companies already known (8 on main on the 26 Dec book, 4
    after S2's stack) would keep every run abnormal. A list of sheets newly stale since the last run
    could be, as a newly lapsed register row is.
  - It works before and after S2's change: with no `stale_sheets` from the register there is no check.
