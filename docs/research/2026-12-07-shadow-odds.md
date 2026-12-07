# Readout-specific odds in shadow mode (plan step 5)

Logged 7 December 2026 under `research/edge/PREREGISTRATION.md` ("Step 5"), written before
any shadow probability was computed. One row a pending gate in
`research/edge/shadow_ledger.ndjson` (`backend/.venv/bin/python research/edge/shadow_step5.py`;
`... score` counts what has resolved). Nothing in the book changed and nothing is scored
yet: the first look is at 50 Phase 3 readouts resolved after today.

## The short version

- **Four shadow forecasters now sit beside the book's odds on the 257 pending gates,**
  each dated before its readout.
- **Recalibrating the level (S0) covers every Phase 3 gate.** The book's Phase 3 odds have
  a median of 0.58; recalibrated on the step 2 baseline they read 0.81, the level announced
  readouts actually meet. It adds no ranking, only the level.
- **The registry feature model (S3) covers 69 of the 154 Phase 3 gates** (110 gates in
  all), median 0.69.
- **Trial-specific odds from Phase 2 (S1) reach only 7 gates.** Most drugs have no Phase 2
  with a posted comparison against control (54 of the 73 Phase 3 gates that name a trial).
  The seven run from 0.12 (etentamig) to 0.99 (ziltivekimab, a 36-patient Phase 2 carried
  to 332).
- **First-cycle odds (S2) cut every FDA decision by about a third.** The book prices a
  decision date at the eventual approval rate (0.87 for relutrigine and ulixacaltamide);
  the chance of approval on that date, at Sacks' first-cycle share, is 0.59. Seven
  decisions, all first cycle; the book holds no advisory committee votes.

## Coverage

| Forecaster | What it is | Gates covered | Median |
|---|---|---|---|
| Book | Live p_gate, else pos_now | 257 | 0.58 (Phase 3) |
| S0 | Book recalibrated: expit(0.939 + 1.669·logit p) | 154 Phase 3 | 0.81 |
| S1 | Phase 2 z shrunk by 1/1.7, carried to the Phase 3's size | 7 | 0.45 |
| S2 | FDA decision on the date: first cycle, or resubmission | 7 | 0.59 |
| S3 | Registry model (A2 label), recalibrated | 110 (69 Phase 3) | 0.69 |
| Flat | Met share of announced Phase 3 readouts | all | 0.824 |

### The seven FDA decisions

| Ticker | Decision | Date | Book | First cycle |
|---|---|---|---|---|
| PRAX | relutrigine | 2026-12-27 | 0.867 | 0.590 |
| NVO | CagriSema | 2026-12-31 | 0.894 | 0.608 |
| DYN | DYNE-251 | 2027-01-21 | 0.867 | 0.590 |
| PRAX | ulixacaltamide | 2027-01-29 | 0.867 | 0.590 |
| SRPT | Amondys 45 | 2027-02-28 | 0.689 | 0.469 |
| SRPT | Vyondys 53 | 2027-02-28 | 0.719 | 0.489 |
| NVO | denecimig | 2027-06-30 | 0.942 | 0.641 |

### The seven Phase 3s with a Phase 2 link

| Ticker | Drug | Book | S1 | Phase 2 z, n | Phase 3 n | S3 |
|---|---|---|---|---|---|---|
| ABBV | etentamig | 0.58 | 0.12 | 0.80, 317 | 421 | 0.51 |
| BIIB | felzartamab | 0.65 | 0.26 | 0.41, 54 | 454 | 0.75 |
| PFE | ibuzatrelvir | 0.60 | 0.30 | 1.59, 156 | 300 | 0.72 |
| BIIB | litifilimab | 0.67 | 0.45 | 2.09, 264 | 562 | 0.73 |
| JNJ | seltorexant | 0.56 | 0.46 | 1.02, 88 | 752 | 0.72 |
| PFE | disitamab vedotin | 0.48 | 0.51 | 3.89, 540 | 412 | 0.58 |
| NVO | ziltivekimab | 0.51 | 0.99 | 3.89, 36 | 332 | 0.72 |

Litifilimab read out positive on 3 December, before this was logged, so it does not
count toward the score; it is listed because it was in the 4 December record.

## Limits

- **S1 rests on a feature that failed out of time** (AUC 0.53, 2019 to 2023) and covers
  seven gates. It is logged because the plan registered it, not because it is expected
  to help.
- **S0 is fitted on announced readouts,** which are 82% met. A gate whose failure is never
  announced is not in that population, so S0 may run high on the gates that matter most.
- **S2's first-cycle share is from new molecules approved 2000 to 2012.** Recent first-
  cycle rates are probably higher; the factor is a registered starting point, not a
  measurement on this book.
- **The registry model predicts the first comparison against control,** not the primary
  endpoint as the sponsor states it, so S3's level and the label differ slightly.

## The scores (registered, none yet)

Phase 3 gates scored on "primary endpoint met", FDA decisions on approval on the
decision, each forecaster against the book's live odds and the flat rate on what it
covers: Brier, log loss, AUC, CORP and the company-clustered loss differential, at 50,
100 and 150 resolved Phase 3 readouts, |t| > 4 at the first two looks and > 3 at the last.
A forecaster that does not beat the book's live odds at the last look is not adopted.
