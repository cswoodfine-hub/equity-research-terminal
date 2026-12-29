# Stakes, outside owners and Bayer after tax (stream S2, task 5, the owner's decisions of 2026-12-27)

For CLAUDE.md, under "The balance sheet registers are renewed each quarter".

- **Equity stakes a filer holds outside its cash and securities lines are added at the carrying
  amount it reports** (`data/other_claims.csv`): Amgen (BeOne about 17% at fair value, $6.9bn,
  and $1.0bn of other stakes), Gilead ($1.8bn: Arcus, Lakefront and others, not the deferred
  compensation plan's assets, which a liability matches) and Bristol Myers ($1.9bn). Each row is
  named `equity_method_investments`, so it replaces the tagged equity-method line a filing gives,
  which it includes. Lilly's $4.0bn noncurrent investments line, which the decision covers too, went
  live on 2026-12-28 as its `long_term_investments` row, so it has no second one here. Regeneron's
  equity securities are inside its marketable securities and have no row.
- **A curated claim may carry a `tax_shield`**: the value stays as filed and the claim is taken
  at value x (1 - tax_shield), the filed figure kept in the note. Bayer's litigation provisions
  and settlements carry 25%, which is Bayer's own figure: on its investor update of 17 February
  2026 its chief financial officer said the settlements "are tax deductible in the United States"
  and the benefit comes "eventually for the full rate in the U.S., approximately 25%", as losses
  carry forward. In June 2020 he had expected about 15%, which would be worth $0.32 a share less.
  Johnson & Johnson's talc and opioid claims ($4.5bn) are still taken before tax.
- **Bayer's net defined benefit asset** (EUR 1,139mm, note 20) is credited beside its pension
  provision, so its pension claim is the EUR 951mm net liability of note 22.
- **A minority named in `data/minorities_at_value.csv` is valued at its share of the group's
  earnings applied to the group's equity** (`other_claims.minority_at_value`, called in `_sotp`
  after the equity is struck), in place of its carrying amount: Roche's Chugai (919 of 13,799 in
  2025, 6.66%). The group's equity is the parent's with the carrying amount put back. Renew a row
  when the year's results are filed. The rule values the subsidiary's profit at the group's own
  multiple, so a row goes in only after its figure is set against a price from outside. For Chugai
  it gives $25.2bn, against $28.0bn for the same 38.9% at Chugai's market value.
- **ViiV's outside owner is taken at the price paid for the stake** (the owner's choice of 29
  December 2026, in place of the earnings share he chose on the 27th): a curated
  `noncontrolling_interests` row for GSK, which stands in place of the filed minus GBP 421mm.
  Shionogi paid $2.125bn for 11.7% of ViiV on 31 March 2026, so its 21.7% is $3.9bn. The earnings
  share gave $11.3bn, because it values ViiV's profit like the rest of GSK's although ViiV's main
  medicines lose their patents from 2028. The book's own forecast of ViiV gives $4.4bn to $4.8bn
  after ViiV's overheads and what it owes Shionogi on HIV sales.
