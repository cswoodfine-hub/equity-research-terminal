# Interim balance sheets, IFRS diluted counts and the dividends after a half year (stream S2, audit BS-3, BS-5, FR-2, 2026-12-27)

For CLAUDE.md, under "The balance sheet registers are renewed each quarter", and beside the
paragraph on the sum of the parts being dated at the balance sheet.

- **The SEC's company-facts API stopped carrying 6-K facts after 2025.** Asked on 2026-12-27,
  AstraZeneca's cash concept answers with three 6-K facts for each year from 2018 to 2025 and none
  for 2026, though its 2026 half-year report is tagged like the ones before it. The SEC Financial
  Statement Data Sets still hold those reports. `fsds_interim.py` reads each filer's facts there
  into the API's shape and runs them through `companyfacts.parse_statements`, so every line is
  read by the same rules, and writes the balance sheet and two flows (the dividends paid by the
  date, the diluted count of the period) for each interim report dated after the API's newest
  sheet. It never writes over an API row; it writes over a row a person read and names any whose
  figure differed. `balance_updates.load` runs it before the curated rows. The data sets come a
  quarter in arrears.
- **The income statement's interim spans are not written yet.** They move each company's trailing
  twelve months (`cost_structure.trailing`), so they come in a change of their own.
- **Roche's workbook is read for its half year** (`roche.parse_balance`, `half_year_shares`): the
  30 June balance sheet under its own date, and the first half's diluted count as a six-month
  row.
- **IFRS diluted counts are read under `AdjustedWeightedAverageShares`**, the element IAS 33's
  count has. The name read before is in no release of the taxonomy.
- **The divisor reads a six-month average where no quarter ends on its day**
  (`forecast_view.share_count_pick`): a half-year filer's first half is newer than its year.
- **Dividends after a half year's balance sheet** (`forecast_view._dividends_after`): the year's
  dividends less what the half year paid, never below nil and never more than the time rule, then
  the full rate for each later year. On a year-end sheet, or with no half year's dividends on
  file, the time rule stands.
- **Curated rows**: Novartis's 30 June 2026 debt (its 6-K tags financial debts under the
  taxonomy's other financial liabilities), BioNTech's third-quarter 2026 diluted count (a quarter's
  figure: `data/balance_sheet_updates.csv` takes a `period` column for a span), Roche's first-half
  dividends (`data/dividends_paid.csv` takes a `months` column).
- **The balance-sheet-age check** (`register_renewal.stale_sheets`, in `worklist` and `health`):
  a company whose filing list holds a 10-Q, 10-K, 20-F or 40-F filed more than 100 days after its
  balance sheet and more than 15 days ago, or whose balance sheet is more than 240 days old. It is
  the scorecard's "companies on a balance sheet older than a filed report"; S6 wires it into run
  health.
- Not changed: the realised flow of the balance sheet's year is still spread evenly over the year
  (`forecast_view._redated`). The pull request measures the value both ways for the owner.
