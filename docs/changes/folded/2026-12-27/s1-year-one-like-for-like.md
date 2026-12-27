# The year-one check reads the same year, like for like (branch `claude/s1-year-one-like-for-like`)

For `CLAUDE.md`, beside the W6-11 year-one check (the cost architecture notes). Stream S1,
accuracy plan task 2; swarm findings SC-3 and FC-6 of 2026-12-26. Label: facts. Shown,
never charged: no value moves.

- `forecast_view._year_one` sets the model's first forecast year against that same year
  as the company has filed it so far: the months reported, carried to the full year by
  the share of the year before that the same months were, which is the company's own
  seasonality (`_filed_to_date`, `_to_date_basis`: the longest of twelve, nine, six or
  three months on file for both years). Until 2026-12-27 the filed figure was the
  trailing twelve months, a quarter of a year's growth away from the calendar year the
  model forecasts (Lilly read +10.7% and is -1.3% on its nine months), or the last full
  year for a filer with no interim rows (argenx +57%).
- `like_for_like` is True where that basis was used. Where the year has nothing on file
  the older basis stands, the block says so, and the flag reads "not the year the model
  forecasts": that gap holds growth and is not an error of the model. On the 2026-12-27
  book 24 of 40 commercial companies are read like for like, all on nine months: median
  absolute gap 6.1%, equity-weighted 3.2%, five over 10% (ALNY, CRSP, INCY, MRNA, SRPT).
  The 16 that are not are the ten IFRS filers, which have no interim revenue row in
  `financials` (ARGX, AZN, BAYN, BNTX, GSK, LEGN, NVO, NVS, ROG, SNY), and six whose
  first forecast year is 2027. An interim row of the usual shape (`Revenues`, `YTD`,
  `6M` or `9M`, for both years) is all the check needs to read them.
- A fiscal year that ends within a week of 31 December counts as the calendar year
  (Exelixis's 2025 ended on 2 January 2026); any other is not read on this basis.
- A product on sale whose forecast opens a year later (47 lines, $26.3bn of base) is out
  of the model's year. `revenue_gap` takes its base out of the filed figure, as the model
  opens; `revenue_gap_gross` counts it at its base on the model's side, so those lines
  are tested and not only set aside. Alnylam: -47% as the model opens, -11% with
  Amvuttra at its base. `opens_later` carries each line's `asset_id`.
- The block also carries `to_date` (the months, the two spans, the earlier year, the
  share, the year at this pace), `operating_gap` on the same span, and
  `opens_later_base`. `filed_revenue_compared` is still the figure `modelled.revenue` is
  set against. The audit's prospective recorder stores the block whole on each company
  line, which is what lets a revenue score be made like for like later.
