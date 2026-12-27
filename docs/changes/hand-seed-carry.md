# claude/hand-seed-carry

For `CLAUDE.md`, with the notes on the sync and the carry. Label: facts. No value moves.

- **A seed load made on this Mac survives the swap** (`local_edits.seed_loads`, called by
  `local_edits.carry`).
  - A pull request's seeds reach the published book only at the next refresh, so a live update loads
    them onto the Mac's book by hand.
  - The carry used to keep hand edits and leave seed loads out. A book the run published from a checkout
    taken before the merge, or a pulse pass (which reseeds nothing), then put the new code on the old seeds
    until the next morning.
  - A row now comes across when three things hold: its latest write on this Mac is a seed load, the new
    book reads it differently, and the new book last wrote it before this Mac did. A row the new book
    wrote later is the new book's, so an older seed never undoes a newer one.
  - It is written back as a `seed_correction`, so the seed reconcile still owns the row and a later change
    to the file reaches it. It is not exported to `data/local_edits.csv`, since the seed files carry it.
  - The sync's carry line adds "N seed load(s) made here kept" when there were any.
