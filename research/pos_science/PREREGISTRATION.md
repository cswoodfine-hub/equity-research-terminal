# Pre-registration: does genetic support separate Phase 3 outcomes? (phase 1)

Written 4 December 2026, before any genetic score was fetched or computed. Known before
writing: the book's base-rate odds rank these outcomes at AUC 0.53 (edge test of
2026-11-23); the published work finds targets with human genetic support about twice to
2.6 times as likely to reach approval (Nelson 2015, King 2019, Minikel 2024).

## Events

Every Phase 3 result the book's reader signed positive or negative (`trial_readouts`,
phase 3) from 1 January 2024, folded: the same company and drug within 30 days is one
event, negative if any of its rows is negative. 195 rows before folding (169 positive, 26
negative).

## The score

- **Drug to target:** the drug's name matched to the company's asset in the book, then to
  Open Targets (search, drug), its mechanisms of action, and their target genes (ChEMBL's,
  as Open Targets carries them).
- **Disease:** the asset's indications in the book (`asset_indications`, with MeSH ids)
  and the conditions of its Phase 3 trials in the registry table, mapped to Open Targets
  disease ids; narrowed to those named in the announcement's own text where any are, else
  all of them (flagged as unspecific).
- **Genetic support:** the Open Targets genetic association score (datatype
  `genetic_association`) for the target and disease, the maximum over the drug's targets
  and the event's diseases. Nought where Open Targets holds no genetic evidence for any pair.
  Events whose drug maps to no target (most antibodies to non-human targets, vaccines, gene
  therapies replacing a gene) are reported apart and not scored.

## Tests (each one, no others)

- **H1:** the score ranks positive above negative results: AUC above 0.5, with an
  interval from resampling companies.
- **H2:** the positive rate among events with any genetic support (score above nought)
  is higher than among those without; difference with the same interval.
- Beside both: the base-rate odds' AUC on the same events.

## What it cannot show

26 negatives make the interval wide. The sample is announcement-selected (companies
announce wins more readily than losses). A pass here is a first read only; the full model
(phase 2) is trained on the registry's completed trials with labels from Drugs@FDA.

## Amendment, 4 December 2026, after the first three rows and before any outcome was compared

Asciminib in chronic myeloid leukaemia scored nought: its genetic evidence (the BCR-ABL
fusion) is somatic, which Open Targets files as `somatic_mutation`, not
`genetic_association`. The registered score stays germline only. A secondary score, the
larger of the two datatypes, is recorded beside it and its AUC reported as secondary, as
Minikel 2024 counts oncology support.

## Robustness pass, 4 December 2026, after the registered result was seen

The registered test scored 68 of 176 events (H1 AUC 0.48, interval 0.32 to 0.69): 84
drugs found no target in Open Targets' drug index (among them remibrutinib, ivonescimab
and empasiprubart) and 24 found no disease. At the analyst's request the mapping is
repaired and the same tests rerun: targets from ChEMBL's own mechanism records (the
parent molecule's, target components to gene symbols, symbols to Ensembl ids through
Open Targets), and diseases through Open Targets' search where the exact-name mapping
found none. Nothing else changes. Because the registered result had been seen, this is
a robustness check, not a new test, and is reported as such.

# Phase 2: a model of trial success from the registry (pre-registration)

Written 4 December 2026, before any registry record for phase 2 was fetched. AACT now
needs an account to download, so the same data is read from ClinicalTrials.gov's own API
(v2): industry-sponsored interventional Phase 2, 2/3 and 3 trials with a primary
completion from 2008 to 2023 (32,943, of which 19,541 have posted results).

## Labels

- **Primary, A: met the primary endpoint.** A trial whose posted results carry a
  statistical analysis of a primary outcome: met where any primary analysis reports a
  p-value of 0.05 or less, missed where every one is above it. Trials without such an
  analysis carry no A label.
- **Secondary, B: stopped for lack of efficacy.** A terminated trial whose stated reason
  names efficacy or futility (missed); a completed trial with label A met (met).

## Features: only what was known when the trial started

From the registry's design fields, which an outcome does not edit: phase; allocation;
masking; arm types (placebo comparator, active comparator); number of arms; primary
purpose; intervention type; the condition's MeSH branch (therapeutic area); oncology;
the primary endpoint's kind from its words (survival or mortality, event or time to
event, response rate, scale or score, biomarker or laboratory value); the sponsor's size
(trials registered before this one) and its record (its share of A-met among its trials
that completed before this one started); how many earlier trials the same intervention
had; and genetic support where the intervention maps to a target (Open Targets, as in
phase 1). Not used: enrollment, site counts, status, dates after the start, anything from
the results section.

## Model and test

- Baseline: the met rate by phase and therapeutic area, from the training years.
- Model: L2-regularised logistic regression on the features above.
- **Out of time:** fitted on trials with primary completion up to 2018, tested on 2019 to
  2023, which the fit never sees. Reported: AUC and Brier for the model and the baseline,
  the difference with an interval from resampling sponsors, and calibration in tenths.
- **Passing:** the model's test AUC above the baseline's, the interval on the difference
  above nought, and its calibration within 5 points in each tenth with 50 or more trials.
- Each feature's coefficient is reported. A feature dropped or a cut tried after the test
  set is seen is reported as searched.

## Round two, 5 December 2026, after the first out-of-time result was seen

The first fit (test AUC 0.691 against the baseline's 0.646, interval on the gain 0.023 to
0.067) failed calibration by 4 to 7 points, and its third largest coefficient was the
number of arms, which label A rewards for multiplicity: more arms, more primary analyses,
more chances of one p at 0.05 or less. Three changes, written before any of them is run.
Because the test years have been seen, every result of this round is reported as
searched, beside the first fit, which stands as the registered result.

- **Label A2: the first comparison against control.** A trial with at least one control
  arm in its protocol (placebo, sham, active comparator or no intervention). On its first
  listed primary outcome measure with analyses, the first listed analysis that sets an
  experimental group against a control group, a group being control where its title is a
  control arm's label (either containing the other, case and punctuation aside) or names
  placebo, vehicle or sham. Met where that one p-value is 0.05 or less, missed where it is
  above, the "> x" rule as for A. One analysis a trial, so the number of arms cannot buy a
  win; single-arm trials carry no A2. The first listed comparison is usually the main one
  (the highest dose, the intention-to-treat set); it is a convention, not a reading of
  each trial.
- **Genetic support, the feature already registered.** Each trial's drug and biologic
  interventions to targets through Open Targets' drug index and ChEMBL's measured activity
  (as in the phase 1 robustness pass), its conditions to diseases through Open Targets'
  exact-name mapping, and the largest germline genetic association score across the
  pairs. Two features: the score where mapped, nought where not, and whether it mapped.
  The somatic score is recorded and not used, as in phase 1.
- **Shadow mode.** The refitted model is applied to the book's pending Phase 2 and 3
  readouts whose registry record it can read, and each prediction is appended, dated, to
  `pos/shadow.ndjson` beside the book's own odds for the same gate. Nothing reaches the
  book. Each is scored when the book resolves the readout. This is the out-of-sample test
  that cannot have been seen: it is judged on 50 resolved readouts by AUC against the
  book's odds and by Brier.

Reported for A2: the same table as the first fit (AUC, Brier, the gain over the baseline
with its interval, calibration in tenths, every coefficient), once without and once with
the genetic features. An intercept re-estimated on the last three training years
(2016 to 2018) is reported beside the plain fit as a calibration check, searched.

## Round three, 5 December 2026: the drug's own Phase 2 result

Written before any Phase 2 result was linked to a Phase 3 trial. The test years have been
seen for the design features (rounds one and two), not for this feature.

**The feature.** For a Phase 3 or 2/3 trial carrying label A2, the drug's earlier Phase 2
trials in the registry: a Phase 2 trial whose experimental arms share a drug with the
Phase 3's experimental arms (names cleaned as in `genetics_registry.clean_names`, a name
that is a comparator in either trial not counted), that shares a MeSH branch with it, and
whose primary completion is before the Phase 3's start. Of those carrying label A2:
- `p2_met`: any met its first comparison against control;
- `p2_z`: the largest z of those comparisons, from the p-value (two-sided, z = Φ⁻¹(1 − p/2),
  capped at 5; a "> x" p-value counted at x);
- `p2_effect`: that z scaled by the trial's size, 2z / sqrt(enrolment), a standardised
  effect that does not grow with the sample;
- `p2_linked`: whether any such Phase 2 exists.

**Tests, out of time as before** (train to 2018 completions, test 2019 to 2023), on
Phase 3 and 2/3 trials only:
1. The met rate of the Phase 3 by its Phase 2 status (met, missed, none on file), with
   intervals from resampling sponsors, in each period.
2. The AUC of `p2_effect` and of `p2_z` among linked Phase 3s, test years.
3. The round two A2 model refitted with the four features: test AUC against the same
   model without them, the gain's interval from resampling sponsors. Passing: the
   interval above nought.

The Phase 2's completion, not its results posting, dates it: sponsors announce a topline
long before posting, so the market has the sign at completion. That is an assumption, and
the posting date is reported beside it.

## Round three, shadow mode widened, 5 December 2026

Written before any trial below was fetched. The book's pending gates resolve at about
ten a quarter, so the registered test of 50 would take more than a year. This adds a
second, wider forward test that the registry resolves by itself.

- **Trials.** Every industry-sponsored interventional Phase 2, 2/3 or 3 trial with a
  control arm (placebo, sham, active comparator or no intervention), a drug or biologic
  intervention, a primary completion from 1 June 2025 to 30 November 2026, and no results
  posted on 5 December 2026. Fetched from ClinicalTrials.gov's API (v2).
- **Predictions.** The round two A2 model without genetic features (`model_a2.json`,
  fitted on completions to 2018), its features built exactly as shadow mode builds them,
  and the training years' phase-and-area met rate as the baseline. One row a trial in
  `pos/shadow_wide.ndjson`, dated 5 December 2026. Nothing is refitted.
- **Resolution.** A trial resolves when its results post with a label A2, the first
  posting after 5 December 2026 (a record whose results first posted on or before that
  date is dropped).
- **The test.** When 200 have resolved: the model's AUC against the baseline's, the
  difference's interval from resampling sponsors, and the Brier score of each. Passing: the
  interval above nought. Read every quarter until then, counted, not scored.
