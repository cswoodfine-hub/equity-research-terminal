# Ivonescimab: the indication layers the seed does not build

Written 2026-12-01 for the owner's ruling, ruled the same day when the owner asked for the most
justifiable answer to each open judgement, and applied the same day on the owner's instruction
("apply it all to the real checkout and the book"). Section 6 says exactly what was applied.
`smmt_ivonescimab_layer_rows.csv` beside this note is the 14 rows as proposed, now also the last
14 rows of `data/assumptions/smmt_ivonescimab.csv`; `held_head_and_neck_rows.csv` holds a third
tumour that was not applied. Every figure marked "engine" came from `assumptions.load` and
`forecast.build`, first on a scratch copy of the book taken at 12:06 on 2026-12-01 and then on
the live book, which gave the same numbers.

## The answer

- **Applied:** colorectal (HARMONi-GI3) at a peak share of 0.1390 and urothelial (HARMONi-GU1) at
  0.1534, both with the lung row's ex-US multiple, urothelial at the Phase 2 chain's 0.107955.
- **Worth:** Summit's share goes from $1,299.6mm to $1,658.3mm (engine), colorectal adding $330.9mm
  and urothelial $27.7mm, once the asset's `pos` is restated to the blend, 0.448755. That
  restatement is a terminal edit the file cannot make (section 3).
- **Held:** head and neck (ILLUMINE), on the book's precedent for a study that does not run in the
  United States. **Not built:** biliary tract (EA2251) and stage III lung (HARMONi-10), section 4.
- **The gap stays open.** With approval certain in lung and both layers, Summit's share is
  $3,695.3mm against an enterprise value near $16bn.

## The rulings

Each takes the route that adds the least new judgement: a rule the book already applies, or a
number the seed already carries.

### Peak share: the lung row's own multiple on a measured anchor

The book's convention for a first-line entrant is a measured anchor times a labelled multiple
(the rilvegostomig, Datroway, disitamab vedotin and KRAS seeds all write it that way). The anchor
is the first-line share of the regimen the entrant has to displace.

The seed's lung row predates that convention and carries a bare 0.20 of first-line treated
patients without an actionable driver. Of 15,659 such US patients starting first-line treatment
from January 2020 to March 2023, 10,448 received a checkpoint inhibitor regimen (7,359 with
platinum chemotherapy, 3,089 alone or in a pair), 66.72% (Chopra et al., Curr Oncol 2025,
doi:10.3390/curroncol32030151, Optum claims, full text read). Those are the regimens HARMONi-3 and
HARMONi-7 test ivonescimab against, so the lung row is a multiple of 0.20 / 0.6672 = 0.2998.

Each of Summit's studies is the same test, ivonescimab in the place of the comparator's antibody
on an unchanged backbone, so the same multiple is applied to each comparator's measured share. No
new judgement enters: the layers are sized by the one the owner already holds in lung, and should
move with it.

| Layer | Anchor, measured | Multiple | Peak share | Sibling check |
|---|---|---|---|---|
| Colorectal | A doublet with bevacizumab in 2,202 of 4,748 first-line patients, 46.38% (Matsubara et al., Br J Cancer 2026, doi:10.1038/s41416-025-03270-4, Flatiron and Foundation Medicine, diagnoses 2012 to 2022, full text read) | 0.2998 | 0.139017 | A little under the two rival bispecifics on a like-for-like funnel, 0.155 to 0.20 |
| Urothelial | Enfortumab vedotin with pembrolizumab in 420 of 821 first-line patients in 2024, 51.16% (Ozay et al., J Clin Oncol 2026;44(7_suppl):692, table re-read on Crossref; the anchor three sibling seeds carry) | 0.2998 | 0.153353 | Below disitamab vedotin's 0.255 (a rival regimen at half the anchor) and vepugratinib's 0.5116 (an add-on at all of it); this is a swap inside the regimen |

Three things changed between the first ruling and this one, all found by opening sources.

- **The lung anchor the book holds is misread.** The rilvegostomig and Datroway seeds carry
  "pembrolizumab regimens were 64.4% of first-line therapy" from Chen et al. (Innov Pharm 2025,
  doi:10.24926/iip.v16i3.6702). The abstract says that; the paper's Table 3 does not. The five
  regimens that make 64.4% of stage IV first-line therapy are carboplatin + pembrolizumab +
  pemetrexed (1,680), pembrolizumab (1,010), carboplatin + paclitaxel (873), carboplatin +
  pemetrexed (713) and carboplatin + paclitaxel + pembrolizumab (507), of 7,423. Two are
  chemotherapy alone. The three pembrolizumab regimens are 3,197, 43.07%, in a cohort diagnosed
  from 2015 that includes driver-positive patients, so a floor. The first ruling used 64.4% and a
  multiple of 0.3106; this one uses the claims count above, which matches the lung row's
  population. The two multiples differ by 3.5%, so the ruling barely moves, but the reason now
  holds.
- **A later colorectal count exists.** The first ruling used 51% from Abrams et al. (J Natl Cancer
  Inst 2014, a 2004 to 2011 cohort). Matsubara's count is a decade later and is the control arm's
  own regimen class. It leans low: doublet backbones only, in patients who had genomic profiling.
  On Abrams the peak would be 0.1529. In left-sided RAS and RAF wild-type disease the share is
  higher, 965 of 1,607, 60% (Nevala-Plagemann et al., J Natl Compr Canc Netw 2022).
- **The 2025 urothelial figure has counts.** 186 of 302 first-line starts in the first half of
  2025, 62%, which would give 0.1846. The last full year is used, as the three sibling seeds use
  it.

A correction to the first draft of this note: it gave the colorectal sibling range as 0.06 to
0.20. Pumitamig's 0.06 sits on an eligible share of 0.45, not 0.1738, so on this funnel it is
0.06 x 0.45 / 0.1738 = 0.155. The like-for-like range is 0.155 to 0.20.

What the clinical record adds, and why it does not move the multiple:

- **Colorectal.** Single-arm Phase 2 only, no bevacizumab arm: 17 of 24 responses (70.8%) at each
  of two doses with mFOLFOX6, median PFS not reached at about seven months (J Hematol Oncol
  2026;19:96, PMC13723926, read 2026-12-01). Enrolment in HARMONi-GI3 "has exceeded initial
  estimations" (8-K 0001599298-26-000088). For less: the price is Keytruda's against biosimilar
  bevacizumab. For more: HARMONi-GI3 completes about two years before either rival's study.
- **Urothelial.** No clinical data were found for ivonescimab in urothelial carcinoma, alone or
  with enfortumab vedotin. That is priced in the probability below, not in the share.

Engine, Summit's share in $mm, at other multiples and anchors and at the siblings' own figures:

| | Peak | Certain | At the layer's probability |
|---|---|---|---|
| Colorectal, multiple 0.25 (the book's lowest, rilvegostomig) | 0.1159 | 629.0 | 276.0 |
| **Colorectal, ruled** | **0.1390** | **754.1** | **330.9** |
| Colorectal, on Abrams's 51% | 0.1529 | 829.3 | 363.9 |
| Colorectal, pumitamig like for like | 0.1554 | 842.7 | 369.8 |
| Colorectal, PF-08634404's figure | 0.2000 | 1,085.0 | 476.1 |
| Colorectal, lung multiple on Chen's 43.07% floor (0.4644) | 0.2154 | 1,168.3 | 512.7 |
| Colorectal, multiple 0.5 (the vedotin seeds') | 0.2319 | 1,257.9 | 552.0 |
| Urothelial, multiple 0.25 | 0.1279 | 213.9 | 23.1 |
| **Urothelial, ruled** | **0.1534** | **256.5** | **27.7** |
| Urothelial, on the 2025 half year | 0.1846 | 308.8 | 33.3 |
| Urothelial, lung multiple on Chen's 43.07% floor | 0.2376 | 397.4 | 42.9 |
| Urothelial, disitamab vedotin's figure | 0.2550 | 426.5 | 46.0 |
| Urothelial, vepugratinib's figure | 0.5116 | 855.7 | 92.4 |

### Urothelial probability: the Phase 2 chain, 0.107955

The book is split on Phase 2/3 studies: four seeds take the table's interpolated rate (0.242 in
oncology), six take the Phase 2 chain, 0.246 x 0.477 x 0.920 = 0.107955, and one takes the Phase 3
chain. The six state a rule
and the four do not: the chain applies while the study "has not produced an efficacy readout"
(Benlysta), "has not separated the stages" (Verquvo), or until its Phase 2 portion "is stated to
have passed" (pumitamig, the sibling bispecific). HARMONi-GU1 meets that rule on every count. Its
Phase 2 portion opened on 2026-10-19 with two of seven US sites recruiting, its stated objective is
"to evaluate safety and identify the recommended Phase 3 dose" (registry, NCT07815665), and no
data exist for the combination at all. At 0.242 the layer would be $62.1mm, not $27.7mm. Replace it with 0.43884 when Summit
states the Phase 3 portion has opened.

Colorectal takes the Phase 3 rate the seed already uses for lung, 0.43884.

### The asset's probability: the blend, 0.448755, by a terminal edit

The engine risks every line of an unlaunched asset at one `pos`, and the seed's header says what
that number is: the value-weighted blend of each line's own probability. With these two layers:
(3,743.3 x 0.4841 + 1,051.5 x 0.43884 + 357.6 x 0.107955) / 5,152.5 = 0.448755, each weight the
line's engine NPV in $mm. Left at 0.4841 the book would carry $1,788.9mm, $130.6mm too much.

### Ex-US multiple: 0.68044 on both

The seed has two rules. Its first-line lung row takes Keytruda's 0.68044 where the study is
multi-regional and nothing is filed anywhere; its post-TKI row takes nil where a US application
existed with none abroad. Neither layer has an application, so both take the lung rule.
HARMONi-GI3 lists sites in eight EU countries, the UK, Japan, Canada and Mexico. HARMONi-GU1 lists
seven US sites and no others six weeks after opening; the basis there is Summit's filed
description of it as "global, multi-regional" (Q3 2026 10-Q), which is the weaker of the two. Nil
would take 40.5% off a layer: colorectal $448.8mm certain in place of $754.1mm, urothelial $152.6mm
in place of $256.5mm. The ratio leans high for both, as the lung row says: it includes China and
the rest of Asia, which are Akeso's, and the book holds Keytruda's sales as US and international
only, so the lean cannot be taken out.

### Head and neck: held

Wave 3 of the layer work refused layers whose study runs outside the United States (Reblozyl,
"ongoing, ex-U.S."; NOA LIFT, "Phase 3 entirely in China"). ILLUMINE is that case: GORTEC sponsors
it, it "is intended to be conducted in multiple countries in Europe and in China", and Summit
"will consider the expansion of this study into the United States" (Q3 2026 10-Q; "may consider"
in the release of 2026-11-04). The engine sizes a layer from the US pool and cannot value the
ex-US leg alone; 59.5% of this layer is the US pool. The arm that is Summit's alone is also the
weaker in the only data: a 30% response rate for ivonescimab alone against 60% with Akeso's
ligufalimab, in a small Phase 2 (Akeso release, 2024-09-15, which also states 40% and 65%).

The anchor method gives much the same share: 646 of 1,779 first-line patients received
pembrolizumab alone or with platinum and 5-FU, 36.3% (Black et al., Front Oncol 2023,
doi:10.3389/fonc.2023.1160144, full text read), times 0.2998 is 0.109.

The rows are kept in `held_head_and_neck_rows.csv` at the siblings' 0.12 and are worth $63.4mm of
Summit's share at the Phase 3 rate, $144.5mm certain (engine). Release them when Summit states US
sites or a US filing route.

### Left as they are

- **Launch years**: 2030 for colorectal and 2032 for urothelial, by the registry convention, riding
  on the asset's `forecast_start_year`, which stays the owner's.
- **The colorectal price**: the asset's one price. The engine reads no other for an unlaunched
  asset.

## 1. What Summit is running

Registry read 2026-12-01 from ClinicalTrials.gov API v2 (`query.intr` ivonescimab, AK112 or
SMT112: 194 studies), set against the book's `trials` and `catalysts` tables and Summit's
filings. The book's six Summit rows agree with the registry on phase, status, enrolment and
primary completion.

### Summit's own global studies

| Study | Registry id | Phase | Status | Tumour and line | Regimen against comparator | Enrolment | Primary endpoint | Primary completion | In the seed |
|---|---|---|---|---|---|---|---|---|---|
| HARMONi | NCT06396065 | 3 | Active, not recruiting | EGFR-mutated non-squamous NSCLC after a third-generation TKI | ivonescimab + pemetrexed and carboplatin against placebo + the same | 420 | PFS, OS | 2025-04-12, actual | Yes, retired after the complete response letter of 2026-11-15 |
| HARMONi-3 | NCT05899608 | 3 | Active, not recruiting | First-line metastatic NSCLC, squamous and non-squamous cohorts | ivonescimab + chemotherapy against pembrolizumab + chemotherapy | 1,600 | OS, PFS | 2028-12-31, estimated | Yes |
| HARMONi-7 | NCT06767514 | 3 | Recruiting | First-line metastatic NSCLC, PD-L1 high | ivonescimab against pembrolizumab | 780 | OS, PFS | 2028-04, estimated | Yes |
| HARMONi-GI3 | NCT07228832 | 3 | Recruiting | First-line metastatic colorectal cancer; MSI-H or dMMR and BRAF V600E excluded | ivonescimab + mFOLFOX6 against bevacizumab + mFOLFOX6 | 900 | PFS by independent review | 2028-05-31, estimated | No |
| HARMONi-GU1 | NCT07815665 | 2/3 | Recruiting (Phase 2 portion) | First-line locally advanced or metastatic urothelial carcinoma | ivonescimab + enfortumab vedotin against pembrolizumab + enfortumab vedotin | 800 | Phase 2: safety, response rate, pharmacokinetics. Phase 3: PFS by independent review, OS | 2030-10-31, estimated | No |
| HARMONi-10 | Not registered on 2026-12-01 | 3 | Announced 2026-11-18; sites expected to open in Q4 2026 | Unresectable stage III NSCLC after concurrent chemoradiation | ivonescimab against durvalumab, as consolidation | Not stated | PFS | None on file | No |
| SMT112-216 | NCT07877194 | 2 | Not yet recruiting | First-line advanced clear cell renal cell carcinoma | ivonescimab + cadonilimab or ipilimumab, or alone, against nivolumab + ipilimumab | 100 | Response rate, adverse events | 2029-04-12, estimated | No (Phase 2) |

Sources: registry records as last updated 2026-07-28 to 2026-11-24; HARMONi-10 from 8-K
0001599298-26-000094 (filed 2026-11-18), which gives no enrolment and no dates beyond site
activation; line and design wording from the Q3 2026 10-Q (0001599298-26-000090).

### Cooperative group studies in Summit's territories

| Study | Registry id | Phase | Status | Tumour and line | Regimen against comparator | Enrolment | Primary endpoint | Primary completion | Sponsor and Summit's part |
|---|---|---|---|---|---|---|---|---|---|
| ILLUMINE | NCT07264075 | 3 | Recruiting | First-line recurrent or metastatic head and neck squamous cell carcinoma, PD-L1 CPS of 1 or more | ivonescimab alone, or with ligufalimab, against pembrolizumab | 780 | OS | 2030-05, estimated | GORTEC sponsors; Akeso and Summit collaborate. One French site on the registry. "Intended to be conducted in multiple countries in Europe and in China; Summit will consider the expansion of this study into the United States" (Q3 2026 10-Q). Ligufalimab is Akeso's, not Summit's |
| EA2251 | NCT07765433 | 2/3 | Not yet recruiting; start estimated 2027-01-11 | First-line locally advanced unresectable or metastatic biliary tract cancer | ivonescimab + gemcitabine and cisplatin against durvalumab or pembrolizumab + the same | 336 | OS | 2028-12-31, estimated | ECOG-ACRIN sponsors with the National Cancer Institute; the registry does not name Summit, whose 10-Q calls it a clinical collaboration and its slides "supported by Summit" |

### Akeso's studies in China, outside Summit's territories

Ten Phase 3 studies, all with Chinese sites only. Study names are Summit's (Q3 2026 10-Q),
matched to the registry by design.

| Study | Registry id | Tumour and line | Against | Enrolment | Primary endpoint | Primary completion |
|---|---|---|---|---|---|---|
| HARMONi-A | NCT05184712 | EGFR-mutated non-squamous NSCLC after a TKI | placebo + chemotherapy | 322 | PFS | 2023-03-10, actual |
| HARMONi-2 | NCT05499390 | First-line PD-L1 positive NSCLC | pembrolizumab | 398 | PFS | 2024-01-29, actual |
| HARMONi-6 | NCT05840016 | First-line squamous NSCLC | tislelizumab + chemotherapy | 532 | PFS | 2025-02-28, actual |
| HARMONi-GI1 | NCT06591520 | First-line biliary tract cancer | durvalumab + chemotherapy | 682 | OS | 2026-10, estimated (record last updated 2026-01-21; Summit reports it positive) |
| HARMONi-BC1 | NCT06767527 | First-line triple-negative breast cancer | placebo + nab-paclitaxel | 416 | PFS, OS | 2026-12, estimated |
| HARMONi-HN1 | NCT06601335 | First-line recurrent or metastatic head and neck cancer, with ligufalimab | pembrolizumab | 510 | OS | 2027-01, estimated |
| HARMONi-GI6 | NCT06951503 | First-line metastatic colorectal cancer, with FOLFOXIRI | bevacizumab + FOLFOXIRI | 560 | PFS | 2027-01-13, estimated |
| HARMONi-8A | NCT06928389 | NSCLC after a PD-(L)1 antibody, with docetaxel | placebo + docetaxel | 536 | OS | 2027-05, estimated |
| HARMONi-GI2 | NCT06953999 | First-line metastatic pancreatic cancer, with chemotherapy, with or without ligufalimab | placebo + chemotherapy | 999 | OS | 2027-05-14, estimated |
| HARMONi-9 | NCT07010263 | Limited-stage small cell lung cancer after chemoradiation | placebo | 560 | PFS, OS | 2028-12-31, estimated |

The count matches Summit's own of 2026-11-30: 18 Phase 3 studies, six Summit-sponsored, two
cooperative and ten Akeso (8-K 0001599298-26-000097, exhibit 99.1).

### The rest of the registry

28 further studies name Summit as a collaborator, 27 of them Phase 1 or 2 and run by
investigators or partners (M.D. Anderson 6, Memorial Sloan Kettering 5, UNICANCER 3, among
others); the other is ILLUMINE. Akeso leads 46 in all. Of the
remaining 115, 72 list Chinese sites only and 33 list none. None of the Phase 1 or 2 work is
drafted here.

## 2. The blocks

Each block is seven rows on an indication the book already holds by name. Colorectal and
urothelial are the proposal; head and neck is the held file.

| | Colorectal | Urothelial | Head and neck |
|---|---|---|---|
| Indication in the book | Colorectal Neoplasms | Carcinoma, Transitional Cell | Squamous Cell Carcinoma of Head and Neck |
| Pool (prevalence = incidence) | 158,850, SEER 2026 estimate, as three sibling seeds carry it | 84,530, SEER, `data/epidemiology.csv` | 72,770, SEER 2026 estimates, as four sibling seeds carry it |
| Eligible share | 0.1738: PF-08634404's first-line funnel by name (35.1% metastatic x 55.9% given chemotherapy x 88.6% pMMR and BRAF wild-type) | 0.137229: the first-line step of the disitamab vedotin and vepugratinib funnel (11,600 first-line patients a year, Hepp et al.), without their biomarker step | 0.11475: Rybrevant's first-line funnel (0.90 squamous x 0.15 metastatic at diagnosis) with the PD-L1 step of BNT113 and Jemperli (0.85) |
| Patients a year in the US | about 27,600 | 11,600 | about 8,350 |
| `penetration_peak_pct` | 0.139017 (anchor 0.4638 x multiple 0.2998) | 0.153353 (anchor 0.5116 x multiple 0.2998) | 0.12 (the two first-line siblings); held |
| Launch year by the registry convention | 2028 + 2 = 2030 | 2030 + 2 = 2032 | 2030 + 2 = 2032 |
| `ramp_midpoint_year` | 2.2 | 4.2 | 4.2 |
| `ramp_steepness` | 1.08, the Enhertu fit the seed's lung rows carry | 1.08 | 1.08 |
| `exus_multiple` | 0.68044, the seed's lung analogue | 0.68044 | 0.68044 |
| Probability | Phase 3: 0.43884 (0.439 in `data/pos_by_area.csv`) | Phase 2 chain: 0.107955 (the table's Phase 2/3 rate is 0.242, interpolated) | Phase 3: 0.43884 |
| Comparator's antibody | bevacizumab | pembrolizumab | pembrolizumab |

Notes on the blocks.

- **Price.** The engine reads one price for an unlaunched asset, so every layer sells at the
  seed's Keytruda analogue, $77,182 net a patient-year. That is the comparator's own antibody in
  the urothelial and head and neck studies. In colorectal cancer it is not: the comparator is
  bevacizumab, whose biosimilars cost Medicare Part B $10,697 (Mvasi) and $8,702 (Zirabev) a
  beneficiary in 2024 against Keytruda's $79,464 (the book's `drug_demand`, CMS). PF-08634404
  carries its colorectal layer at a Keytruda price in the same way and says the same thing.
- **Checked here.** KEYNOTE-048's 754 of 882 and Venderbosch's 3,063 patients (153 dMMR, 197 pMMR
  with a BRAF mutation) were re-read on PubMed. Hepp's 11,600 could not be re-opened by machine
  (PubMed Central served a browser check); it stands on the two sibling seeds, one of which
  records opening the full text.
- **Not sourced, so not narrowed.** No step is applied for patients fit for an anti-VEGF agent,
  for patients able to take enfortumab vedotin, or for recurrence after curative treatment in
  head and neck cancer. The sibling seeds leave the same steps out and say which way each leans.

## 3. The plumbing

- **Indications.** All four names exist in `indications`: Colorectal Neoplasms (10), Carcinoma,
  Transitional Cell (65), Squamous Cell Carcinoma of Head and Neck (58), Biliary Tract Neoplasms
  (59). `asset_indications` pairs the asset with the first two (Phase 3 and Phase 2/3) and with
  neither of the others, because ILLUMINE and EA2251 are not in `trials`: the collaborator pass
  keeps a study another body leads only at 1,000 participants or more, ILLUMINE has 780, and
  EA2251 does not name Summit at all. A seed row needs only the indication's name, so the head and
  neck rows load without a pair, as the seed's Adenocarcinoma of Lung rows already do. A pair
  would need the study pinned and fetched first; `data/asset_indication_additions.csv` takes only
  studies already mapped.
- **What the load needs.** The rows appended to `data/assumptions/smmt_ivonescimab.csv`, ticker
  SMMT and brand `ivonescimab`. Tested: 14 rows written, none skipped or refused, and a second
  load is a no-op. A reconcile of today's book against today's seed files changes nothing, so the
  only movement is these rows. They enter the ledger as `initial_seed`, so a later correction in
  the file reaches the book.
- **Trap 1: a layer without its peak.** In the first pass, with pool rows loaded and no peak rows, each layer is drawn on
  the placeholder curve (5% at peak), `curve_basis` turns to placeholder, and
  `forecast_view.company_rollup` shows the asset and does not count it: Summit's total went from
  $1,299.6mm to 0.0. All seven rows of a tumour go in together or not at all.
- **Trap 2: the loader pointed at this folder.** `reconcile_seeds` on a directory holding only
  the draft file would retract 32 of the asset's rows (dry run), every seed-owned row the draft
  does not restate.
- **The probability row.** The book's `pos` for the asset is 0.4841 with the source "catalyst
  1606 resolved met": the resolver wrote it on 2026-11-30, so it is no longer the seed's. A `pos`
  row in a seed file would not be inserted (the key exists) and would not be corrected (the row
  is not seed-owned). The blend of 0.448755 has to be entered in the terminal with its reason. A
  per-indication `pos` row loads and is never read for an unlaunched asset.
- **Crowding.** None applies at the ruled peaks, nor at the sibling highs tried in the first
  pass: colorectal has 7 claimants, urothelial 2, head and neck 5, and no pool is over-claimed. Pumitamig's seed resolves to no asset in today's book,
  so it is not among them.
- **Gates.** Unchanged. All four pending Summit catalysts are unpriced as `legs_spent` before and
  after: the stated legs were written for the squamous PFS readout, which resolved. HARMONi-GI3's
  2028 readout would need legs of its own. The book holds no catalyst for HARMONi-GU1.
- **Seed tests.** On a scratch tree at `c9ea1841` with the three seed files exactly as committed,
  loaded into a scratch copy of the book, the seed, pool, layer and forecast test files (17
  files): 525 of 525 pass. The full suite was not run by this session.

## 4. What was not built, and why

- **Head and neck (ILLUMINE).** Built and held, not proposed: see the rulings.
- **Biliary tract cancer (EA2251).** Not drafted: one funnel step has no US source that matches
  the line, and the book has no sibling funnel, no single pool figure and no comparable entrant
  to take a peak range from. What was found is set out at the end of this section.
- **Stage III lung, consolidation (HARMONi-10).** Not on the registry on 2026-12-01, so it has no
  primary completion and the registry convention gives no launch year. Summit states no enrolment
  and no timing beyond site activation. It is also a second line inside a tumour the seed already
  holds: the engine keeps one pool row an indication per asset, and Carcinoma, Non-Small-Cell Lung
  is taken, so it would need an indication of its own as the post-TKI line did. No pool or funnel
  was researched.
- **Renal cell carcinoma (SMT112-216).** Phase 2, 100 patients, response rate. Outside the brief.
- **Akeso's other tumours** (breast, pancreatic, small cell lung). No study in Summit's
  territories. AstraZeneca and Daiichi Sankyo plan a Phase 3 of ivonescimab with Datroway in
  first-line triple-negative breast cancer (Summit's slides of 2026-11-30); it is not registered.
- **Steps left out of the funnels for want of a US source**: fitness for anti-VEGF therapy,
  eligibility for enfortumab vedotin, and head and neck recurrence after curative treatment.

### Biliary tract cancer: what was found and what is missing

No sibling seed builds first-line biliary tract cancer (Keytruda's is inside its base, Tukysa's is
a HER2 subset), so each step was looked for afresh on 2026-12-01.

| Step | What exists | Verdict |
|---|---|---|
| Pool | No SEER or American Cancer Society figure covers the whole biliary tract: SEER files intrahepatic bile duct cancer with liver cancer (42,340 estimated new cases in 2026, hepatocellular carcinoma included). The book holds 8,000 bile duct cancers a year on Cholangiocarcinoma and 5,056 gallbladder cancers on Gallbladder Neoplasms (the Tukysa seed, American Cancer Society), 13,056 together | Usable as a sum of two figures the book holds, on Biliary Tract Neoplasms. The Society calls the 8,000 a likely undercount |
| Advanced or unresectable share | No US registry reports unresectable disease. Registries give distant stage by site: 37.1% of intrahepatic and 44.4% of gallbladder cancers, 2013 to 2017 (Ellington et al., Cancer Epidemiol Biomarkers Prev 2021, doi:10.1158/1055-9965.EPI-21-0265), with no figure for extrahepatic disease. A US claims study has 63.2% of 2,648 patients with evidence of metastatic disease over a mean 11.9 months (Healey et al., Adv Ther 2022, doi:10.1007/s12325-022-02342-8; the cohort size is in the abstract, the 63.2% was read in the full text by a research agent and not re-opened). Reviews say 60% to 70%, unsourced to a US count | **Missing.** Distant stage leaves out the locally advanced unresectable patients EA2251 enrols and has no extrahepatic figure; the claims figure is metastatic evidence, not unresectability; a review's range is not a count |
| Share starting first-line systemic therapy | 938 of 2,063, 45.5%, of US patients with advanced or metastatic biliary tract cancer started systemic therapy within 90 days of diagnosis, SEER-Medicare, diagnosed 2010 to 2015 (Danese et al., Gastro Hep Adv 2023, doi:10.1016/j.gastha.2023.01.009; re-read on PubMed). Among patients metastatic at diagnosis in SEER, 2010 to 2016, 3,332 of 6,348 had chemotherapy, 52.5%, ampullary cancers included (Wang et al., Cancer Med 2020, doi:10.1002/cam4.2794) | Usable, leaning low: a Medicare cohort with a median age of 76, a 90-day window, and years before durvalumab and pembrolizumab were approved in this line |
| Peak share | The book's only biliary peak is Tukysa's 0.10, for a HER2 subset in a later line | No comparable entrant |
| Probability | Phase 2/3: 0.242 by the table, 0.107955 by the Phase 2 chain. Akeso's HARMONi-GI1 in China met OS against durvalumab with chemotherapy, per Summit; no number is on file | By rule |
| Launch year | 2028-12-31 + 2 = 2030, on a study that has not started | By rule, and soft |

For scale only, and not a draft: with the 13,056 pool, 63.2% and 45.5% (about 3,750 US patients a
year), the lung row's ex-US multiple and a 2030 launch, the engine puts the layer at $73.8mm of
Summit's share at a 0.10 peak and $147.5mm at 0.20 with approval certain, which is $17.9mm and
$35.7mm at 0.242 and $8.0mm and $15.9mm at 0.107955. On any reading it is the smallest of the four
and smaller than the uncertainty in the colorectal peak share alone.

## 5. The two AstraZeneca seeds, corrected in the worktree

Done at the owner's request on 2026-12-01, in `data/assumptions/azn_rilvegostomig.csv` and
`data/assumptions/azn_datroway.csv`: one row each, the first-line lung `penetration_peak_pct`.
Applied with the rest (section 6).

| | Before | After |
|---|---|---|
| Anchor | "pembrolizumab regimens were 64.4% of first-line therapy" (Chen et al.) | 10,448 of 15,659 first-line patients without an actionable alteration on a checkpoint inhibitor regimen, 66.72% (Chopra et al.) |
| Multiple | 0.25 (the seeds' judgement) | 0.25, unchanged |
| `penetration_peak_pct` | 0.161 | 0.166805 |

- **Why this anchor and not the paper's own count.** Read correctly, Chen gives pembrolizumab
  regimens 3,197 of 7,423, 43.07%, which would make the rows 0.1077. That cohort was diagnosed
  from 2015, before pembrolizumab was a first-line drug, and includes driver-positive patients, so
  it is a floor on today's share in a pool that excludes drivers. The seeds' pool is first-line
  treated patients without a driver, which is the claims study's population, and the same paper
  puts immunotherapy at about 70.5% of stage IV first-line therapy in 2022. The claims count is of
  checkpoint inhibitors as a class, not pembrolizumab alone, and each row's note now says so. This
  is the judgement in the fix: on the floor, rilvegostomig would be worth $722.0mm, not $1,118.5mm.
- **What it moves (engine, scratch copy).** Rilvegostomig's rNPV goes from $1,079.5mm to
  $1,118.5mm, $38.9mm, on an AstraZeneca total of $145,690.2mm. Datroway moves nothing: the engine
  refuses that model by design until a growth rate is written, as its header says.
- **How each reaches the book.** Datroway's row is seed-owned, so the corrected file reaches the
  book on a load. Rilvegostomig's is not: its 20 rows were written on 2026-10-29 with no ledger
  entry, so `reconcile_seeds` leaves them alone, and the book kept 0.161 until the row was edited
  with its reason. A database rebuilt from the seed files
  takes the corrected value.
- **No pool crowds** on the lung indication after the change, and nothing in the code or tests
  depends on 0.161.

## 6. Applied on 2026-12-01

To the real checkout, branch `claude/financials-layout`, two commits on top of `4649f602`:

- `48f2962a` fix(seeds): the first-line lung anchor behind rilvegostomig and Datroway was misread
- `80864761` data(smmt): colorectal and urothelial layers for ivonescimab, and pos as the blend

The second also rewrites the seed's header, which said colorectal and urothelial were not built,
and its `pos` row, so the file and the book agree. Nothing was pushed.

To the live book, after a backup (`backend/er_tool.db.backup-pre-ivonescimab-layers-202612011237`):

| Step | What | Result |
|---|---|---|
| `assumptions.load_seeds` | The 14 layer rows inserted; Datroway's peak corrected by the reconcile | 14 written, 1 corrected, none refused or retracted |
| Edit, reason `correction`, by `claude` | ivonescimab `pos` 0.4841 to 0.448755 | The resolver's row could not be reached from the seed |
| Edit, reason `correction`, by `claude` | Rilvegostomig lung `penetration_peak_pct` 0.161 to 0.166805 | The row had no ledger entry, so the seed could not reach it |

A dry-run reconcile afterwards changes nothing. Engine on the live book, $mm:

| | Before | After |
|---|---|---|
| Summit's share of ivonescimab, and the company total | 1,299.6 | 1,658.3 |
| ivonescimab `pos` | 0.4841 | 0.448755 |
| Rilvegostomig rNPV | 1,079.5 | 1,118.5 |
| AstraZeneca total | 145,690.2 | 145,729.1 |

The running API returns the same for ivonescimab with the cache bypassed.

What this does not cover.

- **The published book.** The scheduled run restores its own book and reseeds from `main`. The 14
  rows and the Datroway correction reach it once these commits are on `main`. The two edits do
  not: they are in the local book's ledger only, so the published book would carry the layers at
  the lung line's 0.4841 and rilvegostomig at 0.161 until the same two edits are made there.
- **The full suite and the push.** Neither was run here.
- **The lung peak.** Still the owner's 0.20. The two layer rows are 0.2998 of their anchors
  because of it and should be moved with it.

## Noticed in passing, not acted on

- No catalyst row exists for HARMONi-GU1 (NCT07815665, primary completion 2030-10-31), and all four
  pending Summit catalysts are unpriced as `legs_spent`.
- ILLUMINE (NCT07264075) and EA2251 (NCT07765433) are not in `trials`.
- The company rollup divides by 747.7mm shares. Per-share figures are left out of this note for
  that reason; the divisor is being looked at elsewhere.
- The seed's lung peak share is a bare judgement of 0.20. Written the book's way it is a 66.72%
  anchor times a multiple of 0.2998, which is how this note reads it.
- The registry record for Akeso's HARMONi-GI1 has not been updated since 2026-01-21 although
  Summit reports the study positive.

## 7. Three more layers, valued later the same day

The owner asked for what sections 4 and the head and neck ruling left out to be valued. Each was
left out for a reason that still stands, so each row says what it rests on. Applied to the real
checkout (uncommitted when this was written) and to the live book after a backup
(`backend/er_tool.db.backup-pre-ivonescimab-three-layers-202612011645`).

| Layer | Pool and funnel | Peak share | Launch | Probability | Summit's share, $mm (engine) |
|---|---|---|---|---|---|
| Head and neck (ILLUMINE) | The seven held rows, unchanged | 0.12 | 2032 | 0.43884 | 63.2 (144.0 certain) |
| Biliary tract (EA2251) | 13,056 x 0.632 x 0.455, about 3,750 a year | 0.21136 (anchor 0.705 x 0.2998) | 2030 | 0.107955 | 10.0 (92.5 certain) |
| Stage III lung (HARMONi-10) | 192,650 x 0.0532, the oleclumab seed's funnel by name, about 10,250 a year | 0.184377 (anchor 0.615 x 0.2998) | 2033 | 0.43884 | 99.4 (226.4 certain) |

- **Head and neck** is against the book's precedent for a study that does not run in the United
  States. The peak row's note says so.
- **Biliary tract** has two inputs graded judgement. The advanced share is Healey's 63.2%, a claims
  flag for metastatic disease during follow-up with no numerator printed, read in the full text;
  it is not the unresectable or advanced share at diagnosis, and no counted US figure for that was
  found. The anchor is 170 of 241 from one conference abstract (Sahai et al., ASCO GI 2026), with
  the 71 derived, and leans high. The ex-US multiple is nil: a US cooperative group study.
- **Stage III lung** reuses measured inputs the book already holds for the identical setting
  (Hansen, Miller and Arunachalam, as `azn_oleclumab.csv` and `rog_alecensa.csv` carry them;
  Arunachalam's 262 of 426 was re-read in its Table 1). What it lacks is a date: the study is not
  registered, so the launch is PACIFIC-9's span from start to primary completion applied from the
  end of 2026, plus the convention's two years. It sits on the Lung Neoplasms name, which no other
  asset claims, so the crowding rule does not see its rivals.
- **The blend** moves from 0.448755 to 0.440267, entered in the terminal with reason `correction`
  as before. Left at 0.448755 the book would carry $1,860.6mm of Summit's share, not $1,825.4mm.

Engine on the live book: Summit's share of ivonescimab $1,652.9mm to $1,825.4mm, the company
$4.19 to $4.51 a share. A dry-run reconcile afterwards changes nothing. Seed, pool, layer,
assumption and evidence tests: 276 pass. The full suite was not run.

Not valued, and why.

- **A takeover premium.** The book has no source for one and no key to hold it.
- **AstraZeneca's $2.0bn.** Summit sold AstraZeneca 108,955.3686 shares of Class A convertible
  preferred stock, convertible into 108,955,369 common shares at $18.3561, closed on 2026-10-05
  (8-K 0001193125-26-405776; Q3 2026 10-Q). Summit's slides of 2026-11-30 give about $2.57bn of
  cash and investments at 2026-10-31. The book holds $629.8mm of cash at 2026-09-30, none of the
  proceeds and none of the shares, and divides by 747.7mm shares where the 10-Q's cover gives
  799,763,918 at 2026-10-30. As converted, about (2,500 + 630 + 2,000) / 908.7mm; as a claim ahead
  of the common, nothing is added. Ruled the same day, as converted, on the terms in the 8-K's Item 5.03
  (dividends and liquidation as converted, no redemption at what was paid): the row is in
  `data/issued_after_balance_sheet.csv`, with the divisor moved to the newest quarter's weighted
  count, 798.2mm, plus the conversion shares. Engine: $5.92 a share.
- **The published book.** As section 6 says, the rows reach it from `main`; the `pos` edit is in
  this book's ledger only.

## 8. New legs, 2026-12-02

The pair written for the squamous PFS readout was spent on it. The owner ruled a new pair for
HARMONi-3's analyses of the first half of 2027, on the seed's own reading that survival decides
and a PFS result carries no weight of its own: the first-line lung line at 0.92 on a survival win
(filing to approval) and 0.20 without one, the 0.20 a judgement no source fixes. As the asset's
blend, with every other line where it stands: `pos_success` 0.721612, `pos_failure` 0.256911.
They imply a 39.5% chance of the win and multiply back to the blend.

Engine on the live book: the gate swings $1,926.7mm of Summit's share, $2.12 a share on 907.2mm
shares, 10.4% of the $20.41 close, where the spent pair swung $0.26. The engine prices it on
catalyst 1607, the non-squamous PFS analysis, which is dated to the same half as the interim OS
(1608) and sorts first.

A row in `data/seed_row_adoptions.csv` lets the seed restate `pos` on a book that still holds the
resolver's 0.4841, so the published book takes the blend and its catalysts stop reading
`legs_spent`. Tried on a copy in that state: three rows corrected, the gate priced, a second load
a no-op. A book that already holds the blend is left alone.
