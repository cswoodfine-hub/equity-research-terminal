# claude/freshness

For `CLAUDE.md`, with the notes on the refresh, run health and the watch. Label: facts. No value moves.

- **`backend/freshness.py`: each value input against its limit.** One document of checks, built from what a
  run and the book already hold. It never fetches a source. `python backend/freshness.py check [DB]` prints
  it; `--strict` exits 1 on any breach, `--json` prints the document.
  - **Tiers** (`data/source_tiers.csv`). Tier A is a source a value reads, from its own table or through a
    reader. Tier B is display only. The list was traced on 2026-12-27: the 42 tables `company_verdict`
    names for all 76 companies, against the tables each fetcher writes. A source in no row counts as Tier
    A, so a new source cannot fail unseen. `tests/test_freshness.py` fails if a fetcher's source has no row.
  - **Spells.** A source is past its limit after two asked runs in a row that erred and fetched nothing, or
    after the empty runs its row allows (`quiet_runs`; blank where an empty run is ordinary). A run that did
    not ask (a TTL skip) neither extends a spell nor ends one. `after_business_day` counts an empty run only
    where the day before was a weekday, since FDA's and EMA's feeds are empty every Sunday and Monday
    morning.
  - **Mutes** (`data/muted_sources.csv`): a dead display source, with why and until when. A muted source
    stops counting through its until day and counts again, as a fault of its own (`mute:<source>`), the
    day after. A value input is never muted; the test refuses it.
  - **Ages.** The newest close for every company (3 business days), exchange rates (5), the daily rate
    series (5), the monthly IRLTLT01 series (100 days), the last read of the Paragraph IV list (14 days)
    and the Orange Book (8), and the Mac's travelled decisions at the run's start (12 hours,
    `one_writer.BACKSTOP_HOURS`).
  - **Alerts are switched on one by one, per channel**, in `data/freshness_alerts.csv`, by the owner:
    `mac` (a notification from the watch) and `github` (a red "Check freshness" step). A check that is not
    switched on is still worked out, printed and shown.
- **A run is abnormal only on a value input.** `run_health.summarise` takes `counted`, which the refresh
  fills from `freshness.counts`: Tier A, or a mute that has lapsed. A display or muted source that fails
  stays in the line after "not counted (display only or muted)".
- **Where it shows.**
  - A whole-universe run carries the document in `detail.health.freshness`. The scheduled job prints its
    line and each breach under the health line.
  - `refresh.yml` ends with a "Check freshness" step. It fails only for a check whose `github` alert is
    on, so GitHub emails the owner on a day the Mac is off.
  - The watch works the document out once an hour, starting an hour after it starts. It adds a check of
    its own: the travel push failing for two hours with no push in between (`travel_push`). An alert whose
    `mac` channel is on is sent through `notify.send` once, then once a day while it lasts, and at once again
    if it clears and comes back (`freshness_told.json` in the logs folder).
  - The watch's log lines, the travel lines among them, now carry a UTC time.
- **A muted source is asked for three companies a run** (`refresh.MUTED_PROBES`). If none answers, the rest
  are recorded as not asked, with a continuity snapshot and a note. If one does, every company is asked.
  From 2026-12-18 the two Nasdaq pages timed out for all 76 companies on every run, about 59 minutes of
  each run's wall time.
- **Before an alert on the GitHub step is switched on:** the Mac's sync waits for the whole workflow to
  succeed (`deploy/sync_book._wait_for_run`), so a red "Check freshness" step would stop the day's swap.
  The sync must first take a published book whatever the last steps did (S6, task 6).
- **Still to add:** the balance-sheet age (FR-2) and the product-quarter coverage (FR-1) checks, from S2
  and S3, through `document(extra=...)`.
