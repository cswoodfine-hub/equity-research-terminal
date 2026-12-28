# The calibration report says what it rests on and what it leaves out (audit OG-5)

For `CLAUDE.md`, in the paragraph on the calibration report (`odds_calibration.py`, R7c),
add:

- `by_basis` splits the score by what each gate's odds rested on: a regulator's `decision`,
  the analyst's `stated` legs, an indication `layer`, or a `derived` placement. The product
  is read through the gate's catalyst as the book holds it today, since an old call's asset
  id can name another asset now. `table_equal` marks the rows whose odds are the table's
  own rate, where the book against the table is the table against itself.
- A decision is set against the table's first-cycle odds (the NDA/BLA rate times CDER's
  share, `approval_tree.first_cycle`): a met or missed PDUFA is approval or a letter at
  that decision.
- `silent` counts the gates the book called whose window then closed with nothing seen
  (`silent_gates`), on the last call before the day it closed, and gives the Brier and pass
  rate if every one had failed and if every one had passed. A window on a study that is not
  registrational is counted and left out of both. The line every page carries says how many
  are not in the score.
- `edge_shown` now also needs the book to beat the constant under both of those bounds.
- `interval_basis` says the interval printed beside published odds is the sampling error of
  the published counts alone.
- On the 27 Dec book: 13 scored gates (4 decision, 1 stated, 4 layer, 4 derived), Brier 0.203
  against 0.178 for a constant and 0.245 for the table (0.279 before decisions were set
  against the first cycle); 5 of the 13 at the table's own rate; 8 called gates closed
  silent, 7 of them registrational: Brier 0.277 against 0.250 if all failed, 0.200 against
  0.128 if all passed. No edge is shown either way.
- The event-day cut in `research/edge/` is S1's and is not touched here.
