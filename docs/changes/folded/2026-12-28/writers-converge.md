# claude/writers-converge

For `CLAUDE.md`, with the notes on the carry and the one writer. Label: facts. No value moves.

- **The two writers stop undoing each other on readouts** (`local_edits.apply_resolutions`,
  `AUTOMATIC_UNKNOWN`).
  - An "unknown" that a rule made from dates alone is not carried onto a readout the target book holds
    pending. Those rules are the calendar's (no announced result and no registry move inside the window)
    and the Phase 1 backfill's hold of 10 Dec.
  - The rules read the same dates on both writers, so where a book holds the readout open, its dates have
    moved since, and they stand.
  - Until 27 Dec the run reopened 12 readouts whose dates had moved, the Mac's carry closed them again at
    every swap, and the Mac's travel closed them again on the runner (accuracy swarm SM-7).
  - Measured on the Mac's book and the 27 Dec published book: main's carry closes those 12, this branch's
    closes none.
  - A result read, a stopped study and a person's ruling are still carried.
  - Both directions go through this one function: the swap's carry, and the runner's `local_edits.apply`
    of the Mac's travelled decisions.
- **The runner deciding the Mac's news itself** (SM-5) raises the freshness check `travel`
  (`freshness.py`): the Mac's decisions more than 12 hours old at the run's start, from
  `claude/freshness`.
