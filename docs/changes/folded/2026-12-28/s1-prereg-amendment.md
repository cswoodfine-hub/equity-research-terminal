# The value call's amendment (branch `claude/s1-prereg-amendment`)

For `CLAUDE.md`, beside the research plan's notes. Stream S1, accuracy plan task 4; scorecard
finding SC-2. Label: facts. No code changes and no value moves.

- `research/edge/PREREGISTRATION.md` gains the amendment of 28 December 2026 to the value call
  (B3, step 7), written before any month was logged: the primary series is P, each month end
  scored on the frozen "scored" version in force (`scored-YYYY-MM`, recorded into its own
  ledger by the audit's recorder with a seed freeze and a leakage count); the registered live
  series L is kept and reported beside it and never adopted from; every scorer of the value
  gap cuts at the month end; indicative reads (two standard errors, "not a test") at 12 and
  20 months; a stop rule at 20 months (mean at or below nought and t below −1: the gap is not
  presented as a signal anywhere); further reads at 36 and 44 months at the registered bar; a
  blinded read of the month-to-month spread from month 6; a pooled panel regression reported
  beside and never decisive; what the 22-month read can and cannot see.
- It also gains the correction of 28 December 2026 to steps 5 and 10b: the cut is the day of
  the event (the code merged as #98).
- `research/edge/value_call.py` logs series P from the first month that needs it: the 31
  December 2026 month end is written once the 31 January 2027 closes are in, so the code that
  reads the scored ledger comes in January.
