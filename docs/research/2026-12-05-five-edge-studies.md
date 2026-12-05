# Five edge studies: the market's odds, Phase 2, the book's stake, study 3 again, shadow mode

5 December 2026. Data for studies 1, 3 and 4: London Strategic Edge (personal-use licence).
Only results and statistics are stated here; the raw data stays in
`~/Library/Application Support/NovatalisLens/lse/` and never enters the book or the
repository. Studies 2 and 5 use ClinicalTrials.gov, which is public. Each was registered
before it ran, in `research/lse_readouts/PREREGISTRATION.md` and
`research/pos_science/PREREGISTRATION.md`, amendments dated.

This follows `2026-12-05-options-and-science-studies.md`.

## The short version

- **The market's odds can't be backed out of the book's legs.** On 59 of 62 pending
  readouts, the options price a bigger move than the book's whole gap between success
  and failure allows. That holds even where the drug is most of the company: Dyne, uniQure,
  Sarepta.
- **A drug's Phase 2 result predicted its Phase 3 in the training years, then stopped.**
  Met rates were 86% after a met Phase 2 against 67% after a miss to 2018. In 2019 to
  2023 they were 72% against 73%. The model gains nothing. Fails.
- **The book's stake, set against the options, does not size the move.** Rank
  correlation −0.15 on 58 met readouts. Fails.
- **Study 3 rerun with its faults fixed: the market's value of the drug is a median 4.4
  times the book's.** The first run said 2.0. That's 18 assets, and 72% are above twice
  the book.
- **Shadow mode now covers 1,859 trials, not 112.** They resolve on their own as results
  post.

Nothing here is an edge yet. Two forward tests are now running that do not depend on the
book's slow resolutions.

## 1. The market's odds on the book's pending readouts

**Method.** A readout that moves the share by (1 − q)G on success and −qG on failure has
a standard deviation of G·sqrt(q(1 − q)). So, with G the book's gap from its gate call
and m the options' event-only move, q(1 − q) = (m / G)². There is no solution where m is
more than G / 2. The event-only move is read on 4 December 2026 across the readout's
window: the expiry before it and the one after.

**Coverage.** 78 pending readouts fall within 200 days.
- 62 have an event-only move, on 20 companies.
- 11 show no event premium (the later expiry priced at or below the earlier).
- 5 have no close on file (OTC ADRs).

**Result.** 59 of the 62 are beyond the book's legs. The other three:

| Readout | Book's odds | Market's odds | Book's gap | Event move |
|---|---|---|---|---|
| Cobenfy (BMY), 9 Dec | 0.58 | 0.70 | 3.8% | 1.8% |
| Datroway (AZN), 11 Jan | 0.58 | 0.93 | 3.2% | 0.8% |
| MariTide (AMGN), 21 Jan | 0.61 | 0.99 | 10.1% | 0.7% |

The six largest stakes in the book, all beyond its legs:

| Readout | Book's gap | Event move | Move over the book's |
|---|---|---|---|
| zeleciment basivarsen, DYNE-101 (DYN), Q1 | 54.3% | 77.8% | 2.9x |
| AMT-130 (QURE), May | 39.1% | 43.3% | 4.6x |
| DYNE-251 (DYN), 21 Jan | 22.7% | 43.1% | 5.6x |
| Amondys 45 (SRPT), Feb | 13.6% | 24.9% | 3.8x |
| litifilimab (BIIB), Dec | 6.0% | 5.7% | 2.0x |
| Cobenfy (BMY), 9 Dec | 3.8% | 1.8% | 0.9x |

"Move over the book's" is the options' move against the move the book's legs and odds
imply.

**What it says.**
- **Small stakes, mostly large caps:** on the 56 readouts where the book's gap is under 5% of the price, its median gap is 0.13%, against an event move of
  4.2%. The options' window also holds other news, so the inversion was never going to
  work there.
- **Single-asset companies:** where it should work, the market still prices 3 to 6 times
  the book's move. That's the "gate swings are mis-sized" finding again, now read before
  the event rather than after it.
- **Composite windows:** Dyne's March window also holds the January readout. Most windows
  hold a results date too (45 of 62).

**The forward test stays registered.** Every row is dated in
`pending_odds.ndjson`. With only three odds read, the test that can run is whether a
high ratio (options against the book) marks a miss. It will be scored at 30 resolved
readouts.

## 2. The drug's own Phase 2 result

**Method.** Each controlled Phase 3 or 2/3 trial in the registry is linked to the same
drug's earlier Phase 2 trials. The drug must be in the experimental arms of both trials,
in a shared MeSH branch, with the Phase 2 completing before the Phase 3 started. 563 of
2,784 Phase 3s link.

| Years | After a met Phase 2 | After a missed Phase 2 | No Phase 2 on file | Met minus missed |
|---|---|---|---|---|
| Train, to 2018 | 85.8% of 218 | 66.7% of 96 | 70.2% of 1,623 | +19.1 points (5.9 to 29.1) |
| Test, 2019 to 2023 | 72.2% of 169 | 72.5% of 80 | 65.6% of 598 | −0.3 points (−13.8 to 13.7) |

The interval comes from resampling sponsors.

- **Ranking:** the Phase 2's z ranks Phase 3 outcomes at AUC 0.73 in training and 0.53
  in test (interval 0.41 to 0.65).
- **Effect size:** z scaled by the Phase 2's size ranks them at 0.50.
- **Model:** the A2 model refitted on Phase 3s gains nothing from the four features.
  Test AUC 0.615 against 0.617; the gain's interval is −0.014 to 0.010. **Fails.**

**Why it may have faded.** The test-year Phase 3s are a different selection. Only 188 of
the 563 links had the Phase 2 posted before the Phase 3 began. And a registry link by
drug name misses renamed drugs: a code in Phase 2 and an INN in Phase 3. The literature's
effect is on Phase 2 effect size within a programme. A name match across the registry is
a weaker version of it.

## 3. The book's stake against the options, as a predictor of the move

The claim: where the book holds more at stake relative to the options' priced move, the
realised move is larger relative to it.

| Version | Events | Companies | Rank correlation | Interval |
|---|---|---|---|---|
| A: gate call recorded before the news | 5 | 5 | −0.20 | too few |
| B: the book now, met readouts only (knows the result) | 58 | 20 | −0.15 | −0.36 to 0.09 |

**Top and bottom thirds (B).** Where the book's stake is largest against the options, the
move came in at 0.41 of the priced move. Where it is smallest, 0.54. **Fails.** Even with
hindsight on its side, the book's relative sizing of drugs carries no information about
the size of their readout moves.

## 4. Study 3 rerun: the market's value of the drug

Three faults found in the first run are now fixed:
- **Benchmark by size.** Companies worth $25bn or more are netted against PPH, the rest
  against XBI.
- **Repeats dropped.** Presentations, approvals and repeat releases are out, read from
  the release and from an earlier readout in the book.
- **Wrong sign dropped.** Met readouts that fell on the size-netted measure are out.

This is searched, since the first ranking had been seen.

| | First run | Rerun |
|---|---|---|
| Met events with an event move | 58 with a book value | 70 |
| Dropped: repeat or not a readout | | 24 (2 by the quote, 22 by an earlier readout) |
| Dropped: wrong sign | | 17 |
| Dropped: a projected results day | | 4 |
| Kept, with a book value | 58 events, 41 assets | 19 events, 18 assets, 13 companies |
| Market's value over the book's, median by asset | 2.0x | 4.4x |
| Ex-post (reaction over 1 − p), median | | 3.5x |
| Assets within half to twice the book | half | 22% |
| Rank correlation, market against book | | 0.44 |

**The gap grows once the noise is out.** First readouts carry larger moves than repeats.

**Largest by ratio:**
- Koselugo;
- deramiocel (Capricor);
- dazodalibep (now its September topline, not the November presentation);
- Ris-Rez;
- Tyvaso;
- baxdrostat;
- remibrutinib (6.0x, the gap the MS layer closed today).

**Two limits:**
- **Koselugo slipped through.** The registered results-day rule missed AstraZeneca's
  12 November 2024 results, which the earlier read found by hand, so its row should be
  ignored.
- **The ratio leans high.** The book's side is the risked value today; the market's gap
  is close to unrisked.

## 5. Shadow mode, widened

The book's pending gates resolve at about ten a quarter, so its registered test of 50
would take more than a year.

**The wider set.** The A2 model now also scores every industry Phase 2 or 3 trial that
meets all of these:
- a control arm;
- a primary completion from June 2025 to November 2026;
- no results posted on 5 December.

The registry fetch returned 3,642 trials. Of those:
- 322 already had results;
- 1,389 had no control arm;
- 72 had no drug.

That leaves 1,859 predicted, across 908 sponsors. The model's median prediction is 55%,
against the baseline's 62%.

**How it resolves.** A trial resolves when its results post after today with a label;
`python shadow_wide.py score` reads them. The test is 200 resolved, model against
baseline, with an interval from resampling sponsors. At the registry's posting rate,
about a quarter of posted results carry a usable label. So 200 is likely 6 to 12 months
away, against more than a year for the book's own gates.

## What this leaves

- **Every test of the book's odds or sizing has now failed.** The things the book
  forecasts (odds, stakes, values) don't line up with the market's move.
- **The one consistent finding is size.** The market holds the drugs at a readout at 3
  to 6 times the book's value, before the event as well as after it. That makes the
  book's asset values the place to work, not its odds: the "unmodelled layer" kind of
  gap Rhapsido had.
- **Running forward:**
  - `pending_odds.ndjson`, scored at 30;
  - `shadow.ndjson` (the book's gates), scored at 50;
  - `shadow_wide.ndjson` (the registry), scored at 200.

## Where everything is

- **Code** (in the repository, no data):
  - `research/lse_readouts/pending_odds.py`, `values_v2.py`, `swing_vs_options.py`;
  - `research/pos_science/phase2_evidence.py`, `shadow_wide.py`.
- **Data** (local only):
  - `results_pending_odds.json`, `results_values_v2.json` and `results_swing.json` in
    `~/Library/Application Support/NovatalisLens/lse/`;
  - `phase2_results.json`, `phase2_links.json` and `shadow_wide.ndjson` in `.../pos/`.

Data: London Strategic Edge.
