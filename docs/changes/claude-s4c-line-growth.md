# claude/s4c-line-growth

Label: model. Part 4 of 7 of the cost fix (accuracy plan D2 to D5), to land as one change. Sits on claude/s4b-overhead.

Decision D4 ("Non-medicines only"). Data: four rows in `data/company_lines/`.

- Bayer's Crop Science and Consumer Health, Roche's Diagnostics and Sanofi's VaxServe end on expected
  inflation, 2.17% (FRED T10YIE, 24 Dec), as J&J MedTech and Merck Animal Health already do. Royalty,
  profit-share and collaboration lines stay at nil (a test holds the rule).
- The owner's decision replaces Crop Science's seed note, which refused inflation as an acceleration.
- MedTech and Animal Health still hold August's 2.32%. One dated rate for all six is a follow-up.

Measured on top of part 3: 3 move, +$23.6bn. BAYN $11.66 to $17.04, SNY and ROG up. Company lines reach the live book at
the next refresh, not at the live update, so Bayer moves in two steps.
