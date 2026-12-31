# Product quarters: Johnson & Johnson read, five quarters of releases, Roche's own workbook, and a check (audit FR-1)

Stacked on #63 (`claude/revenue-quarters`): it changes `revenue_earnings.py` after #63's rewrite.

For `CLAUDE.md`, in the paragraph on product revenue (or under "The balance sheet
registers are renewed each quarter", where the other age checks sit):

- The earnings exhibit reader reads Johnson & Johnson's sales schedule: a quarter or span
  label on a line of its own with its year row a line or two below
  (`revenue_earnings._STACKED_QUARTER`, `_STACKED_SPAN`), and each product printed as its
  name over US, Intl and WW legs, the worldwide figure kept where the legs add to it within
  rounding (`read_segment_blocks`; names matched to the book's case and slashes aside).
  Before this no J&J product had a quarter on file.
- Each run reads every results release of the last five quarters
  (`RESULTS_LOOKBACK_DAYS`, 460): an 8-K the filing list names "Results of operations" or
  a 6-K titled for its results, beside the eight newest exhibits as before. Three July
  press releases had pushed J&J's second-quarter release out of the eight.
- Roche's products take their quarters from the Finance Information Tool workbook's
  quarterly block, each proven against the sheet's own year to date (first quarter, half,
  nine months, year) within whole-million rounding (`revenue_workbook.roche_quarters`,
  called by `fetchers/financials_ir.py`, which now writes a quarter's `period_end`). A
  quarter that does not reconcile, or whose year to date is not printed, is left out.
- `asset_revenue.quarters_behind` names every company whose newest product quarter on
  file is older than the quarter of a results report it filed more than ten days ago (a
  10-Q, an 8-K "Results of operations", a 6-K titled for its results or untitled and as
  long as a results release), with how many of its selling products stop short;
  `quarters_behind_line` is one line for the run's health. Not yet wired into run health
  or Book and data: that is S6's (`refresh._health`, `book_data.tiles`). Roche and Bayer
  file nothing with the SEC and are not dated by it.
