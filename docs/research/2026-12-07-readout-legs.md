# The readout legs against the market (plan step 3)

Run 7 December 2026 under `research/edge/PREREGISTRATION.md` ("Step 3: the legs"), written
before any figure was computed, with one amendment after the registered figures were seen.
Figures in `research/edge/legs_2026-12-07.json`; one row a readout in
`research/edge/legs_ledger.ndjson` (`backend/.venv/bin/python research/edge/legs.py`).
Options from the book's own MarketData record; no LSE data. Nothing in the book changed.

## The short version

- **The book's gap between success and failure is too small on every readout the market
  can measure, by about ten times.** The market's gap is larger than the book's on all 52
  readouts with a readable options move: a median of 65 times, and 9 times on the 9 biotech
  readouts, where one readout dominates the option.
- **For big pharma the options cannot isolate a readout; the tape can.** 73 of the 78
  options reads span a results day, and a big pharma expiry carries several events at
  once, so the pharma ratio of 118 is mostly not the readout. Measured instead from what
  readouts did to the share, a pharma readout moves it about 2.2% between a hit and a miss.
  The book's pharma gaps have a median of 0.15% of the price: a ratio of 14 on 61 readouts.
- **The legs are asymmetric, as the literature says.** One session against XBI, signed
  readouts since 2024: pharma, −0.03% on a win and −2.2% on a miss (120 and 20 events);
  biotech, +2.1% on a win (35 events), with too few misses (5) to read, so the pooled
  −3.9% stands in.
- **The class median does not fit biotech.** The book's biotech gaps (median 15% of the
  price) are larger than the median biotech readout's (about 6%), because the book prices
  the big gates and the tape median includes every small one. Biotech legs need each
  readout's own options, not a class figure.
- **Nothing is adopted yet.** Both leg sets now sit in the ledger beside the book's. The
  registered forward test compares them on the next 30 resolved readouts.

## Figures

255 pending gates in the 4 December gate record; 78 with an options read on the same
catalyst; 26 of those price no more than the share's ordinary days (22 of them pharma),
leaving 52.

| | Readouts | Market gap, median | Book gap, median | Ratio, median (IQR) |
|---|---|---|---|---|
| All (registered) | 52 | 27% of price | 0.26% | 65 (19 to 274) |
| Same at odds of 0.5 (the smallest gap) | 52 | | | 65 (14 to 256) |
| Pharma | 40 | 24% | 0.15% | 118 (37 to 373) |
| Biotech | 9 | 94% | 15% | 9.2 (6.5 to 10.1) |
| R1, windows with no results day | 3 | | | 9.2 (6 to 93) |
| R2, tape gap: all | 77 | | | 8.6 (1.8 to 43) |
| R2, tape gap: pharma | 61 | 2.2% | 0.15% | 14.4 (5.5 to 57) |
| R2, tape gap: biotech | 11 | about 6% | 15% | 0.4 (0.3 to 0.9) |

The market's gap is the options' event-only move m over √(q(1 − q)) at the book's own odds
q. It barely depends on q: at q = 0.5, the smallest gap any odds allow, the median ratio is
the same 65.

### Biotech, readout by readout

| Ticker | Readout | Event move | Book odds | Market gap | Book gap | Ratio |
|---|---|---|---|---|---|---|
| QURE | AMT-130 | 39% | 0.49 | 77% | 29% | 2.6 |
| DYN | DYNE-101 | 78% | 0.46 | 156% | 51% | 3.1 |
| PRAX | ulixacaltamide | 32% | 0.87 | 94% | 15% | 6.5 |
| SRPT | Amondys 45 | 42% | 0.69 | 91% | 12% | 7.4 |
| NAMS | obicetrapib | 112% | 0.46 | 225% | 24% | 9.2 |
| PRAX | relutrigine | 20% | 0.87 | 58% | 6% | 9.2 |
| DYN | DYNE-251 | 73% | 0.87 | 213% | 21% | 10.1 |
| PRAX | vormatrigine | 21% | 0.12 | 64% | 3% | 22.2 |
| SRPT | Vyondys 53 | 42% | 0.72 | 94% | 3% | 27.8 |

Praxis's gaps are from the 4 December record, before today's broad DEE layer, which
lifted the relutrigine decision's stake from $24.55 to $55.02 a share. Where one drug is
most of the company (Dyne, uniQure) the ratio is smallest; where a company has several
readouts sharing one expiry (Sarepta, Praxis) the option's move belongs partly to the
others, so those ratios lean high.

## What this means for the plan

- The book's legs are wrong in size, not in shape, and wrong most for big pharma, where
  the book's gap is a rounding error against the share's realised move. This is where
  step 4 starts: which inputs make an asset that small (missing indications, median
  peaks, the size of the asset against the company).
- The market comparison in step 2 (B1) can now use legs that are not out by two orders of
  magnitude: the market-sized legs for biotech and the tape legs for pharma.
- A market-implied probability still cannot be read from one implied move: the move pins
  the gap, not the odds. That stays a step 5 question.

## Limits

- 52 readouts with readable options, 9 of them biotech. Most windows span a results day;
  only 3 are clean.
- The event-only subtraction removes ordinary days, not other events in the same expiry
  (results, a second readout), so the options ratio is an upper estimate for multi-event
  companies.
- Tape legs are class medians, so they size a typical readout, not this one.
- Gates on stated legs carry the book's `pos_now` as q (Praxis, Dyne, Sarepta); the ratio
  barely moves with q.

## The forward test (registered)

At 30 resolved readouts from at least 10 companies, after 7 December 2026: the absolute
error of each leg set (the book's, market-sized, tape) against the realised one-session
reaction, paired, company-clustered, |t| > 3 to prefer one. Until then the book's legs
stay in the book and the others stay in the ledger.
