# The first call under a price date stands (branch `claude/s1-first-write-wins`)

For `CLAUDE.md`, under "The call log follows the committed record". Stream S1, accuracy
plan task 1; swarm findings SM-3, SM-1 and OUT-7 of 2026-12-26. Label: facts. No value
moves.

- `valuation_snapshots` keeps the first call made for a company and price date, and
  nothing replaces it (`valuation_history.record`, migration `first_call_stands`). The price date is not
  the day a call is made: every run until the next close has the same one, so the
  Saturday, Sunday and Monday morning runs all value Friday's close. Until 2026-12-27 each
  replaced the row the one before had written, 1,129 rows over 12 price dates between
  20 November and 26 December, and all 76 calls of 2026-12-24 were rewritten on
  2026-12-26 by code merged after that close.
- What a later run makes of a price date that already has its call goes to
  `valuation_snapshot_revisions`, the same columns with the run's own fingerprints, one
  row a run. `record` returns `written` (first calls), `revised` (reruns kept beside one),
  `refused` and `skipped`. A column added to `valuation_snapshots` goes on the revisions
  table too: `tests/test_valuation_history.py` fails otherwise.
- `first_call` is 1 on a row written under the rule and NULL on every row written before
  migration `first_call_stands`, never backfilled: which run wrote an older row cannot be read from it.
  `valuation_history.build` (`/valuation-backtest`, `lens_track_record`) scores rows where
  it is 1 and reports the rest as `before_the_rule`, with the count of reruns in
  `revisions`. So the backtest reads "no first call is on file yet" until the first calls
  have a month of forward return.
- The figure recorded is the one the company's page shows: `fair_value.headline(book)`,
  which `fair_value.company` reads in the same three cases. A company with nothing
  modelled is a refusal with the page's reason ("no value against a price: enterprise
  value is not on file"), where the record kept the sum of the parts' net cash as a call
  (Adaptimmune at +309% "upside"). A company on the no-programme register is recorded at
  the figure the register chooses (Caribou and Sangamo at liquidation, 0.29 and 0.10,
  where the record held 0.88 and 0.28). On the 2026-12-27 book: 67 values unchanged, 2 at
  the register's figure, 7 refusals.
- `call_log.record` asks every company the book covers (`covered_tickers`), not only the
  ones with a modelled asset, and writes a row to `call_refusals` where the page gives no
  value, with its reason. `model_calls` still holds a valued call and nothing else, since
  20 modules read it that way. A day's record is its calls and its refusals: 69 and 7 on
  the 2026-12-27 book. A company in neither was missed by the run. `call_log.refusals`
  reads a day's.
- Both new tables travel in `data/history` (`history.HISTORY_TABLES`, `SAME_ROW`,
  `NEVER_DELETED`).
