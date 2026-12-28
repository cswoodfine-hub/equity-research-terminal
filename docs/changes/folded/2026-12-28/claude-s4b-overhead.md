# claude/s4b-overhead

Label: model. Part 3 of 7 of the cost fix (accuracy plan D2 to D5), to land as one change. Sits on claude/s4b-record-coverage-guards.

Decision D2 ("0.4 both ways", and a company's own split where it prints one).

For CLAUDE.md, under the cost architecture:

- General and administrative cost moves 0.4 with the company's real revenue, up and down
  (`ga_elasticity`, a power: revenue that halves takes it down 24%). The revenue is the medicines'
  risked path with its tails plus the launches the research buys. A product whose forecast opens a
  year late counts at its base until it opens. At a company not at scale the income the book does
  not model counts in the size, held in real terms. A company with nothing on sale is unchanged.
- The share of SG&A that is administration is the company's own where its report prints both halves
  (`data/ga_split.csv`, `cost_structure.ga_share_for`): Bayer 14.7%, Roche 41.7%, both FY2025. Bayer's
  medicines then carry EUR 1,207mm and its other lines 938mm, against the 2,160mm it files. Never send
  Bayer through the own-administration-line rule: its base would be below nil.

Measured on top of part 2: 40 move, +$111.6bn. BAYN $2.63 to $11.66, PFE +37.9%, ABBV +6.0%, JNJ +3.3%, NVS
+5.6%, BMY +6.6%, SNY +8.1%, GSK +7.7%; LLY -0.7%. Against S4's lab: Alnylam's G&A is $7.5bn at present
value, not $16.3bn, because Amvuttra opens in 2027 and the lab read its arrival as growth.

The 0.4 was measured on filers above $1bn of revenue. It also holds, loosely, below that: the SEC data
sets' filers with $20mm to $1bn of revenue that print administration apart from selling moved 0.26 to
0.41 over two to five years (20 to 45 firms, AUDIT-2026-12-18/outputs/s4b/scripts/ga_small.py). Under $20mm
it is untested (ABEO, CRSP, RVMD), and there it raises overhead.
