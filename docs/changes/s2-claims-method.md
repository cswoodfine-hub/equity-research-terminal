# Stakes, minorities at value, Bayer after tax (stream S2, task 5, the owner's decisions of 2026-12-27)

For CLAUDE.md, under "The balance sheet registers are renewed each quarter".

- **Equity stakes a filer holds outside its cash and securities lines are added at the carrying
  amount it reports** (`data/other_claims.csv`): Amgen (BeOne about 17% at fair value, $6.9bn,
  and $1.0bn of other stakes), Gilead ($1.8bn: Arcus, Lakefront and others, not the deferred
  compensation plan's assets, which a liability matches), Bristol Myers ($1.9bn) and Lilly
  (its $4.0bn noncurrent investments line). Each row is named `equity_method_investments`, so it
  replaces the tagged equity-method line a filing gives, which it includes. Regeneron's equity
  securities are inside its marketable securities and have no row.
- **A minority named in `data/minorities_at_value.csv` is valued at its share of the group's
  earnings applied to the group's equity** (`other_claims.minority_at_value`, called in `_sotp`
  after the equity is struck), in place of its carrying amount: Roche's Chugai (919 of 13,799 in
  2025, 6.66%) and GSK's ViiV (573 of 6,289, 9.11%). The group's equity is the parent's with the
  carrying amount put back. Renew a row when the year's results are filed.
- **A curated claim may carry a `tax_shield`**: the value stays as filed and the claim is taken
  at value x (1 - tax_shield), the filed figure kept in the note. Bayer's litigation provisions
  and settlements carry 25%, an assumption the owner accepted. Bayer's net defined benefit asset
  (EUR 1,139mm, note 20) is credited beside its pension provision, so its pension claim is the
  EUR 951mm net liability of note 22.
