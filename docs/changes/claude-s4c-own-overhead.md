# claude/s4c-own-overhead

Label: model. Top of the version of the cost fix without the research change (claude/s4c-*).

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
