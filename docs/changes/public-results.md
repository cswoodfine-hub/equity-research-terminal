# Public results nobody owned (claude/public-results)

Label: facts. Six results the companies announced, entered in `data/announced_readouts.csv`,
and two FDA decision dates in `data/curated_catalysts.csv`.

- Five results the filing results check (`backend/filed_results.py`, PR #77) named, each
  checked against the company's own release: AbbVie's VERONA (NCT04401748, missed
  2025-06-16), Bristol's Reblozyl study in alpha-thalassemia (NCT05664737, met 2026-02-23),
  and Gilead's ASCENT-07 (NCT05840211, missed 2025-11-07), ASCENT-03 (NCT05382299, met
  2025-05-23) and ASCENT-04 (NCT05382286, met 2025-04-21).
- Johnson & Johnson's LIBREXIA-Stroke (NCT05702034, missed 2026-12-14), from the parked
  branch `claude/watch-board` (PR #66), checked against J&J's release.
- Bristol's PDUFA dates for Reblozyl in myelofibrosis-associated anemia (2027-03-11) and for
  mezigdomide in relapsed or refractory multiple myeloma (2027-05-13), from the same parked
  branch, checked against the second-quarter 2026 results release (8-K exhibit 99.1). The
  third-quarter results presentation still lists mezigdomide's date and does not mention
  Reblozyl's.
- Each quote is the clause of the release that states the result. Bristol's
  alpha-thalassemia release refuses automated readers, so its row quotes the company's
  first-quarter 10-Q and is dated by the release.
- Loaded as a refresh loads them, on a clone of the 26 Dec book: the loader closed all six
  readouts and wrote both decisions, and the stepper recorded nil for each, so no odds
  moved. Values: BMY +$7.99mm (the two decisions, now priced gates), JNJ -$1.66mm, ABBV and
  GILD unchanged; the book +$6.33mm.
