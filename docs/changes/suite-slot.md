# One suite at a time, a log for each worktree, and no suite in the app's checkout

Branch `claude/suite-slot`, stacked on `claude/travel-race`. Label: facts (tooling; no value
moves). For `CLAUDE.md`: the repo map (a new `tools/` folder at the root), the "Running"
section (`make verify`, `make slot`), and "Rules for you, Claude Code".

## What to fold in

- **The suite slot (`tools/slot`).** One full suite runs at a time on this Mac. The slot is a
  lock on `~/Library/Application Support/NovatalisLens/locks/suite.lock` (lockf(1)). It belongs
  to the process that took it and goes when that process ends, so there is no stale lock to
  clear. `make verify` and the pre-push hook take it themselves; a live update takes the same
  one.
  - `tools/slot <command>` waits for the slot, runs the command and gives the slot back.
  - `tools/slot git push origin claude/<branch>` queues before git connects, so the
    connection idles only for your own suite.
  - `tools/slot --status` (or `make slot`) says who holds it and since when.
  - To stop a suite, stop pytest, not lockf.
- **`make verify` runs `tools/verify`.**
  - It refuses to run in the checkout the app runs from (the one named in
    `~/Library/Application Support/NovatalisLens/repo_path`), and in any worktree whose
    `backend/er_tool.db` is a link to the live book.
  - Its log is `<the worktree's git folder>/er_verify.log`, one for each worktree. Nothing
    writes `/tmp/er_verify.log` any more.
  - After the summary it prints the worktree, the commit, the exit code, the book the suite read
    and the log's path.
- **The hook takes the slot** with the `tools/slot` beside it. Every worktree runs the hook of
  the checkout `core.hooksPath` names (the app's), so a branch cut before the slot existed
  queues with the rest once the app's checkout holds this change.
- **`tools/wt new <stream> <task> [<base>]`** makes a worktree in
  `~/Library/Application Support/NovatalisLens/streams/<stream>/wt-<task>` on a new branch
  `claude/<task>`: never under iCloud Drive, fetched inside itself and never in the app's
  checkout, tracking nothing, with `backend/.venv` linked to the app's venv and
  `backend/er_tool.db` a clone (`cp -c`) of the day's shared book copy.
- **`tools/wt book [--fresh]`** gives the day's read-only copy of the live book
  (`.../streams/books/book_raw_<UTC time>.db`, made with sqlite's backup), shared by every
  session. Clone it for each run.
- **`tools/wt list [--dirty]`** lists every worktree: the app's, merged (its commit is already in
  `origin/main`), open or gone; in iCloud or not; the size of its book file; its uncommitted
  files.
- The suite never touches the machine's slot: `conftest.py` gives it a lock folder of its own.

## Why

On 2026-12-26 this Mac ran 21 pre-push suites. Two at once took 21 to 27 minutes each against
13 to 16 alone. Every one wrote `/tmp/er_verify.log`, and #76's saved log ended with the tail
of another run. Sessions held each other off by message, and the messages arrived late: twice
in a minute a push started inside an announced hold.

## Choices to check

- A push from the app's own checkout is now refused unless it is the watch's `data/mac` push:
  the hook reaches `make verify`, which refuses there. Anything else that goes up from that
  checkout (`make export-edits`, then commit and push) needs a worktree, or the hourly travel
  push, which already carries the Mac's edits.
- A push that waits in the hook for the slot keeps its connection to GitHub open and idle for
  the whole wait. The keepalive in `.git/config` has held for 27 minutes; a longer queue is not
  proven. `tools/slot git push ...` waits before git connects.
- If lockf itself is killed, the slot is free while the suite it started runs on. A live update
  therefore still checks for a running suite as well as taking the slot.
