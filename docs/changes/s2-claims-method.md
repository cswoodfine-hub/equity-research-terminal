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
