# claude/growth-rebase (S3 task 7, FC-1; model, on the owner's "4 ship now")

**Growth seeds re-based on 2026's own filed months.** A marketed line's growth row was most
often its last reported year over the one before (FY2025 over FY2024), set before any 2026
quarter was filed. Lines whose third-quarter 2026 report prints the product now carry the
nine months of 2026 over the same nine months of 2025, as filed: the same months a year
apart, so a seasonal product is held to its own season. Each row quotes the stored filing
and names the periods in the words `assumptions.growth_period_end` reads, so the engine
treats 2026 as its own year and charges nothing inside the nine months twice (#85, #89).
Where the old fade was a band measurement or the convention, the fade is re-read for the new
rate by `growth_analogues`' own rule (`for_growth`, `fade_source`). A line is left on its
seed where the nine months compared held under 55% of its 2025 (a launch still ramping, or a
product sold mostly late in the year, such as a flu vaccine), or where the filer does not
print the product on its own. Roche and Bayer are not re-based: their reports are not stored.
Two more stay on their seeds: 16 rows `assumptions.reconcile_seeds` will not correct (their
latest ledger entry was written under another asset before a fold or renumbering, so the row
is never the file's), and Tyvaso, whose January 2026 cliff inside the nine months makes its
value fall as growth rises under `forecast.shown_from` (`test_sensitivity_axis`).
Figures and quotes: `AUDIT-2026-12-18/outputs/s3_growth_rebase_2026-12-28/`.

**`growth_check.lines_off(conn)`: the year-one check by line.** Every marketed line whose
forecast opens in 2026, its first year as the engine builds it against the year its own filed
periods imply: its months filed so far over the same months a year earlier times that earlier
year, or, without those, its months carried to the year at the company's own seasonality
(`forecast_view._to_date_basis`, as the company's year-one check does). Lines more than 5%
apart are listed beside their seed's vintage. Shown, never charged. `python
backend/growth_check.py [db]` prints it; a Book and data tile or run health is S6's to wire.
