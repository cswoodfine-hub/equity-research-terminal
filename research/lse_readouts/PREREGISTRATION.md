# Pre-registration: readout studies on London Strategic Edge data

Written 4 December 2026, before any option-flow, implied-odds or drift result was computed.
The timing study (timing.py) was running when this was written; it measures when news
arrived, not any of the outcomes below. The panel (panel.py) was built: 221 events, 191
met, 30 missed. Nothing else had been looked at beyond the first readout-swing study
(docs/research/2026-12-04-readout-swings.md), whose figures are cited where they set an
expectation.

## The event clock (all studies)

Pre-news session: the last regular session that closed before the minute the price
jumped (timing.py), or before the book's day where no jump is found. Reaction session: the
first regular session that closed after the news. Abnormal return: the share's return
less XBI's over the same closes.

## 1. Event-only move and implied odds

- **Event-only move.** At the pre-news close, the at-the-money volatility of the last
  expiry before the news (E1) and the first after it (E2), each from the trades of that
  session (options flow), interpolated in strike around the share price, call and put
  averaged. The event variance is the book's own formula
  (`event_moves.priced_variance`): iv2²T2 − iv1²T1 − base·(T2 − T1), base the earlier
  expiry's rate. A window holding the company's results filing (10-Q, 10-K, 6-K, 20-F) is
  reported apart. Primary comparison: the event-only move against the absolute abnormal
  reaction (ratio, rank correlation), and the share of reactions beyond one and two
  event standard deviations.
- **Implied odds.** On E2's smile at the pre-news close, a two-outcome model: the share
  jumps up by u with probability q or down by d otherwise (q·e^u + (1 − q)·e^d = 1),
  then diffuses at σ. Fitted by least squares in implied volatility against the traded
  contracts, with at least six strikes from 0.6 to 1.6 times the price, and kept only
  where it fits better than one lognormal by a margin set below (an F-test at 5%). The
  standard error of q comes from resampling the contracts. q is a risk-neutral
  probability and not the real-world one; the comparison says so.
- **Primary test of the gates.** On events with a fitted q: Brier score and AUC of q
  against the outcome, beside the same for the book's base-rate odds (panel.py, base_p)
  and for a flat rate, with confidence intervals resampled by company. The hypothesis is
  that the market's q ranks outcomes better than the base rate (which ranked Phase 3
  outcomes at AUC 0.53 on 2026-11-23).

## 2. Option flow before the news (a leak diagnostic, not a trading rule)

The announcement day is not known in advance, so a rule that trades the five sessions
before it uses hindsight. This asks only whether option trading moved before the news,
which would show informed trading.

- Trades counted: premium of at least $5,000, contracts expiring within 60 days, from the
  options flow. Pre-window: the five sessions before the news. Baseline: sessions 25 to 6
  before.
- **H1 (direction).** The call share of premium in the pre-window less its baseline share
  is higher before met results than before missed ones. Test: AUC of that difference for
  met against missed, interval resampled by company; and its rank correlation with the
  signed abnormal reaction.
- **H2 (activity).** Total qualifying premium in the pre-window over its baseline daily
  rate is higher before news than in placebo windows: the same companies, five-session
  windows ending on days drawn at random at least 30 sessions from any panel event.
  Test: the event median ratio against the placebo distribution (permutation p).
- **H3 (size).** The same activity ratio ranks the absolute reaction. Test: rank
  correlation.
- An event needs options flow in both windows. Each of the three is one test; no other
  thresholds, windows or premium floors will be tried. If any is tried later, it is
  reported as searched.

## 3. The market's value of the drug

From the two-outcome fit, (e^u − e^d) is the gap between the share's value on success and
on failure, as a share of the price. Beside it: the book's gap where it recorded a gate
call before the event, and otherwise the gap in the book's current forecast of the asset
(per-share value if it passes less if it fails, over the price), labelled as current
and therefore not the book as it stood. A second, ex-post estimate: the abnormal reaction
over the probability the result resolved (1 − q for a met result, q for a miss). Output:
the assets ranked by the market's value against the book's.

## 4. Timing

Reported as measured: the session each announcement came in, and the days between the
book's date and the tape's.

## 5. History

For every event, and every pending catalyst due within 180 days with listed options, the
daily one standard deviation move to the first expiry after the event (the book's
`implied_moves` definition), kept in the local research store for backtests. Descriptive
only: how the priced move builds into an event.

## 6. Insider trades

Coverage only: for each company in the book, the first filing date London Strategic Edge
holds, against the SEC data sets already used. No new test is run unless the coverage
reaches before 2025 for enough companies to give an out-of-sample period.

## 7. Drift

The two rules registered in data/signals.csv on 2026-12-04 (readout_positive_drift and
readout_negative_drift), measured through backend/signal_test.measure at 21 sessions,
written first, so they need t of 2 by month and by company after costs, with both halves
on their side.

## Amendment, 4 December 2026, before any study 1 result

Found while writing implied.py, before any option data for study 1 was read. The book's
formula needs an expiry that is still alive at the measurement and expires before the
news; at the close just before a pre-market announcement there is none (the last one
expired at that close). So study 1's event-only move is measured two ways, both stated
here before results:

- **Primary, the book's formula:** measured at the last session from which the last
  expiry before the news is still at least one session from expiring, provided that is
  no more than ten sessions before the news; otherwise not measured.
- **Second, two expiries after the news:** at the pre-news close, the first two expiries
  after it, with the diffusive rate taken as flat between them:
  σ² = (iv3²T3 − iv2²T2)/(T3 − T2), event variance = iv2²T2 − σ²T2.

The comparisons in study 1 are reported for each. The F-test and the optimiser are written
in plain Python (no scipy in the project's environment): Nelder-Mead from a grid of
starting points, and the F distribution from the regularised incomplete beta function.

## Amendment, 4 December 2026, after study 1's fits were seen

Of 154 two-outcome fits, 55 beat one lognormal and only 10 of those have q inside 0.05 to
0.95; the rest sit at the bounds, a fit to ordinary skew rather than to a binary event. So
study 3's (e^u − e^d) is reported for the 10 interior fits only, and a second estimate is
added, chosen after seeing the fits and so reported as searched: the market's event-only
move (two expiries after; the book's formula where that is missing) divided by
sqrt(p(1 − p)), p the book's base-rate odds, which inverts the book's own statement of a
binary readout's move (event_moves: sd = |up − down|·sqrt(q(1 − q))).

## Registration, 4 December 2026: the book against the options on an event's size

Written at the analyst's request ("register idea 1 and backtest it after"), before any
straddle return or any comparison below was computed.

**The claim.** Where the book holds a readout to matter more, relative to what the options
price, than other readouts, the options under-price it; where it holds it to matter less,
they over-price it. The book's knowledge is in the ranking, not the level: its gate swings
are about a hundredth of the options' moves across the board (2026-12-04 study), so a level
rule would only say "sell volatility everywhere".

**Inputs, each as it stood before the news.**
- The market's event move m: the event-only move at the pre-news close (two expiries after;
  the book's formula where that is missing), study 1.
- The book's event move b: the model's move on the gate the book had recorded a call for
  before the news, as event_moves states it, |success − failure| / price · sqrt(p(1 − p)),
  from gate_calls. No other source of the book's view is used: the current forecast knows
  the outcome.

**The rule.** Rank the events by b / m. Buy an at-the-money straddle on the first expiry
after the news for the top third, sell one for the bottom third, nothing for the middle;
equal premium on each. Bought at the pre-news close at the price its at-the-money
volatility gives (Black-Scholes), held to expiry, settled on the share's close that day.
Return per event: payoff over premium less one, negated for a sale. Costs: a round trip of
10% of the premium, an assumption, since no option quotes are on file.

**The baseline.** The same straddle bought on every event in the panel, no signal.

**Passing.** The long-minus-short spread's mean net return above nought with t of 2 by
company, at least 30 events in the ranked thirds over at least 10 companies, both halves of
the period on its side. Events after 2026-12-04 are the forward record; until 30 of those
have fallen, a pass is a backtest only.

**Known before running.** The book's gate calls begin on 9 October 2026, so the backtest
can hold only the panel events since then with a gate call (nine when the panel was built).
That is below the minimum, and the result will say so; the rule's real test is forward.

## Registration, 5 December 2026: the market's odds on the book's pending readouts

Written at the analyst's request ("back out the market's own odds for each pending
readout"), before any option figure for a pending readout was read for this purpose.

**Inputs, as they stand on the last session on file.**
- The book's legs: the newest `gate_calls` row for each pending readout, its gap
  G = (per_share_success − per_share_failure) / price and its odds p (p_gate; where the row
  has none, the odds implied by its own legs, (pos_now − pos_failure) / (pos_success −
  pos_failure)).
- The market's event move m: the book's formula (`event_moves.priced_variance` shape:
  iv2²T2 − iv1²T1 − iv1²(T2 − T1)), E1 the last expiry before the earliest day the readout
  can fall on and E2 the first after the latest (a month date spans the month, a quarter
  the quarter); where E1 is missing, two expiries after (study 1's amendment). At-the-money
  volatility from each contract's daily Greeks, interpolated between the strikes either
  side of the close, call and put averaged. A window the company's next results are likely
  to fall in (91 days on from its last results, ±10) is flagged and reported apart.

**The inversion.** A readout that moves the share by (1 − q)G on success and −qG on
failure has a standard deviation of G·sqrt(q(1 − q)) (`event_moves`). So
q(1 − q) = (m / G)². Where m > G / 2 there is no solution: the options price more at stake
than the book's legs hold, and the readout is listed as "beyond the book's legs". Where
there is, the two roots are q and 1 − q; the one on the same side of a half as the book's
p is reported, and the ratio R = m / (G·sqrt(p(1 − p))) is reported beside it (R above 1:
the options price more uncertainty or more at stake than the book; R = 1: they agree).

**The forward test.** Each pending readout's q, R and p are written, dated, to
`STORE/pending_odds.ndjson`. When 30 have resolved (met or missed in the book's catalysts)
across at least 10 companies: the AUC of q against the outcome beside the AUC of p, and the
AUC of R for a miss. The hypothesis: where the options price more uncertainty than the
book's legs (R high), a miss is likelier. No backtest is possible: the book's legs exist
only from 9 October 2026, and the panel holds nine events since.

## Amendment, 5 December 2026: study 3 rerun with its three faults fixed

Written before the rerun. The five largest gaps of the first run were read against the
filings (docs/research/2026-12-05-options-and-science-studies.md) and four were not
evidence about the drug; the rerun fixes the three faults that read found, and is
reported as searched, since the first run's ranking had been seen.

1. **Benchmark by size.** The reaction is netted against PPH (large pharma) for a company
   worth $25bn or more at the pre-news close (latest diluted share count on file × close),
   and against XBI otherwise.
2. **New news only.** An event is dropped where the release's quote (the book's
   `trial_readouts`) reads as a repeat or not a readout (builds on / previously announced
   topline, will be / were presented, late-breaking, full / detailed / additional /
   pooled results or data, published in, an approval), or where the book holds an earlier
   readout of the same trial (NCT) or the same drug with the same outcome in the 365 days
   before.
3. **Sign.** A met readout whose size-netted reaction is nought or below is dropped.
4. **Results days, foreign filers.** The book holds 2024 and 2025 results dates for few
   foreign filers, so each 2026 results date is also projected back 364 and 728 days, and a
   reaction window within 7 days of one is set apart.

Output as before: the market's gap m / sqrt(p(1 − p)) against the book's current value of
the asset, ranked, with the ex-post gap (the size-netted reaction over 1 − p) beside it.

## Registration, 5 December 2026: does the book's stake, against the options, size the move?

Written before the comparison below was computed. The claim: the more the book holds at
stake in a readout relative to what the options priced, the larger the realised move
relative to what the options priced. Measured as the rank correlation of b / m with
|reaction| / m, m the market's event-only move (study 1), the reaction size-netted (study 3
rerun: PPH at $25bn and above, XBI below).

- **A, as the book stood.** b = |per_share_success − per_share_failure| / price ·
  sqrt(p(1 − p)) from the last gate call before the news (`book_gate_calls`). Possible only
  since 9 October 2026; too few to pass, reported as a count and a sign.
- **B, the book now (contaminated).** For met readouts only, b = the asset's current
  per-share value over the pre-news close · sqrt(p(1 − p)), p the base rate. The current
  book knows the result, so this is not a test of the book's foresight; it asks only
  whether the book's relative sizing of drugs carries information about the size of
  their readout moves. Passing: rank correlation above nought with its interval
  (resampling companies) above nought, at least 30 events on 10 companies.

Amendment the same day, after the first read and before any readout resolved: a zero or
negative event variance (the expiry after priced at or below the one before) is "no event
premium" and not measured; the first read had written 31 such rows as odds of 0 or 1. And
a small company's contract reports volatility only on days it trades, so each contract's
latest reading within the week is used, else the week's traded smile (study 1's reading).
The first read's ledger rows were replaced.
