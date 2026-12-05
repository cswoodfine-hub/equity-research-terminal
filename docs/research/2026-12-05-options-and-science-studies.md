# Readout options and trial science: eight studies

5 December 2026. Data for studies 1 to 7: London Strategic Edge (personal-use licence).
Only results and statistics are stated here; the raw data stays in
`~/Library/Application Support/NovatalisLens/lse/` and never enters the book or the
repository. The science phases use ClinicalTrials.gov, Open Targets and ChEMBL, all
public. Plans written before any result: `research/lse_readouts/PREREGISTRATION.md` and
`research/pos_science/PREREGISTRATION.md`, amendments dated in each.

This follows `2026-12-04-readout-swings.md`, which found the book's gate swings about 1%
of the options' priced move.

## The short version

- **The options price a readout's size about right.** The event-only move the options
  priced is a median 0.82 of the move that came, on 89 clean events (rank correlation
  0.46). The tails are fat: 17% to 28% of reactions pass two standard deviations.
- **Trading volume in the options rises before a readout. The direction of the trades
  does not predict the result.** Activity runs at 0.90 against 0.71 for placebo windows
  (p < 0.001). Call-versus-put tilt does not call the outcome (AUC 0.46).
- **The market values the drug at a readout about twice the book's value.** That's a
  median of 2.0 times, across 41 drugs. It names the assets the book most likely holds
  too small.
- **Nothing tradeable has passed.**
  - Drift after a met readout: dropped.
  - Drift after a miss: too few events.
  - The event-size straddle rule: too few events.
  - Buying every straddle: positive mean, negative median.
  - Selling straddles: loses.
- **Genetic support doesn't separate wins from losses at announced Phase 3.** AUC 0.48 on
  87 events.
- **A registry-wide model ranks trial outcomes better than the base rate, out of time.**
  AUC 0.691 against 0.646. It fails its own calibration test, so it has not passed.

## Studies 1 to 7: options around readouts

**The panel.** 221 readout events from July 2024 (191 met, 30 missed), each dated to the
minute the price jumped where one was found:
- 152 jumps: 88 pre-market, 46 in the regular session, 18 after hours;
- timing confidence high 111, medium 80, low 14, none 16.

### 1. Event-only move

The priced event variance is split out of the term structure in two ways:
- the book's formula: variance across the expiry that spans the event, less the
  ordinary variance;
- two expiries after the news.

The ratio of the actual reaction to the priced move:

| Method | Clean events | Median actual / priced | Rank correlation | Past 2 SD |
|---|---|---|---|---|
| Two expiries after | 89 | 0.82 | 0.46 | 17% |
| Book formula | 18 | 0.95 | 0.70 | 28% |
| Whole move to expiry (for comparison) | 132 | 0.41 | 0.41 | 7% |

**"Clean"** leaves out any window that contains the company's results day. The book
formula needs an expiry either side of the event, which only 18 clean events had. The
whole move to expiry includes the ordinary days, so it overstates the event by about
two and a half times.

**The implied odds could not be read.** The strike-by-strike two-outcome fit was tried
on 154 events:
- 55 fits were kept;
- 37 events had too few strikes;
- most kept fits sit against the odds bounds (2% and 98%);
- their Brier score, 0.123, equals a flat guess at the met rate (0.124).

So the option chains date and size a readout, but don't give its odds.

### 2. Options flow before the news

200 events on 44 companies, against 299 placebo windows. Trades of $5,000 premium or
more, 60 days or less to expiry, in the five sessions before the event, against a
20-session baseline.

| Hypothesis | Result |
|---|---|
| H1: direction (call minus put tilt calls the outcome) | No. AUC 0.46, interval 0.33 to 0.62 |
| H2: activity rises before an event | Yes. Median 0.90 against 0.71 for placebos, permutation p < 0.001 |
| H3: activity scales with the size of the move | Weakly. Rank correlation 0.14, interval 0.01 to 0.30 |

### 3. The market's value of the drug

The amended method: the event move divided by the square root of p(1 − p), with p the
base rate for the phase and area, is the market's value of the drug as a share of the
company. It uses met events in clean windows only, and is searched, since it was amended
after the two-outcome fits failed.
- **Coverage:** 58 events have a book value, across 41 assets on 20 companies.
- **The gap:** the market's value is a median 2.0 times the book's current value of the
  same asset. Half the assets are within a factor of two.
- **Largest gaps:**
  - dazodalibep (Amgen);
  - bepirovirsen (GSK);
  - Wayrilz (Sanofi);
  - Koselugo (AstraZeneca);
  - deramiocel (Capricor);
  - Ris-Rez (GSK);
  - remibrutinib (Novartis);
  - Tyvaso (United Therapeutics);
  - baxdrostat (AstraZeneca).

These are candidates to read, not corrections: one readout's move carries read-through
to other indications and the mechanism.

**The five largest gaps, read against the filings (5 December).** Four of them are not
evidence about the drug:

| Asset | What the event was | What moved the shares | Reading |
|---|---|---|---|
| dazodalibep (Amgen), 2026-11-11 | the full data of a topline already out on 22 September | +0.4% raw; the "net" move is XBI falling 2.5% | not evidence |
| Hibsago (GSK), 2026-05-28 | conference data of a January topline | −2.0%, with pharma peers | not evidence |
| Wayrilz (Sanofi), 2025-09-03 | a re-filed approval release | amlitelimab's COAST 1 data the next day, −9.1% | not evidence |
| Koselugo (AstraZeneca), 2024-11-12 | KOMET, on results day | the results, a raised guide and a detained China president, all that morning | not evidence |
| Rhapsido (Novartis), 2026-09-01 | REMODEL in relapsing MS, an ad hoc release with no other news | +4.7% against a pharma index | **the book is too small** |

Rhapsido's gap is real.
- **The size of it:** the book holds a $435mm peak, held flat at the 2026 run rate.
  Novartis's own guidance of 19 November is $8bn across CSU, CIndU and relapsing MS (6-K
  0001171843-26-007584, in the book).
- **What the seed is missing:** it has no MS layer at all.
- **One correction made:** its myasthenia gravis layer was still at 61% odds after the
  study stopped for futility (NCT06744920). It is now nil.

**Three faults in the method, which a rerun should fix before the ranking is used:**
1. **The wrong benchmark.** XBI nets large-cap pharma against small biotech, so XBI's own
   swings become "net moves" for Amgen and AstraZeneca. Large-cap events should be netted
   against a pharma index.
2. **Repeat presentations.** Three of the five events resolved nothing new: repeat
   presentations of data already out, and a re-filed release. They should be dropped.
3. **Wrong sign.** A met readout on which the share fell cannot give a positive market
   value. Such events should be left out, not read as large values.

### 4. Timing

Reported as measured; see the panel above. On 168 of 221 events the session that
reacted is the book's event day; on 53 it differs, and those events are dated from the
tape in every other study.

### 5. How the priced move builds into an event

**Coverage.** A daily series for 202 of 221 past events, a median of 44 sessions each,
and 196 of 211 pending events. 16,159 rows are in the store.

| Sessions before the event | At-the-money vol / last session's | 1 SD move / last session's |
|---|---|---|
| 2 to 5 | 0.96 | 1.14 |
| 6 to 10 | 0.90 | 1.39 |
| 11 to 20 | 0.89 | 1.75 |
| 21 to 40 | 0.89 | 2.39 |
| 41 to 60 | 0.88 | 2.70 |

**Volatility.** On the same expiry, at-the-money volatility rises a median 13% over the
last 20 sessions, and rises on 71% of the 174 events with one expiry throughout.

**The book's one standard deviation move falls as the event nears.** It runs to expiry,
so it carries the ordinary days left as well as the event. Read 60 sessions out it is
2.7 times its value on the eve, and 40 sessions out 2.4 times. The book's
`implied_moves` figures for events far ahead are therefore not comparable with ones
read close in. Ranking pending events by the raw figure favours the distant ones. The
event-only variance (study 1's book formula) is the figure to compare across dates.

### 6. Insider trades

London Strategic Edge covers 48 of the book's 75 companies, and only from May 2025. That
leaves no out-of-sample period beyond the SEC data sets already used. No test was run.

### 7. Drift after a readout

Two rules were registered in `data/signals.csv` before any drift was measured: 21
sessions, entry at the next close, through `signal_test.measure`.

| Rule | Events | Companies | Median vs XBI | t by month | t by company | Status |
|---|---|---|---|---|---|---|
| readout_positive_drift | 89 | 31 | −1.6% | −1.16 | −0.71 | dropped |
| readout_negative_drift | 20 | 12 | −1.7% | 0.06 | −0.89 | too few to say |

At 63 sessions, met readouts lag XBI: median −8.5%, t −2.22 by month and −2.61 by
company. That horizon and side were not registered. It is a lead to write down first and
test on later events, not a result.

### The event-size straddle rule

Registered 4 December, written first. It's long straddles where the book's event move is
large against the options', short where it's small.
- **Result:** only 6 events could be ranked, and 4 traded. That's too few against the 30
  the registration needs.

**Baselines, at 10% cost a round trip:**
- **Buying every straddle:** mean +17.6% (t 1.92 by company) on 191 events. The median
  is −24%, and the mean is negative with the top 5% capped.
- **Selling every straddle:** mean −37.6%.
- **High-confidence subset:** shows +61%, but it can't be used for a payoff. It requires
  a detected jump, so it selects for large moves.

## Science phase 1: genetic support at announced Phase 3

**Question.** Does genetic evidence linking a drug's target to its disease (Open Targets,
the genetic association datatype only) separate positive from negative Phase 3 results?
The clinical datatype was excluded, since it is built from the trials being scored.

| Run | Scored | Negatives | AUC | Interval |
|---|---|---|---|---|
| Registered | 68 | 14 | 0.48 | 0.32 to 0.69 |
| Robustness pass (ChEMBL activity targets, search diseases) | 87 | 15 | 0.485 | 0.33 to 0.69 |
| With somatic evidence (secondary) | 87 | 15 | 0.49 | 0.33 to 0.76 |

**No signal.** Supported drugs succeeded 81% of the time against 84% for unsupported ones.

The literature's effect is on success from Phase 1 to approval. Among results a company
chooses to announce at Phase 3, with 85% positive, there is little left to separate.

## Science phase 2: a registry-wide model of trial outcomes

### Data

- **Source:** ClinicalTrials.gov API v2, all industry Phase 2, 2/3 and 3 interventional
  trials with a primary completion from 2008 to 2023. That's 31,395 trials.
- **Label:** a trial "met" when any primary analysis posts p ≤ 0.05. 7,214 trials carry
  a label.
- **Split:**
  - train on completions to 2018 (5,055 trials, 68.2% met);
  - test on 2019 to 2023 (2,159 trials, 64.3% met), never seen by the fit.

### Model

- **Method:** L2 logistic regression, with the penalty chosen by five-fold
  cross-validation inside the training years.
- **Features**, all known at the trial's start:
  - phase, design, masking, arms, purpose;
  - intervention type, area, endpoint kind;
  - the sponsor's record to date, point in time.

### Results

| | AUC | Brier |
|---|---|---|
| Model | 0.691 | 0.209 |
| Baseline (met rate by phase and area) | 0.646 | 0.217 |
| Flat rate | | 0.231 |

**AUC gain:** 0.045, interval 0.023 to 0.067 from resampling sponsors.

**Calibration fails.** The model over-predicts by 4 to 7 points in the middle deciles.
Most of that is the met rate drifting down from 68% to 64% between the two periods.

**The model does not pass the registration as written.**

**Largest coefficients, per standard deviation:**
- Phase 3: +0.61.
- Randomised: −0.39.
- Log arms: +0.36. This is an artefact of the label: more arms means more primary
  analyses, so more chances of one p ≤ 0.05.
- Blinding: +0.25 to +0.28.

## Caveats

- **The high-confidence timing grade is selection-biased.** It requires a detected price
  jump, so it favours large moves. It's usable for dating events and unusable for
  payoffs.
- **Label A counts multiplicity.** Any primary analysis at p ≤ 0.05 favours many-armed
  trials, and single-arm trials can "meet" against a fixed threshold.
- **Phase 2's calibration drifts.** Training-period rates are higher than test-period
  ones. An intercept recalibration would be chosen after seeing the test, so it would be
  searched.
- **Small samples.** Study 3's ranking rests on one event per asset. The drift and
  straddle rules have too few misses to judge.
- **Option prices are trades, not quotes.** London Strategic Edge supplies trades and
  their implied volatility, with no bid or ask. A thinly traded strike can be stale.

## What could follow

- Show the event-only priced variance, not the raw one standard deviation move, wherever
  the book ranks pending events by the options.
- Read the assets with the largest market gaps in study 3, starting with dazodalibep and
  bepirovirsen.
- Phase 2:
  - tighten the label (the primary analysis against control only);
  - add the pre-registered genetic support feature;
  - run it in shadow mode on the book's pending gates.
- Write the 63-session lag after met readouts into `data/signals.csv` as a new rule, and
  measure it only on events after today.

## Where everything is

- **Code** (in the repository, no data):
  - `research/lse_readouts/`: the London Strategic Edge client, panel, timing, studies
    1 to 7, `build_store.py`, `store.py`;
  - `research/pos_science/`: genetics, the robustness pass, the registry fetch, the
    dataset and the fit.
- **Data** (local only):
  - `~/Library/Application Support/NovatalisLens/lse/research.db`, with tables:
    - `events`, `book_gate_calls`, `timing`, `reactions`;
    - `option_reads`, `flow_daily`, `implied_history`;
    - `insider_coverage`, `results`.
  - `store.events(confidence, with_options, clean)` loads a backtest panel.
  - `~/Library/Application Support/NovatalisLens/pos/` holds the registry pages,
    `trials.json` and the fit results.

Data: London Strategic Edge.
