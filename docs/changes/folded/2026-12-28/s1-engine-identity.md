# One identity for a model version (branch `claude/s1-engine-identity`)

For `CLAUDE.md`, under "The call log follows the committed record", after the bullet on the
two fingerprints. Stream S1, accuracy plan task 6; swarm findings SC-1, SC-7 and SM-1 of
2026-12-26. Label: facts. No value moves. Stacked on `claude/s1-first-write-wins`.

- A third fingerprint says which model made a value: the engine fingerprint
  (`fingerprint.engine`, column `engine_fingerprint`, migration
  `202612271431_engine_fingerprint.sql`). `code_version` and `code_fingerprint` are the
  commit, and the commit moves every day, because the scheduled refresh and the news
  passes commit the day's `data/history` to `main`: 79 commits in 78 call days where 44
  engines had run, and 11 of the 26 pairs of days since 30 November differed in nothing
  but the history files. So a day on which only the market moved could not be told from a
  day the model changed.
- It is two hashes joined by a dot, `backend.data`: git's blob ids for every file the
  commit holds under `backend/` and under `data/`, less the tests, the history and the
  random audit register (the code fingerprint's own scope), then the same `+` and hash of
  uncommitted changes the code fingerprint carries. The same string is the same code on
  the same data files, whatever the commit. The side of the dot that moved says whether
  it was the program or a seed or register.
- It is written beside the other two on `model_calls`, `valuation_snapshots`,
  `valuation_snapshot_revisions` and `call_refusals`, NULL on every earlier row and never
  backfilled (for those, `code_version` names the commit and git can say what it held).
  The run's health carries it (`health.code.engine`, and in the job log's code line).
- The value a page shows says what made it: `/companies/{ticker}/fair-value` returns
  `made_by: {code, engine, inputs}` (`fingerprint.made_by`), the same three a recorded row
  carries, so the page and the record can be set side by side. `inputs` is `own.book` as
  the record makes it; the book's half is hashed once for each state of the book and the
  data files (about two seconds on the 2026-12-27 book) and kept.
- A reader that wants to know whether the published book was built by the code the
  terminal runs compares `health.code.engine` with `fingerprint.engine()` of the checkout:
  they differ only where `backend/` or `data/` differ.
