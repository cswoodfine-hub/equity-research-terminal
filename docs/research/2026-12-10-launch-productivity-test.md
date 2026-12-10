# Launch productivity, tested against what came next (10 December 2026)

The line for launches beyond the named pipeline (`backend/future_pipeline.py`) values the
next generation of drugs from what each company's R&D has bought before: a filer's own
rate blended with a pool of large filers by credibility. `docs/ACTION_PLAN.md` notes it
has never been tested against realised launch economics. This note does that.

**Part 1 is the registration, written and committed before any result was computed.**
Results go in Part 2, below it. Part 1 is not edited after Part 2 exists.

What was known when this was written: today's rates at the 2025 anchor (BMY 0.154 own,
0.295 blended; pool 0.321, k = 38; Regeneron counted with no launches). No rate at the
2019 anchor, no realised rate and no factor has been computed.

## Part 1. Registration

### R1. The pool takes only filers whose product lines are on file

A filer enters the pool today when its R&D window is complete, its product revenue is
over $5bn and its lines are dated. Nothing checks that the lines on file cover what it
sells. Regeneron is counted with $30bn of R&D and no launches, because the only line on
file for 2025 is its Dupixent collaboration share, which the rate excludes as partner
funded.

Rule, adopted as a data-quality gate rather than a model claim: product lines on file in
the anchor year must reach `productivity.MIN_REVENUE_COVERAGE` (0.5) of the filer's
reported `Revenues` for that fiscal year, or it is shown and not pooled. The threshold is
the book's existing one for the same question, so it is not chosen here.

### R2. Which rate predicts a filer's next launches

**Then.** At anchor 2019, each filer's rate exactly as `filer_productivity` builds it
(revenue in FY2019 from drugs first approved in the 12 years to 2019, over R&D in the 12
years 2007 to 2018), the pool as `pooled()` builds it with R1's gate, and the credibility
blend as `credibility()` and `blend()` build it on the 2019 panel.

**Realised.** For each filer: revenue in FY2025 from drugs first approved 2020-01-01 to
2025-12-31, with the module's exclusions (acquired, partner funded, a switch form dated
from its parent), over R&D in the six years 2019 to 2024. Each launch's FY2025 revenue is
first converted to its average level over a 12-year earning life, because the simulation
grants a cohort a flat level for its life and a launch one year old has not climbed. The
conversion uses `data/launch_ramp.csv` with the median nine years to peak: level =
revenue / curve(age / 9) x mean over ages 0 to 11 of min(curve(age / 9), 1), with age the
FY2025 year less the approval year. Same currency conversion as the module.

**Sample.** Filers counted in the pool at both anchors under R1.

**Error.** Mean absolute log error across filers, with predicted and realised rates
floored at 0.02.

**Candidates.**
- E0: the 2019 pool, the same for every filer.
- E1: the filer's own 2019 rate.
- E2: the blend as built today (Buhlmann-Straub k on the 2019 panel). This is the
  incumbent.
- E3: a blend whose k is chosen out of sample. For each filer, k is picked from {1, 2, 3,
  5, 8, 12, 20, 30, 50, 80, 130, 200, infinity} to minimise the error on the other
  filers, then used to predict the held-out one.
- F1 to F4: E2 adjusted by one financial factor at a time, measured at FY2019:
  predicted = E2 x exp(c x z), z the factor standardised across the sample, c fitted on
  the other filers by least squares on log(realised / E2) and applied to the held-out
  one.
  - F1: R&D intensity, R&D over revenue.
  - F2: free cash flow margin, operating cash flow less capital expenditure, over
    revenue.
  - F3: net debt (total debt less cash) over operating cash flow.
  - F4: reliance on bought launches, the acquired launches' revenue over that plus the
    filer's own recent-launch revenue.

**Decision rule.** A candidate replaces E2 only if its error is lower than E2's and the
95% interval of the improvement, from 2,000 bootstraps resampling filers (the held-out
predictions fixed), lies wholly above zero. If several pass, the one with the lowest
error is taken. If none passes, E2 stays.

**What adoption means.** E3 adopted: `credibility()` takes the k E3 chose on the full
panel, written with its source in `data/future_pipeline_defaults.csv`. A factor adopted:
`blend()` applies its fitted adjustment. Either moves every valuation, and the effect on
each is reported.

### R3. Does productivity fall for later cohorts

Measured like for like. Pooled ramp-corrected rate of the launches approved 2014 to 2019
(FY2025 revenue converted as in R2, over R&D 2013 to 2018), against that of the launches
approved 2020 to 2025 (over R&D 2019 to 2024), across the same filers. Annual decline d =
1 - (late / early) ^ (1 / 6). Bootstrap over filers, 2,000 draws.

**Decision rule.** A per-cohort decline enters `simulate()` only if the 95% interval of d
lies wholly above zero. If it does, a cohort launching in year y earns rate x (1 - d) ^
(y - 2025) for launches after 2025. If it does not, the docstring records the estimate and
its interval, and the constant rate stays.

### R4. Shown either way

- A fair-value lens re-running the company with its own rate in place of the blend, and
  one at the pool rate (`forecast_view._future_pipeline`'s `rate_override`).
- A funding diagnostic: per year, the R&D the line assumes against the cash the book's
  products generate before R&D, less dividends and interest. Shown on the sum, and it
  moves no value unless F1 to F3 passes R2.

### What is not tested here

The 8-year lag, the 12-year life and the ceiling (`docs/perpetuity.md`). The study is
run on main's published book and again once `claude/phase1-book-fixes` (GSK product
sales, Eylea revenue) merges, and both are reported.

## Part 2. Results

Not yet run.
