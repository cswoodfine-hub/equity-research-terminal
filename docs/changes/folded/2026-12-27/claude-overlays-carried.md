# A first forecast year struck on its own periods is charged once (audit FC-3)

Builds on `claude/growth-own-year` (audit FC-4): it reads the same statement on the growth
row, `assumptions.growth_period_end`.

For `CLAUDE.md`, under "LOE and patents" (after the paragraph on a cliff placed on its
day) and under "Medicare negotiated prices are in the base case" (after "A base that runs
past the day the price started already carries it for those months"):

- Where the first forecast year is the year its own filed periods imply (a growth rate
  struck on them, on a full-year base or a re-dated one), what happened on or before the
  last of those periods is in that year already, and the forecast is charged the rest
  (`forecast.level_end` inside `_build_one`).
  - A Medicare price in force from 1 January of that year cuts nothing more: the rate was
    struck on months that all carry it (`price_step.in_own_year`). Eliquis, Jardiance and
    Enbrel were cut 6.6% to 22% on a 2026 already at the new price.
  - A loss of exclusivity before the year leaves the year whole. One inside the periods is
    carried for the share of them that came after it, so a generic launched in the last of
    the nine months is still nearly all to come, and the value does not jump where the
    periods end. Revlimid's 2026 read 595mm against 1,380mm filed; it reads 1,345mm.
  - With no copy on the market the evidence is the year's own periods, read for how much
    of the fall they show (`forecast.shown_from`, `measured_share`): the cliff lands on the
    day that makes the curve show that much. Periods that did not fall have not seen it,
    and it lands when they end, on a level left whole (Krystexxa, Cresemba, Vyndaqel's US
    part before the December fix); periods that fell as far as the curve gives a cliff on
    its date have seen all of it (Bridion: -17% measured, -16.9% on the curve). The date
    moves with the rate and never jumps, so a line is never worth less for growing a
    little more. A fall in a full reported year is a cliff seen, as before.
  - A region with a date of its own is treated the same way; a region with none still
    takes the US date.
- Nothing changes for a rate from another year, for anything after the periods, or for a
  line built from patients.
- Measured on the 2026-12-26 book against the branch it builds on: 18 lines, 7 of 76
  values: AstraZeneca +1.1% (Farxiga), Bristol Myers +1.3%, Pfizer +4.4%, Merck +0.6%,
  Lilly +0.1%, Amgen +0.3%, Bayer +0.5%; the book +$10.7bn. The first forecast year is
  closer to the filed nine months and third quarter on 16 of the 18 and further on one
  (Yervoy, 0.4% either side); the gap to filed on those lines falls from $12.0bn to
  $4.8bn.
- Not changed, and still wrong where the filings show no fall: a patent date on a biologic
  nothing has copied is a certain cliff (Krystexxa), a dateless region takes the US date
  (Farxiga's emerging markets, 40% of the line), and a line whose growth row is last year
  over the year before is run down from its date whatever 2026's quarters show (Tyvaso).
