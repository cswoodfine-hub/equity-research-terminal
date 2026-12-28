# claude/s4c-after-close

Label: model. Part 6 of 7 of the cost fix (accuracy plan D2 to D5), to land as one change. Sits on claude/s4c-pending-at-price.

The owner's answer of 2026-12-28 to the first open question: a company just bought keeps the price
paid until the first real evidence after closing. No value moves today (no registered deal has closed).

For CLAUDE.md, beside the pending deals:

- From the day a deal in `data/pending_acquisitions.csv` closes, its assets stand at the upfront paid
  (`bought_at_price`), which the balance sheet has lost, so nothing moves that day
  (`backend/deal_carry.py`). The hold ends at the first catalyst of its drugs resolved after the
  closing, or a year after it where one of them is on sale. The assets then count at the book's value.
- Keep the row in the register after the Item 2.01. It comes out once the evidence is in.
- Deals that closed before this rule are valued as they were.
