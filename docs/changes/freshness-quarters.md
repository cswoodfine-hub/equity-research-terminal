# claude/freshness-quarters

For `CLAUDE.md`, with the freshness notes. Label: facts. No value moves.

- **Product-quarter coverage is a freshness check** (`freshness.quarter_checks`, accuracy swarm FR-1).
  - It reads S3's `asset_revenue.quarters_behind` (#100): a company whose newest product quarter is older
    than the quarter of a results report it filed more than ten days ago.
  - The Tier A check `product_quarters` names the companies with no product at that quarter, and counts
    those with only some products behind. It shows in the run's freshness block and the job log; its
    alert row is in `data/freshness_alerts.csv`, off.
  - On the 27 Dec book with today's main: 17 companies (ABBV, ABEO, ALNY, AMGN, AUTL, BMRN, EXEL, GILD,
    INCY, IONS, IOVA, JNJ, LNTH, NBIX, RARE, SRPT, VRTX) and 11 more partly behind. Roche and Bayer file
    nothing with the SEC, so nothing dates their reports.
- **A company newly behind since the last whole-universe run makes the run abnormal**
  (`refresh._quarters_behind`, diffed against that run's `health.quarters`). The ones already known stay
  in the freshness block, and the first run that carries the list finds nothing new.
