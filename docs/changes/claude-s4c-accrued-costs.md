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

Measured on top of 199ae154, on main cc09f3ea and the 28 Dec 16:51Z copy: 7 move, book $4,571.4bn to
$4,635.9bn (+$64.5bn, +1.4%). Pfizer goes from Sell to Hold; no other call changes.

| Step | What it is | Book, $bn | Moves |
|---|---|---:|---|
| Vyndaqel's date | fact | +7.9 | PFE 18.93 to 20.29 |
| One working-capital and tax rule, three years | consistency | +38.0 | PFE to 21.23, ABBV 159.70 to 166.10, REGN 1,134.66 to 1,241.30, LLY 923.97 to 933.26, BIIB 195.12 to 213.50, MRK 150.22 to 149.82 |
| Middle of three years and two | judgement | +18.6 | PFE to 23.50, LLY to 938.64, BIIB to 216.35, REGN to 1,243.89, SNY 63.17 to 63.34, MRK to 149.67 |

Every working-capital sum was checked against its statement: operating cash less the sum equals net income and
the adjustments above it. Pfizer's charge is 8.6% on three years and 5.1% on two, so 6.9%. The check that prompted
this put it at 6.4%, before counting the ViiV dividends (0.4 points), whose stake has since been sold.

Left out, from the same check: $2,381mm still owed on past deals (-$0.41 a share), long-term investments (+$0.25)
and production cost charged to sales a partner books (-$1.22, estimated).
