# claude/s4-tax-forward

Label: model. For the February model cut. Decision D3 of the accuracy plan, decided by the
owner on 2026-12-27 ("Guided, then floor").

For CLAUDE.md, under the cost architecture (after "its own plug and tax"):

- A company's own products and lines are taxed at the rate it guides, never below 15%
  (`cost_structure.tax_rate_for`). The guided rates are rows in `data/tax_forward.csv`, one a
  company, each the midpoint of the guided range with the filing and the sentence it is read
  from; the adjusted (core, non-GAAP) rate where both are guided. A company with no row keeps
  its seeded rate, an aggregate of four to six past years, raised to the floor (`tax_floor` in
  `data/cost_structure.csv`) where it is lower. A guide that carries a one-off the company names
  has no row (Merck's 2026 rate holds the Cidara and Terns charges). A comparator stack keeps
  its domicile's statutory rate. Renew a row when the company guides again. Until 2026-12-27
  the seeds stood for the life of every product: Alnylam at 2.9%, Pfizer at 5.0%, GSK at 10.4%.

Measured on all 76 (main 07d48916 against the branch, clones of one book copy with the company
facts re-read; main $4,351.6bn): 23 move, book -$151.2bn (-3.5%). AZN -$25.3bn (-8.3%), LLY
-$22.9bn (-2.8%), ABBV -$15.4bn (-5.5%), NVS -$11.6bn (-4.5%), GSK -$10.9bn (-8.9%), PFE -$9.6bn
(-20.2%), SNY -$9.2bn (-9.0%), AMGN -$9.1bn (-4.1%), VRTX -$8.3bn (-6.0%), MRK -$6.8bn, REGN
-$6.4bn, BMY -$5.3bn, JNJ -$4.8bn, NVO -$4.8bn, ALNY -$3.1bn (-12.5%), ARGX -$2.4bn, BIIB, LEGN,
SRPT, CRSP; GILD +$5.3bn (+4.5%), EXEL +$0.3bn, BMRN. No seed file changes.

Against the first measurement shown to the owner (-$149.6bn): Amgen takes its non-GAAP range
(15.0% to 16.5%) by the register's rule, not the GAAP one; a line or shared asset that carried
another rate now takes the company's (GSK's Seretide line, Vertex's Casgevy and so CRISPR).

Re-measured after the evening train of 2026-12-27 (main 51eaf589, the branch rebased on it, company
facts re-read by that main; main $4,325.0bn): 23 move, book -$151.7bn (-3.5%). AZN -$25.6bn (-8.2%),
LLY -$22.9bn, ABBV -$15.4bn (-5.7%), NVS -$11.6bn (-4.7%), GSK -$10.9bn (-9.5%), PFE -$9.6bn (-18.6%),
SNY -$9.2bn (-9.4%), AMGN -$9.2bn, VRTX -$8.3bn, MRK -$6.9bn, REGN -$6.4bn, BMY -$5.4bn, ALNY -12.5%;
GILD +$5.3bn (+4.5%).
