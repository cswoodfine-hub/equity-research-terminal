# Pre-registration: scoring the book's odds and value calls against the market

Written 7 December 2026, before any score below was computed. This is steps 1 and 2 of the
plan in `reports/Quant methods for biopharma valuation.md` (sequenced plan, B1, B3, B4, A4).
Nothing in this file changes a value, an odds figure or an assumption in the book.

Known before writing, so not a finding of this work:

- The first edge test (2026-11-23) put the book's Phase 3 gate rate at AUC 0.53 and Brier
  0.2095 against 0.2061 for a flat rate, on 169 Phase 3 readouts with the reader's
  positive or negative sign as the label.
- The live record: 10 signed readouts since the call log began (2026-10-09) had a gate on
  the same drug recorded before them, and all 10 were positive (`gate_calibration.build`,
  counted on 7 December before any scoring). A sample with no negatives cannot be scored
  for discrimination.
- The options price a bigger move than the book's legs allow on 59 of 62 pending readouts,
  and the market's value of a drug at readout is a median 4.4 times the book's.

## The success label (A4)

Every past score used the reader's sign (`trial_readouts.outcome`). The label from here is
**primary endpoint met**, read from the result sentence the reader stored verbatim
(`trial_readouts.quote`, with `endpoint` where filled), by the rules in
`research/edge/labels.py`, fixed today:

1. **Missed** where the sentence says a primary endpoint was not met: "did not meet",
   "failed to meet", "not met", "did not achieve", "failed to achieve", "did not reach",
   "missed", or "not statistically significant", within the same sentence as "primary".
   Checked first.
2. **Met** where the sentence says a primary (co-primary, dual-primary) endpoint was met or
   achieved, or reports a statistically significant result on it, with none of the rule 1
   phrases present.
3. **Unclear** otherwise ("positive topline results", a secondary or safety endpoint, no
   mention of the primary). Unclear events carry no label in the primary analysis and are
   counted.
4. **Conflict** where the rules say met and the reader said negative, or missed and the
   reader said positive. Excluded and listed by name.

Sensitivity S1 scores the same forecasts with the reader's sign on every signed event, so
the effect of the label change is visible.

## Events

- **Population P3 (primary):** signed Phase 3 readouts (`trial_readouts`, phase 3, outcome
  positive or negative) from 1 January 2024, folded exactly as `gate_calibration.build`
  folds them (one company, news anchor and drug name is one event).
- **Population P2 (secondary):** the same for Phase 2, scored and reported apart.
- **Population L (live):** the events of P3 and P2 that `gate_calibration.build` finds
  "priced": a gate call on the same drug dated before the readout.

## Forecasts compared, each on the same events

- **F0, flat.** The out-of-sample flat rate: the label's mean over all earlier events in
  the population (strictly before the event's date), from the 21st event on; the first 20
  events are scored only by forecasts that exist for them and reported apart. The in-sample
  mean is the uncertainty term of the decompositions.
- **F1, the book's base rate, replayed.** The gate rate the book's own method gives the
  event's gate (Phase 3 to filing for P3, Phase 2 to Phase 3 for P2): the area row of
  `data/pos_transitions.csv` as `pos_granular._area_chain` reads it, and the geometric mean with
  every cut the asset qualifies for (`pos_granular._cuts`, `_split`). The asset is matched
  by company and drug name (`gate_calibration.same_drug`); an unmatched event takes the
  all-indications row. Asset attributes (area, modality, prevalence) are today's: a known
  hindsight risk, small because none of them is set by a trial's result.
- **F2, the book's live odds.** `p_gate` from the gate call `gate_calibration` matches
  (population L only).
- **F3, the market's priced odds, from the tape.** For a two-outcome event with zero
  expected abnormal return, q = |d| / (u + |d|), where u and d are the abnormal returns on
  success and failure. One leg is the event's own reaction (`after_1d` against XBI, as
  `gate_calibration` measures it, from the book's daily closes); the other is the median
  reaction of the opposite sign among other companies' events in the same population
  (leave-company-out). A reaction of the wrong sign is floored at 0.1% in the right
  direction. F3 uses the realised reaction, so it is an ex-post estimate of what the market
  had priced, not a forecast available beforehand; it answers "did the market know more",
  not "could this be traded".
- **F4, the market's odds on the book's legs.** p = (P − V_fail) / (V_success − V_fail),
  with P the call's price and V the company's value a share under each leg (the model
  call's value, less the asset's risked value, plus the leg). Population L only, reported
  raw, with the count outside 0 to 1.

No LSE data enters any of these: reactions come from the book's own daily closes.

## Scores (B1)

On each forecast, with probabilities clipped to 0.01 to 0.99 for the log score only:

- Brier score, and Brier skill against F0.
- Log loss.
- Murphy decomposition on five equal-count bins: reliability, resolution, uncertainty.
- CORP decomposition (Dimitriadis, Gneiting and Jordan 2021): isotonic recalibration by
  pool-adjacent-violators; miscalibration = Brier(p) − Brier(isotonic), discrimination =
  Brier(flat) − Brier(isotonic), uncertainty.
- Calibration intercept and slope from a logistic recalibration of the outcome on logit(p).
- AUC, with a 95% interval from 2,000 resamples of companies (seed 20261207).
- Loss differentials: F1 against F0, F1 against F3. Mean difference in Brier with a
  company-clustered standard error and its t.
- **Encompassing regression:** outcome on logit(F1) and logit(F3) together, logistic, with
  company-clustered standard errors. Market term significant and book term not: the book
  is missing what the market knows. Book term only: edge. Both: complementary.

## Thresholds and what this is

This run is the **before-state**, frozen in `research/edge/baseline_2026-12-07.json`. It
claims no edge whatever it shows. Every later change to the odds or the legs is scored
against it on events after 7 December 2026 only.

- A difference counts only at |t| > 3 on the company-clustered loss differential.
- **Forward looks (B1):** at 50, 100 and 150 resolved gates after 7 December 2026. The
  interim looks need |t| > 4, the last |t| > 3.
- **Kill rule:** if the Brier skill of the book's live gate odds against F3 is at or below
  zero after 100 forward resolved gates, the gate odds are not presented as an edge
  anywhere in the book, and odds work stops in favour of sizing.

## The value call (B3), registered now, first read in October 2028

Each month end from November 2026: the Spearman correlation across companies between the
model call's (value / price − 1) and the next month's return less XBI's, from
`model_calls` and the book's closes. The statistic is the mean monthly correlation with a
t from the monthly series (Fama-MacBeth). The placebo is date-matched: the same months,
values permuted across companies, 1,000 times. First read at 24 months, needing t > 3.
The 12-month cross-section of late 2027 is one draw and is reported as one.

## The searched register (B4)

`research/edge/register.csv` lists every variant the book has tried, from the record, with
its date, family, metric, result and status. From today a variant is added before it is
measured (`written_first`) or, where found while looking at results, added the same day as
`searched`. Each family's count is the effective number of tries a surviving result in that
family is weighed against. Under the null, the best of N independent tries reaches about
1.2 standard errors at N = 5, 1.9 at N = 20 and 2.5 at N = 100.

## Amendment, 7 December 2026, after reading the labels and before any forecast was scored

The rules were run over the 228 signed readouts from 2024 to see what they labelled; no
forecast had been computed. Two faults were found and fixed in `labels.py`:

- Rule 1 missed four ways of saying a primary endpoint failed: "neither", "unable to
  meet", "unlikely to meet" and "futility". "Neither study achieved statistical
  significance against the primary endpoints" read as a conflict; an IDMC futility stop
  read as unclear. Both phrases now count as missed, as do "non-statistically
  significant" results.
- Sentences were split at semicolons, which cut "(bpm; nominal p=0.0007)" away from the
  "(primary endpoint)" it reports. Sentences now split only at a full stop followed by a
  capital.

After the fix, before folding: Phase 3, 114 met, 24 missed, 58 unclear; Phase 2, 35 met,
1 missed, 7 unclear; no conflicts. Phase 2 has one miss, so population P2 is described,
not scored.

# Step 3: the legs (A1), registered 7 December 2026 before any figure below was computed

Known before writing: the options' move exceeds half the book's gap on 59 of 62 pending
readouts (LSE options, 5 December); the book's legs put no market probability inside 0 to 1
on any of 10 live readouts (step 2). Not yet computed: anything on the MarketData record.

## Events

Every pending catalyst in the newest day of the committed gate record
(`data/history/gate_calls.ndjson`) that has a read in the committed options record
(`data/history/implied_moves.ndjson`), the newest read a catalyst. One row a catalyst.
Options from the book's own MarketData record only; no LSE data.

## Figures, one a readout

- **m**, the options' event-only move: one standard deviation of the event alone, the
  expiry's variance less the share's ordinary variance to it (`implied_record.event_only`,
  130 closes of the book's own series). Events where m is nil or unreadable are counted
  and left out of the ratios.
- **q**, the book's odds: the call's `p_gate`, else its `pos_now`, clipped to 0.05 to 0.95.
- **G_mkt = m / √(q(1 − q))**, the gap between success and failure the options imply at
  the book's odds. Sensitivity: q = 0.5, the smallest gap any odds allow (2m).
- **G_book = (per-share value on success − on failure) / price**, from the same call.
- **The leg-error ratio R = G_mkt / G_book.** Reported as a median with its interquartile
  range, the share above 1, 2 and 10, and by engine (pharma, biotech, cell and gene).
- **Market-sized legs:** up = (1 − q)·G_mkt, down = −q·G_mkt, the split that gives the
  event a zero expected abnormal move at the book's odds. The book's own legs, (success
  value − value now) / price and (failure value − value now) / price, are kept beside them
  as a separate forecast, unchanged.
- **Tape legs by company type:** the median one-session abnormal reaction against XBI
  (`gate_calibration`'s reaction, the book's own closes) of signed readouts since 2024, by
  engine and sign, with counts. A cell under 8 events takes the pooled median for its sign.

## The ledger

`research/edge/legs_ledger.ndjson`, append-only, one row a readout a run: the date, the
catalyst, every figure above, and both leg sets. Nothing is written to the book.

## The forward test (registered now, scored at 30 resolved readouts)

For each readout that resolves after 7 December 2026 with a reaction on file: the absolute
error of the realised one-session abnormal reaction against the leg that happened, for the
book's legs, the market-sized legs and the tape legs. Paired differences in absolute error,
company-clustered; a leg set is better only at |t| > 3. Read at 30 resolved readouts from at
least 10 companies.

## Amendment, 7 December 2026, after the registered step 3 figures were seen

The registered run gave a median leg-error ratio of 65 on 52 readouts (pharma 118, biotech
9). A big pharma option that spans a results day carries that day's variance, which the
event-only subtraction (ordinary days only) does not remove, so the pharma figure may be
inflated. Two robustness checks are added, reported beside the registered figures and not
in place of them:

- **R1, clean windows:** the ratio on reads whose span from the read to the expiry holds no
  projected results day. A projected day is any results day of the last 400 days (Nasdaq's
  reported date, or a 10-Q, 10-K or 20-F filing) moved forward 364 days.
- **R2, the tape's gap:** the ratio of the tape legs' gap for the company's type (up less
  down) to the book's gap, a gap measured from what readouts have done rather than from
  options.

# Step 4: the gaps (B2, A2, A3), registered 7 December 2026 before any figure below was computed

Known before writing: the model call of the newest day puts 17 companies 30% or more from
their price; `breakpoints.company` solves every lever alone for the price (seen on GSK
only, to learn its output). The 4.4x readout ratio comes from study 3 rerun
(`research/lse_readouts/values_v2.py`, 18 assets, 13 companies).

## 4a. The reverse solve (B2)

- **Names:** every company `breakpoints.company` values today whose equity a share is 30%
  or more above or below its last close.
- **For each:** every lever `breakpoints` solves (company: one shift on every discount
  rate, one on every growth fade, one scale on every ceiling, launch productivity;
  product and line: discount rate, growth, fade, ceiling, LOE year, first-year erosion,
  peak uptake, price, persistence, probability), with the value at which, moved alone,
  equity meets the price.
- **Plausible** where the break value sits within reach of the evidence: a discount rate
  (company or product) within 2 points of the model's; a probability at or below 0.95; any
  other lever within 2.5 of `breakpoints`' own distance units (half the model's value for
  a rate, price or scale; five years for a date). Fixed now, not tuned to the results.
- **A gap is named** by its plausible levers, nearest first. A gap with none is "joint or
  mispricing": no single input explains it.
- **Read across names:** the count of names each lever family explains, split by the
  direction of the gap. One family explaining most gaps in one direction is a systematic
  model error, not a set of mispricings.
- **Reference class beside it:** where `street` holds consensus revenue for the next
  fiscal years, the model's revenue over consensus, as the check on any revenue lever.

## 4b. Indication options and mean peaks (A2, A3), applied to the book's side of study 3

No parameter is fitted on study 3's readouts.

- **A3, mean over median peak:** every asset's gap times 1.3 and, as the upper case, 1.65,
  the derived band in the report (a lognormal peak error of the spread consensus errors
  imply). The factor is applied to the book's gap, not to the market's.
- **A2, indication options:** for each asset, its indications on file in Phase 2 or 3 with
  no assumptions of their own (the model values none of them), each taken at the size of
  the asset's modelled value times the published chain from its phase to approval for the
  asset's area. The asset's gap is scaled by 1 plus the sum. Equal size is a stated
  assumption: an expansion is often smaller than the lead.
- **Measured:** the median market-over-book ratio by asset, before and after A3, A2 and
  both, against the plan's target band of 1.5 to 2.
- **Held out:** the same overlays are logged on every readout that resolves after
  7 December 2026 and read with the step 3 forward test at 30 readouts. Study 3's 18
  assets were seen before the overlays were chosen, so they are the first read, not the
  test.

## Correction, 7 December 2026, step 4a, before the names were read across

`breakpoints` ranks a price lever's distance in $mm with a floor of 0.01, so a doubled or
tripled net price per patient read as near. The registered rule is "half the model's
value" for a price; `reverse_solve.plausible` now applies it to net and list prices as
written, and the saved solves were re-scored (`--rescore`). Two names lost their only
plausible input (VKTX, NAMS). No rule was changed.

# Step 5: readout-specific odds in shadow mode (A5, A6, A7), registered 7 December 2026

Written before any shadow probability below was computed. Known before writing: the
newest gate record (4 December) holds 257 pending gates (154 Phase 3 to filing, 47 Phase 2
to 3, 2 filing to approval, 54 on stated legs, most of them FDA decisions); 115 name their
deciding trial; the registry model of `research/pos_science` (A2 label) has logged odds on
112 of the book's pending trials (5 December); the Phase 2 to Phase 3 link failed out of
time (AUC 0.53, 2019 to 2023), so A5 is expected to add little.

Nothing here changes the book. Every forecaster is logged with its date, before the
readout, beside the book's own odds, in `research/edge/shadow_ledger.ndjson`.

## The forecasters

- **S0, the book recalibrated (A4).** expit(0.939 + 1.669 · logit(p)), the step 2 fit of
  the label on the book's Phase 3 rate, applied to the gate's live odds (p_gate, else
  pos_now). Phase 3 gates only.
- **S1, trial-specific Phase 3 odds (A5).** For a Phase 3 gate naming its trial: the
  drug's Phase 2 trial with posted results and the largest enrolment
  (`pos/phase2_links.json`, drugs matched by name to the trial's experimental drugs). Its
  z is shrunk by 1/1.7 (van Zwet's exaggeration of a just-significant result), carried
  to the Phase 3's enrolment, and turned into the chance the Phase 3 meets its primary
  endpoint at one-sided 0.025:
  Φ((s·z2·√(n3/n2) − 1.96) / √(1 + s²·n3/n2)), s = 1/1.7. No link: no S1.
- **S2, regulatory state (A6).** For an FDA decision gate: the first-cycle approval
  chance, the book's odds times 0.50 / 0.735 (Sacks 2014: 50% first-cycle, 73.5%
  eventual); after a complete response on the same asset, a resubmission at 0.47 (the
  share of first-cycle failures eventually approved in the same counts). A positive
  advisory committee vote would set 0.97 and a negative 0.33 (Daval 2023); the book holds
  no votes, so those states are registered and unused until it does.
- **S3, the registry feature model (A7).** The newest `pos/shadow.ndjson` prediction for
  the gate's trial, model `a2`, recalibrated (`p_model_recalibrated`). It predicts the
  first comparison against control meeting its primary endpoint.
- **Beside them:** the book's live odds and the flat rate (82.4%, the met share of
  primary-labelled Phase 3 readouts before today, from step 2).

## Scoring (registered now)

- **Phase 3 gates:** label "primary endpoint met" (`labels.py` on the readout's quote).
  **FDA decisions:** approved on the decision (the catalyst resolved met).
- Each forecaster against the book's live odds and the flat rate on the readouts it
  covers that resolve after 7 December 2026: Brier, log loss, AUC, CORP, and the
  company-clustered loss differential.
- Looks at 50, 100 and 150 resolved Phase 3 readouts; |t| > 4 at the first two, > 3 at the
  last. A forecaster that is not better than the book's live odds at the last look is not
  adopted.

# Step 6: the lenses (A8, A9, A10, B5), registered 7 December 2026 before any figure below

Each lens is a forecaster of its own: a value per company (or a flag) logged dated in
`research/edge/lenses_ledger.ndjson`, and scored exactly as the value call is in B3
(monthly Spearman of value over price less one against the next month's return less XBI's,
Fama-MacBeth t, date-matched permutation placebo, first read October 2028, t > 3). The
book's own value is logged beside each. Nothing in the book changes.

Known before writing: `data/erosion_defaults.csv` already holds measured first-year
erosion (oral small molecules 0.71 from 134 brands' Part D cost; biologics 0.25 from nine
biosimilar cliffs), and some seeds state their own older convention (relutrigine's 0.60).

- **L1, erosion at the measured curve (A8).** Every asset whose modality is a small
  molecule or a biologic revalued with the measured default row for its modality
  (first-year, decay, late decay and its year), replacing any value its seed states. The
  funnel recalibration against CMS treated counts is not built in this step: Part D counts
  only Medicare patients and the book holds no patient series for most marketed products,
  so a comparison would measure coverage, not the funnel.
- **L2, discount rates capped at an industry beta (A9).** Each product's and line's rate
  replaced by the lower of its own and the rate an industry beta of 0.9 gives on the same
  risk-free rate, equity premium, debt weight, cost of debt and tax (Thakor and Lo: the
  sector's beta about 0.7 to 0.9; clinical risk sits in the odds, not the rate).
- **L3, the cash floor (A10).** For a clinical-stage company in dollars: the larger of the
  book's value and the realisable cash a share, net cash less one year's trailing burn,
  floored at nil. **The takeover lens is not built:** no verified base rate for the chance
  of a bid was found (the research gives premia, not frequencies), and the book's
  `takeover_fit` signal has no event source yet. It is registered as waiting on both.
- **L4, the positioning flag (B5).** Per company: +1 where an officer bought shares in the
  open market (Form 4 code P) in the last 90 days; −1 where days to cover in the newest
  FINRA short interest sits in the universe's top fifth; the sum is the flag, and the parts
  are logged. Specialist ownership is not in the flag: it needs a list of specialist funds,
  which would be a judgement made today; it is registered as waiting on a sourced list.
  Scored as a conditioning variable on B3: the value gap's rank correlation within flagged
  and unflagged names.

## Correction, 7 December 2026, step 6, after the first run and before any lens was read

A recompute with nothing changed returns Sanofi at $72.61 against its stated $55.80 (the
recompute path does not carry the pending Insmed price; no other company differs). Each
lens is now read against its own no-change rerun, logged as `recompute_base`. The first
run's ledger lines, written minutes earlier on the same day and never read, were replaced.

## Correction, 7 December 2026, step 6, the book fixed

The fault named above is fixed in the book: `breakpoints.Book` now takes the price of a
deal agreed and not closed off the equity, as the company sum does, so Sanofi's no-change
recompute reads $55.80 (test: `test_every_trial_on_the_book_takes_the_price_off_too`).
The 7 December ledger lines stay as written. For Sanofi on that day, where a lens level is
wanted rather than its change, it is read as the lens over `recompute_base` times `book`;
from the next run `recompute_base` and `book` agree for every company.

# Step 7: the monthly value call (B3), mechanics registered 7 December 2026

B3 above fixed the statistic, the placebo and the read. This fixes how each month is
built, written before any month was computed. Nothing in the book changes.

- **The month end** is the last calendar day of the month; the first is 30 November 2026.
- **The call** for a company is its newest row in the committed call record
  (`data/history/model_calls.ndjson` on `origin/main`, else the working copy) dated on or
  before the month end and no more than 7 days before it. One row a company and day; a
  scheduled row wins over any other.
- **The value gap** is `fair_value` over the call's price, less one. The price is the
  settled close of the call's `price_date` where the book's daily series has moved past
  it (`price_record.settled_close`), else the recorded price.
- **The return** is the company's close on or before the next month end over its close on
  or before this month end, less XBI's over the same two days (`benchmark_series`). Each
  close must fall within 5 days of its month end; a company without both is left out of
  that month and counted.
- **A month counts** with at least 10 companies. The pairs are frozen once written to
  `research/edge/value_call_ledger.ndjson`, one line a month and forecaster, with each
  company's gap and return; a month is written only once its next month end has passed
  and never rewritten.
- **The lenses (step 6)** are logged the same way from `research/edge/lenses_ledger.ndjson`:
  each company's newest lens row within the same 7 days, the lens value read as lens over
  `recompute_base` times `book` (a lens that does not move a company is the book), over the
  row's close. L1, L2 and L3 are forecasters; L4 splits the book's month into flagged
  (flag not nil) and unflagged names, each needing 10.
- **Blind until the read.** The script writes the months and reports only how many are
  logged and their sizes. It computes no correlation before 31 October 2028; on that day
  it reads every month whose return has ended (November 2026 to September 2028, 23
  months): the mean monthly Spearman, its Fama-MacBeth t, and the placebo (the gaps
  permuted across companies within each month, 1,000 times, seed 20261207), one-sided
  p as (1 + permutations at or above) / 1,001. Adopted only with t > 3 and p < 0.01.
- **The 12-month draw** is opened on 1 December 2027: the 30 November 2026 calls against
  each company's return to 30 November 2027 less XBI's, one Spearman, reported as one draw.
- **Cohorts** (pharma, biotech, cell and gene) are reported beside the pooled read and are
  not tests.

Known before writing, and the limit of the blind: the book's track record
(`call_log.score`, the Track record view and `lens_track_record`) has shown a daily
information coefficient of the same calls at 1, 3, 6 and 12 months since October 2026, and
keeps showing it. The monthly series here is a different cut of the same calls, so it is
blind only in that this script computes nothing early; the daily figure is not a read of
this test and is not cited as one.

## Amendment, 7 December 2026, how the ledgers are kept from now on (no result read)

Written when the logging was put on a daily schedule, before any forward result.

- **The record is `main`'s.** Steps 3 to 5 and 7 read `data/history` as `origin/main`
  holds it (`ledger_io.history`), since this checkout's working branch can sit days
  behind the scheduled run's commits. Today's first rows were logged from the working
  copy's 4 December record.
- **A row stands until a later one replaces it.** From the second run on, the step 3, 4
  and 5 ledgers write a row only for a gate not yet on them or whose figures changed;
  step 3 compares the market's read date, the book's odds and their source, the gate and
  its date, since its legs are fractions of the day's price and move daily. A gate's
  forecast on any day is its newest row on or before that day.
- **Step 5 scores the forecast in force.** Each resolved gate is scored on its newest row
  logged before the day of its result, not its first row.
- **Step 6's lenses are logged in the last seven days of each month only**, the window
  step 7 reads them in, and only on a book whose newest close is at most four days old.
- The runner is `research/edge/daily_log.py`. A day it does not run is a day with no
  new rows, never a backfilled one.

# Step 9: what the market pays for in biotech that the book does not model (descriptive)

Written 7 December 2026 before any figure below was computed. A decomposition, not a
test: nothing is adopted from it, and any input it points to is changed only after its
own forward test. Population: the biotech and cell and gene engines with a value on file.

- **The market's enterprise value** is the close times the diluted shares, less the
  book's net cash and other claims (the equity bridge run backwards). The gap to explain
  is that less the book's enterprise value today, after the spend to launch.
- **Odds.** The market's value over the book's with every pipeline product unrisked
  (its NPV in place of its rNPV): the multiple the market pays if it prices success as
  certain. Near 1 says the market prices odds the book does not.
- **Peak.** The multiple on the book's product values (marketed and pipeline rNPV) that
  meets the market's value, every other part held. Compared with the published error in
  launch peak forecasts.
- **Breadth.** The company's clinical assets (Phase 1 to 3) with no model in the book,
  counted from `asset_indications`, set against the peak multiple by Spearman.
- **Takeover.** The value of a bid, as the chance of one within three years times the
  published premium, both from sources; compared with the share of the gap it covers.
- **Platform.** The peak multiple on cell and gene against biotech.
- Reported as medians and counts across companies; per-company rows rest on the book's
  own figures and no LSE data, so they may be written in full.

## Step 9, amendment, written after the single-input figures and before this one

No one input reaches the market's value (odds multiple median 2.0 and peak multiple 3.7
where the market sits above the book), so the sourced corrections are applied together,
each at its published size and none fitted: (a) every pipeline product's odds recalibrated
by the step 2 fit, expit(0.939 + 1.669 logit p), its rNPV scaled by the ratio; (b) every
product value at the mean peak, x1.3 and x1.65 (report A3); (c) a takeover option on
equity of P x premium, P the chance of a bid in three years at 2% and 5% a year (Penn,
0.021 for small firms; a count of 42 public biotechs in 621 over about eighteen months),
premium 53% (H1 2026 median, Gibson Dunn survey of $1-25bn biopharma targets). Reported
as the market's value over the corrected book, median over the companies where the
market sits above the book, low and high cases.

# L5, the sourced corrections lens, registered 7 December 2026 before it was computed

Decided by the analyst: the three corrections step 9 found close most of the gap go
beside the headline as a lens, not into it, so the tests that were registered to decide
them still run. Logged monthly in step 7 as L5, scored exactly as L1 to L3.

- **Odds (S0).** Each pipeline product whose gate is Phase 3 (p3_to_nda), its rNPV times
  expit(0.939 + 1.669·logit p) / p. Phase 3 only, as S0 is registered: the fit was made
  on Phase 3 readouts. (Step 9's descriptive run applied it to every pipeline product.)
- **Mean peak (A3).** ×1.3 (low) and ×1.65 (high) on every pipeline product and every
  marketed product whose modelled peak year is after the price date, after the odds. A
  product past its peak has no peak forecast left to be skewed.
- **Takeover option (A10).** Equity times 1 + P·0.53, P the chance of a bid in three
  years at 2% (low) and 5% (high) a year, only where the market value is $25bn or less
  (the survey's target range).
- Carried to the price date with the enterprise value; the spend to launch, net cash and
  claims as the book has them. The lens is low, the average of the two, and high.

# P1, the Investment Portfolio, registered 7 December 2026 before it was computed

Asked for by the analyst: a weighted portfolio of the covered names built to capture what
alpha the evidence supports. No signal in the book has passed its harness (lens_lab: 0 of
8) and the book's own upside has ranked the wrong way so far (one-month IC −0.17 on one
independent month; the street's +0.14), so the portfolio does not rest on the book's
headline. It blends four sourced signals, sizes by Grinold's rule, and is itself a
forecaster scored forward. Research, not advice. Script `research/edge/portfolio.py`.

- **Eligible.** The book values the company (breakpoints.Book ok); the 60-session median
  traded value is $5mm a day or more; the close is $3 or more; at least 250 sessions of
  closes; L5's midpoint above nil; not a cash-burning company with under 12 months of
  runway (the financing is then the position).
- **Cohort.** The engine; a company on no engine counts as biotech. Ranks are taken within
  cohort where it holds 5 or more eligible names, else across all.
- **Signals, each a percentile rank in 0 to 1.**
  - *Street, 0.30.* Mean analyst target over close, within cohort. Da and Schaumburg
    (2011, J. Financial Markets): target-implied return ranked within industry earns
    alpha where the raw level does not. The only input with a positive measured IC here.
    No target on file reads 0.5.
  - *Value, 0.25.* L5 midpoint over close, within cohort: the book with step 9's sourced
    corrections, ranked within cohort because the book's level bias differs by cohort
    (medians −4% pharma, −45% biotech).
  - *Momentum, 0.20.* Return from 252 to 21 sessions back, within cohort (Jegadeesh and
    Titman 1993; within industry, Moskowitz and Grinblatt 1999).
  - *Funding, 0.15.* Cash generative or 36 months of runway or more 1; 24 to 36 0.67; 12
    to 24 0.33. Issuers underperform (Loughran and Ritter 1995); weighted low because the
    book's own short-runway test did not pass.
  - *Steadiness, 0.10.* One minus the percentile of one-year daily volatility across all
    eligible names (lottery-like stocks underperform: Ang, Hodrick, Xing and Zhang 2006;
    Bali, Cakici and Whitelaw 2011).
- **Selection.** The 20 highest composite scores.
- **Weights.** Active weight proportional to z over volatility (Grinold: alpha = IC·σ·z,
  weight ∝ alpha/σ²), z the composite's standard score across the eligible names. Capped
  at 8% and floored at 2.5% a name, cell and gene 20% at most, no cohort over 50%,
  solved by repeated capping and rescaling.
- **Benchmark.** The portfolio's own cohort mix at formation: the pharma weight in XLV and
  the rest in XBI. A date-matched placebo of 1,000 random 20-name sets from the eligible
  names, weighted by the same rule with random scores, is the bar to clear.
- **Record.** Rebuilt at each month end with step 7 and appended to
  `research/edge/portfolio_ledger.ndjson`; first read at twelve months (December 2027),
  scored as excess over the benchmark against the placebo's distribution. Weights and
  signals are not changed before that read except by an amendment written first.

## P1, correction, 7 December 2026, after the first run (holdings seen) and before any return

Two faults found in the first run, both fixed before the portfolio was written up; the
signal weights, the selection and the sizing rule are unchanged.

- **The caps did not bind.** The rescaling loop let the last renormalisation lift names
  past 8% and pharma past 50%. Replaced by a bounded fill: clip to the floor and cap,
  scale a cohort over its cap down, then hand the remainder to names with room in
  proportion to z over volatility, until the weights sum to one.
- **Inputs the book already knows are wrong read neutral (0.5), never estimated.**
  Value for GSK and Ionis: `docs/research/2026-12-07-layers-productivity-burn.md` says
  their product revenue is barely on file ($0.8bn, $0.1bn), so their pipeline value
  rests on the pool's rate and their gap "measures missing data". Street for Sanofi:
  four targets ranging 57 to 136.32, a converted ordinary-share figure beside ADR
  figures, so the mean is in no one unit. Each is listed in the output with its reason.

## P1, a backtest over the last year, registered 7 December 2026 before it was run

Asked for by the analyst. It does not change P1 or its forward test, and it cannot stand
in for it: two of P1's signals have no history. Street targets are on file from 29
October 2026 and the book's values from 9 October 2026, so 55% of the rule cannot be
rebuilt as it stood a year ago. Script `research/edge/portfolio_backtest.py`.

- **Two runs, reported side by side and never blended.**
  - *A, the rebuildable rule, point in time.* Rebuilt at each of the 12 month ends from
    November 2025 to October 2026, held to the next, on what was knowable that day:
    momentum and volatility from closes to that day, funding from balance sheets taken
    as public 60 days after a quarter end and 90 after a year end (signal_test's dating).
    Weights renormalised over the three: momentum 0.20, funding 0.15 and steadiness 0.10
    of 0.45. Selection, sizing, caps and filters as P1 (liquidity, close, runway on that
    day's data); the book-values filter is dropped, since it has no history.
  - *B, today's 20 held for the year.* Illustration only, with look-ahead: today's
    momentum signal is last year's return, so B is biased upward by construction.
- **Returns.** Closes, so dividends are left out on both sides (XLV pays about 1.5%).
  20 basis points a side on turnover in A.
- **Measured against.** The blend of each month's pharma weight in XLV and the rest in
  XBI; XBI and XLV alone; and a placebo of 1,000 random 20-name sets drawn each month
  from the same eligible names, sized by the same rule. A's place in the placebo's
  distribution of twelve-month excess is the result.
- **What it cannot show.** Twelve months is one draw: no figure here is significant and
  none is read as evidence the rule works or fails. The names are today's covered list,
  so companies that left the book are missing (survivors only).

# Step 10: the four measurements of the readout report, registered 7 December 2026

Asked for by the analyst, from `reports/Biopharma opportunity and readout edge.md` ("How a
researcher could earn a genuine advantage in 2027"). Written before any figure below was
computed. Known before writing: step 3 already sizes a market gap at the book's odds from
the MarketData record (one expiry); the local LSE study `pending_odds.py` already reads the
two-expiry event move m for pending readouts and inverts it against the book's gap; step 4a
already reverse-solved every gap of 30% or more. Nothing here changes the book.

## 10a. Market-sized gaps and odds that do not lean on the book's legs

Added to `research/lse_readouts/pending_odds.py` (local only: London Strategic Edge data):

- **gap_market = m / sqrt(p(1 − p))**, the two-expiry event move carried to a gap at the
  book's odds; and **gap_market_half = 2m**, the smallest gap any odds allow. Logged beside
  the book's gap, which stays a separate forecast.
- **q_smile**, the market's own odds: study 1's two-outcome fit (`implied.two_outcomes`) on
  the first expiry after the readout's window, on the week's trades to the read day. Kept
  only where it passes study 1's rule (F-test at 5%, six or more strikes between 0.6 and 1.6
  times the price); otherwise none, and the reason is logged. No estimate stands in.

## 10b. The 2027 forecast set

`research/edge/forecast_set.py`, run daily by `daily_log.py` (change-only rows):

- For every pending readout and FDA decision in the newest gate record dated in 2027 or
  before: the book's odds (p_gate, else pos_now), S0 where the gate is Phase 3, the
  evidence-adjusted odds E1 where the report gives one, and the step 3 market gap and
  implied move. Committed ledger `research/edge/forecast_set_ledger.ndjson`. q_smile stays
  in the local LSE ledger and is joined at scoring only.
- **E1, evidence-adjusted.** The report's speculative column, one figure an event, as
  written on 7 December 2026 (the first figure where the report gives two), in
  `research/edge/evidence_odds_2026-12-07.csv`. Single-analyst judgement, not calibrated.
  It is never revised; later views would be a new forecaster with its own date.
- **Scoring**, at the book's resolution of each event (met or missed in catalysts), from
  the newest row before the event: Brier and log loss for each forecaster on the events it
  covers. **The encompassing test:** a logistic regression of the outcome on logit(book)
  and logit(q_smile), company-clustered; the book's term carrying weight once the market's
  is in is the only result that would count as an edge on odds. Read at 30 resolved events
  with both forecasts, 10 companies at least; |t| > 3 to count. Sizing: absolute error of
  the realised one-session abnormal move against the book's leg and the market-sized leg,
  as step 3 registers it.

## 10c. The give-back after met readouts, split by an offering

The events of `readout_positive_lag` (met, the share up over the reaction; study 7's
panel, local), each marked by whether the company filed a 424B4 or 424B5 prospectus (an
underwritten or shelf offering) on EDGAR from the reaction session to 30 calendar days
after it. Forms read from each company's EDGAR submissions record; an at-the-market
programme's supplement counts as an offering and is a stated weakness.

- Measured by `signal_test.measure` at 63 sessions, side underperform, against XBI and a
  same-day placebo, after one spread a round trip, $1mm a day floor, t by month and by
  company. Each group alone, and the difference in mean excess with a company-clustered t.
- **Read:** the give-back is a supply effect if the offering group lags and the other does
  not, the difference at |t| > 2. Descriptive: the events are the ones the searched rule
  was found on, so nothing here passes a rule; it says whether the mechanism is worth a
  rule written for later events.

## 10d. The three named gaps, one input at a time

Vaxcyte (VAX-31), Lilly (Foundayo, orforglipron) and Revolution (Rasonque, daraxonrasib),
on today's book (burn to launch included). For the named asset: its value and the
company's equity with one input moved to a sourced bound, each alone: peak (the ceiling at
the report's market-implied peak and at 1.65 times, the A3 upper case), indications (A2:
each unmodelled Phase 2 or 3 indication at the asset's size times the area's chain), odds
(to the step 2 recalibration and to 0.95), launch year (one year earlier). Then
`breakpoints`' own solve for the price on that asset's levers. A gap is called a sizing
error where a single sourced input closes most of it, and a view where none does.

## Step 10a, amendment, 7 December 2026, after the first smile fits and before any resolved

The first run kept 54 two-outcome fits on 78 pending readouts, but 33 sit at the fit's
bounds (0.97 or above) and 32 share an expiry with another of the company's events, so the
fit reads the share's ordinary skew rather than the readout. No outcome is known for any.
q_smile counts in the 10b scoring only where all four hold: the resampled interval is
narrower than 0.3; q lies inside 0.03 to 0.97; the readout is the company's only pending
event in that expiry window; the book's gap on it is 5% of the price or more (the event can
move the share). On the first run one readout passes (uniQure's AMT-130, q 0.33 against the
book's 0.94). Rows that fail are kept on the local ledger with the reason.

## Amendment, 28 December 2026, the value call (B3, step 7): which record is read, and the reads on the way (no month read)

Written before any month was logged: `value_call_ledger.ndjson` holds no line, and the
first is written on the first run after 31 December 2026's closes are in the book. Step 7
stands as written except where this says otherwise. Nothing in the book changes.

Known before writing, and the reason for it. The committed call record was made by 44
versions of the valuation code in 78 call days (9 October to 26 December 2026), 17 of them
since 30 November, and the fixes merged between 18 and 26 December moved the book's equity
by $474bn net. The first registered month end, 30 November 2026, holds 36 companies valued
by the code of that day, before those fixes. Read on that record, the test scores no one
model. The same calls have shown a daily information coefficient at one month in the
terminal since October (`call_log.score`): −0.16 on the book of 27 December 2026, over 52
call days of which two are a month apart, against +0.12 for the analysts' targets on the
same days. That is on the changing code: known, and not a read of this test.

### 1. Series P, the scored version, is the primary series

- **A scored version** is an annotated tag `scored-YYYY-MM` on `main`: the code and every
  data file at that commit, valued from a checkout of the tag that is never changed. The
  first is `scored-2026-12`, cut on 30 December 2026.
- **Its record** is its own ledger, `prospective/<tag>/companies.ndjson` under the
  application's support folder, written once a day by the audit's recorder
  (`W7_prospective/record.py`) from that checkout on a copy of the morning's published
  book, append-only and hash-chained. Each line carries the tag, the code fingerprint, the
  book's fingerprint, the company's price date and close, and the value a share the
  company's page would show under that code. A company the page shows no value for is a
  line with its reason and no value.
- **Facts flow in and model changes do not.** Before valuing, the recorder puts the tag's
  seed files back on its copy of the book and reverses every assumption edit made after
  the cut that is a model change: a seed load, or an edit by a person that follows no
  event. Edits a rule made from an event (a readout, a regulator's decision) stay. Each
  line carries the count of edits reversed and their effect on the company's value. A day
  on which that effect exceeds 0.1% of any company's value is marked.
- **Data files a refresh loads** (added on 28 December 2026, before any month of P was
  read). The product revenue, regional sales and claims rows a person keeps in the tag's
  data files are put back each day as the book held them at the cut, with the tag's own
  files loaded over them. The rows put back count towards the day's reversed total and
  its effect. Rows a fetcher or a parser wrote are filed facts and flow in. Measured on
  28 December 2026 with January's queued changes: without this 67 of 76 values of the
  scored version would have moved, with it none. What can still reach a scored version is
  a rule's write from an event, whatever version of the rule wrote it, and a change to
  the code that parses filings: each day's run line lists the changes it detects.
- **The version in force** at a month end is the newest scored tag cut at least one day
  before that month end. A version is cut at most once a month. A defect found in a
  scored version is written on a register against it, with its effect measured on a copy
  of the book, and fixed in the next version. The one exception is a crash or a value
  that is not a number: it may be patched (`.1`) only where the patch moves no company by
  more than 0.1% on the cut day's book. Otherwise the version's series ends, and the month
  is scored as missing.
- **Each month of P** is built as step 7 builds a month, with the scored ledger in place
  of the committed call record: each company's newest line dated on or before the month
  end and no more than 7 days before it; the value gap is that value over the settled
  close of the line's price date, less one; the return, the 5-day rule, the 10-company
  minimum and the freeze are step 7's. The pairs are frozen in `value_call_ledger.ndjson`
  as forecaster `P`, each line naming the version that made it.
- **The first month of P is 31 December 2026**, on `scored-2026-12`. The registered read
  on 31 October 2028 covers its months from 31 December 2026 to 30 September 2028, 22
  months, at the registered bar: adopted only with t > 3 and p < 0.01.
- **Series L, the live book.** The registered series on the committed call record goes on
  exactly as step 7 has it, as forecaster `book`, from 30 November 2026. It is read on the
  same days as P and reported beside it. Nothing is adopted from L: it is the record of
  what the terminal showed, made by code that changed inside its months. The 12-month
  draw of 1 December 2027 is L's, as registered, and stays one draw.
- The lenses (L1, L2, L3, L5) and the L4 split stay on the live book's rows, as
  registered.

### 2. One cut

Every scorer of the value gap cuts at the month end as step 7 defines it. The audit's own
scorer (`W7_prospective/score.py`) cut at the first recorded day of each calendar month,
which would have set a section starting 30 December beside one of 1 January. It now cuts
at the month end.

### 3. Indicative reads at 12 and 20 months

Step 7 computes no correlation before 31 October 2028. Two reads are added, and nothing
else is computed early.

- **When.** Once 12 months of P have ended (the months 31 December 2026 to 30 November
  2027, read in January 2028) and once 20 have (to 31 July 2028, read in September 2028).
- **What.** For P and for L: the mean monthly Spearman, its standard error from the
  monthly series, the interval of two standard errors either side, the Fama-MacBeth t, the
  placebo's p, and the company-months. Each is printed with the words "indicative, not a
  test".
- **What it may change.** Nothing, apart from the stop rule below. No input, no rule of
  the model and no claim in the terminal is changed on an indicative read. Adoption stays
  with the registered read.
- **The spread, read blind.** From the sixth month of P the script may print the standard
  deviation of P's monthly correlations and nothing else: not their mean, not their sign,
  not any one month. It is used only to restate how many months a given strength of signal
  needs (the table in section 6). It changes no threshold and no date.

### 4. The stop rule (futility)

If at the 20-month read the mean monthly Spearman of P is at or below nought and its t is
below −1, the value gap is not presented as a signal anywhere in the terminal: no list is
ordered by it, no page calls a company cheap or dear on it, and the rating is shown as the
model's arithmetic with the record's own line beside it. The values themselves stay. The
series is still logged to the registered read, so the rule can be seen to have been right
or wrong.

Under a true correlation of +0.10 the rule fires less than once in 3,000 times at the
widest spread measured so far; under none, about one time in six; under −0.05, three
times in five to four in five (simulated with the monthly t, 400,000 draws).

### 5. Reads after October 2028

If the registered read neither adopts P nor follows a stop, P goes on being logged and is
read again once 36 months have ended and once 44 have, each at the same bar (t > 3 and
p < 0.01). There are no other reads. Three reads at t > 3 adopt a signal that is not
there about one time in 170, before the placebo's condition, which can only lower it.

### 6. What the registered read can and cannot see

Stated now so that a quiet result is not read as proof of no signal. With M monthly
sections of N companies and a spread of τ between months beyond sampling, the mean
correlation has standard error √((1/(N−1) + τ²)/M). On the record so far τ is not pinned
down: one weekly phase gives 0.12 to 0.13, driven by one 20-name section, and four other
phases and all 70 overlapping call days give about nought.

| | τ = 0 | τ = 0.13 |
|---|---|---|
| Months for an even chance of t > 3 at a true correlation of 0.10 (N = 69) | about 13 | about 28 |
| Months for four chances in five | about 23 | about 48 |
| Smallest correlation the 22-month read detects four times in five | 0.10 | 0.15 |
| Two standard errors at the 12-month read | 0.07 | 0.10 |
| Two standard errors at the 20-month read | 0.05 | 0.08 |

The "about 20 monthly cross-sections" in the audit's roadmap (R12) was a count at two
standard errors with a month-to-month standard deviation of 0.22 in all. At the
registered bar of t > 3 the same figure needs about 44 months.

### 7. A second statistic, reported beside and never decisive

A pooled regression over every company-month of the series: the next month's return less
XBI's on the company's value gap ranked within its month (0 to 1), with a fixed effect for
each month, by least squares, the slope's standard error clustered by company (and, on a
second line, by month). Reported for P and for L at each indicative read and at each
registered read. It decides nothing: adoption and the stop rule read the monthly Spearman
alone.

### 8. How the record is kept

- The scored ledger is checked against its hash chain before every read, and a copy of it
  leaves this machine each day. A month whose lines fail the chain is not read.
- `research/edge/value_call.py` logs P beside the registered forecasters and refuses the
  same reads on the same dates, with the two indicative reads and the blind spread added.

## Correction, 28 December 2026, steps 5 and 10b: the cut is the day of the event

Step 5 scores each gate "on its newest row logged before the day of its result" and step 10b
"from the newest row before the event". Both were coded to the time the book resolved the
row (`catalyst_resolutions.resolved_at`) or last changed it (`catalysts.updated_at`), which
can follow the event by days: a row logged after the news and before the book caught up
counted as a forecast of it. On the record to 26 December, 8 of 14 scored rows differed
between the two cuts; on the ledgers to 27 December, step 5 counted five resolved gates, three
of them on rows logged after their event. Since 28 December both scorers take the event's day
as `call_log` dates it and score the newest row strictly before it
(`research/edge/ledger_io.in_force`). No score had been read at a registered look.
