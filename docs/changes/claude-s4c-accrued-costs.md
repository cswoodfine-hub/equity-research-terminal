# claude/s4c-accrued-costs

Label: model. A follow-up on top of claude/s4c-cash-charge. Asked for by the owner on 2026-12-28, after an
independent check of Pfizer.

For CLAUDE.md, under the cost architecture, in place of the paragraph on how the other-costs charge is solved:

- The other-costs charge is solved on what the business earned: operating cash before every change in assets
  and liabilities, plus current tax, against the same years' cost lines (`backend/cash_charge.py`). One rule for
  every company. Until then other assets and liabilities were taken out for Sanofi and Merck and left in for
  Pfizer, and four filers' tax sat inside lines that were taken out while the tax they paid was added back.
- It is the middle of the reading over the last three filed years and the one over the last two. That is a judgement.

Also: Vyndaqel and Vyndamax lose US exclusivity in June 2031, when generic companies that settled may launch, not in
December 2026 (`data/disclosed_loe.csv`; Form 10-Q for the third quarter of 2026, 0000078003-26-000127).

Three smaller points from the same check, each by one rule for every company it applies to:

- Sales a partner makes and books carry no cost of sales, and the company's cost falls on the rest
  (`data/partner_booked_sales.csv`: Pfizer, AstraZeneca, Biogen; Merck's were seeded at nil). The first year's total
  stays. Launches the research buys are costed as the company's own products.
- Payments owed on past deals are deducted at the balance sheet's fair value where XBRL tags only the fair-value
  table: PFE, AZN, SNY, JNJ, BMY, NVS, GILD, BIIB, AMGN (`data/other_claims.csv`, loaded at the refresh). AbbVie's
  and GSK's long-term part are left out, because what they pay already runs through the other-costs charge.
- Long-term investments with a line of their own on the balance sheet are added at carrying value: PFE, LLY,
  ABBV, AZN, GSK (same file).

Measured on top of 199ae154, on main cc09f3ea and the 28 Dec 16:51Z copy: 14 move, book $4,571.4bn to
$4,614.9bn (+$43.5bn, +1.0%). No call changes.

| Step | What it is | Book, $bn | PFE | Others that move most |
|---|---|---:|---:|---|
| Handed in | | | 18.93 | |
| Vyndaqel's date | fact | +7.9 | 20.29 | |
| One working-capital and tax rule, three years | consistency | +38.0 | 21.23 | ABBV 159.70 to 166.10, REGN 1,134.66 to 1,241.30, LLY 923.97 to 933.26, BIIB 195.12 to 213.50 |
| Middle of three years and two | judgement | +18.6 | 23.50 | LLY to 938.64, BIIB to 216.35 |
| Partner-booked sales | fact on current products and lines (-$2.10 on PFE); judgement on pipeline and launches (-$1.94) | -24.0 | 19.16 | BIIB to 193.80, AZN 191.05 to 193.76 |
| Owed on past deals | fact | -6.3 | 18.75 | nine companies, under 1% each |
| Long-term investments | fact | +9.3 | 18.98 | LLY to 943.14, AZN to 194.83, GSK 54.46 to 55.07 |

Partner-booked sales take $4.34 off Pfizer: products on sale -$1.32, company lines -$0.78, pipeline -$0.46, future launches
-$1.48, rolling to today -$0.27 and other +$0.03. The check first said -$1.22, on one flat rate for tablets and biologics alike, and now
gets about -$3.50. The first three parts agree within $0.05. It costs launches on the mix with partner-booked sales in it (26.6%
against 28.0% here), which gives PFE 19.53, AZN 200.96 and BIIB 196.12. Not taken: partners book 1.6% of the revenue of the launches the
research rate is measured on. The check has since accepted this version for Pfizer and did not test the others. On 2025 sales the modelled products' cost is within 0.1% of the filed rate at Pfizer and 0.3% at AstraZeneca.

Regeneron's rise (+9.6%): 199ae154 took its accrued liabilities out of the cash, unpaid tax among them, and added back only
the tax it paid. It incurred $3,719mm over three years and paid $2,866mm (2.0 points of sales). It also put $903mm into
prepaid and other assets, less $214mm of deferred revenue (1.7 points). With both out, the business earns 30.3% of
sales over 2023 to 2025. Its reported operating income plus acquired research is 28.9%, and 29.8% with plant at replacement.

Every working-capital sum was checked against its statement: operating cash less the sum equals net income and
the adjustments above it. Pfizer's charge is 8.6% on three years and 5.1% on two, so 6.9%. The check put it at 6.4%,
before counting the ViiV dividends (0.4 points), whose stake has since been sold.
