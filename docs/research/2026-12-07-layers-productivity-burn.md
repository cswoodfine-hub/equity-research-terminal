# Layers, launch productivity and the spend to launch (7 December 2026)

The three model changes plan step 4 named. Two are in the book; one is a check.

## The short version

- **The largest fault was not the one step 4 named.** A clinical-stage company's
  spending before its first launch was charged nowhere, because a pipeline product's cash
  flows start at launch. Charged now, it moves 19 companies by a median of −32%. Of the
  six it moves that the book held above their price, two now read below it (Cabaletta,
  Fate) and the other four sit closer (Intellia, Allogene, PepGen, Capricor). It widens
  the gap on every biotech already below its price (Vaxcyte $27.64 to $10.02 against
  $65.04), and three values fall below nil (Fate, Kyverna, Korro).
- **Follow-on indications, built properly, move little.** Ten layers on five drugs add
  $0.2 to $0.4bn of risked value each, about 0.2% of Novartis and nothing visible at
  Merck. Step 4's 4.4 to 2.0 counted every open indication at the lead's size and every
  registry term separately; most of those terms duplicate a layer already seeded.
- **Launch productivity is not wrong at the four companies; it is borrowed.** Bristol's
  own record is 0.154 a dollar, the rate its price needs. GSK and Ionis have almost no
  product revenue on file ($0.8bn and $0.1bn), so they take the pool's 0.31. Merck's own
  0.30 against the 0.19 its price needs is the 0.61 ratio the late launch cohort shows
  pooled.

## Item 9: the spend to launch, and the cost of raising it

`forecast_view._burn_to_launch`. The trailing twelve months of operating cash flow, from
the balance sheet to 1 January of the first year a modelled pipeline product sells,
discounted at the cost of equity, in full and not risked. Then the shortfall against net
cash is raised at 10.3% of proceeds (7.1% direct costs, Lee, Lochhead, Ritter and Zhao
1996; 3.2% offer discount, Altinkılıç and Hansen, 1990s offerings), discounted from the
day cash runs out. Applied where the filings show no product sales, no marketed product
is modelled, the filer reports in dollars and a launch is modelled. The break-points and
lenses carry both, and a recompute with nothing changed still reads the stated value.

| Company | Before | After | Close | First launch |
|---|---|---|---|---|
| PCVX | 27.64 | 10.02 | 65.04 | 2030 |
| VKTX | 19.17 | 10.84 | 32.59 | 2029 |
| STOK | 11.84 | 5.38 | 37.11 | 2029 |
| VOR | 6.95 | 2.90 | 21.34 | 2029 |
| NTLA | 21.96 | 18.94 | 10.50 | 2028 |
| CABA | 2.37 | 0.61 | 1.12 | 2029 |
| PEPG | 15.17 | 11.61 | 4.41 | 2031 |
| FATE | 1.45 | −1.68 | 1.07 | 2031 |
| KRRO | 9.99 | −5.42 | 12.37 | 2032 |
| KYTX | 3.53 | −1.78 | 4.78 | 2029 |

**The open point.** Three values are below nil because the full burn runs to a launch
four to six years out, while a company whose lead fails stops spending. Spend should be
charged in full to the lead's next readout and at the lead's odds after it. That is the
next change, and until it is made these three read low by construction.

The issue cost is small everywhere (at most $0.28 a share, Viking) because most of these
companies hold the cash to reach their first launch or most of it.

## Item 7: ten layers on five drugs

Researched by agent under `work/indication_backfill/BRIEF.md`, each draft passed
`verify_seeds.py`, appended to the drug's own seed file.

| Drug | Layers added | Outcome |
|---|---|---|
| Rhapsido | Inducible urticaria (RemIND positive), food allergy, progressive MS (REMASTER) | rNPV $4.90bn to $5.38bn |
| Ianalumab | Lupus (SIRIUS-SLE 1 and 2), lupus nephritis (SIRIUS-LN), each at the Autoimmune Phase 3 chain given the lead | $177mm to $550mm |
| Sacituzumab tirumotecan | Ovarian (TroFuse-022), post-neoadjuvant TNBC (TroFuse-012), late-line bladder (TroFuse-031), at the Oncology Phase 3 chain given the lead | $2.11bn to $2.28bn |
| Tezspire | COPD (EMBARK, JOURNEY, 2029), eosinophilic oesophagitis (CROSSING positive) | $5.32bn to $5.23bn: carved out of the published franchise peak, not added on top |
| Vyvgart | None. Sjögren's (UNITY) stopped for futility on 8 October; myasthenia gravis approved for all adults since May | UNITY's readout closed as missed |

Duplicate registry terms seeded nothing: hidradenitis, the myositis subtypes, nephritis,
fallopian tube cancer, cold, peanut, milk and egg allergy.

Weakest numbers, as the agents gave them: every new peak share is a judgement; the food
allergy pool counts a patient with two allergies twice (its peak is solved to a patient
count, so the value does not rest on it); the inducible urticaria subtype split is one
Istanbul clinic; the TNBC layer crowds a pool Trodelvy and Datroway already claim.

Found in passing: Rhapsido's dermographism approval (7 October) is on its label and in no
layer; the sacituzumab tirumotecan seed's existing lung, endometrial and cervical layers
ride on the asset's 0.7354, which is TroFuse-005's positive readout and not theirs; two
existing pool rows fail the verifier (sacituzumab tirumotecan's breast cancer pool,
Rhapsido's MS pool).

## Item 8: launch productivity against the record

`future_pipeline.pooled()`, 16 filers counted, pool 0.321, credibility k = 38 launches.

| Company | Own rate | Launches | Blended | Price needs |
|---|---|---|---|---|
| BMY | 0.154 | 7 | 0.295 | 0.15 |
| MRK | 0.301 | 13 | 0.316 | 0.19 |
| GSK | 0.011 | 1 | 0.313 | 0.19 |
| IONS | 0.020 | 2 | 0.306 | not on the list |

- **Bristol** is valued at the pool's rate because seven launches earn its own record
  little weight, and its own record is what its price pays.
- **GSK and Ionis** are not counted in the pool: $0.8bn and $0.1bn of product revenue on
  file against tens of billions sold. Their own rates measure missing data, so their
  value rests on the pool. GSK's product revenue is the fix to make before reading its gap.
- **Merck** is on its own record. The 0.61 the late cohort (approved 2020 to 2025) earns
  against the early one, pooled, is the cut its price makes.

Nothing was changed. The engine's own notes already decline vintage decay for a stated
reason (the decay more than covers the lag uplift it would replace), and a forward decay
on the pool would move every company. If it is wanted, it belongs as a lens in step 7
first.
