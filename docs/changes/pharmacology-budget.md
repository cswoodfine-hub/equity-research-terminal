# claude/pharmacology-budget

For `CLAUDE.md`, with the notes on the refresh and its sources. Label: facts. No value moves.

- **The pharmacology fetch has a time budget** (`backend/fetchers/pharmacology.py`,
  `SLOW_CALL_S` 10 s, `SLOW_BUDGET_S` 300 s).
  - Three rules, each on what one run has spent asking the source, summed over its companies:
    300 seconds in lookups of 10 seconds or more (`SLOW_BUDGET_S`); a mean of 3 seconds or
    more once 40 lookups are in (`SLOW_MEAN_S`, `MEAN_AFTER`); 9,000 seconds in all
    (`RUN_BUDGET_S`, about 37 minutes on four workers against 26 on an ordinary Sunday).
  - Once any rule is met the source is not asked again on that run. Each later company's fetch is recorded as a failed fetch
    (`SourceTooSlow`), with the reason in the run's source errors and on the company's snapshot
    (`fetch_kind: error`).
  - Nothing of a company cut short is replaced, so its drugs keep the rows of their last fetch.
    A failed fetch is not a live one, so the 7-day TTL has still lapsed and the next run asks
    again.
  - Why: on Sunday 2026-12-27 ChEMBL took 18 to 48 seconds a request and answered 504 to
    others. The fetch carries on drug by drug, and the weekly every-source run (#280) was still
    in its fetch stage three and a half hours in, heading for GitHub's six-hour kill with
    nothing published. Sunday is the only day this source runs
    (`scheduled_refresh.force_mode`), so a weekday never shows it.
  - Measured that day against the real ChEMBL, on a clone: Regeneron's fetch (28 drugs) stopped
    after 5 lookups and 312 seconds, its 85 rows untouched. On a run's four workers that is
    about three minutes of wall time.
  - Not covered: the two Nasdaq sources still time out for all 76 companies on every run (about
    59 minutes). They fail fast enough per call to need a different rule, which is S6's next
    piece.
- **A universe refresh says where it is every five minutes** (`refresh._Progress`,
  `HEARTBEAT_S`, env `ER_TOOL_REFRESH_HEARTBEAT_S`, 0 turns it off).
  - While fetching: how many companies are done, and what each worker is on and for how long,
    longest first. Example: `refresh: 62 min in; 41 of 76 companies fetched; in flight: AZN
    pharmacology 512 s, BMY consensus_nasdaq 88 s`.
  - After the fetch: which reader is running and for how long, or "between readers".
  - Each line carries a UTC time in the shape `scheduled_refresh._log` uses, so the job's page
    reads as one log. A run under five minutes prints nothing new.
  - Why: the scheduled run printed "fetch mode" when it began and nothing more until it ended,
    so a stuck source had to be found from outside.
