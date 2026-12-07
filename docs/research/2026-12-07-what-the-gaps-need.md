# What the gaps need: the reverse solve and the size overlays (plan step 4)

Run 7 December 2026 under `research/edge/PREREGISTRATION.md` ("Step 4"), written before any
figure was computed. Figures in `research/edge/reverse_solve_2026-12-07.json` and
`research/edge/overlays_2026-12-07.json`; the held-out half is logged in
`research/edge/overlays_ledger.ndjson`. Study 3's per-asset rows rest on LSE data and stay
in the local store; only medians are here. Nothing in the book changed.

## The short version

- **Where the book is below the price, no single input explains it.** 17 companies sit
  30% or more below their price. One input, moved alone to a plausible value, closes the
  gap for one of them (Lilly: growth lasting 8.3 years where the model has 5.3). The other
  16, among them Moderna, Arrowhead, Summit, Stoke, Krystal, Revolution, Vaxcyte, Praxis
  and Roche, need several inputs at once or something the model does not hold. That is
  what the size work below points at.
- **Adding follow-on indications closes most of the readout gap.** On study 3's 18
  assets the market's value of a readout over the book's falls from a median of 4.4 to 2.0
  once each asset's unmodelled Phase 2 and 3 indications are counted at the published odds,
  and to 1.5 with the peak taken at its mean (×1.3). The plan's target band was 1.5 to 2.
  The upper peak case (×1.65) overshoots to 1.2.
- **Where the book is above the price, two inputs recur.**
  - **The future pipeline, at big pharma.** GSK, Bristol, Merck and Ionis meet their
    prices if each R&D dollar buys about 40% less launch revenue than the book's measured
    rate (GSK 0.31 to 0.19, Bristol 0.30 to 0.15, Merck 0.32 to 0.19). One input across
    four names is a model question, not four mispricings.
  - **Odds, at small cell and gene companies.** Regenxbio, PepGen, Rocket and Fate meet
    their prices only with the lead's odds cut to about a fifth (RGX-202 0.81 to 0.18,
    PGN-EDODM1 0.46 to 0.09, RP-A501 0.46 to 0.08, FT819 0.19 to 0.02). The rule calls these
    plausible because they stay below 0.95, but cuts that deep more likely stand for
    something the book does not charge, such as the dilution a cash-burning company
    faces before launch. Six more cell and gene names above the price (Intellia,
    Cabaletta, Legend, Autolus, Abeona, Allogene) are explained by no single input.
- **The consensus revenue check could not be used.** `street` reads the book's revenue for
  the guided year as nil where the book has no revenue split for it, so every revenue gap
  it holds is −100%. It is reported as unavailable, not as a finding.

## 4a. The reverse solve

`breakpoints.company` for all 75 companies: 61 valued, 14 refused (no enterprise value on
file), 33 at 30% or more from the price (17 below, 16 above). Each
lever is solved alone for the price and marked plausible by the registered rule: a
discount rate within 2 points, odds at or below 0.95, anything else within half the
model's value (five years for a date).

| Company | Gap | Nearest plausible input | Model | Price needs | Grade |
|---|---|---|---|---|---|
| LLY | −55% | Every growth fade, uncapped | 5.3 years | 8.3 years | analogue |
| MRK | +33% | Every discount rate | 6.6% | 8.3% | published |
| IONS | +34% | Tryngolza's growth fade (and five more) | 7 years | 4 years | analogue |
| FATE | +35% | FT819's odds | 0.19 | 0.02 | analogue |
| GSK | +45% | Launch productivity | 0.31 | 0.19 | measured |
| BMY | +63% | Launch productivity | 0.30 | 0.15 | measured |
| RCKT | +70% | RP-A501's odds | 0.46 | 0.08 | analogue |
| RGNX | +217% | RGX-202's odds | 0.81 | 0.18 | analogue |
| PEPG | +244% | PGN-EDODM1's odds | 0.46 | 0.09 | none |

Merck's second plausible input is launch productivity (0.32 to 0.19), so that family
reaches four names.

Not explained by one input: MRNA −81%, ARWR −75%, SMMT −71%, STOK −68%, VOR −67%, KRYS
−63%, RVMD −62%, PCVX −58%, PRAX −54%, IOVA −52%, NAMS −52%, BMRN −47%, LNTH −41%, VKTX
−41%, CRSP −39%, ROG −35%; NVO +31%, REGN +36%, NTLA +109%, CABA +112%, LEGN +179%, AUTL
+180%, ABEO +251%, ALLO +284%.

**A correction made before reading across names.** `breakpoints` measures a price lever's
distance in $mm with a floor of 0.01, so Viking's net price doubling and NewAmsterdam's
nearly tripling read as close. The registered rule is half the model's price; applied as
written, both fail it. The saved solves were re-scored with the rule as registered.

## 4b. Follow-on indications and mean peaks

| Book's side of study 3 | Median market over book, by asset (18) |
|---|---|
| As it is | 4.36 |
| Peak at its mean, ×1.3 | 3.35 |
| Peak at its mean, ×1.65 | 2.64 |
| Follow-on indications (A2) | **1.97** |
| A2 and ×1.3 | **1.51** |
| A2 and ×1.65 | 1.19 |

A2's factor is 1 plus the published odds of each Phase 2 or 3 indication on file that the
model does not value, each taken at the size of the modelled value. 9 of 18 assets have
any; the factor runs from 1.0 to 6.3 (remibrutinib, ten indications). After A2 with the
upper peak, 44% of assets sit within a factor of two of the market.

The median moves further than the median factor (1.19) because the assets the market
valued most above the book are the ones with the most unmodelled indications. That is the
finding: the gap sits where the model values one indication of a drug in many.

## Limits

- **A2 is crude and leans high.** Each indication is counted at the lead's size, and the
  registry's terms overlap (cold urticaria inside chronic inducible urticaria; lupus
  nephritis beside nephritis; overweight beside obesity). Proper layers, each with its
  own pool, will come out smaller.
- **Study 3 is not a test set.** Its 18 assets were seen before the overlays were chosen.
  Nothing was fitted on them, but the held-out read is the forward one: A2 factors for all
  257 pending gates are now logged before their readouts (47% have a factor above 1), and
  they are read with the step 3 test at 30 resolved readouts.
- **A3's factor is derived, not measured.** The 1.3 to 1.65 band comes from the report's
  arithmetic on consensus error, not from the book's own forecast history.
- **"Plausible" is a rule fixed in advance,** not a judgement on each name. An odds cut
  from 0.81 to 0.18 passes it and is still unlikely to be the true reason.

## What this means for step 5 and beyond

- The model's largest single fault is structural: one indication valued where the
  market values several. Proper indication layers on the drugs with the most open
  indications (remibrutinib, ianalumab, efgartigimod, sacituzumab tirumotecan, Tezspire)
  are the change this step names.
- Launch productivity is the one input that recurs across big pharma above the price.
  The measured rate deserves a check against what these companies' R&D has bought.
- Small cell and gene companies above the price need a charge the book does not make
  (dilution before launch), not lower odds.
