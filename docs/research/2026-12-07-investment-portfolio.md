# The Investment Portfolio, first build (7 December 2026)

Rule registered before it was computed: `research/edge/PREREGISTRATION.md`, "P1", and the
correction after the first run. Script `research/edge/portfolio.py`; figures in
`research/edge/portfolio_2026-12-07.json`; holdings appended to
`research/edge/portfolio_ledger.ndjson`. Closes of 30 November (the Mac's book has not
synced since). Research, not advice.

## The short version

- **Twenty names, half big pharma, half biotech and cell and gene.** The largest
  positions are Merck, Vertex, AstraZeneca, Bristol and GSK (7.8% each), Axsome (7.7%),
  Johnson & Johnson (6.1%) and Legend (5.7%).
- **It is not the book's top-upside list.** The book's own upside has ranked the wrong
  way so far (one-month IC −0.17, on one independent month) and none of the eight rules
  in the lab has passed. The portfolio ranks four signals with published support, each
  within its cohort, and lets no one of them decide.
- **The portfolio carries what it is built to carry:** a median street target 79% above
  the price (the eligible median is 35%), and a median L5 value 30% above the price
  (eligible: 4%), at about the universe's momentum and volatility. 60% of the weight is in
  companies that generate cash.
- **What it is worth is unknown until it is scored.** It is rebuilt every month end and
  read against its benchmark and a placebo in December 2027. Published effects weaken
  out of sample (McLean and Pontiff 2016, J. Finance: returns about 26% lower out of
  sample and 58% lower after publication), so expect less than the papers report.

## How it is built

| Signal | Weight | Read as | Why it is in |
|---|---|---|---|
| Street | 30% | mean analyst target over close, ranked within cohort | Da and Schaumburg (2011): target-implied return ranked within industry earns alpha where the raw level does not. The one input with a positive measured IC here (+0.14) |
| Value | 25% | L5 midpoint over close, ranked within cohort | The book with step 9's sourced corrections (Phase 3 odds, mean peak, takeover option). Within cohort because the book's level bias differs by cohort (median value over price −4% pharma, −45% biotech) |
| Momentum | 20% | return 12 months to 1 month back, within cohort | Jegadeesh and Titman (1993); within industry, Moskowitz and Grinblatt (1999) |
| Funding | 15% | cash generative or 36+ months of cash 1; 24 to 36 0.67; 12 to 24 0.33 | Issuers underperform (Loughran and Ritter 1995). Low weight: the book's own short-runway test did not pass |
| Steadiness | 10% | one minus the volatility percentile | Lottery-like stocks underperform (Ang, Hodrick, Xing and Zhang 2006; Bali, Cakici and Whitelaw 2011) |

- **Eligible:** 52 of 75. Excluded are names the book cannot value (14), names trading
  under $5mm a day (6) or under $3 (3), and any company burning cash with under 12
  months of it left (none of those reached this filter).
- **Sizing:** the 20 highest scores, each weighted by its score's standard deviation
  above the mean divided by its volatility. This is Grinold's rule: the forecast alpha is
  IC × volatility × score, so the active weight is proportional to score over volatility.
  Each name is held between 2.5% and 8%, cell and gene at most 20%, and no cohort above
  50%. Pharma reaches its cap: the rule wants more of the steady names than the cap
  allows.
- **Benchmark:** the portfolio's cohort mix at formation, 50% XLV and 50% XBI. The bar is
  a date-matched placebo of 1,000 random 20-name sets weighted the same way.
- **Three inputs read neutral, not estimated.** GSK's and Ionis's value signals rest on
  product revenue that is barely on file, so their gap measures missing data. Sanofi's
  street target mixes ordinary-share and ADR figures (range 57 to 136.32).

## The holdings

Street and L5 are the stated value over the 30 November close. Momentum runs from 12 to
1 months back. Rank is the composite's position among the 52 eligible names.

| # | Company | Weight | Street | L5 | Momentum | Funding | The case, and against it |
|---|---|---|---|---|---|---|---|
| 1 | MRK | 7.8% | +13% | +61% | +40% | cash | Top of pharma on value and momentum, with the street above the price. Against: two thirds of revenue loses exclusivity inside five years (Keytruda), which the book models and the market may fear more |
| 2 | VRTX | 7.8% | +19% | +12% | +25% | cash | The street's strongest pharma case, with all three ranked signals positive. Inaxaplin's AMPLITUDE interim is due by mid-2027 |
| 3 | LEGN | 5.7% | +137% | +273% | −19% | 166 mo | The street, the book and L5 all read Carvykti well above the price. Against: a falling share and 76% volatility |
| 4 | AZN | 7.8% | +17% | +24% | −7% | cash | Street and value both above the price at low volatility. Against: momentum is weak |
| 5 | BMY | 7.8% | +6% | +98% | +25% | cash | Top of pharma on L5. Against: most of that gap is the book valuing Bristol's pipeline at the pool's launch productivity (0.295) when its own record (0.154) is what the price pays. The street sees little upside |
| 6 | AXSM | 7.7% | +79% | +62% | −5% | 46 mo | Street and L5 agree, and it is commercial. The AXS-12 decision is due in May 2027 |
| 7 | NTLA | 4.2% | +83% | +210% | +55% | 21 mo | Three of the four ranked signals are at the top of its cohort. Against: lonvo-z's FDA decision on 10 March 2027 is binary, with 21 months of cash |
| 8 | PRAX | 4.2% | +100% | −23% | +53% | 48 mo | Held on the street and momentum. The book reads it below the price, and two FDA decisions land within five weeks (27 December and 29 January) |
| 9 | GSK | 7.8% | +14% | neutral | +1% | cash | Held on the street and its steadiness. Value reads neutral until GSK's product revenue is loaded. The Jemperli decision is due in February 2027 |
| 10 | GPCR | 3.3% | +450% | +10% | −36% | 55 mo | The street's largest gap: 10 buys, none lower than $70 against a $19 price. Against: 93% volatility and a falling share |
| 11 | QURE | 3.0% | +139% | +37% | −8% | 42 mo | Street and L5 agree. Against: 126% volatility, the highest held |
| 12 | BAYN | 5.0% | none | +6% | +53% | cash | Held on momentum and funding. It has no target on file |
| 13 | IONS | 3.3% | +147% | neutral | −46% | 54 mo | Held on the street. Value reads neutral (the same product revenue gap as GSK) |
| 14 | JNJ | 6.1% | +7% | −5% | +33% | cash | The steadiest name in the universe, held on momentum and steadiness, not on value |
| 15 | INCY | 3.6% | +13% | +32% | +11% | cash | Value with modest support from the other signals. About three quarters of revenue loses exclusivity inside five years |
| 16 | VOR | 2.9% | +94% | −49% | +163% | 48 mo | Momentum and the street. The book reads it far below the price |
| 17 | VKTX | 3.0% | +192% | +1% | −26% | 25 mo | Held on the street. The book's spend to launch now cuts its value |
| 18 | RGNX | 2.8% | +145% | +311% | −44% | 20 mo | Street and L5 agree. Against: step 9 lists Regenxbio among the names where the book sits above the market for reasons not yet studied |
| 19 | SRPT | 2.9% | +47% | +28% | −8% | cash | Street and value agree. Two exon-skipper decisions are due on 28 February 2027 |
| 20 | REGN | 3.3% | 0% | +66% | +4% | cash | Held on value and steadiness. The street sees nothing |

**Just missed:** AbbVie (21), Sanofi (22), Beam (23), Biogen (24), Neurocrine (25).

**Not held, and why:**
- **Lilly:** L5 −38%, street +9%.
- **Vaxcyte, Summit, Revolution:** L5 well below the price. These are three of the six
  lead drugs step 9 flagged, where the book's peak may be the error, so their exclusion
  rests on that unchecked judgement.
- **Alnylam:** momentum −61%.

## What to weigh

- **The signals disagree on half the book.** Where the street and L5 point the same way
  (Legend, Axsome, Intellia, uniQure, Sarepta, Regenxbio, AstraZeneca, Merck) the case
  is strongest. Where they disagree (Praxis, Vor, Bristol, Regeneron) one signal is
  carrying the name.
- **Event risk is concentrated in four names:** Praxis (two PDUFAs by 29 January),
  Intellia (10 March), Sarepta (28 February) and Axsome (May). The book's gate odds do not
  rank outcomes (AUC 0.53) and readout moves are priced within minutes, so it has no edge
  either on the result or in trading after it. Their small weights are the protection.
- **The prices are a week old.** The book's sync is blocked until the GitHub token gets
  Contents: read. The rebuild at the December month end will use current closes.
- **Your own account is not considered.** The portfolio is built from the covered
  universe alone.

## How it will be judged

- **When it runs:** rebuilt in the last week of each month by the daily research run
  (`daily_log.py`, "P1 portfolio") on current closes, appended to the ledger.
- **The first read:** December 2027, as excess return over 50% XLV and 50% XBI against
  the placebo's distribution.
- **No changes before then:** weights and signals stay as registered unless an
  amendment is written first.
