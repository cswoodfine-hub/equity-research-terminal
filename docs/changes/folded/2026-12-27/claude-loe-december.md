# A December the filer states is December, not the year (audit FC-5)

For `CLAUDE.md`, under "LOE and patents", after the sentence on a bare year:

- A filer's period is stored on its last day (`loe._period_end`), so "2026-12" and "2026"
  were both 2026-12-31, the day `forecast.cliff_instant` reads as a year alone and puts at
  the middle of the year. The record now keeps the period as stated (`stated` on
  `loe.for_assets` and on the engine's `loe` input) and `forecast.record_instant` reads a
  month alone on the day it is stored on, its last, as every other month already was. A
  year alone still falls at its middle. Three records state a December: Pfizer's Vyndaqel
  and Vyndamax (2026-12) and Merck's Keytruda (2028-12). Regions were never affected: a
  region's stated period reaches `cliff_instant` as written.
- Measured on the 2026-12-26 book (main `0f26cd1a`): 2 of 76 values move, Merck 93.04 to
  97.60 (+4.9%) and Pfizer 8.24 to 8.38 (+1.6%). Keytruda itself is +$3.9bn and Vyndaqel
  +$1.1bn; the rest of Merck's move, +$7.3bn, is the research line's room cap, which reads
  the book's best year, and that year is Keytruda's 2028.
