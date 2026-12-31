# claude/project-thread-ohz7o5: Bristol Myers Squibb on the evidence of its audit

Label: `model`. Bristol only. Fair value a share goes from $87.90 to $53.20, against a close of $56.04 on
30 December 2026. The other 75 values are identical to the last digit, part by part.

The analyst chose this on 31 December 2026 ("About $51, evidence only") over a version that takes research to
break even and lands near the brokers' average. No share price and no broker's figure set any input here.

## What moved it, one step after another

Book published 31 December 2026, with each side's own files loaded as the morning refresh loads them.

| Step | Value a share | Change | Kind |
|---|---:|---:|---|
| As it stood | 87.90 | | |
| Merck's 20% to 24% of Reblozyl charged to Reblozyl alone | 86.82 | -1.08 | fact (10-K for 2025, note 4) |
| Payments still owed: $1,850mm to BioNTech and Hengrui, $250mm on iza-bren | 86.01 | -0.81 | fact (10-Q for September 2026, notes 3 and 4); the 21% tax relief is an estimate |
| Orencia's sales fall from 2028 | 73.33 | -12.69 | judgement, on CMS's 2028 price and a copy before the FDA |
| Sales by year for the other 22 medicines the book had | 59.49 | -13.83 | judgement |
| Medicines Bristol reports and the book never valued: Zenbexus, the Winrevair royalty, other growth and legacy products | 74.02 | +14.52 | 2025 sales are filed, the years after are a judgement |
| Medicines in trials the book left out or undersized: pumitamig, RYZ101, BMS-986365, milvexian's half, about 40 others | 83.01 | +9.00 | judgement |
| Studies of the medicines in the forecast charged as a cost | 66.73 | -16.29 | judgement: Bristol does not report research by medicine |
| A dollar of research with no named medicine earns back 86 cents | 53.20 | -13.53 | judgement |

So the facts alone give $86.01, and $32.81 of the fall is judgement. The two research rows are $29.82 of it. The
judgements are the settled figures of the independent audit of 31 December: three separate valuations and a
review of 19 points, **all four of them Claude's**. No person has checked them.

**The 86 cents is the audit's 76 at this book's rate.** The audit's valuers settled on 76 cents and discounted
at 7.6% to 7.8%. This book discounts Bristol at 6.6%, and a return that pays about twelve years on is worth more
at the lower rate: 0.756 x (1.077 / 1.066)^12 is 0.855. The analyst chose the restated figure on 31 December
2026 ("86 cents, about $53 a share"). Kept at 76 cents the value is $49.61; at 100 cents, $58.48.

The fair value range already prices the launches at Bristol's own record (seven launches, no weight on other
companies), which gives $49.56, and at the pool of large companies' rate, $71.55. The value sits near the low
end. The record is seven launches, and the test of 10 December found that a company's own record predicted its
later launches no better than the pool.

## The separate check of 31 December 2026

A second Claude read the change without the author's notes, reproduced both values and the 75 that do not move,
and found eleven points. No person has. What changed for them (from $50.46 to $49.61, both at 76 cents):

- News moved a chance the wrong way: the book's own odds replaced the row's once they had moved two points, so
  worse news raised a medicine whose row stood below the book. The step is now carried in log-odds.
- Bristol's half of milvexian outlived the asset being stopped by Johnson & Johnson. It now goes with it.
- Iza-bren paid its partner a share struck beside a cut the path had dropped. `partner_pct`, 15.9%.
- A launch on a path lost its year of preparation and its fixed selling. Both are back, to the last year the
  path sells at half its best.
- $250mm owed on an iza-bren milestone at 30 September was in neither cash nor claims.
- The asset card called sales at their odds sales. It lists sales if approved, with the odds beside them.
- Three citations named the wrong note of the filing.

## What the code does

- `data/sales_paths.csv` and `backend/sales_paths.py`: sales entered by calendar year, one row for each use of a
  product, with the chance it is approved. A product on a path takes no growth rate, erosion curve, Medicare
  price, copy schedule, ceiling, patient layer or crowding from the engine, because the path carries them. Its
  costs, tax and discount rate are the book's, not the audit's. After 2045 the sales halve each year.
- The book's own odds stay in charge of news. Each row names the odds it follows and what they were on the day.
  When they move, the row's chance moves by the same step in log-odds, so better news never lowers it. An
  approval takes it to one and a stop to nil. The rows that follow nothing say so: Zenbexus after
  transplant, Cobenfy's three smaller uses, and the line of other named medicines, whose sales are already at
  their odds.
- A what-if on a product with a path moves the whole path (`sales_scale`). Growth, exclusivity and erosion are
  named as levers that do nothing.
- `data/research_view.csv` and `backend/research_view.py`: a company's own figures for what its named trials cost
  and what the rest of its research earns back. The named cost beyond what each asset is charged goes on the
  research line, and leaves the budget that buys launches. The sentence `research.said` prints beside the line on
  the Forecast tab, the company page and the note: that it is a judgement, and what the launch rate would give.
- Provenance: every path is class E, a proxy, on assets and company lines alike.
- The Forecast tab counts each year entered as a judgement: 66% of Bristol's value now shows as resting on
  judgement, where the rows on file alone would have said 17%. An asset's card lists the yearly sales in place of
  the growth, exclusivity and patient rows they replace, with one slider for them, and "what the price needs"
  gives them as a multiple of the sales entered.
- `company_rollup` leaves a partnered asset to the company line that carries it. Bristol's half of milvexian is
  such a line, because the asset row is Johnson & Johnson's and a path there would move its value. The two halves
  now rest on different forecasts of one medicine.
- The lens of sourced corrections leaves products on a path out: they are expectations already, not median peaks.

## What was checked and left out

- **Leases, pensions and environmental costs**, part of the $2.51 a share of missing claims the audit listed:
  they already run through the filed costs, so taking them off again would count them twice.
- **Halia** ($1.8bn, agreed and not closed) is already handled at its price by the pending deal rule.
- **The Celgene contingent value right lawsuit** ($6.4bn claimed, trial in January 2028): Bristol states no
  amount it expects to pay, so it is named here and not deducted. Lost in full it is about $3 a share.
- The audit's line for other medicines in trials also held eight the book already values on their own
  (atigotatug, BMS-986446, ofirnoflast, imzokitug, BMS-986511, navlimetostat, BMS-986435, BMS-986353). Their
  expected sales come off that line, about $0.95 a share.
- `bmy_pumitamig.csv` lost its broker's peak and its patient builds. It had never loaded. BioNTech's model
  claims the same patients.

## Taking it live

The files must be loaded in the same step as the code. The code reads `sales_paths.csv` and `research_view.csv` at
once, but the new company lines, seeds, pumitamig's asset row and the claim are loaded into the book by the
refresh. Between the two Bristol would read $31. Run `curated_register.apply`, the seed load,
`company_lines.load_seeds` and `other_claims.store`, or take it live just before a refresh.

## Known and not fixed

- **The research budget is the book's, larger and longer than the audit's**: $11.5bn in 2030 against $8.8bn, and
  charged past 2045 where the audit stopped. At 86 cents a dollar that costs about $2 a share.
- **A row that covers several uses is one chance.** The first approval takes all of it to one, worth about $1.34
  too much on admilparant and $0.68 on arlo-cel until the row is split.
- **A trial that fails leaves its cost in `named_trials`** until the register is read again.
- The range's DiMasi lens moves Bristol by nothing, since the named trials set its development cost.
- Orencia is the largest single product change, and rests on one reading of when a copy arrives.
- The book's costs are about $2.1 a share lighter than the audit's over all: Breyanzi's cost of goods is 17% of
  sales here and 35% there.

- The same two faults in research, named trials not charged and launches that earn more than they cost, are in
  the shared rules for every company. This change does not touch them.
- The audit used a 7.7% discount rate. The book's 6.6% is kept: one rate rule for all companies is a separate
  decision. At 7.7% the value would be lower.
- The rows are dated 31 December 2026 and do not update themselves with a new quarter. Read them again after
  each of Bristol's results.
