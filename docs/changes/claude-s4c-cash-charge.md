# claude/s4c-cash-charge

Label: model. Part 8 of the cost fix (accuracy plan D2 to D5), to land as one change. The top of the
stack; sits on claude/s4c-own-overhead. Asked for by the owner on 2026-12-28, who wanted the weak points
of the version before it resolved.

For CLAUDE.md, under the cost architecture:

- The other-costs charge is solved on one set of years and on the business's own pre-tax cash
  (`backend/cash_charge.py`; answers in `data/cash_charge.csv`, inputs in `data/cash_charge_inputs.csv`).
  Tax is added back as paid. Solved at the seeded rate, the charge held the tax a company paid above it, and
  the guided rate (part 1) then charged that tax twice. The window's cash is set against the window's own
  cost lines. Interest received, accrued liabilities a filer prints apart from payables, licence purchases inside capital spending (Sanofi) and named non-cash
  items (Pfizer's COVID write-offs) are out, and stock pay is in. Every line of a company takes the charge.
- Run `python cash_charge.py` on a book when a filing adds a year to a window, and read the change row by row.
- A partner's profit share is charged to the products that owe it, as a royalty, and leaves every other
  product (`data/partner_profit_share.csv`), as Eliquis does at Bristol. BioNTech's share of Comirnaty was
  in Pfizer's cost of sales. Regeneron's share of Dupixent and Kevzara was in Sanofi's other-costs charge.

Measured on top of part 7, on main cc09f3ea and the 28 Dec 16:51Z copy: 9 move, book $4,441.1bn to
$4,571.4bn (+$130.3bn, +2.9%). PFE 10.92 to 18.93, LLY +3.5%, MRK +10.0%, AZN +9.3%, SNY 61.99 to 63.17,
REGN -9.9%, BIIB +22.7%, ABBV +0.5%, INCY +2.2%. Sixteen companies were rebuilt; the seven not in the
register stay at their floor or at nil. Lilly's 2025 interest income is not printed, which flatters its
charge by about a tenth of a point.

Pfizer, worked (millions of dollars, 2023 / 2024 / 2025, Form 10-K for 2025, 0000078003-26-000026):

| Step | Figures | Where |
|---|---|---|
| Revenue | 59,553 / 63,627 / 62,579 | income statement |
| less non-cash Paxlovid reversal | -3,500 / +771 / 0, so 188,488 over the window | Note 17C |
| Cost of sales, selling and administration, research | 24,954, 14,771, 10,679 / 17,851, 14,730, 10,822 / 16,067, 13,794, 10,437 | income statement |
| less COVID stock write-offs in cost of sales | 6,199 / 0 / 0 | cash flow statement, Note 17A |
| Margin these leave | 29.9% / 30.9% / 35.6%, 32.1% over the window | |
| Operating cash | 8,700 / 12,744 / 11,704 | cash flow statement |
| less plant spending | 3,907 / 2,909 / 2,629 | cash flow statement |
| plus tax paid | 3,147 / 3,605 / 4,688 | page 57; Note 5, page 72 |
| plus interest paid, less interest income | 2,215 / 3,227 / 2,739, less 1,624 / 545 / 603 | page 57; Note 4 |
| plus deal and settlement payments | 0 / 0 / 1,413 | data/cash_one_offs.csv |
| plus receivables, stock and payables build | 1,122 / 1,986 / 171 | cash flow statement |
| less stock pay | 525 / 877 / 799 | cash flow statement |
| Cash of the business | 43,043, 22.8% of revenue | |
| **Charge** | 35.6% less 3.5% (gain on the window) less 22.8% = **9.3%** | |

Its other assets and other liabilities lines (a net outflow of 2,181) are left in the cash, because they mix
long-term items. Taken out, the charge would be about 8.2%.

Found and not changed here, because they belong to the research line (held back):

- `data/acquired_launches.csv` misses bought products at most large companies: Strensiq and Lokelma at
  AstraZeneca, Tukysa, Tivdak and Talzenna at Pfizer, Uptravi at J&J, Tecartus at Gilead, Camzyos and
  Cobenfy at Bristol, Vraylar and Elahere at AbbVie, among others. They count as the buyer's own research.
- Licences count as the buyer's own launches while their price is in neither the R&D nor the charge.
- AstraZeneca may owe up to $10.2bn of development and $21.3bn of sales milestones, undiscounted and
  before any risk (Form 20-F 2025, Note 30). Not deducted: the note names no product.
