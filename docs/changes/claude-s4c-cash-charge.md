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

Measured on top of part 7, on main cc09f3ea and the 28 Dec 16:51Z copy: 11 move, book $4,441.1bn to
$4,603.7bn (+$162.5bn, +3.7%). PFE 10.92 to 19.04, LLY +5.2%, MRK +12.9%, AZN +9.3%, SNY 61.99 to 63.84,
REGN -9.4%, BIIB +22.2%, JNJ +1.0%, ABBV +1.2%, INCY +2.2%, LEGN +0.9%. Solved on 2025 alone or on 2024 and
2025, each charge lands within 3.1 points of the one used, Pfizer's 2024 to 2025 figure the furthest (6.2%
against 9.2%). The seven others rebuilt stay at their floor.

Found and not changed here, because they belong to the research line (held back):

- `data/acquired_launches.csv` misses bought products at most large companies: Strensiq and Lokelma at
  AstraZeneca, Tukysa, Tivdak and Talzenna at Pfizer, Uptravi at J&J, Tecartus at Gilead, Camzyos and
  Cobenfy at Bristol, Vraylar and Elahere at AbbVie, among others. They count as the buyer's own research.
- Licences count as the buyer's own launches while their price is in neither the R&D nor the charge.
- AstraZeneca may owe up to $10.2bn of development and $21.3bn of sales milestones, undiscounted and
  before any risk (Form 20-F 2025, Note 30). Not deducted: the note names no product.
