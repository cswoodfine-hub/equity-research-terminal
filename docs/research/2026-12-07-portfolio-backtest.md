# The Investment Portfolio over the last year (backtest, 7 December 2026)

Registered before it was run: `research/edge/PREREGISTRATION.md`, "P1, a backtest over
the last year". Script `research/edge/portfolio_backtest.py`; figures in
`research/edge/portfolio_backtest_2026-12-07.json`. Month ends from 30 November 2025 to
30 November 2026, price returns (no dividends), 20 basis points a side on turnover.
Research, not advice.

## The short version

- **The portfolio would have trailed its benchmark.** Both versions rose (13% and 16%)
  in a year when XBI rose 30% and XLV 16%. Against the 50/50 XLV and XBI blend they
  were 10 and 7 points behind.
- **The selection added nothing measurable.** Random 20-name portfolios, sized by the
  same rule, would have done about as well. The rebuildable rule sits at the 42nd
  percentile of 1,000 of them, today's holdings at the 53rd.
- **Most of the shortfall is the sizing, not the picks.** The median random portfolio
  also trailed the blend, by 8 points. Weighting by score over volatility leans toward
  steady large names, and this was a year when biotech's volatile names led.
- **Only 45% of the rule can be tested this way.** The street targets and the book's
  values, 55% of its weight, have no history before October 2026. The forward test
  stays the real one.

## What was run

| Run | What it is | Honest? |
|---|---|---|
| A | The rule's three signals with history (momentum, funding, steadiness), rebuilt every month end on what was knowable that day, then sized, capped and filtered as P1 | Point in time; survivors only |
| B | Today's 20 holdings at today's weights, rebalanced monthly | Looks ahead: its momentum signal is this year's return |

## The figures

| | A, rebuilt monthly | B, today's 20 | Eligible names, equal weight |
|---|---|---|---|
| Return, after costs | +13.3% | +16.5% | +23.0% |
| XLV/XBI blend, same mix | +23.7% | +23.7% | +26.4% |
| Over the blend | −10.4 pts | −7.2 pts | −3.4 pts |
| Over an XLV/IBB blend | −8.3 pts | −5.2 pts | |
| Volatility, annual | 19.4% | 21.1% | 23.6% |
| Tracking error | 9.0% | 14.7% | 16.9% |
| Information ratio | −0.91 | −0.35 | −0.09 |
| Months ahead of the blend | 5 of 12 | 5 of 12 | 5 of 12 |
| Worst month-end drawdown | −6.4% | −10.8% | −9.6% |
| Turnover a month | 44% | rebalancing only | |
| Percentile of the placebo | 42nd | 53rd | |

Benchmarks over the year: XBI +30.1%, IBB +26.8%, XLV +16.3%. The placebo's twelve-month
excess over the blend: median −7.8%, 5th to 95th percentile −25.7% to +14.1%.

## Reading it

- **A run of twelve months is one draw.** An information ratio of −0.9 over one year
  is well inside what a rule with no skill, or with some, produces. This neither shows
  the rule works nor that it fails.
- **The drag is mostly structural.** Random sets sized the same way lost 7.8 points to
  the blend, and A lost 10.4, so selection cost about 2.6 points. The sizing gives the
  steadier names more weight, which in practice is pharma and large biotechs, and the
  blend's biotech half is XBI, which weights its small names equally. Against IBB,
  which weights by size, the gap narrows by about 2 points.
- **One name made a large share of A's return.** Moderna rose 156% in the month A held
  it (3.4% weight, August 2026, on news the book's feed does not carry), adding about
  5.6 points. Without it A would have returned about 8%.
- **What A tended to hold:** steady pharma (GSK, Johnson & Johnson, Novartis, AstraZeneca,
  Gilead) through the winter, then Krystal, Arrowhead, Merck and Lantheus as momentum
  turned. Its worst contributors were Structure (−4.0 points), Alnylam and uniQure.
- **Survivors only.** The names are today's covered list, which leaves out companies
  that failed or were bought during the year. That flatters the eligible names more
  than it flatters A, which held few small biotechs.

## What it means for P1

Nothing in P1 changes: the rule is registered and is judged forward. Two things are
worth an amendment before the first read, each to be decided by the analyst and
written down first:

- **The benchmark.** If sizing by volatility stays, the biotech half of the benchmark
  arguably belongs in IBB rather than XBI. Otherwise the portfolio is measured against
  a small-cap index it is built not to resemble.
- **The sizing.** The placebo shows that score over volatility costs about 8 points in a
  year like this one, before any signal acts. An equal-risk cap on the steady names, or
  a looser cohort cap, would change that.
