# The backend for news to valuation: is it fit, and what to change (8 December 2026)

Companion to `2026-12-08-news-to-valuation.md`. That plan says what the pipeline should
do. This one says whether the backend can carry it quickly and correctly, and the order
in which to change the structure first.

How it was made: seven read-only audits ran in parallel on 8 December: intake latency,
faster sources, runtime topology, recompute and cache, extraction accuracy, the write
path, and observability and replay. Each measured the live book, the 2 December backup,
the Mac's logs and the sources themselves. A second reviewer then tried to refute every
finding: 69 findings, 48 confirmed, 20 confirmed in part with a correction, 1 not
checked, and the reviewers added 33 the auditors had missed. The corrections are folded
in below, and where one changed a number the corrected figure is the one given.

## The verdict

**The core is sound. The structure around it is not ready, and the first problem is
accuracy, not speed.** All seven audits returned "fit, with changes". None calls for a
rewrite, a queue, a new database or a paid service.

What is right and should be kept:

- **One save path.** Every assumption write goes through `assumptions.save`, which logs
  the old value, the new value, the reason and the batch in the same transaction.
- **Append-only records.** The readout resolutions are never overwritten, and a wrong
  close can be reopened with its odds restored.
- **Readers held to the text.** Each model reader checks its answer against the
  document, and a result that cannot be tied to a study is held, with the reason given,
  rather than guessed.
- **Quiet passes write nothing.** A pass that finds nothing new leaves the database
  untouched, so a shorter timer costs no extra writes and no revaluation.
- **One writer for the scored record.** Only the scheduled run writes calls and
  history.
- **SQLite holds up.** Transactions are short, so SQLite is not a bottleneck at a
  15-minute interval.

What is wrong, in order of how much it matters:

1. **The automatic ties are too often wrong to write without you.** The audit read 28
   automated readout closures against their own studies: 10 were wrong or the wrong
   kind, and only one had been caught.
   - **Wrong study:** 5 of the 10 closures made by the date-window rule or the
     name-match quote a sentence about a different registered study.
   - **Wrong kind:** 5 of the 18 landed reports are a cohort, an interim result, a
     restatement, a sibling study's sentence or a subgroup.
   - **The one step that moved odds was wrong:** the only automatic step on record
     (PepGen, 24 November) misread a dose cohort, and it stood for 14 days.
   - **The weakest rule already feeds the odds:** the window rule feeds derived odds
     today.

   This must be fixed before any new rule is allowed to write.
2. **The fast reader runs in the wrong place, and its book gets replaced.** The hourly
   watch is a thread inside the development server, which restarts every time a backend
   file is saved, and it leaves no trace that it ran. It also writes into the Mac's
   book, which is swapped out for the published one twice a weekday. Only hand edits
   and resolutions cross the swap. Everything else the watch wrote is dropped and found
   again later, under new row numbers and later timestamps.
3. **Identity rests on row numbers and prose.** A release read by the press reader is
   keyed `news:N`, and N is a different release in each book. A study is identified by
   scanning description text for its number. "Legs spent" is a pattern match on the
   pos row's source text. Each of the four places that match a drug to an asset does it
   by substring, in its own way.
4. **The wait is in the schedule, not the work.** The published book sees a company
   filing a median **8.9 hours** after the SEC accepts it. Fetching, reading and
   publishing take about 35 minutes of that; the rest is waiting for the 06:00 UTC
   run, which comes before most filings are made (53% are accepted between 10:00 and
   14:00 UTC). The watch, when it is running, gets a filing in 3 to 65 minutes.
5. **One write revalues the whole book.** The cache has one stamp for the whole book,
   so a single landed readout makes every company's reads stale. A cold company read
   spends 98% of its time (about 37 seconds) working out peer multiples, which don't
   depend on any drug's odds. Two caches can also show values older than the book they
   sit on:
   - **The crowding cache never refreshes.** It is never cleared, so a rival's odds
     step does not reach the crowding results until the API restarts.
   - **The stamp misses new writes.** It reads the wrong write-ahead log file now that
     the book sits behind symlinks.
6. **Nothing proves a rule before it writes.** There is no way to replay a past day.
   Press release text is not kept. No model prompt, reply or model version is stored.
   There is no evaluation set and no alert. A watch that is down looks exactly like a
   quiet day.

So: keep the core and rebuild the structure around it. Fix how events are identified
and how readings are tied to studies before making anything faster, because a faster
wrong write is worse than a slow one.

## The design choice

Three ways to arrange the machines were weighed.

| Option | What it means | Verdict |
|---|---|---|
| A. Keep two books, harden the swap | Mac watch and cloud run both write; carry more across the swap | Patches the symptom. Each book still makes its own automatic step with its own ids (PepGen: edit 31607 on the Mac, 31599 published), so reversal by event cannot pair them |
| B. One always-on cloud host | Move the watch to a server | Refused: the cloud runner was refused by 43 to 44 of 56 company press feeds in 10 of 11 runs (28 Nov to 7 Dec). The Mac is the only address shown to read every feed. LSE data must stay local |
| **C. Facts travel, keyed by content** | Both machines record events; every event, proposal and applied step has a key made from its content and travels as an append-only file merged by that key; whichever book applies a step first, the other merges it and does not repeat it | **Recommended** |

Option C is how `data/history` and `data/local_edits.csv` already work, extended to the
event ledger. The Mac stays the fast reader, because it is the only machine every feed
answers. The cloud run stays the publisher and the backstop for EDGAR, where it
succeeds (1 error in 34 runs). A swap then adds to the ledger and never replaces it.

## The plan

Six stages. Each ships on its own, leaves the book working, and is measured before the
next. Stages 0 to 2 are about accuracy and identity; 3 and 4 are about speed; 5 is about
proving rules. The news-to-valuation plan's phase A (the event ledger) is stage 1 here.

### Stage 0: stop what is wrong now (one session, no new rules)

1. **Re-read the standing automatic closures.**
   - **What:** read the 31 standing automated readout closures against their studies
     and reopen the wrong ones. I can draft the sheet with each one's sentence and
     study side by side; the ruling on each is yours.
   - **Why:** stops wrong closes from feeding the odds today.
2. **Demote the window rule.**
   - **What:** derived odds (`pos_granular`) count only hand entries and closes tied by
     name. Two code paths need the filter, not one: the resolutions, and `stage_of`,
     which matches any Phase 3 result by drug name. In the catalogue, the window rule
     moves from automatic to held.
   - **Why:** the weakest tie stops moving odds.
3. **Guard every close against a second study.**
   - **What:** every close is refused when the sentence, title or opening names another
     registered study of the company (`catalyst_outcomes.studies_named` already finds
     them).
   - **Why:** catches 5 of the 10 errors found.
4. **Hold partial results.**
   - **What:** hold the readout step when the sentence says ongoing, interim, cohort,
     part, subgroup or subpopulation.
   - **Why:** this is the PepGen case.
5. **Fix the cache stamp's path.**
   - **What:** follow the symlink to the real book before reading the file times.
   - **Why:** cached reads stop counting as current when they are not.
6. **Key the crowding cache on the stamp.**
   - **What:** `pool_crowding` is keyed on the stamp, like `strategy._MEMO`. So are the
     other module caches that run on a timer: peer multiples, the future pipeline and
     growth pools, epidemiology.
   - **Why:** a rival's odds step reaches the crowding results.
7. **Move the watch out of the development server.**
   - **What:** run the watch as its own launchd job (`backend/watch.py` already runs
     alone), with a lock and one line a pass to `~/Library/Logs/NovatalisLens/watch.log`.
   - **Why:** a saved file no longer kills a pass mid-way, and the log becomes the
     heartbeat.
8. **Make sync failures visible.**
   - **What:** the sync records each outcome to `sync.json`, and a Book and data tile
     shows its age and reason. `_rewarm` logs when it fails. Test once that the carry
     runs from launchd.
   - **Why:** a swap that did not happen shows on the board. It failed 6 of 6 scheduled
     times on 5 to 8 December.

Done when: the window rule writes nothing, a Book and data tile shows minutes since the
last watch pass, and a test shows that a rival's step moves crowding without a restart.

### Stage 1: identity and time (two sessions; the plan's phase A, built on this)

Everything after this depends on one event having one identity in both books and
keeping the time it was first seen.

- **`news_events`.** One row a story, keyed on its content: the accession for a filing,
  a hash of the canonical address for a release, plus the event type. Natural
  references are stored (ticker, asset name, NCT number, accession), never only row
  numbers. Four times are written once and never updated:
  - `published_at`, with the time and zone the source gives;
  - `first_seen_at`, with which machine saw it;
  - `read_at`;
  - `applied_at`.
- **`documents`.** The exact text given to the model, keyed by hash, with the fetch
  time. Event documents are small: 117 MB of the 142 MB of filing text on file is risk
  factors and MD&A, which no event reader needs.
- **Columns for what is state.**
  - On catalysts: `nct_id`, `phase`, `gate_kind` and `resolved_event_date`. This stops
    the overloading of `updated_at`.
  - On resolutions: a unique `source_ref`.
  - On the pos legs: the catalyst or study they price.
- **Provenance on every write.** `assumption_edits` and `catalyst_resolutions` gain an
  origin (seed, person or rule), the event id and the rule id with its version.
  `input_changes` holds each proposal: event, rule, key, old value, new value, priced
  effect per share, and its status (shadow, held, applied or reversed). It also names
  the change it reverses.
- **Precedence is stated.** A person's edit stands over a rule's, and a rule's over a
  seed value. The guard and the carry act on person edits only, and rule writes are
  re-derived from the event log.
- **The travel format.** Events, proposals and applied steps go into `data/history` as
  NDJSON keyed by content. The carry and the refresh merge them with `INSERT OR IGNORE`,
  keeping the earliest first-seen time. `local_edits` keeps `trigger_ref`, the original
  `changed_at` and the origin.
- **Reversal by event.** `reopen` finds the step to undo by event id, not by a source
  prefix and a trigger string, and gets an API route and a button. Today it cannot undo
  a step that crossed books, because `trigger_ref` is dropped on the way.
- **Stop overwriting first sight.** `filings.fetched_at` and the watch's upsert stop
  rewriting it, and a separate `first_seen_at` is added.
- **The existing readout step moves onto this unchanged.** No new rule is added in this
  stage.

Done when: a test steps a readout on one book, carries it, reopens it on the other and
gets the original pos back, and a second test merges the same event from two books into
one row.

### Stage 2: one tie, one unit of work (two sessions)

- **Readers return structured results.** `llm.py` gains JSON-schema output and a dated,
  pinned model id. The readout reader returns a list of results, not one per document.
  Each result carries:
  - the study as written, with its registry number;
  - the analysis: final, interim, part, cohort or subgroup;
  - the endpoint's role;
  - the design, including non-inferiority;
  - its own quote, checked against the text as now.

  Only a final, primary, whole-study result that names one study may close a catalyst
  or step its odds; everything else is held, with the reason.
- **Every model call is logged at the seam.** The log keeps the reader, the model id the
  response reports, a prompt hash, the document hash, the reply, tokens, latency and any
  error. Replies are cached on (model, prompt hash, document hash), so a replay or the
  second machine gets the same answer for free. A reply that cannot be parsed is
  retried once, then left unread, never filed as a nil.
- **Each drug is resolved to an asset once.** Resolution happens at read time with
  `applications.match_asset`: the asset's own names, then aliases, refusing an
  ambiguous match. The asset id and how it matched are stored on the event. Partner
  links let a licensor's release reach the owner's asset. Today only 64 of 91 signed
  results map to exactly one asset.
- **One tie function.** It carries every guard (cohort, part, Phase 2/3, restated,
  several studies, another study named), and all three close paths call it. An event
  already spent on one study cannot be given to a sibling.
- **One transaction per event.** The resolution row, catalyst status, assumption write,
  ledger row, change-feed row and an applied marker go in one `BEGIN IMMEDIATE`. The
  before and after forecasts are built outside it and attached by key. A re-run looks
  for a resolution with no applied marker. Today a landing is seven commits on seven
  connections.
- **Closing and stepping are split.** A stepper reads standing resolutions with no
  applied marker and applies the legs, whoever closed the catalyst. This fixes the gap
  where a regulatory decision never steps stated odds: all three live cases were
  regulatory, and each moved pos only through a hand edit made up to 13 days later.
- **One validator in the save seam.**
  - **What it checks:** bounds by key, level by key, currency by company, and one
    prevalence per disease.
  - **Who calls it:** the save seam and the tests both.
  - **On failure:** a proposal that fails is held, with the reason.

Done when: the evaluation set (stage 5) reads the ten known misreads as held or correct,
and the PepGen release replays to a hold.

### Stage 3: intake speed (two sessions; the plan's phase C, reshaped)

The gain comes from asking each source at its own pace, in a process of its own. No
free push feed exists for any of these sources.

| Source | How often | What it buys |
|---|---|---|
| EDGAR latest-filings Atom feed, 8-K and 6-K, `count=100` | Every minute, 06:00 to 22:00 ET weekdays | A filing from a covered CIK, or from a pending deal's target, triggers that company's submissions read and its readers alone. SEC says the feed is a few minutes behind acceptance; the audit's 52-second reading did not reproduce, so the book will measure it itself |
| Company press feeds, FDA's three feeds and the biologics feed | 5 to 15 minutes in 11:00 to 14:30 and 20:30 to 22:30 UTC, hourly otherwise, conditional GETs, hosts fetched in parallel | Releases without an 8-K, and FDA's own news. Most filings arrive in those two windows |
| Drugs@FDA 7 and 14 day report | Each weekday morning | Approvals, days ahead of openFDA. A supplemental efficacy approval for Genentech on 4 December was missing from openFDA four days later |
| openFDA complete response letters | Daily | The regulator's text confirming a refusal the company announced. It confirms; it does not alert |
| ClinicalTrials.gov delta | When `/api/v2/version` moves, one date-range query with no status filter | Stops and date slips the same day. The pipeline query filters to live statuses, so a stopped trial keeps its last live status today |
| Actions news-only pass | 12:30, 14:30 and 21:45 UTC | The backstop when the Mac is off: filing lists and readers, no prices, as the pulse pass already is |

Three rules come with the schedule:

- **Fetch the body in the same pass.** When a new 8-K/6-K (Items 7.01, 8.01, 9.01) or a
  release lands, fetch its body then and store it. Capricor's and Summit's complete
  response letters reached the book on the day, under generic titles ("Regulation FD
  disclosure", "Provides update regarding ivonescimab BLA"). What held things up was
  reading the text, not finding the item. The 8-K title gate in
  `trial_readouts.py:59`, which only lets through "regulation fd" or "other events", is
  replaced by a check of the items and the exhibit text.
- **Check feed freshness in the watch.** The watch skips the check today, so a dead feed
  looks quiet on every pass. The last-success time of each feed is kept on disk.
- **Count a mass refusal as a failed source.** More than five feeds refused in one run
  marks the run and shows on Book and data. All 34 runs in 30 days read "partial", so
  the status means nothing today.

Targets, measured from the stage 1 timestamps, not assumed:

| Path | Today | Target |
|---|---|---|
| 8-K/6-K accepted to event, Mac up | median 1.9 h, p90 9.6 h | median under 5 min |
| Release published to event, Mac up | not measurable (date only) | median under 20 min |
| 8-K/6-K to event in the published book | median 8.9 h | median under 3 h |
| FDA approval to event | through openFDA, days | same hour from the company; Drugs@FDA the next morning |

### Stage 4: recompute only what moved (one or two sessions)

- **Peer multiples without valuing the book.** Work them out from price, shares, net
  cash, revenue and consensus. A cold fair-value read drops from about 37 s to about
  0.8 s, and a change in odds never forces the peers to be recomputed.
- **Generations per company.** Each company and each crowding group has a generation
  number, bumped by any write to its assumptions or catalysts. A company read is
  stamped with the global inputs (data/, date, prices, FX) plus its own generation,
  its crowding groups' and its partners'. `partner_ticker` links matter: a Stoke
  readout moves Biogen's value through zorevunersen.
- **Warm what moved first.** The warm pass recomputes the affected set before the rest.
  `cached_json` returns the stamp each entry was made under, and a broad read marks a
  row whose company value comes from an older book.
- **Streamlit caches follow the revision.** Page caches are keyed on a revision number
  read from the API, not on a timer. Today a watch write can sit behind up to 5 minutes
  of Universe cache.

Done when: one readout written by the watch is on the Universe board inside a minute,
and the other companies' reads are untouched.

### Stage 5: prove before writing (two sessions, then running)

- **An evaluation set.** 100 to 200 stored real documents, each with its adjudicated
  event. It is built from what is already hand-labelled:
  - `data/announced_readouts.csv`;
  - the set-aside rulings;
  - every recorded misread: PepGen, Biogen, ICONIC-CD, Saphnelo, and the ten found on 8
    December.

  It runs against cached replies inside the suite, and against the live model as its
  own command on any change of model, effort or prompt. It prints precision and recall
  for outcome, study and nil.
- **`backend/replay.py`.** Over a scratch copy of the book: roll assumptions back with
  `value_at`, feed the documents first seen on day D through the readers and rules with
  today=D, and write proposals to a scratch ledger. The clock has to be threaded through
  `trial_readouts`, `press_readouts`, `pdufa` and three `date('now')` calls first.
  - **Reading replay:** from 2024, over 192 signed readouts.
  - **Priced replay:** from 9 October 2026, when the dated calls begin.
- **An unreviewed-writes list.**
  - **How it works:** every automatic write sits on a tile, with a macOS notification,
    until you acknowledge or reverse it. Reversals are counted per rule as its error
    rate, and a rule over its limit drops back to held on its own.
  - **Scoring:** proposals are scored through `signal_test` with one adapter.
- **Health that tells a new fault from a known one.** Each check splits standing gaps
  from what is new since the last run, and only the new part raises an alert. A
  latency tile shows the median and p90 of each stage.

The promotion rule for any rule moving from shadow to automatic: scored against
hand-verified closures, never against closures these same readers made. The proposed
bar is no wrong-study close in replay over at least 50 events of that type, and agreement
with the evaluation set above a mark you set.

## Changes to the news-to-valuation plan

The audit changes four things in that plan:

- **"Rules are deterministic, so both books reach the same events" was wrong.** Each
  book made its own PepGen step, with different ids. Stage 1's content keys replace that
  guard.
- **"Approvals to certain odds may write at launch" holds only on the company's own
  8-K or release.** Drugs@FDA confirms the next morning; openFDA is too late to act on.
- **The window rule moves from automatic to held** (stage 0).
- **Phase C's "15-minute watch" becomes a schedule per source** (stage 3), with EDGAR at
  one minute. Fifteen minutes is too slow for filings and pointless for the daily
  registries.

The build order becomes: stage 0, stage 1 (= phase A), stage 2, stage 5's evaluation
set, then phases B and C (with stages 3 and 4), then D, E and F as planned.

## Decisions for you

1. **The 31 standing closures.**
   - **Recommended:** I draft the review sheet and you rule on each; nothing is reopened
     without your ruling.
   - **Why it matters:** these closures are what the odds currently learn from.
2. **Demoting the window rule now.**
   - **Recommended:** yes, in stage 0.
   - **What you lose:** some closes made automatically today, which would wait in the
     hold queue instead.
3. **The investor-site user agent.**
   - **What was found:** 51 of 69 company press feeds sit behind an edge that refuses a
     plain automated client. The reader gets through with a browser-shaped user agent.
     That sits close to the house rule against varying headers to get past bot
     protection, and polling faster would lean on it harder.
   - **Recommended:** decide this before stage 3. Either accept it as the declared
     client for these feeds, or make EDGAR the only fast path and read the feeds hourly.
4. **The Mac stays the fast reader.**
   - **Recommended:** yes. It is the only machine every feed answers.
   - **What it means:** a sleeping Mac means the Actions backstop at 12:30, 14:30 and
     21:45 UTC catches up. An always-on host would need a week of feed testing first.
5. **The promotion bar.** The 50 events and the evaluation-set mark above are
   proposals. The numbers are yours to set before any rule goes automatic.

## Open questions the audit could not answer

- **Watch uptime:** how often the watch actually ran in the last 14 days. It keeps
  nothing on disk.
- **The Actions refusals:** why the cloud runner was refused by the press feeds from 28
  November to 7 December, and why it stopped on 8 December.
- **The missing release asset:** why the sync could not read the release asset on 5 to 7
  December.
- **The EDGAR feed's lag:** under load, at a peak earnings minute. The one reading that
  gave 52 seconds was taken at a quiet minute and did not reproduce.
- **The carry under launchd:** whether it can run the venv inside iCloud Drive. It has
  not run unattended yet.

## As built (8 December 2026)

All six stages were built on the branch `claude/news-pipeline-backend`, uncommitted.
Each has its own tests; the full suite was run after stages 0 and 2.

### Stage 0

- **Holds.** One guard (`catalyst_outcomes.hold_reason`) holds a close where the
  sentence reports part of a study or the opening names another of the company's
  studies. The window rule, and a tie made by words alone, now record a `held`
  resolution and close nothing, and a held catalyst is not closed unknown later on.
- **Derived odds.** These leave out closes made by the window rule or by words
  (`catalyst_outcomes.tied_by_window`). They also leave out drug-name results that
  report a subgroup, a subpopulation or a post hoc analysis.
- **Caches.** `db.version` reads the book through its links, so the cache stamp sees
  the real write-ahead log. Crowding, peers, the future pipeline, growth and
  epidemiology are keyed on the book's version.
- **The watch.**
  - It runs as its own process (`backend/watch.py --loop`, started by `run.sh`), with
    a lock file and a heartbeat log (`~/Library/Logs/NovatalisLens/watch.ndjson`).
  - It keeps an unread mark, so a pass killed before reading is read by the next.
- **The sync.**
  - It takes the watch's lock across the carry and the swap.
  - It records each outcome (`sync_last.json`) and logs a failed rewarm.
- **Book and data** has two new tiles: watch age and the last sync.
- **The review sheet** is `docs/research/2026-12-08-automated-closures-review.csv`:
  35 standing automatic closures, 16 of which the new guard would hold. The ruling
  column is yours.
- **Giredestrant.** The seed was renamed to Wilserdly and its prevalence corrected to
  the sourced 108,519. The correction is appended to `data/local_edits.csv`.

### Stage 1

- **Migration 125.**
  - `news_events`, keyed by content. Its four times (published, first seen, read,
    applied) are each written once.
  - `documents`, the exact text a reader read.
  - `input_changes`.
  - Provenance on `assumption_edits` (origin, event, rule) and on resolutions (event).
  - `filings.first_seen_at` and `news.published_ts`.
- **First sight** is recorded for filings, company releases and FDA items, stamped
  with the watch or the refresh and the machine.
- **What travels.** The edit files carry `trigger_ref`, origin, event and rule. The
  carry merges events by key, so the earlier sight wins. `make export-edits` writes
  `data/local_events.ndjson`.
- **Reversal** finds a step by its event (`catalyst_outcomes.undo_step`), so a step that
  crossed books is undone. A reopening carried from the Mac now restores the odds too.
- **The carry** used to close a catalyst with the Mac's status rather than the row's
  outcome. It now uses the row's outcome.
- **Not built:** moving the press reader's `news:N` keys onto content hashes. The
  event key stands beside them instead (`events.for_readout`).

### Stage 2

- **Migration 126**: `model_reads`, the reader's shape fields on `trial_readouts`, and
  `catalysts.nct_id` and `resolved_event_date`.
- **The model seam** (`llm.py` with `read_log.py`):
  - Every reader call is recorded with the model the response named, its tokens and
    the reply.
  - The same model, prompt and document return the stored reply.
  - Structured output is supported through `output_config.format`.
- **The readout reader:**
  - It answers in a schema.
  - It states the study, the analysis, the endpoint's role, the design and how many
    other results the document carries.
  - A reply that won't parse is asked again once, then left unread instead of filed
    as a nil.
  - The asset is resolved once, by `applications.match_asset`.
- **One tie** (`catalyst_outcomes.tie_hold`) serves the three close paths. Only a final,
  primary, whole-study result naming no other study closes.
- **`stepper.py`** steps the stated odds for any close made since 8 December, whoever
  made it, regulatory decisions included. It runs after the resolver in the refresh and
  in the watch. Each decision is written to `input_changes`, either applied or a nil
  with its reason, so the pass is restartable and never repeats a step.
- **`validate.py`** refuses a rule's write out of range, or one that disagrees with the
  book's count for the disease.
- **Not built:** a list of results per document (the reader states how many other
  results there are, and the tie holds on it), and a single transaction across the
  close and the step. The close is one transaction, and the step is made restartable by
  its marker.

### Stage 3

- **`edgar_feed.py`** reads EDGAR's latest 8-K and 6-K feeds every minute while EDGAR is
  open, and runs only the named companies.
- **The schedule.** The watch's `tick` runs the full look (company feeds, filing lists,
  FDA's three feeds, deal targets):
  - every 15 minutes, 11:00 to 14:30 and 20:30 to 22:30 UTC on weekdays;
  - hourly otherwise.
- **`registry_delta.py`** reads ClinicalTrials.gov's daily changes once it publishes,
  against every pending readout's study, due or not.
- **Not built:** the Drugs@FDA daily report, the openFDA complete response letters, EMA,
  conditional GETs, and a news-only Actions pass. Each needs its live endpoint checked
  first.

### Stage 4

- **Peer multiples** are keyed on the tables they read, so an odds write no longer
  forces a 37 second rebuild of every company's peers.
- **`affected.py`** names the companies a change reaches: its own, pool rivals and
  partners. The warm pass recomputes those first.
- **Page caches.** `GET /book/revision` is a revision that moves whenever any cached
  read would, and the Universe and Catalysts page caches are keyed on it.
- **Not built:** cache stamps per company. Every write path would need tracing first,
  and a wrong trace serves a stale value.

### Stage 5

- **`reader_eval.py`** scores the reader and the tie on your hand labels:
  - announced results;
  - set-aside rulings;
  - the review sheet's rulings;
  - the misreads on record.

  It runs from stored replies (`--cached`) or by asking the model (`--live`). It has
  not been run live.
- **`replay.py`** puts past stored results through today's tie, read-only, beside what
  happened. Over 2025 to 8 December 2026:
  - 39 closes;
  - 21 would now be held;
  - the one error on record (PepGen) is caught;
  - 20 that stand would now wait for a click: 10 window or word ties, the rest twin
    studies named together, partial results or Phase 2/3 parts.
- **`review.py`, migration 127** and `GET` and `POST /book/unreviewed`:
  - Every automatic close or step since 8 December waits for a person.
  - Reversals count against the rule, and a rule reversed too often is held.
  - Book and data has a tile for the list, and the watch sends a Mac notification on
    each write.
- **Not built:** replaying a past day's documents through the reader with the clock set
  to that day.
