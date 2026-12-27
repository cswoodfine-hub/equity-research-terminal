# Dividends paid are read for every IFRS filer and for Roche (stream S2, audit BS-2, 2026-12-27)

For CLAUDE.md, beside "The dividends paid between the balance sheet and the close come off the
equity at the last full year's rate" (the sum of the parts is dated at the balance sheet).

- The dividends-paid line (`statements.py`, `DividendsPaid`) now reads the four ways an IFRS
  filer tags it: the financing concept it began with (AstraZeneca, Novo), dividends paid to the
  equity holders of the parent (Novartis, Sanofi, GSK), the operating classification IAS 7 also
  allows, and the plain `DividendsPaid` last. Until then Novartis ($7,818mm in 2025), Sanofi
  (EUR 4,772mm) and GSK (GBP 2,564mm) had no dividend on file, so nothing came off a value struck
  on their 31 December 2025 balance sheets a year later.
- Roche's workbook has no dividends line (it stops at free cash flow). Its dividends to its own
  shareholders are a curated row in `data/dividends_paid.csv`, CHF 7,731mm for 2025, quoted from
  its Half-Year Report 2026. `balance_updates.load_dividends` writes each row as that year's
  `DividendsPaid`, insert-only, and `balance_updates.load` calls it when a refresh loads the
  curated balance sheet rows, so no caller changes. The dividends to Roche's shareholders are
  read, not the cash flow statement's total: that also holds what Chugai pays its minority.
- The rule is unchanged: the last full year's dividends times the years from the balance sheet
  to the close. On a year-end sheet that is 98% of last year's payment where the filer has paid
  this year's since (Roche CHF 7,802mm in March 2026, Novartis $9,068mm, Sanofi EUR 4,923mm), so
  the deduction is a little short until the interim balance sheets are read (task 4), which
  hold those payments in their net debt.
