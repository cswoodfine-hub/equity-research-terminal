# The readout report's four measurements, built (7 December 2026)

The four parts of "How a researcher could earn a genuine advantage in 2027" in
`reports/Biopharma opportunity and readout edge.md`, registered as step 10 in
`research/edge/PREREGISTRATION.md` before any figure here was computed, with one amendment
written after the first smile fits and before any event resolved. Nothing in the book
changed. Research, not advice.

## The short version

- **Three of the four were already half built.**
  - Step 3 sizes each readout's gap from options.
  - The local pending-odds study already reads the two expiries around each readout.
  - Step 4a already reverse-solved every large gap.
  - What is new: a market-sized gap per readout, the market's own odds from the options
    smile, a scored 2027 forecast set with the report's evidence-adjusted odds, the
    offering split, and the three named gaps solved input by input.
- **The book's gaps are about 16 times too small.** On the 17 clean pending readouts,
  options carried to a gap at the book's odds give a median 16 times the book's gap. This
  echoes step 3's 65 times on the MarketData record.
- **The options smile gives the market's own odds for one readout so far.**
  - 54 fits passed study 1's test, but most read the stock's general skew. 33 sit at the
    fit's bounds, and 32 share an expiry with another of the company's events.
  - After the amendment's four conditions, one readout counts: uniQure's AMT-130, whose
    approval the options put at **0.33** (interval 0.30 to 0.35).
  - That is against the book's 0.94 and the report's evidence-adjusted 0.50.
- **Offerings do not explain the give-back after good results.**

  | Met readout, share up | Events (companies) | 63 sessions vs XBI, mean | Median |
  |---|---|---|---|
  | Offering within 30 days | 14 (12) | −14.0% | −17.5% |
  | No offering | 80 (30) | −6.7% | −7.1% |

  The difference (−7.4 points) has a t of −0.78, and the give-back is present, and
  stronger against the placebo, without an offering.
- **Two of the three named gaps are partly peaks and partly views; Lilly's is not about
  Foundayo.**
  - Vaxcyte: the market's implied peak closes 45% to 65% of the gap.
  - Revolution: the implied peak closes 39% to 49%.
  - Lilly: Foundayo is worth $49.80 a share against a $772.60 gap.

## 10a. Market-sized gaps and the market's own odds

`research/lse_readouts/pending_odds.py`, version 2 rows in the local ledger (London
Strategic Edge data: per-readout rows stay in the local store). Read on 4 December closes,
78 pending readouts inside 200 days, 51 calls.

- **Market-sized gaps.** The two-expiry event move m carried to a gap at the book's odds,
  m / sqrt(p(1 − p)), with 2m (the least any odds allow) beside it. On the 17 readouts with
  no results day in the window, it is a median 16 times the book's own gap.
- **The smile odds.**
  - Study 1's two-outcome fit, run on the first expiry after each readout: 54 kept, 24
    not, for too few strikes, no fit better than one lognormal, or no expiry.
  - Most kept fits are not the readout's own. For the big pharmas the odds come out 0.87
    to 0.98 on events worth under 1% of the price, and every event a company has in one
    expiry gets the same odds. The fit is reading the share's skew.
  - The amendment counts a fit only where:
    - the interval is narrower than 0.3;
    - the odds lie inside 0.03 to 0.97;
    - the readout is the company's only event in that expiry;
    - the book's gap is 5% of the price or more.
  - One readout passes all four: AMT-130.
- **Why AMT-130 is worth noting, not acting on.** The options put the Huntington's gene
  therapy's approval at about a third. The book says 0.94, and its own legs contradict its
  universe table (the report lists this row among those to fix). The report's
  evidence-adjusted figure is 0.50, on the FDA reversing twice on external controls.
  One fit is not a result; it is the kind of disagreement the forecast set will score.

## 10b. The 2027 forecast set

`research/edge/forecast_set.py`, now in the daily run, with the market odds read daily
beside it (`daily_log.py`, "step 10 forecast set" and "step 10 market odds").

- **172 pending readouts and decisions** to the end of 2027 are logged with:
  - the book's odds;
  - S0, the recalibration, on 92 Phase 3 gates;
  - the step 3 market gap;
  - E1, the report's evidence-adjusted odds, on 22.

  E1 comes from `research/edge/evidence_odds_2026-12-07.csv`. It is 21 events, one of
  which two companies share. It is never revised.
- **Kyverna and PepGen are not covered.** Kyverna's approval and PepGen's FREEDOM2 have no
  pending catalyst to match, so they carry no E1.
- **Scoring:**
  - Brier and log loss for each forecaster, from the newest row before each event.
  - The encompassing test: does the book's term carry weight beside the market's? It is
    read at 30 resolved events with both forecasts across 10 companies, at |t| > 3.
  - Today: 0 resolved. Events that resolved before their first row are never scored.

## 10c. The give-back after met readouts, by offering

`research/edge/offering_split.py`. Prospectus dates (424B4 and 424B5) are from EDGAR for
73 companies, cached in `research/edge/offerings_424b.json`; no company was missing. The
events are study 7's met readouts with the share up over the reaction, 101 in all, and 7 at
the one company without a CIK are left out.

| Group | Events | Companies | Measured at 63 sessions | Mean vs XBI | Median | Over the placebo, after costs |
|---|---|---|---|---|---|---|
| Offering within 30 days | 14 | 12 | 11 | −14.0% | −17.5% | +13.1%, t 1.17 by month, 1.18 by company |
| No offering | 80 | 30 | 57 | −6.7% | −7.1% | +10.4%, t 1.99 by month, 3.50 by company |

(The placebo column is on the rule's side: positive means the group lagged.)

- **The supply story is not supported.** The offering group lags more, but the difference
  (−7.4 points) has a company-clustered t of −0.78. Most of the give-back, and nearly all
  of its statistical weight, sits in readouts with no offering.
- **Something else drives it.** The searched rule `readout_positive_lag` still needs a t of
  3 on later events. The no-offering group's t of 3.5 by company is on the events it was
  found on, so it counts for nothing yet.
- **Offerings after good data are less common than assumed:** 14 of 94 met readouts (15%)
  were followed by a prospectus within 30 days.

## 10d. Three named gaps, one input at a time

`research/edge/named_gaps.py`, on today's book (spend to launch included). "Closes" is the
share of the gap between equity and price that the single input closes.

| Input moved alone | Vaxcyte, VAX-31 | Revolution, Rasonque | Lilly, Foundayo |
|---|---|---|---|
| Equity / close | $10.02 / $65.04 | $68.28 / $179.38 | $621.75 / $1,394.32 |
| Peak at the market-implied | 45% to 65% (×3.7 to ×4.9) | 39% to 49% (×1.8 to ×2.2) | not studied |
| Peak ×1.3 / ×1.65 (A3) | 5% / 11% | 15% / 32% | 0% / 0% |
| Odds to the recalibration or 0.95 | 1% / 0% | already 1.0 | already 1.0 |
| Launch a year earlier | 1% | 5% | 1% |
| Unmodelled indications (A2) | 9% (one Phase 3) | none | none |
| breakpoints' solve on the asset | no lever reaches the price alone | none | none |

- **Vaxcyte and Revolution: half sizing error, half view.** No sourced input closes most
  of either gap. The peak the market implies closes about half; nothing else closes more
  than a tenth. What remains is a view on the size of a pneumococcal franchise and of RAS
  inhibition beyond second-line pancreatic cancer. Those are judgements to make, not
  model faults.
- **Lilly's gap is not Foundayo.**
  - Foundayo is $49.80 a share; the gap is $772.60. Even doubling the drug would close 6%.
  - Step 4a named the company's growth fade as the one plausible lever.
  - Corrected 8 December: the first run raised Foundayo's ceiling without re-solving the
    launch growth rate that reaches it, so the trial moved nothing. With the engine's own
    lever (`forecast_view.apply_lever`), a peak 1.65 times higher adds about $25 a share,
    3% of the gap. The model was right; the script was not.

## What changed in the repository

- **New scripts:** `research/edge/forecast_set.py`, `offering_split.py` and
  `named_gaps.py`.
- **New data files:** `evidence_odds_2026-12-07.csv` and `offerings_424b.json`, with
  their dated output files.
- **Changed:** `research/lse_readouts/pending_odds.py` gains version 2 (market gaps, smile
  odds, the last weekday by default).
- **Daily run:** `research/edge/daily_log.py` runs the forecast set and the market odds
  every day.
- **Tests:** `research/edge/test_portfolio.py` covers the smile rule, the recalibration and
  the evidence file.
