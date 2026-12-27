# claude/revenue-quarters (PR #63): for CLAUDE.md

Label: `facts`. Suggested place in CLAUDE.md: Data source rules, after "SEC EDGAR (financials, filings)".

### Product revenue quarters: a year to date is never a quarter

- Quarterly product revenue comes from the results releases (`revenue_earnings.py`, 8-K and 6-K exhibits and 6-K bodies) and from the quoted hand rows in `data/product_revenue.csv`. `fetchers/product_revenue_sec.py` writes full years only.
- A cumulative label on a line of its own ("9M 2026", "H1 2026", "FY 2025") heads its own table, so a quarter's heading never reaches into the year to date below it. Nine months to September is read as a year to date (`NINE_MONTHS`) and never stored as a period.
- The reader does not replace a figure it has stored on a plain re-read, because a reader that misreads a figure it once read right must not undo it. A stored reader row is corrected only where the release's own arithmetic proves another figure: the quarter read, plus the quarters on file before it, equals the year to date the same release prints, within the rounding of each printed figure.
- A product a release states for the year to date and not for the quarter gets its quarter as the year to date less the quarters on file. Every part must be on file, in the same unit. A hand row, another source and another release are never touched.
- A half or nine months is held to the company's own year to date (`financials` YTD), never to the quarter ending the same day.
- Before calling a stored quarter right or wrong, set it against the year to date its release prints (`AUDIT-2026-12-18/outputs/revenue_quarters_2026-12-26/audit_ytd.py`).
