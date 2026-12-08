# Readout swings: what the options priced, what the book priced, what happened

4 December 2026. Option data for past events: London Strategic Edge (personal-use
licence; the raw data is kept out of the book and the repository, only results are stated
here). Option data for pending events: the book's own `implied_moves`, read from
MarketData.

## The question

On 3 December Biogen rose 18.7% against XBI's 0.2% on its lupus results. The book had
priced a win on that gate at +$5.26 a share, about 2% of the price. Is that one miss, or
does the book size every readout far below what the market prices and does?

## What was measured

- **Events.** Every data readout the book resolved met or missed between July 2024 and 27
  November 2026, one per company per day: 78 events (64 met, 14 missed). Biogen's is after
  the book's last price (30 November) and is not in the set.
- **Actual move.** Prior close to the close of the day after the event, less XBI's move
  over the same days, so a release before the open and one after the close are both caught.
- **Ordinary move.** The median of the same two-day abnormal move over each stock's
  previous 130 trading days, so an event is read against its own stock's noise.
- **Options' priced move.** The at-the-money implied volatility on the last close before
  the event, to the first expiry after it, as one standard deviation (the book's own
  implied-move definition). 59 of the 78 events have it. It runs to the expiry, a median
  7 days, so it includes ordinary days and is an upper bound on the event alone.
- **The book's priced swing.** From the gate calls: the per-share change if the gate
  passes, if it fails, and the probability-weighted expected size of the move. Gate calls
  start on 9 October 2026, so past events have few; the pending events supply the rest.

## Findings

1. **Most readouts barely move the stock; a few move it enormously.** The median event
   move is 1.55 times an ordinary two-day move (met 1.37x, missed 2.85x). 38% of events
   move more than twice the ordinary amount and 13% more than four times. The tail is
   where the money is: Capricor +295%, Praxis +232%, PepGen +121% on met readouts.
2. **A "met" is usually priced in.** The median abnormal move on a met readout is -0.2%
   (mean +9.8%, carried by the tail). A miss is the larger surprise: median -3.5%.
3. **The options rank events and overprice the typical one.** Implied and actual moves are
   rank-correlated at 0.44. The median actual move is 0.45 of the options' priced move, and
   19% of events exceed it. They missed the largest surprise: Praxis priced about 13% and
   moved 232%.
4. **The book's swings are about 1% of the options'.** On the 36 pending events with both a
   gate call and an options read in the book's `implied_moves` (16 companies), the book's expected move has a median of
   0.13% of the price against 20% for the options (to their expiries, so an upper bound).
   The ratio's median is 0.007, its upper quartile 0.017, and no event reaches half. The
   two rank events at 0.15, barely related. On the six past events with a gate call, the
   book priced 0.0% to 0.4% for Lilly, Merck, Bristol and GSK, where the stocks moved
   between -2.5% and +5.3% net of XBI. PepGen is the exception the other way: +458% priced
   against +121% actual.

## What it means for the book

The gate swing is the change in one asset's risk-adjusted value when its gate settles. For
a large company that asset is a small part of the value, so the swing is near zero by
construction, while the market moves the whole company on a readout: read-through to the
mechanism and to other indications, a revised view of the pipeline, positioning. Biogen
shows the scale: the whole of litifilimab is $15.79 a share in the book if it succeeds,
and the market added $48.58 on a partial success.

So the gate's per-share swing is not a forecast of the price move and should not be read
as one. Three things would make the gap useful rather than misleading:

- **Show the options' priced move beside the book's swing** on each pending gate (the book
  already records it in `implied_moves`), and flag a gate whose swing is under a tenth of
  it. The flag says the market prices something about this readout that the book's model
  of the asset does not hold.
- **Read the market's implied asset value.** The options' move times the market value,
  over the probability gap the readout closes, is roughly what the market thinks the asset
  is worth. Set beside the book's rNPV it names the assets whose peak or scope the book
  most likely has too small (litifilimab's $2bn peak is the first candidate).
- **Rebuild the book's swing for the 59 past events** from the book as it stood the day
  before each (`lens_as_of`), which this study could not do from the gate calls alone,
  and test whether the book's swing explains any of the actual move once the options'
  move is known.

## Limits

- 78 events, 14 misses; the tail results rest on a handful of names.
- The options' move runs to the expiry, not the event day, so it overstates the event.
- 12 of the 59 options reads are from the last day the contracts traded before the prior
  close, not that close itself; 3 use one side of the straddle.
- The actual move is two days net of XBI, which catches the release whenever it lands but
  adds a day of noise.
- The book's own swings exist only since 9 October 2026: the comparison with the book is
  on pending events and six past ones.
