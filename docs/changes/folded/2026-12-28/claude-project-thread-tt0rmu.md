# claude/project-thread-tt0rmu

Label: facts. No value moves: all 76 `company_verdict` payloads are identical, field for field, on
main at cc09f3e and on this branch, over the same copy of the 28 December book.

- **A readout has a likely share move, for a pass and for a miss** (`backend/readout_moves.py`,
  `data/readout_moves.csv`, `GET /companies/{ticker}/readout-ranges`).
  - 748 past results with the share's two-session move net of XBI, or of PPH from $25bn. Ranges run
    from the 10th to the 90th percentile. On 584 unseen results 78% landed inside.
  - The model's own change in value a share is not a forecast of the share. Pages now call it "our
    value changes by" and set the range beside it.
  - No range where the market cap is unknown or under $100mm, or closes are too few. It says why.
  - No valuation reads it. The study is `docs/research/2026-12-28-readout-moves.md`.
- **What was said is on file before the result and scored after it** (`readout_range_log.py`,
  table `readout_range_calls`, `GET /lab/readout-ranges/score`).
  - The scheduled run writes a company's ranges when none is on file, when the newest is stale, or
    when a bound has moved. Rows are appended, never replaced, and travel with `data/history`.
  - The score sets the range, the options' move and the change in our value beside the actual move.
    A day with a pass and a miss together is listed, not scored.
- **The options record reads an expiry the result can fall in** (`implied_record.options_from`).
  - A registry date is the last patient's measure, and a result comes a median 59 days later. So
    the expiry is sought from 60 days after it.
  - Left out: extension, follow-up and safety studies, and registry-dated studies at $25bn and over.
    Where several events share one expiry, the figure is said to cover them all (`shared`).
  - A page shows a recorded move through `implied_record.current` only: read in the last 45 days, at
    an expiry the rule would still pick. Older rows stay in the table.
- **New table:** migration `202612282030_readout_range_calls.sql`, in `HISTORY_TABLES` and `SAME_ROW`.
- **Reloads:** `catalysts_readouts` REVISION 7, `lab_view` 6, `strategy_page` 6, `share_range_view` 1.
