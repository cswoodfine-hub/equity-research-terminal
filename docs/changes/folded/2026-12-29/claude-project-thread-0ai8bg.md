# claude/project-thread-0ai8bg: the clinical scorecard ranks treatments on the disease

Label: facts (display only; no company's value or rating moves, measured on all 76)

Charles asked on 2026-12-29 for the clinical scoring to be right before the new Comps tab names a best drug in each disease. The four faults he was shown were checked against ClinicalTrials.gov and all four were real. The method is in `docs/design/clinical-scorecard-statistics.md`, 2.2a and 2.2b.

## The four faults, against the registry

| Fault | Trial | What it measures |
|---|---|---|
| Denosumab first in breast cancer and myeloma | NCT00330759, NCT01345019, NCT00321464, NCT00556374 | time to a skeletal event, and fractures; a prostate study (NCT00286091) measures bone metastasis-free survival |
| Plerixafor third in myeloma | NCT00103662 | share of patients giving 6 million CD34+ cells/kg for transplant |
| Retatrutide last in obesity | NCT05936151 | measured kidney filtration rate at week 24, 55 people analysed |
| Lupus and Alzheimer's led by a count of people | NCT02185040 (nine people a dose, people with side effects), NCT00423085 (people at each point of a scale) | not a share, and in lupus not a benefit |
| Lung's most effective on 65 people | NCT03875092 | the China extension of KEYNOTE-407, not the global trial NCT02775435 |

The first three drugs of all 11 diseases were then checked. The same faults stood in five more: vaccine antibodies counted for dupilumab, lebrikizumab, tezepelumab and benralizumab; donanemab scored on amyloid cleared (NCT05108922) while its iADRS trials were skipped; crisaborole on gene expression; small cell trials in non-small cell lung cancer and juvenile arthritis in rheumatoid arthritis; Blenrep's DREAMM-7 win (NCT04246047) credited to bortezomib.

## Fact

- Directions of rating scales that fix their own (iADRS up is better, ADAS-Cog down is better); loss of asthma control and loss of response are bad events.
- Side effects, vital signs and laboratory checks are not efficacy results.
- A count of people is shown as a share of its arm.
- Small cell lung cancer is not non-small cell, juvenile arthritis is not rheumatoid arthritis.
- DREAMM-7's control arm spells bortezomib "Bor", so Blenrep is what the trial tested; an arm called "PBO" is a placebo.
- A label is read across every row of the same brand or compound.
- `data/asset_alias_map.csv`: LY3437943 is retatrutide (NCT05936151's own title says so). Its obesity Phase 2 (NCT04881760, 338 people) was matched to no drug. Its results are fetched at the next refresh. Tried on a copy of the book, it is then ranked 6th of 10 in obesity (66, range 3 to 9): efficacy 94, held back by one Phase 2 trial.

## Judgement

- Supportive care is not ranked against treatment, bone metastasis-free survival included.
- Vaccine response, laboratory markers, amyloid on a scan and kidney filtration are not what a treatment of another disease is ranked on.
- A marketed drug is not ranked where its US label is of another disease and its last study here closed more than three years ago.
- "Most effective" reads each drug's largest trial, asks for a win, and puts wins with 100 people on the dose ahead of wins with 50. No card where no drug won.
- The wordings of one measure are read together.

## Before and after

| Disease | Ranked | First three before | First three after |
|---|---|---|---|
| Non-small cell lung cancer | 33 to 25 | osimertinib 83, nivolumab 74, pembrolizumab 72 | osimertinib 84, nivolumab 75, alectinib 72 |
| Obesity | 12 to 9 | semaglutide 84, tirzepatide 82, orforglipron 75 | the same |
| Breast cancer | 35 to 27 | denosumab 77, abemaciclib 77, exemestane 74 | abemaciclib 76, exemestane 74, imlunestrant 72 |
| Prostate cancer | 21 to 15 | Lu-177 vipivotide 90, Lu-177 PNT2002 78, darolutamide 78 | Lu-177 vipivotide 89, darolutamide 77, Lu-177 PNT2002 77 |
| Ulcerative colitis | 14 to 11 | guselkumab 89, mirikizumab 88, upadacitinib 83 | the same |
| Atopic dermatitis | 11 to 6 | dupilumab 89, upadacitinib 85, lebrikizumab 84 | dupilumab 92, upadacitinib 86, lebrikizumab 86 |
| Multiple myeloma | 10 to 7 | denosumab 74, vorinostat 71, plerixafor 71 | carfilzomib 66, isatuximab 62, venetoclax 61 |
| Asthma | 15 to 13 | mepolizumab 88, tezepelumab 83, benralizumab 81 | mepolizumab 89, tezepelumab 87, benralizumab 83 |
| Rheumatoid arthritis | 10 to 10 | baricitinib 88, upadacitinib 81, etanercept 79 | baricitinib 88, upadacitinib 81, etanercept 78 |
| Alzheimer's | 1 to 3 | donanemab 76 | donanemab 74, rivastigmine 61, seltorexant 39 |
| Lupus | 11 to 7 | belimumab 76, anifrolumab 71, litifilimab 62 | the same |

"Most effective", which is one measure and not the whole score:

| Disease | Before | After (people on the dose) |
|---|---|---|
| Non-small cell lung cancer | pembrolizumab, 17.4 months of survival (65) | selpercatinib, 13.7 months progression-free (159) |
| Obesity | tirzepatide, 24.4 points | tirzepatide, 20.1 points of weight (625) |
| Breast cancer | abemaciclib, 13.4 months | tucatinib, 8.6 months progression-free (326) |
| Prostate cancer | abiraterone, 16.8 months of survival | abiraterone, 18.2 months progression-free (597) |
| Ulcerative colitis | guselkumab, 21.1 points | upadacitinib, 29.4 points in remission (341) |
| Atopic dermatitis | dupilumab, 69.4 points (27) | upadacitinib, 50.7 points at EASI 75 (297) |
| Multiple myeloma | belantamab, 23.2 months | the same (243) |
| Asthma | dupilumab, 21.6 points (74) | mepolizumab, 1.2 fewer exacerbations a year (156) |
| Rheumatoid arthritis | upadacitinib, 40.8 points (49) | sarilumab, 33.0 points at ACR20 (399) |
| Alzheimer's | rivastigmine, "8.0 participants" | donanemab, 2.9 points of iADRS (775) |
| Lupus | CC-220, "5.0 participants" with side effects | belimumab, 13.7 points of SRI response (446) |

Across the 250 diseases with a page, 124 have a "Most effective" card where 181 had. The rest have no drug with a win on 50 people or more.

## Values

All 76 companies were valued on one copy of the published book with main's seeds and with this branch's: every value, rating and model rating is identical. Seven have no value on either side (ADAPY, ATRA, CAPR, EDIT, IPSC, SANA, VYGR). The disease areas' clinical scores read the scorecard and move with it.

## The payload

The shape of `/indications/{id}/overview` stands. Added fields: `label_names_disease` and `in_use_here` on a candidate, `proven` on a ranked row, `part` on an endpoint folded into a merged one. The efficacy card can be absent.

## Found, not fixed

- Myeloma is thin. The daratumumab trials (POLLUX NCT02076009, ALCYONE NCT02195479, CASTOR NCT02136134) and CARTITUDE-4 (NCT04181827) posted medians "not reached" and no hazard ratio, so daratumumab and Carvykti are placed on little or nothing. It would take a sourced register of published hazard ratios.
- Venetoclax is third in myeloma and is not approved for it: one study here (NCT02899052) is still open, so it counts as in development.
- "Most effective" sets drugs side by side across trials, lines of treatment and subtypes. It is not a head to head.
- Semaglutide leads tirzepatide on weight of evidence, though tirzepatide won the head to head (SURMOUNT-5, NCT05822830).
- The labels on file are US only, so baricitinib in atopic dermatitis is read as not approved.
- Litifilimab's lupus result is from the skin part of its study; seltorexant's Alzheimer's result is agitation.
