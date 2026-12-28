# claude/sync-on-state

For `CLAUDE.md`, with the notes on the sync (`deploy/sync_book.py`). Label: facts. No value moves.

- **The swap waits for the book, not the workflow.** `--wait` returns once the release holds a book
  published since today's run began.
  - It used to wait for the whole run to succeed, and so for the steps after the publish (the deployed
    app's saved reads, the history commit, the freshness check).
  - On 27 Dec run #280 published at 11:40:15Z and was killed 20 minutes later, and the Mac kept the 26 Dec
    book. On an ordinary morning the swap waited 43 minutes after the publish.
- **A book whose run's code the live checkout lacks is held** (`_held_for_code`).
  - The newest whole-universe run's code stamp (`health.code.fingerprint`) is compared with the live
    HEAD through GitHub's comparison. Where the run changed files in `backend/` or `data/` (not
    `data/history/`) that the checkout lacks, the old book stays.
  - The line says "held on the book published ...: ... Fast-forward the live checkout first", and the
    sync exits 8. `--any-code` takes the book as it is.
  - Where the checkout is ahead of the run (after a live update), the swap goes ahead: the code reads its
    own files, and the carry keeps the hand-loaded seeds (`local_edits.seed_loads`).
  - Proof on the 27 Dec book: it would have been held, because main `0f26cd1a` changed 21 files that the
    live checkout `796fb7a0` lacks.
  - **For S0:** while main is ahead of the live checkout, the Mac keeps its book until the live update.
    The watch's next look after the fast-forward takes the book.
- **The sync follows state, not a timetable.**
  - The watch writes the live HEAD to `live_head.json` in the app folder. The launchd jobs may not read
    inside iCloud Drive, so they cannot ask git themselves.
  - Every 30 minutes the watch starts `sync_book.py --kind refresh --if-newer` in the background
    (`backend/sync_watch.py`; `ER_TOOL_SYNC_LOOK=0` turns it off). It says nothing and records nothing
    where no newer book is published.
  - It takes one sync at a time (`book/sync.lock`) and waits for a suite or a live update that holds the
    suite slot.
  - A held book is fetched again only once the release or the live HEAD has moved (`book/sync_held.json`).
  - From 10 to 26 Dec the Mac served a book behind the newest refresh for 18% of its awake hours (FR-4).
- **Freshness `sync` check:** a held book, or a book on this Mac published over 26 hours ago, is a breach.
  It is in `data/freshness_alerts.csv`, off like the rest.
- **Going live** needs S0's live update (the watch and the API) and `deploy/install_trigger.sh`, so the
  06:00 and 10:00 jobs run the new `sync_book.py`.
