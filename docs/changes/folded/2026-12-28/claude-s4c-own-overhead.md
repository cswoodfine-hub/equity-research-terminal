# claude/s4c-own-overhead

Label: model. Part 7 of 7 of the cost fix (accuracy plan D2 to D5), to land as one change. The top of the stack; sits on
claude/s4c-after-close. The research change (D1) is held back and is in no branch of this stack.

For CLAUDE.md, under the cost architecture:

- `data/ga_split.csv` holds each large company's administration apart from its selling, as its own
  report shows it: AstraZeneca (20%, amortisation out: $4.1bn of its $7.4bn), Bayer, Roche, Gilead; Merck, Pfizer and Sanofi
  from what their commercial units do not spend. Sanofi last printed it for 2022, and it is a floor.
- A company with over $20bn of revenue that shows no split takes the mean of the eight that do
  (27.2%), not the 40.7% of eighteen filers of which two sell over $5bn: ABBV, AMGN, BMY, GSK, JNJ, LLY,
  NVS. The mean rests on eight companies ranging from 8.5% to 41.7%.
- Amortisation booked inside administration is out of the overhead and out of the other-costs credit
  that offset it (`cost_structure.cash_costs`), so the first year's margin holds. Only AstraZeneca has a row.
- Two tests that pinned seeded tax rates at Amgen and Vertex now read the guided ones.

Measured on top of part 6: 13 move, +$65.8bn.

The whole stack on main cc09f3ea, the 28 Dec 16:51Z copy of the live book with each tree's files loaded:
40 of 76 move, book $4,354.8bn to $4,441.1bn (+$86.3bn, +2.0%), 11 to 12 below nil (Iovance, -$0.02).
