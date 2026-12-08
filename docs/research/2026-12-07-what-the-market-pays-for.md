# What the market pays for in biotech that the book does not model (step 9)

Run 7 December 2026 under `research/edge/PREREGISTRATION.md` ("Step 9" and its amendment),
written before the figures. A decomposition, not a test: nothing in the book changed.
Script `research/edge/missing_value.py`; figures in `research/edge/missing_value_2026-12-07.json`.
Closes of 30 November (the Mac's book has not synced since).

## The short version

- **The gap is a few names, not the sector.** On the biotech and cell and gene engines
  the market's enterprise value exceeds the book's at 24 of 35 companies, by $81bn in
  all. Six names hold $66bn of it: Revolution $23.9bn, Summit $14.7bn, Vaxcyte $8.7bn,
  Krystal $6.8bn, argenx $5.9bn and Praxis $5.9bn.
- **No single input explains it, as step 4 found.** Where the market sits above the book
  it pays a median 2.0 times the book with every pipeline product's odds set to certain,
  and 3.7 times the book's product values. The published correction for peak skew is 1.3
  to 1.65, and a takeover option at published rates is worth 3% to 8% of equity.
- **Together, the sourced corrections close most of it.** Recalibrating the book's
  Phase 3 odds (step 2's fit), valuing the mean peak rather than the median, and adding
  the takeover option, each at its published size with nothing fitted, take the median
  market-to-book multiple from 2.19 to 1.49 (low case) or 1.32 (high case). Ten of 15
  companies end within 1.5 times.
- **What is left is six lead drugs' peaks.** Vaxcyte, Summit, Krystal, Revolution, Solid
  and Iovance stay 1.5 to 4.7 times the corrected book, and in each the gap is one
  product. These are judgements to check name by name, not a model fault.
- **Unmodelled programmes are not it.** Clinical assets with no model in the book (median
  one per company) do not rank with the gap (Spearman −0.01).

## The three corrections, applied together

| Correction | Size | Source |
|---|---|---|
| Phase 3 odds | expit(0.939 + 1.669·logit p) | Step 2's fit on 113 announced Phase 3 readouts; book median 0.58 reads 0.81 |
| Mean peak, not median | ×1.3 (low), ×1.65 (high) | Report A3, from Cha, Rifai and Sarraf's consensus errors |
| Takeover option | P(bid in 3 years) × 53% premium; P at 2% and 5% a year | Premium: Gibson Dunn survey, H1 2026 median. Rate: 2.1% a year for small firms (Penn), under 5% for public biotech (a count of 42 in 621) |

The odds correction lifts the pipeline by about 40% at the companies whose value is a
Phase 3 bet (Summit, Viking, NewAmsterdam, Solid) and by nothing where the lead is
approved (Krystal, Revolution, Iovance). The takeover rate is the weakest number here:
no study isolates public small and mid cap biotech.

## The six names left

| Company | Lead | Book peak | Peak the residual implies | Market over corrected book |
|---|---|---|---|---|
| PCVX | VAX-31 | $0.7bn (2031) | $2.6 to 3.4bn | 3.6 to 4.7 |
| SMMT | ivonescimab | $4.9bn (2039) | $13.0 to 16.0bn | 2.7 to 3.3 |
| KRYS | Vyjuvek | $0.8bn (2030) | $1.5 to 1.8bn | 1.9 to 2.2 |
| RVMD | Rasonque | $6.6bn (2042) | $11.9 to 14.4bn | 1.8 to 2.2 |
| SLDB | SGT-003 | $0.6bn (2041) | $1.0 to 1.4bn | 1.6 to 2.2 |
| IOVA | Amtagvi | $1.0bn (2031) | $1.5 to 1.8bn | 1.5 to 1.8 |

Vaxcyte's is the one to read first. A pneumococcal vaccine aimed at the market Prevnar
leads carries a $0.7bn peak in the book, and the spend to launch now charged against it
($962mm a year to 2030) leaves the book's enterprise value below nil. Summit's
ivonescimab is priced as a successor to the PD-1 standard; the book's $4.9bn is a 2039
peak at 44% odds. Krystal also holds three clinical programmes the book does not model.

Each is a class 5 cause in `work/indication_backfill/BRIEF_SIZE_GAPS.md`: a judgement
the analyst decides, with the published case for more and against. The literature's
caution applies: consensus peaks are biased upward on average, more for small companies,
so the market's figure is not evidence by itself.

## What this does not settle

- **Whether the corrections are right**, only that together they are about the size of
  the gap. Each is already logged as a forecaster: the odds as S0 (step 5), the mean peak
  as A3 (step 4), the takeover lens as waiting (step 6). The forward tests decide them.
- **The names where the book sits above the market** (Intellia, Regenxbio, Autolus,
  Abeona, Allogene). Step 4 pointed to a charge the book did not make, and the spend to
  launch charged today closed part of it; the rest is not studied here.
- **Platform value.** Cell and gene's peak multiple (2.3) is above biotech's (1.9), but
  the residual six are four biotechs and two cell and gene names, so a platform premium
  is not what is left.

## Built as a lens (L5), not into the headline

Decided by the analyst the same day: the three corrections sit beside the headline as
`fair_value.sourced_corrections`, shown in every company's fair value range as "sum of
the parts, sourced corrections (under test)" and logged monthly in step 7 as L5. The
headline, the rating and the logged calls are unchanged, so S0, A3 and the takeover lens
are still tested against the book. Registered before it was computed ("L5" in the
pre-registration), with two scope changes from the descriptive run: the odds correction
touches Phase 3 products only, and the mean peak only products still climbing; the
takeover option only companies worth $25bn or less.

| Engine | Median value over price, book | L5, midpoint |
|---|---|---|
| Big pharma | −4% | +16% |
| Biotech | −45% | +6% |
| Cell and gene | −43% | −23% |

It brings biotech to about the market and overshoots big pharma, where the mean peak
lifts many still-climbing products and pipelines that the market prices near the book.
Which of the two is right is the test's question, first read October 2028.
