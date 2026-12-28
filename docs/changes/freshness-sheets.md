# claude/freshness-sheets

For `CLAUDE.md`, with the freshness notes. Label: facts. No value moves.

- **Balance-sheet and debt age are freshness checks** (`freshness.sheet_checks`, accuracy swarm FR-2).
  - They read S2's `register_renewal.health`:
    - `stale_sheets`: a company valued on a balance sheet that a filed 10-Q, 10-K, 20-F or 40-F has
      overtaken, or a sheet over 240 days old;
    - `stale_debt`: a debt line more than 100 days older than the cash it is netted against.
  - They show as the Tier A checks `balance_sheet` and `debt` in the run's freshness block and the job
    log. Their alert rows are in `data/freshness_alerts.csv`, off.
  - `open_issues` (share rows a later report should settle) is a reading list, not a stale input, so it is
    not a check.
  - With no `stale_sheets` from the register (a build before S2's change) there is no check.
- **A sheet or debt line gone stale since the last run makes the run abnormal** (`refresh._newly_stale`,
  diffed against the previous whole-universe run's health, since the register keeps no run state). The
  ones already known stay in the freshness block, not in the reasons. The first run that carries the lists
  finds nothing new.
