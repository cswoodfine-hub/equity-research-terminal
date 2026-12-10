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

Run on 10 December 2026 by `research/launch_productivity/study.py`, which reads every rate
through `future_pipeline.py` itself. Two books, as registered: the book published at
06:01 UTC that day, and the same book with `data/product_revenue.csv` loaded, which
carries GSK's product sales and Eylea's revenue (merged in PR #18 at 10:43 UTC, after
that book was built). The numbers below are the published book's; the second book gives
the same R2 and R3 results, because GSK's 2019 lines cover 0.49 of its reported revenue
and stay out of the 2019 panel. Full output: `research/launch_productivity/results_*.json`.

### R1. The pool gate

Applied. Two defects found, both data, neither a model claim:

- Regeneron: product lines cover 0.41 of reported revenue in 2025 and it leaves the pool.
- BioMarin: a subtotal row, "Products Excluding ALDURAZYME", was read as a product and
  doubled its product revenue past the $5bn floor. `approval_dates.is_product_line` now
  treats a line naming what it excludes as a subtotal, and BioMarin's $3.2bn leaves the
  pool on size.

The pool moves from 0.321 on 16 filers (k 38.2) to 0.330 on 14 (k 31.9). With the PR #18
rows loaded it is 0.319 on 16 (k 30.9): GSK enters at 0.280 on 11 launches, and
Regeneron enters again at 0.000. Its lines now cover 0.96 of its revenue, but they are
Dupixent (partner funded), Eylea (2011) and Eylea HD (dated from Eylea as a switch form).
Libtayo, its one counted launch, has no line on file. Its rate under the module's rules
would be about 0.05.

### R2. Which rate predicts the next launches

**Sample.** 6 filers counted at both anchors: Amgen, Biogen, Bristol Myers, Gilead,
Lilly and Merck. Product revenue by line before 2020 is on file for few filers.
AstraZeneca, Novo Nordisk, Pfizer, AbbVie and Regeneron have no 2019 lines. Johnson &
Johnson (0.43), Sanofi (0.28), Novartis (0.11) and GSK (0.49) fall below the R1 gate.
Six filers is the sample the rule allowed. It gives the test little power, and the
intervals below show how little.

**At the 2019 anchor** the pool is 0.226 and credibility finds no difference between
filers beyond their noise (tau2 below zero), so the blend as built gives every filer the
pool. E2 equals E0.

**Realised, 2020 to 2025 launches** (ramp-corrected, over R&D 2019 to 2024): Lilly 1.355
(Mounjaro and Zepbound), Amgen 0.137, Bristol Myers 0.087, Merck 0.045, Gilead 0.041,
Biogen 0.040. Median 0.066; pooled across the six, 0.299, all of it Lilly.

| Candidate | Error | Gain on E2 | 95% interval | Passes |
|---|---|---|---|---|
| E0 pool | 1.380 | 0 | 0 to 0 | no |
| E1 own | 1.538 | -0.157 | -0.472 to 0.176 | no |
| E2 blend (incumbent) | 1.380 | | | |
| E3 k out of sample | 1.380 | 0 | 0 to 0 | no |
| F1 R&D intensity | 1.407 | -0.026 | -0.564 to 0.408 | no |
| F2 free cash flow margin | 1.041 | 0.339 | -0.214 to 0.892 | no |
| F3 net debt to cash flow | 1.686 | -0.306 | -1.275 to 0.288 | no |
| F4 bought launches | not testable | | | |

- E3 picked k = infinity for every held-out filer, which is the pool.
- The filer's own record predicted worse than the pool. Bristol Myers, Gilead and Biogen
  ran well above the pool in 2019 and well below it after.
- F2 came closest. Its fitted sign is negative: a higher free cash flow margin in 2019
  went with lower later productivity, set by Lilly (lowest margin, highest realised) and
  Biogen (highest margin, near the lowest). Its interval spans zero on six filers.
- F4 could not be run. No launch in the six filers' 2008 to 2019 windows is logged as
  bought, so the factor is zero for all six.

**Decision.** Nothing passes. E2 stays, and the blend is unchanged. No financial factor
enters, so the funding diagnostic (R4) moves no value.

### R3. Does productivity fall for later cohorts

Across the R2 sample: launches approved 2014 to 2019 earn 0.376 a dollar of the R&D
before them, and those approved 2020 to 2025 earn 0.299. d = 3.7% a year, 95% interval
-16.4% to 31.0%. **It fails, and the constant rate stays.**

Shown and not decided on: across the 14 filers counted today, which is not the
registered sample, 0.442 against 0.219, d = 11.1% a year, interval -1.0% to 23.4%. With
the PR #18 rows, 16 filers, d = 11.6%, interval -0.5% to 23.7%. This misses the rule
narrowly. It is the test to register again once more years of product lines are on
file. The ramp correction carries most of the 2020 to 2025 cohort's weight, since a
launch one year old is scaled up about tenfold, so a wrong curve moves d either way.

### What this says about the line

- The test cannot tell the blend from the pool: at 2019 the method itself chose the
  pool. It says the own record is no better a guide, which supports leaning on the pool
  as today's weights do (Bristol Myers 18% own).
- It does not say the pool's level is right. Five of the six filers realised well below
  the 2019 pool and one realised six times it. The line is a mean over a skewed outcome,
  and a company's value from it is an estimate resting on that mean. The bridge says so
  (R4).
