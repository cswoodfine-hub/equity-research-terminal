# claude/project-thread-xfdqww: the fix list of 29 December 2026

Label: model. It holds facts and display fixes too, kept apart below. Asked for by the owner on 2026-12-30 ("do the fix
list as a task"). The list: 63 items found by the redesign threads. The missing FDA decision dates (PR 153) and the
scorecard ranking (PR 146) are not here. Every item was checked against its source before it was changed; the ones that
proved right as they stood are at the end.

For CLAUDE.md.

## What moves a value, facts

- **A licence upfront paid since the balance sheet** (`data/agreement_payments.csv`, `agreement_payments.py`). Net cash is
  the newest balance sheet's; deals and share issues since were carried and a licence upfront was not. Sanofi paid
  Regeneron $1.0bn in October 2026. A row lapses the day a balance sheet dated on or after the payment arrives.
- **Regeneron's product rows are what Regeneron books** (`data/product_revenue.csv`): Eylea and Eylea HD in the United
  States, where the worldwide total had been filed beside the Bayer collaboration line. The results reader will store the
  worldwide figure again next quarter unless a hand row stands. Three launches now show in Regeneron's own record, so the
  research rate every company blends with goes from 31.74% to 31.81% of research spend. What Sanofi paid towards two of
  them is left out: Praluent whole, as Dupixent is, and half of Libtayo (`partner_share` in
  `data/partner_funded_launches.csv`, from the 10-Ks for 2015 and 2022). With both counted in full it was 31.90%.
- AstraZeneca's six printed "other" groups, $1,650mm in 2025, are a line (`data/company_lines/azn.csv`). Its growth is an estimate, below.
- Milvexian is valued at Johnson & Johnson's half; Bristol Myers takes the other half.
- GSK's contingent consideration due within a year is nil in `data/other_claims.csv`: the payments run through the operating
  cash flow its other-costs charge is solved on. The long-term part was already left out for that reason.
- Savolitinib is filed (0.92) and sonesitatug starts in 2028, both with FDA decisions due in the second quarter of 2027.
  Each now pays its royalty: 9% to Hutchmed, the lowest stated tier, and 10% to KYM, below.
- Ixo-vec is in Phase 3; both ABP 234 trials are met.
- 22 products gain a United States and international split (`data/region_revenue.csv`).

## What moves a value, estimates made from reported figures

These are counted in the facts column of the table and can be argued with.

- **Heplisav-B**, bought with Dynavax in February 2026: about +$1.0 a share for Sanofi. The base is filed. Growth is Dynavax
  management's projection to 2030, in which the shingles vaccine earns nothing before 2033. The long-run fall, -4.38%, puts
  that projection's 2032 to 2033 fall and its bankers' -10% into one rate. The line comes to more than the price paid,
  because the book discounts Sanofi at 7.0% and the bankers used 11.5% to 13.5%.
- **Novo's insulins** (all of its -$1.89) take the nine-month 2026 class rates. Novo prints no rate for a product, so Fiasp
  and Tresiba at their class's rate are estimates, about -$0.9 each. The third quarter alone was better: +7% for the
  fast-acting class and +4% for the long-acting one.
- **AstraZeneca's other medicines** carry their nine-month rate, -8.9%, forward.
- Sanofi's established medicines carry their nine-month rate forward.
- Sonesitatug's 10% royalty (KYM states "low double digits") and its 2028 launch.
- The 14.4% tax on Regeneron's $1.0bn. At 21% it is worth $0.63 a share less.

## What moves a value, judgement

- **Rese-cel after the FDA hold of 22 December**: 61.4% to 42.8%, launch 2029 to 2030. Of 33 cell and gene therapy holds from
  2020 to 2022, 26 were lifted and 23 programmes went on (Wills 2023, doi.org/10.1016/j.omtm.2023.101125). The book had no
  rule for a hold. The owner decided on 2026-12-30 that this is the rule: while an asset is on hold its odds are multiplied by
  23/33 and its launch moves a year, stated in its own seed. REGENXBIO's RGX-121, the other programme on hold, has no value to cut.
- **Vertex's type 1 diabetes**: zimislecel is held at nil and VX-017 is modelled in its place at 15.2%, launch 2032, on
  zimislecel's population and price. Vertex's 10-Q says it now puts VX-017 first. `stated_phase` on a seed gives a programme
  with no registry study of its own the phase its trial costs start from; the registry's phase always stands over it.
  The reviewer questioned the odds, because the registry lists the trial the two share as Phase 3 (NCT04786262). They
  stand: the same 10-Q expects to "advance VX-017 into pivotal development in 2027". At zimislecel's 57.1%, right once that
  study starts, Vertex would be about $496. The 10-Q does not say zimislecel was stopped; both its trials are open.
- **Amgen's three copies of biologics take the published biosimilar rate** (`biosimilar` on the seed, read by
  `pos_granular._placed_on`; class rows in `data/pos_transitions.csv`), decided by the owner on 2026-12-30. The same
  BIO, Informa and QLS study gives biosimilars 86.4% from Phase 3 to filing (n=81) and 93.2% from filing to approval (n=132),
  Figure 9. The area rates measure whether a new medicine works. ABP 692 (Ocrevus) goes from 46.0% to 80.5%; ABP 234 (Keytruda)
  and ABP 206 (Opdivo), both at the FDA's step, from 92.0% to 93.2%. Such an asset takes no other cut. Amgen +$2.75 a share, of
  which ABP 692 is about $2.65. No other company moves, and no other company in the book has a copy in development.
- **Oleclumab**: the Phase 3 oncology antibody rate, 53.4%, in place of the Phase 2 rate; launch 2028 to 2029.

## Display and calendar

- Months of cash run from the balance sheet date, not from today (`runway.py`), which had put 47 cash-out dates about three
  months late.
- A study on FDA hold says so (`data/clinical_holds.csv`, `clinical_holds.py`). Display only.
- A drug that blocks tumour necrosis factor is no longer an oncology product because "tumor" is in its label, and thyroid
  cancer and thyroid eye disease are told apart. `data/product_areas.csv` states an area where the label misleads.
- A corrected sales figure no longer reads as a company restating. One decision has one calendar row.
- Figures a share are on one share count across the Forecast and Catalysts pages, and a partnered product shows one share.
- Net income is read under the profit-loss tag where a filer moved to it, and for half years.
- Holdings sets the account against the market with dividends in both.
- A headline's deal belongs to the party whose clause holds the verb.

## Found right as they stood, and left

RGX-121's BLA dates (V11), Bosulif and Gadavist's exclusivity (V15), Repatha's Medicare line (V18), and the display items the
new pages had already fixed (D7, D16, D31).

## After #153

- Vyvgart Hytrulo's February 2027 decision is out of `data/curated_catalysts.csv`: argenx filed one application for both
  forms, and the Vyvgart row carries it.
- Savolitinib keeps its stated 0.92. The book's lead for it is kidney cancer, so the engine does not read the lung cancer filing
  as the forecast's own and would hold it at 0.47. A stated filing has no published rate beside its gate odds.

## Measured

All 76, on the book published on 29 December, main f54a9ae against this branch, from frozen worktrees. No market price was
used to choose an input. Of the 64 companies not in the table, 46 move on the shared research rate alone, by less than
1.2% each (Korro, near nil, by one cent), and 18 do not move. The facts column is a run of its own, with the judgement
seeds as they stand on main, so the facts can go in alone.

| Company | Before | Facts and estimates | Judgement | After | Why |
|---|---|---|---|---|---|
| REGN | 1133.78 | +16.17 | 0.00 | 1149.95 | the $1.0bn received +8.1; own product rows |
| AZN | 182.44 | +2.20 | +0.44 | 185.08 | other medicines; savolitinib, sonesitatug less royalties; oleclumab |
| SNY | 61.29 | +1.20 | 0.00 | 62.49 | Heplisav-B; older products; the $1.0bn paid |
| GSK | 58.22 | +0.92 | 0.00 | 59.14 | payments to Shionogi counted once |
| NVO | 56.52 | -1.89 | 0.00 | 54.63 | insulin growth |
| PFE | 18.92 | -0.07 | 0.00 | 18.85 | regional splits |
| AMGN | 419.24 | +1.73 | +2.75 | 423.73 | ABP 234 met +1.3; shared research rate; the biosimilar rate |
| LLY | 941.58 | +1.20 | 0.00 | 942.79 | ixo-vec +0.6; shared research rate |
| BMY | 87.92 | +0.40 | 0.00 | 88.32 | milvexian; shared research rate |
| JNJ | 173.52 | -0.11 | 0.00 | 173.41 | milvexian, less the shared research rate |
| VRTX | 496.99 | +0.70 | -5.58 | 492.12 | zimislecel to VX-017 |
| CABA | -0.82 | 0.00 | -0.19 | -1.00 | the hold |

## Checked by a reviewer who did not build it

On Regeneron, Vertex, AstraZeneca, Novo, Sanofi and the shared rate, from the sources and the diff alone. No filed figure
opened was wrong and the values reproduced. It led to the partner shares above, the steeper Heplisav-B fall, the section of
estimates, and Klygefa's row coming out of `data/marketed_additions.csv`. It did not check the other seven companies.

- **Left for the owner.** `forecast.selling_fixed` sizes a marketed product's fixed selling cost on its reported base, and an
  approved drug with little or no sales on file on its first forecast year, not on its peak as a launch. Fifteen drugs live
  today are read that way (Icotyde, Baxfendy, Lipfendra and others). On their own peaks: Regeneron -0.2%, AstraZeneca
  about -0.7%, Johnson & Johnson -0.9%, GSK -0.6%, Roche -0.5%, others less. Klygefa stays out until it sells or this is settled.
- **Known gaps.** Sanofi's transfer of about 20 mature medicines to Cheplapharm for a 26.4% stake; Regeneron's Inmazeb
  ($37.4mm) and other products ($10.1mm).
