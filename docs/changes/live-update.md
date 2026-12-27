# The live update is one job with one log line

Branch `claude/live-update`, stacked on `claude/suite-slot`. Label: facts (tooling; no value
moves). For `CLAUDE.md`: the "Running" section and "Rules for you, Claude Code".

## What to fold in

- **Only the integrator takes main live, and with `tools/live_update.py`.**
  - `tools/live_update.py check <sha>` is read-only. It says whether the update can run and
    what it would change, and where the update changes `data/assumptions/**` it loads the
    seeds onto a copy of the live book and writes the rows for review.
  - `tools/live_update.py run <sha> --prs "..." --go "<the owner's words>" [--seeds <file>]`
    does the update. Run it with the venv's Python from a clean worktree at `<sha>` (or name
    one with `--tree`), never from the live checkout.
- **What `run` does, in order.**
  1. Stops unless: `<sha>` is in the remote's main; the live checkout is on main at an
     ancestor of it; no file the update changes is edited or untracked there; no book download
     is under way; the API answers; the tree is clean at `<sha>`.
  2. Takes the suite slot and the watch's lock (`~/Library/Logs/NovatalisLens/watch.lock`), so
     no suite, watch pass or book swap runs in the gap. Inside the slot, a suite or push that
     is running anyway stops it.
  3. Reads the 76 live values as they stand.
  4. `git merge --ff-only <sha>` in the live checkout: by commit, never `origin/main`. Files
     edited there are fingerprinted before and after.
  5. Seeds, where the update changes them: on a copy of the live book first, stopping unless
     the rows written are exactly the reviewed ones; then on the live book, checking the same
     rows went in. The commit's migrations are applied first, as the app's own start does.
  6. Waits ten seconds, restarts the app job, and checks port 8000 is held by that start's own
     processes.
  7. Recomputes the 76 values on the running API (`x-cache-bypass: 1`).
  8. Values the 76 from the clean tree on a copy of the live book and compares to the cent.
  9. Appends one line to `AUDIT-2026-12-18/LIVE_UPDATES.md`: when, the commits, the pull
     requests, what moved, live against the clean tree, the seeds, the book, and the owner's
     words.
- Nothing is rolled back automatically. A step that fails says where things stand.
- A push that is waiting for the slot is not a push that is running: only git pushing, make
  running verify, and Python running the whole suite count.

## Why

On 2026-12-26 eight live updates were done by hand by several sessions. Three fast-forwarded
to `origin/main` and so took whatever had merged since the owner's word. One kickstart a second
after a fast-forward left an API worker holding the port with no parent. Twice a push started
in the gap between a suite ending and the restart. #72's seed rows were loaded by hand 48
seconds after its code went live.

## Choices to check

- Holding the watch's lock makes the watch skip its passes for the length of the update (ten
  to fifteen minutes with the rewarm and the clean-tree run). A book swap waits ten minutes for
  that lock and then goes ahead without it; the job says so in its log line if the book
  changed under it.
- The research jobs (10:40, 11:15, and 11:45 on the 2nd) append to files in the live checkout.
  An append between the two fingerprints reads as a file the fast-forward changed and stops
  the job before the restart. Keep updates clear of those times.
- A register row a merged PR added (`announced_readouts.csv`, `curated_catalysts.csv`) reaches
  the live book at the next refresh and swap, not at the live update. Only
  `data/assumptions/**` is loaded here.
