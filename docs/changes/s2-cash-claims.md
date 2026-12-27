# Cash, three claims and two registers read as filed (stream S2, audit BS-4, BS-7, BS-8, 2026-12-27)

For CLAUDE.md, under "The balance sheet registers are renewed each quarter".

- **Short-term investments read the face's own total first** (`statements.py`). The candidate
  that reaches the newest balance sheet wins the line, so a kind of security listed ahead of the
  total took it: Pfizer's "Short-term investments" is tagged `OtherShortTermInvestments`
  ($12,448mm at 2026-09-27) and its notes tag the available-for-sale part ($9,118mm). Incyte's
  marketable securities sit under `DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent`
  ($578.7mm), which is now a candidate.
- **Long-term securities a filer holds inside a current line are not added again**
  (`cashflow._fits_outside_current_assets`). Ionis's notes tag $560.9mm of debt securities as
  non-current and its balance sheet shows them inside short-term investments. A long-term
  securities figure larger than total assets less current assets, plant, goodwill and
  intangibles cannot be a line of its own and is left out of cash;
  `inputs.long_term_securities_in_current_assets` carries what was left out. It is a test of
  what cannot be: a figure that fits is still taken on trust.
- **Century's long-term investments** ($56.9mm of Treasuries and corporate bonds) are in
  `data/long_term_investments_as_cash.csv` from its 30 September 2026 10-Q.
- **Three curated claims that counted something twice are out of `data/other_claims.csv`**, each
  leaving a dated comment: Ultragenyx's guided spend above its seeds' cost ratios (the bridge
  has charged its filed costs in dollars since 2026-12-23), Autolus's royalty liability
  (Aucatzyl's seed pays it as a 5% royalty) and Vor's 2025 Warrants at fair value. The warrants,
  $0.002 a share with no expiry and outside Vor's weighted count, are shares as converted in
  `data/issued_after_balance_sheet.csv`: a claim at their fair value moved with the market's
  price and not with the book's value.
- **A share row gets an end.** Common stock written by `company_events.py` is dated into the
  count at its closing (it was written blank, which adds the shares for ever). Vaxcyte's
  pre-funded warrants end at their closing, since its weighted count holds them from issue.
  `register_renewal.worklist` lists every share row with no `in_count_from` that a periodic
  report has been filed after (`open_issues`; `health` carries the tickers).
- **Licence milestones are listed.** `deal_payments.KINDS` lacked the kind `company_events.py`
  writes, so `rows()` dropped those rows; `deal_owed.for_company` now lists a licence's
  milestones with no closed deal behind them, valued only where the register places them on an
  asset and an event the book holds.
- Not done here: IFRS diluted share counts (BS-5). The tag fix alone moves three filers the
  wrong way (their 2025 average is stale), so it lands with the interim counts. And SG&A read
  from its two halves (BioNTech, Lantheus) is a pull request of its own, `claude/s2-sga`.
