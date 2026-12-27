# Total debt is the filer's own borrowings lines (stream S2, audit BS-1, 2026-12-27)

For CLAUDE.md, under "The balance sheet registers are renewed each quarter".

- Total debt is read from tags (`companyfacts.total_debt_series`), and every basis of the
  ladder is now the whole of what the filer owes or it is not a basis. A non-current line
  takes its current portion: the long-term split always did; the lease-mixed concept now
  takes its own current portion and the short-term borrowings (`_lease_mixed`: AbbVie read
  $72,230mm at 2026-09-30 against $80,903mm on its face), and the single long-term tag takes
  a current tag on a date where the two add up to a total the filer also tags
  (`_long_term_tag_made_whole`: Biogen's `LongTermDebt` is its non-current line, and its
  `NotesPayable` is that plus the current portion of its term loan).
- An IFRS filer is read from the two borrowings lines of its statement of financial
  position, ahead of the `Borrowings` tag. That tag is a note's figure and has meant three
  things: GSK's net debt (refused where it equals the filer's own `NetDebt` tag on every
  date they share), AstraZeneca's borrowings with its lease liabilities, and Novartis's
  long-term debt alone (its commercial paper and other short-term debt are added where its
  face lines confirm the sum, `_ifrs_parts_confirmed`). Leases are in total debt only where
  the filer's own borrowings lines hold them (GSK, Novo), which is the rule
  `cashflow.py` already stated.
- A current portion a filer last tagged more than five quarters ago, or last tagged at nil,
  has left its balance sheet and is read as nothing due (`_nothing_due`). Until then any
  such tag made every later date a gap: Regeneron's $1,987mm never resolved and was read
  by hand each quarter, and uniQure's year ends fell to a tag that holds payments due. A
  date before a filer's first current tag is still a gap.
- The proof is `tests/test_debt_faces.py`: each SEC filer's borrowing facts and the
  borrowings lines of every balance sheet it filed from September 2025 to June 2026 (270
  faces, 73 filers), read from the SEC Financial Statement Data Sets by `fsds_faces.py`
  with the filer's own captions. The ladder equals the face or stands aside on every one,
  bar two named differences; the dates it stands aside on are listed with why, and a new
  one fails the test. Rebuild the fixture with `backend/fsds_faces.py debt-fixture`.
- A debt line more than a quarter older than the cash it is netted against still counts,
  and says so: `debt_basis` reads "filed, at 2025-12-31: 273 days before the balance
  sheet", `inputs.debt_age_days` carries the days, and `register_renewal.worklist` lists
  the company under `stale_debt` with the report to read (`health` carries the tickers).
  Ionis was the one company in that state; its 2026-09-30 row is in
  `data/balance_sheet_updates.csv`.
- Not changed: rows the parser no longer gives for a date stay in `financials` (the upsert
  never deletes), so GSK's 2014 and 2015 rows are still its net debt and Novartis's 2016
  to 2021 rows are still its long-term debt alone. No current value reads them. An
  amended annual report (20-F/A, 10-K/A) is not among `statements.FORMS`, so a fact filed
  only in one is not read.
