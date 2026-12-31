# What a share does on a readout, and how well it can be said beforehand

28 December 2026. The study behind `backend/readout_moves.py` and `data/readout_moves.csv`.

## Correction, 31 December 2026

The market caps of Structure's four rows were three times too high. Its US-listed share is three
ordinary shares, and the count they were worked out from is of ordinary shares. The register now
holds $2,744mm, $1,594mm, $2,097mm and $3,261mm. The other companies in it whose US share is not
one ordinary share were checked and are right.

The method is unchanged. On the corrected register its own test reads a little lower than the
figures below, which are left as they were written:

| 2021 to 2026 | As written below | Corrected |
| --- | --- | --- |
| Inside the 80% range, all 584 | 77.9% | 77.6% |
| Inside the 80% range, under $25bn | 80.0% | 79.5% |
| Middle width of a range, under $25bn | 83 points | 82 points |
| Widening of a pass range, under $25bn | 1.27 | 1.26 |

The average errors, the misses by third, the 75% at covered companies and the column for $25bn and
over are the same as printed. The 9.6% was not worked out again. The largest change to a range on
the calendar is Structure's own: a miss in Phase 3 goes from between -82% and +4% to between -91%
and +6%.

## The finding

The figure the terminal showed for a readout was the change in its own value a share when the odds
move, over the price. That is a statement about the model, not a forecast of the share. On the 38
results the calendar resolved from 9 October 2026, 21 single-outcome results had such a figure on
file from before the day: the median was 0.04% against a median actual move of 1.1%. At Allogene,
Cabaletta, PepGen and Viking it showed a fall of more than the whole price.

A range for a pass and a range for a miss, read from what similar shares did, holds up. On 584
results the method had not seen (2021 to 2026), 77.9% landed inside a range built to hold 80%. An
exact move cannot be predicted: what is known the day before explains 9.6% of the size at companies
under $25bn.

## The record

748 announcements, January 2017 to December 2026, that a Phase 2 or 3 study passed or missed, at
companies worth more than $100mm: 544 at 224 companies under $25bn, and 204 at 25 companies at or
over it (199 of those since 2024). Each row has its source, its label, the market cap and volatility
at the close before, and the move over two sessions, from that close to the close of the session
after the announcement, less XBI below $25bn and PPH at or above it.

| | Under $25bn | $25bn and over |
| --- | --- | --- |
| Results | 544 | 204 |
| Pass, mean and median | +15.2%, +2.8% | +0.4%, +0.1% |
| Miss, mean and median | -40.0%, -36.5% | -2.7%, -1.3% |
| Middle size of the move | 16.0% | 1.4% |
| Middle size on an ordinary two sessions | 2.7% | 1.0% |

- Under $25bn, 60% of shares rose on a pass and 40% fell. 11% fell by more than 20%.
- 93% fell on a miss.
- If the prices before the announcements were fair, they gave a pass a chance of 73% (95% interval
  66% to 80%). 74% passed. The record holds announced results only, so this is not a base rate for
  a trial: a study stopped early or dropped without an announcement is not in it.

## The method

- Passes and misses are fitted apart, and so are companies under and over $25bn.
- The size of a move is a ridge regression of the log of its absolute value. Under $25bn the inputs
  are the market cap, the volatility of the last 21 sessions, the number of drugs in Phase 2 and 3,
  sales against market cap, and whether the study is a Phase 3. At or over $25bn they are the
  volatility and the market cap.
- The shape is the percentiles of the past moves, each over its own predicted size.
- The ranges are widened (by 1.27 for a pass and 1.16 for a miss under $25bn) until, over past years
  each predicted from the years before it, eight in ten held.
- A range runs from the 10th to the 90th percentile and the middle figure is the median.

`readout_moves.evaluate` repeats the test from the register, and the pages print its answer.

## The test, each year predicted from the years before it

| 2021 to 2026 | Under $25bn | $25bn and over |
| --- | --- | --- |
| Results tested | 414 | 170 |
| Inside the 80% range | 80.0% | 72.9% |
| Middle width of a range | 83 points | 5.5 points |
| Middle size predicted | 17% | 1.4% |
| Middle size that happened | 16% | 1.4% |

- It improves the size of a miss. On 109 misses under $25bn the average error was 23.0 points
  against 28.6 for one fixed range. By thirds, the worst predicted median was -62% and the actual
  -66%, then -36% against -16%, then -18% against -17%: the middle third was predicted too deep.
- It does not improve the size of a pass: 28.3 points against 28.2 on 305 passes.
- A range made from the share's ordinary volatility alone held 29% of moves under $25bn.
- At companies the terminal covers under $25bn it was tested on 89 results, 10 of them misses, and
  75% held. That is thin.
- At or over $25bn the range is a little too narrow: 73% held against the 80% intended.

## The options record

`implied_moves` held 1,953 rows on 28 December 2026. 1,815 of them were for a date that is only the
registry's primary completion. For those the chain was often read at an expiry that had nothing to
do with the result: the middle one was 134 sessions out, and 44% gave an event move of nil.

A result comes a median 59 days after the completion date. 78% have come by 60 days after it and
92% by 120. So the record now looks for an expiry from 60 days after a registry date, and leaves out
extension, follow-up and safety studies and registry-dated studies at companies of $25bn and over,
where a result barely shows in the options. On 28 December that takes the calendar from 215 events
and 189 chains to 87 events and 62 chains at 36 companies.

Rows already recorded are kept. A read older than 45 days, or of an expiry that would now be passed
over, is not shown. On the seven results with a usable read from before the day, the options had
priced a median 5.3% and the shares moved 0.6%. Seven is too few to conclude anything, and pages
print the count. The move the options price comes with no direction and covers a pass and a miss
together, so it stands beside the ranges and does not set them.

## What it does not do

- The labels were read once, by Claude, and not read again by a person. 116 passes rest on the
  company's own word that the result was positive, not on a stated endpoint.
- It says nothing about how good a pass is. A study can meet its endpoint and disappoint, which is
  why four small companies in ten fell on one.
- A secondary share sale announced with the result is inside the move.
- A company under $100mm gets no range: the record holds none so small.
- Prices are Yahoo's closes. A company that was bought or delisted, and whose prices Yahoo no longer
  serves, is missing.
- Nothing here depends on the model's valuations, and nothing in a valuation reads it.
