# The gate odds, scored: the before-state (plan steps 1 and 2)

Run 7 December 2026 under `research/edge/PREREGISTRATION.md`, written before any score was
computed. Numbers frozen in `research/edge/baseline_2026-12-07.json`
(`backend/.venv/bin/python research/edge/score_gates.py`). Nothing in the book changed.

## The short version

- **The book's base-rate odds are worse than a flat rate, because their level is wrong.**
  On 113 Phase 3 readouts labelled "primary endpoint met", the book's gate rate averages
  58% while 82% of announced readouts met their endpoint. Brier 0.202 against 0.154 for a
  flat rate built only from earlier events (Brier skill −31%, t 2.05 by company: below the
  registered bar of 3). On the reader's old positive or negative sign the gap clears the
  bar: 0.204 against 0.119, t 5.36.
- **There is almost no ranking in them.** AUC 0.59 (0.39 to 0.70) on the new label, 0.52 on
  the old. Of the 0.202 Brier score, 0.058 is miscalibration and 0.007 is discrimination
  (CORP). Recalibrating the level (A4) would recover most of the loss and add no skill.
- **The market benchmark built from the tape fails as a benchmark.** F3 (one leg from the
  event's own reaction, the other a pooled median) scores AUC 0.32 and Brier 0.240. With
  one leg pooled, q measures the size of the surprise more than what the market priced.
  The encompassing regression therefore says nothing yet: book term t 1.82, market term
  t −0.86, neither near 3.
- **The book's own legs cannot carry a market probability at all.** On the 10 live events
  with a gate recorded beforehand, p = (price − value on failure) / (value on success −
  value on failure) fell inside 0 to 1 on none of 10 (from −10,028 to 2,929). The price
  sits far outside the book's two legs: the same finding as 59 of 62, from the other side.
- **The live record cannot be scored yet.** 10 events, 8 met, 2 unclear, no misses.

This is the before-state. It claims no edge and finds none. It says the order of the plan
holds: the odds' level is a quick fix, and the market comparison waits on step 3 (legs).

## The label change (A4)

The new label reads the result sentence for a stated primary endpoint (`labels.py`, rules
fixed before scoring, one amendment recorded before any forecast was computed).

| Phase 3, from 2024 | Reader's sign | Primary endpoint |
|---|---|---|
| Events (folded) | 193 | 193 |
| Labelled | 193 (167 positive, 26 negative) | 136 (112 met, 24 missed) |
| Unclear, left out | none | 57 (55 of them signed positive) |
| Success rate | 86.5% | 82.4% |

Most of what the old label called a win and the new one leaves out is "positive topline
results" with no primary endpoint named. Phase 2 has one miss in 43 events and is
described, not scored.

## Scores, Phase 3, primary endpoint label

113 events where every forecast exists (the flat rate starts at the 21st event), 92 met,
21 missed, 26 companies, February 2025 to November 2026.

| | F0 flat | F1 book rate | F3 market, tape |
|---|---|---|---|
| Mean forecast | 0.831 | 0.584 | 0.801 |
| Brier | **0.154** | 0.202 | 0.240 |
| Log loss | 0.491 | 0.596 | 0.890 |
| AUC (company resamples) | 0.42 (0.31 to 0.58) | 0.59 (0.39 to 0.70) | 0.32 (0.05 to 0.53) |
| CORP miscalibration | 0.003 | 0.058 | 0.089 |
| CORP discrimination | 0.000 | 0.007 | 0.000 |
| Murphy reliability / resolution | 0.007 / 0.004 | 0.057 / 0.007 | 0.108 / 0.024 |
| Calibration intercept, slope | 3.28, −1.11 | 0.94, 1.67 (±1.25) | 2.09, −0.24 |

Uncertainty (the flat in-sample Brier) is 0.151 throughout.

- F1 against F0: Brier loss +0.048 a readout, t 2.05 (26 companies). Not past 3.
- F1 against F3: −0.038, t −1.24.
- Encompassing, outcome on logit F1 and logit F3: book 1.89 (se 1.04, t 1.82), market −0.25
  (se 0.29, t −0.86).

## Sensitivity S1, the reader's sign

169 events, 146 positive, 33 companies. F0 0.119, F1 0.204, F3 0.197. F1 against F0: +0.085,
**t 5.36**. AUC F1 0.52. Encompassing: book t 0.41, market t −0.57. On the old label the book's
odds are worse than a flat rate past the registered bar, and the label change narrows that
mostly by removing wins.

## The live record

| Ticker | Drug | Date | Label | Book p_gate | p on book legs |
|---|---|---|---|---|---|
| ROG | sefaxersen | 2026-10-23 | unclear | 0.578 | 136.2 |
| LLY | retatrutide | 2026-10-28 | met | 0.979 | 38.0 |
| ARGX | efgartigimod | 2026-11-09 | met | 0.578 | 2.9 |
| LLY | Foundayo | 2026-11-09 | met | 0.578 | 2,929 |
| PEPG | PGN-EDODM1 | 2026-11-10 | unclear | none | −0.07 |
| MRK | sacituzumab tirumotecan | 2026-11-20 | met | 0.773 | −43.6 |
| GSK | Exdensur | 2026-11-25 | met | 0.578 | −10,028 |
| NVS | Rhapsido | 2026-11-30 | met | 0.578 | −584 |
| ARGX | empasiprubart | 2026-12-02 | met | none | 12.6 |
| BIIB | litifilimab | 2026-12-03 | met | 0.667 | 2.0 |

## Limits

- F1 replays the rate with today's asset attributes (area, modality, prevalence). 34 of
  193 events matched no asset and took the all-indications row.
- The sample is announced readouts, 82% met: a selected population, which is why a flat
  rate is hard to beat and why the book's registry-based level is too low here.
- F3 uses the realised reaction, so it is an ex-post read and could never be traded. Its
  failure is a finding about the construction, not about the market.
- 21 misses and 26 companies: every interval is wide. Nothing here clears t 3 except the
  old-label comparison against a flat rate.

## What this freezes

The before-state for every later change to odds or legs: Brier 0.202, AUC 0.59, CORP
miscalibration 0.058 and discrimination 0.007 for the book's rate on 113 primary-labelled
Phase 3 readouts. Later changes are scored on events after 7 December 2026, at the forward
looks the pre-registration fixes (50, 100, 150 gates).
