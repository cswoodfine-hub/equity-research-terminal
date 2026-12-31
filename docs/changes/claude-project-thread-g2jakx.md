# Figures read in the wrong share unit (claude/project-thread-g2jakx)

Label: facts. The owner asked whether the fault found in GSK's broker targets was anywhere else,
and for it to be fixed. It was in four places, one of them a company's own value.

Measured on the book published on 31 December 2026 at 06:28 UTC, all 76 companies valued before
and after. **One value moves: Structure Therapeutics (GPCR), $16.81 to $50.44 a US-listed share.**
The other 75 are the same figure for figure, and so are their ratings.

## Structure's own value

- **The fault.** One US-listed share of Structure is three ordinary shares (8-K
  0001104659-26-057226, 7 May 2026; its 10-Q 0001104659-26-124503 states 1,538,462 listed shares as
  4,615,386 ordinary ones). `adr_ratios` had no row for it, and no row reads as one for one, so the
  value was per ordinary share and stood beside a price for three. 086 put the same fault right for
  Legend and 133 for Adaptimmune.
- **Why no check caught it.** The check that every foreign issuer has a ratio reads
  `is_foreign_private_issuer`, and Structure files as a US company. It now reads the share class in
  `data/cusips.csv` too, so a company listed there as a depositary share with no ratio fails
  `tests/test_analytics.py`.
- **The options.** `forecast_view.award_overhang` left out any company whose ratio is not one,
  because its strike was per ordinary share. It now puts the options, the units and the strike in
  US-listed shares, so Structure's options are counted as they were. Of the 76 only Structure is
  affected: Legend has no options on file and Adaptimmune's are from 2018.

| GPCR | Before | Now |
|---|---|---|
| Value of the equity | $3,831mm | $3,831mm |
| Shares it is divided by | 227.87mm | 75.96mm |
| Value a US-listed share | $16.81 | $50.44 |
| Market value on Comps | $4,025mm | $1,342mm |
| Enterprise value on Comps | $2,785mm | $102mm |
| Model's own call, recorded and not shown | Hold | Strong buy |
| Call shown | Not rated (Tier 3) | Not rated (Tier 3) |

- **An outside check.** Investing.com gives Structure a market value of $1.34bn and 71.59mm shares
  (read 31 December 2026), which are the book's new figures.
- **What this does not say.** The assumptions behind the value are as they were. It rests on one
  drug, aleniglipron, in Phase 3, and on $1.24bn of net cash. The December audit graded it Tier 3.
- **argenx and Autolus** are depositary shares of one ordinary share each. No row reads as one for
  one, so they were right. Each has a row now, so a depositary share with none is always a fault.
- **Holders.** The share of the company that 13F filers hold was blank for these three and now
  reads 94.7% for Structure, 45.6% for argenx and 49.7% for Autolus.

## Broker targets set for a London or a Paris share

- **The fault.** Nasdaq's feed gives a company one mean target with its low and high, all
  labelled "per US-listed share". A target a broker sets for the home share goes into that mean
  turned into dollars but not multiplied by the home shares in one US-listed share. Bank of
  America's 1,900p on GSK went in as $24.38. One US-listed share is two London shares, so it is
  worth $48.75.
- **Where it is.** Every target and earnings estimate on file from this feed was checked: 571
  targets of 72 companies. Only GSK (12 rows, from 3 December) and Sanofi (17 rows, from
  26 November) mix units. AstraZeneca's and Novo's targets are converted too and are right,
  because one US-listed share is one home share. No earnings estimate mixes units.
- **Sanofi's was only half hidden.** `data/target_mixed_units.csv` told readers to leave it out,
  and each reader had to ask. `/companies/{ticker}/street` did not, so the pages that read it
  (Price, Forecast, Trading, Ask) showed $86.45.

| Newest row, 17 December | Mean before | Mean now | Range before | Range now |
|---|---|---|---|---|
| GSK | $43.16 | $51.28 | $24.38 to $55.90 | $48.75 to $55.90 |
| Sanofi | $86.45, or none | $61.72 | $57.00 to $134.43 | $56.46 to $67.22 |

- **How each target's unit is proved.** `data/target_units.csv` replaces the old register and
  lists the targets behind the two means, each with its evidence. A row is restated only where
  the targets listed for its day give back the feed's own mean, low and high to the cent, at one
  exchange rate read from the feed's own figures. All 29 rows pass. The rates are within 0.65%
  of the ECB's for the day.
- **One reader.** `consensus.target_reader` is the only way to a target now, and
  `consensus.latest` goes through it, so a new page cannot miss the rule. The stored rows stay as
  the feed gave them, and the note beside a restated figure gives the feed's own mean.
- **What else it corrects.** GSK's target history read as a cut from $57.95 to $43.16 and is one
  to $51.28. The street table read GSK as "book above, street below" the price and now reads
  "both above the price".
- **The guard.** A mean that mixes units and is not proved is shown nowhere: the Price tab says
  why, the daily run's notes name the company, and `/book/data` counts it in a new tile, "broker
  targets in one share unit" (72 of 72 today).
- **What it asks for.** When a broker moves a GSK or Sanofi target, the new mean will not match
  the list, and that company shows no target until the row is added. Nasdaq's feed last answered
  on 17 December, so this will happen when it answers again.

## The Strategy lab's market value filter

`lab_blocks.diluted_shares` multiplied a count of ordinary shares by the price of a US-listed
share. Seven companies were wrong: Roche ($47bn, now $378bn), Bayer ($14bn, now $58bn), Sanofi
($65bn, now $130bn), GSK ($200bn, now $100bn), Legend, Structure and Adaptimmune. None changes
size band today and no saved rule uses the filter.

## Structure in the record of past readouts

Structure's four market caps in `data/readout_moves.csv` were three times too high. The other
companies in the record whose US share is not one ordinary share were checked and are right. The
ranges shown for a readout move a little for 70 of the 76 companies. Structure's own is the largest
change: a miss in Phase 3 goes from between -82% and +4% to between -91% and +6%. Elsewhere the
largest is Sana's best case on a pass in Phase 2, +212% to +202%. The method's own test holds 77.6%
of results where it held 77.9%. No valuation reads these ranges. The study's note carries the
correction.

## After it is live

- The code and the ratio are live at the update. A page that reads recorded calls (Structure's fair
  value line on the Price tab, Universe, the Strategy lab's gates) keeps $16.81 until the next
  06:00 refresh, and the line then steps up. The 41 calls recorded for Structure from 31 October
  2026 stay as they were written.

## Known and left alone

- The feed's earnings estimates for Structure are per ordinary share, as its reported loss is. They
  are shown on Trading and Comps, and nothing is worked out from them.
- The street table shows a foreign filer's reported earnings per share in its home currency and per
  home share beside a dollar estimate per US-listed share (GSK: £1.39 for 2025, $4.76 for 2026) and
  does not say so.
- The feed carries few brokers: three for GSK, where MarketScreener's list of 20 December had 23 at
  £21.35 on average, about $54 a US-listed share.
- The test portfolio of 7 December (`research/edge`) used GSK's target of 3 November, before the
  mix, and left Sanofi's out.
