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
  research rate every company blends with goes from 31.7% to 31.9% of research spend. That is why 50 other companies move,
  each by under 1.1% or by 11 cents a share or less.
- **A company that sold a product since its last full year** can have a line outside reported revenue: Heplisav-B, bought
  with Dynavax in February 2026. Growth and the long-run fall are Dynavax management's and its bankers' (Schedule 14D-9).
  The line comes to more than the price paid, because the book discounts Sanofi at 7.0% and the bankers used 11.5% to 13.5%.
- AstraZeneca's six printed "other" groups, $1,650mm in 2025, are a line (`data/company_lines/azn.csv`).
- Sanofi's established medicines and Novo's insulins grow at the nine-month 2026 rates. Fiasp and NovoRapid take the
  fast-acting class rate, an estimate: Novo prints no rate for either.
- Milvexian is valued at Johnson & Johnson's half; Bristol Myers takes the other half.
- GSK's contingent consideration due within a year is nil in `data/other_claims.csv`: the payments run through the operating
  cash flow its other-costs charge is solved on. The long-term part was already left out for that reason.
- Savolitinib is filed (0.92) and sonesitatug starts in 2028, both with FDA decisions due in the second quarter of 2027.
  Each now pays its royalty, at the lowest tier as the book does: 9% to Hutchmed, 10% to KYM (an estimate, no tier stated).
- Ixo-vec is in Phase 3; both ABP 234 trials are met.
- 22 products gain a United States and international split (`data/region_revenue.csv`).

## What moves a value, judgement

- **Rese-cel after the FDA hold of 22 December**: 61.4% to 42.8%, launch 2029 to 2030. Of 33 cell and gene therapy holds from
  2020 to 2022, 26 were lifted and 23 programmes went on (Wills 2023, doi.org/10.1016/j.omtm.2023.101125). The book had no
  rule for a hold, and this is a rule for one company until the owner decides.
- **Vertex's type 1 diabetes**: zimislecel is held at nil and VX-017 is modelled in its place at 15.2%, launch 2032, on
  zimislecel's population and price. Vertex's 10-Q says it now puts VX-017 first. `stated_phase` on a seed gives a programme
  with no registry study of its own the phase its trial costs start from; the registry's phase always stands over it.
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

## Measured

All 76, on the book published on 29 December, main f54a9ae against this branch, from frozen worktrees. No market price was
used to choose an input. Fifty companies not in the table move on the shared research rate alone, each by under 1.1% or
by 11 cents a share or less; 14 do not move.

| Company | Before | Facts | Judgement | After | Why |
|---|---|---|---|---|---|
| REGN | 1133.78 | +17.43 | +0.00 | 1151.21 | the $1.0bn received; own product rows |
| AZN | 182.44 | +2.49 | +0.44 | 185.38 | other medicines +1.9; savolitinib, sonesitatug less royalties; oleclumab |
| SNY | 61.29 | +1.38 | +0.00 | 62.67 | Heplisav-B +1.1; older products; the $1.0bn paid |
| GSK | 58.22 | +1.01 | +0.00 | 59.23 | payments to Shionogi counted once |
| NVO | 56.52 | -1.85 | +0.00 | 54.67 | insulin growth |
| PFE | 18.92 | -0.04 | +0.00 | 18.88 | regional splits |
| AMGN | 419.24 | +2.22 | +0.00 | 421.46 | ABP 234 +1.3; shared research rate |
| LLY | 941.58 | +1.94 | +0.00 | 943.52 | ixo-vec +0.6; shared research rate |
| BMY | 87.92 | +0.56 | +0.00 | 88.48 | milvexian; shared research rate |
| JNJ | 173.52 | +0.03 | +0.00 | 173.56 | milvexian, less the shared research rate |
| VRTX | 496.99 | +1.49 | -5.63 | 492.85 | zimislecel to VX-017 |
| CABA | -0.82 | +0.00 | -0.19 | -1.00 | the hold |
