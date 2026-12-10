# News to valuation: the plan (8 December 2026, revised the same evening)

The aim: a piece of news arrives, the terminal reads it, works out which inputs of
which forecasts it bears on, and either moves them or records why it moves nothing.
The company's own valuation changes, its rivals' change where they share patients or a
mechanism, and the comps follow. Every step is sourced, logged, priced and reversible.

Research, not advice.

## Your two decisions (8 December, evening)

1. **The model sets the size of a move.** Not a table of written rules. The model reads
   the news, reads the drug's current inputs and the book's own evidence, and proposes
   the new value with its reasoning.
2. **Anything that would change an asset's value writes without you at launch.** The
   odds, peak share, launch year, price, base revenue and loss of exclusivity. Nothing
   waits in shadow first.

What follows is the plan rebuilt on those two, and the guards that take the place of
your review.

### What they change

- **The house rule in CLAUDE.md changes.** It says the model is "never a value, a
  forecast or a rule". From phase A it is: the model reads and sizes; the code checks
  and writes; a person reviews after. CLAUDE.md is amended in the same change that ships
  the sizer, with today's date and your words, so the rule and the code never disagree.
- **Null over estimate still holds.** Where the document and the book give the model no
  basis for a size, it returns a nil with the reason. It never fills a gap with a figure
  of its own. Every number it cites must be found in the source or in the book's own
  inputs, or the proposal is refused.
- **Your review moves from before the write to after it.** Every automatic write goes to
  the review list built today (`/book/unreviewed`, a Book and data tile and a Mac
  notification), with the event, the quote, the old and new values, and the effect a
  share. One action reverses it. Reversals count against the kind of event, and a kind
  you reverse too often goes back to waiting for you on its own (`review.py`).
- **Your own numbers come first.** Where you wrote the drug's legs before the event (75
  seed files), the legs are the answer: they are your sizing, set in advance. Where you
  edited a value by hand after the model's last write, your edit stands and the model's
  proposal is held. The model sizes everything else.
- **The stage 0 holds split in two.** A hold about *which study* a result belongs to
  stays a hold: these are the window rule, a tie by words, another study named, and
  several studies in one document. A wrong study moves the wrong asset, and no size
  fixes that. A hold about *what kind of result* it is now goes to the model to size:
  an interim, a cohort, a subgroup, a secondary endpoint or a non-inferiority miss. An
  interim win that ends a trial (SERENA-6, met at a planned interim) is the largest
  move of all, and a cohort result may be a small one. The model judges which.

## Where the book stands tonight

Built today on `claude/news-pipeline-backend`. The detail is in
`2026-12-08-backend-for-news-pipeline.md`, "As built".

- **The ledger and the identity are built.**
  - One event a story, keyed by its content, with the times it was published, first
    seen, read and applied (`news_events`).
  - The text each reader read (`documents`).
  - Every proposed change and what became of it (`input_changes`).
  - Provenance on every write.
  - Reversal by event.
- **Speed.**
  - The SEC feed is checked every minute.
  - The full look runs every 15 minutes in the busy windows, with FDA's feeds in it.
  - The registry's daily changes are read the day they publish.
  - The watch runs as its own process with a heartbeat.
- **One tie decides whether a result is a study's, and a stepper steps any closed
  catalyst whoever closed it.** For now it steps the stated legs only.
- **The proof machinery.**
  - Every model call is on record and replayable.
  - An evaluation on your hand labels.
  - A replay of past results through today's rules.
  - The review list, with automatic demotion.
- **What does not exist yet** is the sizer itself: the step from "this happened" to
  "this input moves to this value" for any event without your stated legs.

## The design

### 1. The sizer

A new module, `sizer.py`. For each event that bears on a modelled asset:

1. **Gather what the model needs:**
   - the event's typed facts and its quoted sentence;
   - the document it came from;
   - the drug's current inputs (odds, peak share, launch year, price, base revenue,
     loss of exclusivity), each with its source;
   - the book's evidence for this kind of event: the phase transition rates, comparable
     readouts (`lens_comparable_readouts`), the base rates, the options market's priced
     move where one is recorded.
2. **Ask the model for proposals**, in a fixed schema. Each proposal names:
   - the input;
   - the new value;
   - the direction;
   - which figure in the context or the document it rests on;
   - its reasoning in two or three sentences.

   Or it returns a nil with one of a fixed list of reasons. The model is Claude Opus 5.5
   at high effort: these are judgements about value, a few a day, and worth the larger
   model. The readers stay on Haiku.
3. **Check it in code (`validate.py`, extended):**
   - each value within its bounds;
   - one prevalence for each disease;
   - the direction agrees with the event (a missed endpoint never raises odds);
   - every number cited is in the source or in the book;
   - the step is within the largest step allowed for that kind of event (below).

   A proposal that fails is held, with the failure as its reason.
4. **Have a second, independent model call check the proposal against the evidence.**
   This is the pattern `grade_review.py` already uses for evidence grades. It writes only
   where the second read agrees. Disagreement holds.
5. **Write it** through `assumptions.save`:
   - with `rule_id` `sizer:<event kind>`, the event and the reasoning;
   - recorded in `input_changes` with its effect a share, priced before and after by the
     what-if machinery;
   - placed on the review list, with a notification.

Each reply is stored (`model_reads`), so the same event on the same inputs gives the
same answer on a re-run, and the replay re-reads it for nothing.

### 2. The largest step a kind of event may take

These guard against a misread or a confident wrong answer at launch. Each is a starting
bound you can change, not a size: the model sizes within it.

| Event | Inputs | Largest automatic step |
|---|---|---|
| Phase 3 met or missed, final | Odds; peak share on effect | Odds to any value from 0 to 1; peak share by at most half its value |
| Interim, cohort, subgroup, secondary | Odds | At most 15 points either way |
| Phase 2 result | Phase 3 odds | At most 15 points |
| Approval | Odds, launch year, label population | Odds to 1 for that indication; launch year to the approval year; population by at most half |
| Complete response letter | Odds, launch year | Odds down by at most 40 points; launch later by at most 3 years |
| Filing accepted | Odds, launch year | Odds up by at most 10 points; launch year to the decision date's year |
| Trial delay | Launch year | Later by at most 3 years |
| Clinical hold, new boxed warning | Odds, peak share | At most 20 points; peak share by at most a third |
| New quarter of revenue | Base revenue | To the trailing four quarters as filed |
| Generic entry, patent settlement | Loss of exclusivity year | To the stated date |
| A rival's result in the same pool | Peak share | Re-solved by the pool crowding arithmetic, not by the model |
| A result for the same mechanism (class read-through) | Odds | At most 5 points |

A step beyond its bound is not refused: it is held for you with the model's reasoning.
That is how a genuinely large move still reaches the book.

### 3. Company events write too (decided 8 December, evening)

Offerings, acquisitions agreed and licences change the company rather than an asset, and
they are automatic as well. The model reads the filing, the code checks the figures and
the row is written to the register the book already reads:

- **A share or debt offering:** cash and the share count, in
  `issued_after_balance_sheet.csv`.
- **An acquisition agreed:** the pending deal registers.
- **A licence:** economics shares and deal payments.

Each row quotes its filing and carries `automatic` in its basis. Each goes on the review
list like any other write, and one action takes it out. The same rules apply: every
figure must be in the filing, the second read must agree, and a row the code cannot
check waits for you.

What still waits for you is identity. That means a result that cannot be tied to one
study, and anything read only from the pulse or another lead with no primary source.

### 4. One writer, so the two books agree

The model need not give the same answer twice, so two books sizing the same event could
disagree. The sizer therefore runs on this Mac, where the watch reads first. Its changes
travel up keyed by content (event, rule, asset, input), and the published book applies
them rather than sizing again. The scheduled run sizes an event only when it is more
than 12 hours old and the Mac has not sized it, the backstop for a day the Mac is off.
The content key means the first answer wins and the second is never made.

## The event catalogue

Every kind writes at launch except where marked. "Sized by" says who decides the number.

| Event | Inputs | Sized by | Writes |
|---|---|---|---|
| Readout, study named, your legs on file | Odds | Your legs | Yes (built) |
| Readout, study named, no legs | Odds; peak share on effect | The model | Yes |
| Interim, cohort, subgroup, secondary endpoint, non-inferiority miss | Odds | The model, smaller bound | Yes |
| Readout tied by window or words, or naming several studies | n/a | n/a | Held: identity |
| Phase 2 result | Phase 3 odds | The model | Yes |
| Phase 3 met | The next gate is created | The model, from the approval-stage rate | Yes |
| Filing accepted | Odds, launch year | The model | Yes |
| Approval | Odds to certain, launch year, label population | Rule for odds and launch; the model for the population | Yes |
| Complete response letter | Odds, launch year | The model, from the letter's stated deficiencies | Yes |
| Trial delay | Launch year | The model, where the study gates the launch | Yes |
| Trial stopped, not for futility | Odds | The model | Yes |
| Clinical hold, boxed warning | Odds, peak share | The model | Yes |
| New quarter of product revenue | Base revenue | Rule: the trailing four quarters | Yes |
| Generic entry, patent settlement | Loss of exclusivity year | Rule: the stated date | Yes |
| Rival's result in the same pool | Peak share | Pool crowding, re-solved | Yes (built) |
| Same mechanism (class read-through) | Odds | The model, smallest bound | Yes |
| Offering, acquisition agreed, licence | Company registers | The model, figures from the filing | Yes |
| Guidance, IRA, leadership, conferences | None | n/a | Nil, recorded |

## How the model earns its keep

There is no shadow period now, so the record is kept from the first write.

- **Your reversals.** Every reversal is a mark against the kind of event, and the review
  list shows each kind's record. Two reversals that are more than a fifth of what you
  have read send that kind back to waiting for you.
- **The market.** Every write is set beside the share's move against XBI on the day and
  over the week, and beside the options market's priced move where it is recorded. A
  sizer that moves the book the wrong way more often than chance is visible within
  weeks.
- **Your legs as a benchmark.** For the 75 drugs with legs, the model also sizes in
  shadow, so its answer can be scored against yours on the same events.
- **The evaluation and the replay.** `reader_eval.py` and `replay.py` are extended to the
  sizer. The evaluation scores sizes on your hand-entered results. The replay runs past
  events through the sizer from their stored replies, so a prompt or model change is
  measured before it ships.

## What's next, in order

| # | What | Size |
|---|---|---|
| 1 | Commit today's backend work and open its pull request; merge PR #18 first, since this branch sits on it | Your go-ahead |
| 2 | The sizer: context assembly, the schema, the code checks, the second read, the step bounds, the write, the review list. CLAUDE.md amended. Your legs keep precedence | Two sessions |
| 3 | The stage 0 holds split: kinds of result go to the sizer, identity holds stay | Part of 2 |
| 4 | Regulatory readers: approvals from the company's own release or 8-K the same hour, confirmed by FDA's Drugs@FDA report the next morning; complete response letters from the company and from openFDA's published letters; filing acceptance into odds and launch year | Two sessions |
| 5 | Asset events by rule: revenue re-based to the trailing four quarters, launch year from delays, loss of exclusivity from generic entry | One session |
| 6 | The news to value view: each event, what it moved and by how much a share, or why nothing; the review list with reverse and stands buttons | One or two sessions |
| 7 | One writer: the sizer's changes travel up keyed by content; the scheduled run's 12 hour backstop | One session |
| 8 | Across drugs: disease groups beyond obesity, order of entry, mechanism coverage, class read-through at the smallest bound, effect fields into the clinical scorecard | Three sessions |
| 9 | The rest of intake: EMA, conditional requests to company feeds, a news-only scheduled pass at 12:30, 14:30 and 21:45 UTC, the pulse as a tripwire | One session |

After 2 and 4, the example you described works end to end. A company discloses a
readout; within minutes of the filing the terminal reads it, the model sizes the drug's
odds and peak share within the bounds, a second read agrees, the value moves, rivals in
the same pool re-solve, the comps follow, and you get a notification with a reverse
button.

## What could go wrong, and the guard

| Risk | Guard |
|---|---|
| The model sizes a move from nothing | Every cited number must be in the source or the book; no basis returns a nil |
| A confident wrong size | Bounds by event; a second independent read must agree; a step past its bound waits for you |
| A misread release moves the wrong drug | Identity holds stay with you: one study named, one result a document |
| A run of bad writes before anyone looks | A notification on every write; automatic demotion of a kind of event on your reversals |
| The two books size the same event differently | One writer (this Mac), content keys, a 12 hour backstop |
| A size cannot be reproduced | Every reply stored and replayed from the record |
| The model overrides your judgement | Your legs and your later edits take precedence over the model |
| Cost | Opus for sizing, a few events a day; Haiku for reading |

## Decisions still open

1. **The step bounds** in section 2 are starting values. Change any you disagree with.
2. **Class read-through** now writes, at most 5 points. It is the least proven idea
   here, and the genetics study is the warning. Say if you would rather it start held.
3. **The pulse** stays once a weekday and a lead only; a second pass at the US close is
   cheap if you want it.

## As built (8 December, night)

Steps 2, 3 and the company events are on `claude/news-pipeline-backend`, uncommitted.

- **`sizer.py`.** It sizes each event no stated legs priced, through these steps:
  - context from the book;
  - Opus 5.5 at high effort, in a schema (`llm.judge`);
  - code checks: allowed input, bounds, direction, every cited phrase found in the
    document or the book, step bounds;
  - a second read by Sonnet 5.5;
  - the write through `save_assumptions` with the rule and the event;
  - `input_changes` and the review list.

  A step past its bound, or a second read that disagrees, waits on the review list. No
  basis is a recorded nil.
- **`sizer_events.py`** finds the work:
  - closed catalysts the stepper had no legs for;
  - results held for their kind (interim, cohort, subgroup, secondary, non-inferiority,
    a Phase 2 part), which now reach the model while identity holds stay with you;
  - regulatory decisions that closed no gate.
- **`regulatory_events.py`** (migration 128):
  - It reads each new release or 8-K that could carry a decision, for its kind (approval,
    complete response letter, acceptance, refusal to file, clinical hold, boxed warning,
    label expansion), with the drug and the quote checked against the document.
  - It closes the one pending gate in the window the same hour, and the stepper or the
    sizer then moves the odds and the launch.
  - FDA's own published complete response letters (openFDA `/transparency/crl.json`,
    checked live) are read once a day by the refresh as confirmation.
- **`company_events.py`** (migration 129) writes four kinds of event to the registers:
  - offerings to `issued_after_balance_sheet.csv`;
  - agreed acquisitions to `pending_acquisitions.csv`;
  - agreed takeovers to `pending_takeovers.csv`;
  - in-licences to `deal_payments.csv`.

  Every figure must appear in the filing word for word and a second read must agree,
  else the row waits. Out-licensing writes nothing.
- **One writer.** The sizer and the company writes stand aside on the GitHub runner
  (`ER_TOOL_SIZE_ON_RUNNER=1` overrides). The 12-hour backstop on the runner is not
  built.
- **CLAUDE.md** is amended with the exception, in your words, and the guards.
- **Not built:**
  - reversing a written register row from the review list (for now, delete the row in
    the CSV);
  - the target's CIK on an automatic acquisition row, so the closing watcher cannot
    follow it until the CIK is added;
  - Drugs@FDA's daily report.
- **Not run against the live model:** the sizer, the regulatory reader and the company
  reader have run only against stand-in models in tests. Their first live calls happen
  on the watch's next pass that finds such an event.

## As built (8 December, late): the app headless, and the news to value view

- **Headless.** `deploy/install_app.sh` installs the login job `com.novatalis.lens.app`,
  which starts `Novatalis Lens.app` in Application Support, which runs `run.sh`. A plain
  launchd shell is refused the iCloud checkout; a small app is let in. `run.sh` now
  supervises: the watch restarts at the end of a pass when backend code changes
  (`watch.CODE_CHANGED`), and if the API or the UI stops everything stops and the job
  starts it again (tested: back in about 30 seconds). `install_app.sh status|restart|remove`.
- **News to value** (item 6): Universe, News to value. Each event the watch read, what it
  moved a share (the ledger's rNPV on either side of the write over the company's divisor)
  or each reader's reason for nothing; Stands and Reverse on every unread automatic write,
  Leave as is on a held proposal; each rule's record. `backend/news_value.py`,
  `frontend/news_value_view.py`, `GET`/`POST /news/value`. Reverse restores the input from
  the ledger (refused where a later hand edit stands), takes a register row out, or reopens
  a gate, and counts against the rule.
- **Found on the first live night and fixed.** The sizer recorded one proposal a key, so a
  held proposal hid the write beside it (Wilserdly's odds were written with no record; the
  record was restored from the ledger). The company reader wrote Sanofi-Insmed a second time
  beside the analyst's row; it now skips what the register holds (`company_events.already`),
  and the duplicate was reversed from the new view.
- **Found and not fixed.** Automatic acquisition rows name no asset and no target CIK, so
  `pending_acquisitions.rows` skips them: they change no value and the closing watcher
  cannot follow them. The sizer can move an indication's odds the valuation does not read
  (Wilserdly is valued on the drug-level 0.92; Cosentyx is valued as marketed); the view
  says so ("the valuation does not read this input"), but the sizer should be told which
  rows enter the value.

## Audit of the first live fortnight (8 December, late) and what it changed

47 events read, 17 November to 8 December. Most "nothing" verdicts were right; the misses
were on the news that mattered. Each miss and the change that stops it recurring:

| Miss | Why it missed | Fix |
|---|---|---|
| Summit HARMONi-3 squamous cohort met (30 Nov, shares +92%); gate stayed pending | The study index held only registry-derived gates; HARMONi-3's three gates were written by hand with NCT05899608 in the description, so the release tied to "no study the book holds". A cohort result was also held as "part of a study", and a tie closed every gate a study has | `landed_readouts._hand_gates` joins a hand gate citing one registry number to its study and learns the name it gives ("HARMONi-3 (NCT…)"); `pick_gate` closes only the gate whose own words the result carries; `catalyst_outcomes.gate_names_part` lets a cohort or interim result close a gate that is that cohort's analysis. Gate 1592 closed met; ivonescimab odds stepped 0.44 to 0.72 on the stated legs (rNPV 2,526m to 4,140m) |
| Litfulo vitiligo filing accepted; odds stayed at the Phase 3 rate | The sizer's prompt did not carry the book's own stage rates, so it saw no basis | `sizer.stage_rates` puts the area's published rates in the prompt; rule 9; a filing may move odds to exactly the Filed rate past the 0.10 step. Re-sized: the vitiligo odds are not read by the valuation, see below |
| Vertex povetacicept PDUFA extended to 28 Feb 2027 | No kind for an extended review | `review_extended` kind; `move_gate` moves the one pending decision gate; the sizer reads it as a delay (nil: launch stays 2027). The book has no decision gate for povetacicept |
| Wilserdly approval moved nothing | The sizer wrote the indication row; the launch build reads the drug-level row | `sizer.reads` keeps only rows a trial build moves; prompt marks unread rows. Drug-level pos set to 1.0 (7,472m to 8,122m) |
| Cosentyx PMR approval cut its value | An indication covered by the label dropped its layer though none of its sales are in the base | `approved_indications.approved_since`: approved after the base year stays a layer (12,659m to 12,914m) |
| Sanofi-Insmed written twice | The company reader never looked at the register | `company_events.already`; the duplicate reversed |
| GSK Hibsago 6-K read as no decision | The 6-K's text kept its HTML codes, so the correct quote failed the word-for-word check | `regulatory_events._text` decodes them; a decision headline read as none gets a second read by the stronger model; a decision read twice is kept as a duplicate and sized once |
| Ionis Tryngolza EU approval matched no asset | Brackets and salt words in the book's names | `applications._core`; a release naming one asset by brand picks it over a shared generic |
| FDA pages credited to the wrong company (25 of 94 in a month) | The trade's own words ("Rare", "Gene", "Solid", "Pharmaceutical") and word-like tickers (RARE, NAMS) were company tokens; first match won | `rssfeed`: those words are stop words, ticker tokens match in capitals only, two companies matched is none. On the live feed, 8 items change, all from wrong to none |

**Left for the analyst.** Litfulo's approved alopecia business is modelled as "Alopecia
universalis" with no peak share, so it is not built at all, and its three unapproved
indications (vitiligo, chronic urticaria, paediatric alopecia) are valued at certainty
because every built row is a layer and the risking rule stands aside. Four other marketed
products stand aside the same way, correctly: one approved indication the label test
misses (Lipfendra, Fluzone, Fayuvi, Balversa). Povetacicept has no PDUFA gate.
Misattributed FDA rows already in the news table keep their old company.

## As built (9 December): one writer, and each indication's share of the value

- **One writer (step 7), `backend/one_writer.py`.** The Mac exports what travels (its edits,
  resolutions, first sightings, every automatic decision in `input_changes` with the nils,
  and the register rows the company reader wrote) and pushes it to the `mac-edits` branch
  as `data/mac/`, one commit built from blobs and a tree, so the working tree and the
  current branch are never touched; unchanged content is not pushed. The refresh workflow
  fetches that branch into `ER_MAC_EDITS_DIR`; `local_edits.apply` reads the Mac's files
  from there, and `one_writer.apply` brings in the decisions by content key (the first
  answer wins) and adds the register rows the run's copy lacks. The sizer and the company
  reader then decide on the run only what the Mac has not, once it is 12 hours old
  (`one_writer.may_decide`). The push runs from the watch at most hourly and only where
  the analyst has switched it on: `bash deploy/install_app.sh travel on`. Off until then,
  since it is a standing automatic push to GitHub.
- **News to value** says, for odds on one indication, what part of the drug they apply
  to: Gazyva's lupus is 185m of 1,087m (17%), so a step from 94.1% to 100% lifts the
  drug 1% while lifting the lupus part 6.3%.

## As built (9 December): the rest of intake (step 9)

- **EMA.** `fetchers/news_ema.py` reads two of EMA's RSS feeds, checked live on
  9 December: `ema.europa.eu/en/new-human-medicine-new.xml` (new medicines and CHMP
  opinions) and `/en/human-medicine-new.xml` (public assessment reports). An item's title
  is the record ("...(EPAR): Baxfendy, baxdrostat, Status: Opinion"). Kept: a positive
  opinion, a first authorisation (an EPAR with a date of authorisation and no revision), a
  refusal, a withdrawn application. Left out: revised reports, nine items in ten, which do
  not say what changed. Stored as news with source `ema`, keyed by the medicine's page
  and the step (`?ema=opinion`), since one page carries both. Matched with
  `rssfeed.match_company` on the medicine and its substance only, against each company's
  brands and one-word generic names; a medicine named after its substance, or a
  substance already authorised in the EU under another name, goes to no company (a
  generic or biosimilar is not the originator's news). On the live feed: Baxfendy to
  AstraZeneca, Povofortay to Incyte, Rasonque to Revolution; Ruxolitinib Zentiva and
  Pebrilzo to no one. Sent with the project's name and no contact address.
- **`ema_events.py`** turns each matched item into a regulatory event with no model: the
  title is the quote. A positive opinion is the new kind `positive_opinion`, which the
  release reader may also return. It closes no gate (the book holds no EU decision gate)
  and the sizer reads it within its own bound: odds up by at most 25 points, the launch
  earlier by at most two years, with a kind note in that kind's prompt only. A first
  authorisation (`eu_approval`), refusal and withdrawal are recorded and sized by no one:
  the opinion moved the odds, the Commission follows it, and a European refusal says
  little of an American filing. The same decision read from a release within a week is
  a duplicate.
- **Conditional requests** (`conditional.py`). The watch sends each feed's last ETag and
  Last-Modified; an unchanged feed answers 304. Validators sit beside the watch log
  (`validators.json`) for one book file, so after the morning swap every feed is asked
  in full once, and one is kept only after its source's answer reached the book.
  Company feeds, FDA's three and EMA's two support it; EDGAR's submissions lists send no
  validator. The watch's pause is now EDGAR's alone. Measured on 9 December against live
  sources, on a copy of the book, the look alone: 67.0 s before (143 sources), 49.9 s
  after with no validators yet (144 sources, EMA added), 40.6 s with them (64 feeds
  answered 304). What is left is mostly EDGAR: 73 filing lists at five a second.
- **News pass** (`news_pass.py`, `refresh.yml`): at 12:30, 14:30 and 21:45 UTC on
  weekdays the workflow restores the published book, runs one watch pass (feeds, filing
  lists, FDA, EMA, deal targets, then the readers) and publishes and commits as the
  other passes do. No price, no benchmark, no options; `MARKETDATA_TOKEN` is blanked for
  the step. The sizer and company writes stand aside on the runner. The gate skips a
  scheduled news pass when a news pass or a refresh began in the last 90 minutes. It
  shares the refresh's concurrency group, so one run writes the release at a time; GitHub
  cancels a pending run when another queues behind it in the group, so a refresh pending
  behind a running pass can be cancelled by a news pass queued after it.
- **The pulse as a tripwire** (`pulse_tripwire.py`). Every five minutes the watch reads
  `results_check.unconfirmed` (pulse readouts and decisions led by a covered company's
  name that none of its own sources carried); a lead of the last three days not acted
  on yet starts `run_once(only=...)` for that company, with FDA and EMA for a decision.
  Each lead trips once (`pulse_tripwire.json` beside the watch log). The pulse writes
  nothing: the look reads only primary documents.
- **Not built:** EMA's extensions of indication (only in the monthly page on the CHMP meeting,
  which names many medicines); conditional requests to EDGAR (none offered) and to the
  press pages read daily by the refresh.

## As built (9 December): steps 4, 5 and 8

**Step 4, Drugs@FDA confirmation (`drugsfda_confirm.py`).** Once a refresh, openFDA's
drugsfda endpoint, approvals of the last 14 days (originals and efficacy supplements, each
submission checked in code since openFDA matches clauses across submissions). Matched by
application number, else by sponsor and product name. An approval the company announced is
recorded as a confirming row and sized once; one it did not announce is a decision of its
own (closes its gate, reaches the sizer). Dry run on a copy of the book: Gazyva confirmed,
Gleevec's supplement read as unannounced, NDA213051 left unmatched (held for two assets).

**Step 5, asset events by rule (`asset_rules.py`).** No model, so the rules run on both
books and the content key decides each event once.
- `rule:revenue_rebase`: a marketed product's `base_revenue` to its four newest
  back-to-back filed quarters; nil where four quarters are not on file, the currency
  differs, the base is not the product's own filed revenue, or the product's exclusivity
  ends inside the trailing year (Pomalyst would have been cut twice). Next live trigger:
  Q4 2026 results from late January. A dry run from 1 October writes 41 (Mounjaro 22,966 to
  36,737; Winrevair 1,443 to 2,274); a backfill is the analyst's call
  (`python backend/asset_rules.py 2026-10-01`). The base becomes a trailing twelve months
  while the valuation anchors on FY2025, so near-term growth is counted slightly twice.
- `rule:launch_delay`: an extended review or a Phase 3 primary completion slipping into a
  later year moves `forecast_start_year` to the earliest pending late-stage gate's year,
  later only, at most 3 years alone; the sizer no longer sizes a delay the rule decided.
- `rule:loe`: built, with no live source. Nothing writes `generic_entry` or
  `patent_settlement` events yet; the Paragraph IV list and `disclosed_loe.csv` already set
  LOE directly.

**Step 8, across drugs.**
- Pools: every population two or more claimants share is now solved, not only the
  commonest, and migration 130 adds five groups the seeds already pool by copying
  (NSCLC, lipoprotein(a), painful diabetic neuropathy, ATTR amyloidosis, Alzheimer's).
  Measured on a copy: 29 claims change pool-mates, ten assets move, -43.9mm in all
  (DII235 and MK-7262 -14.2% each, now pooled; ianalumab -2.3%; obinutuzumab -0.7%).
  Ivonescimab's adenocarcinoma pool is written as 107,168 x 0.09132 against the others'
  figure and does not pool until the seed writes the same number.
- Order of entry (`order_of_entry.py`, `data/order_of_entry.csv`, Urban et al. 1986 as the
  seeds cite it): entry position reported on every pooled asset; the share split is off
  (`ER_TOOL_ORDER_OF_ENTRY=1`) because three seeds already apply it inside their shares.
- Class read-through (`class_readthrough.py`): a landed readout makes `class` events for
  drugs of the same ChEMBL mechanism in the same area, sized by the sizer at 5 points at
  most, up on a win and down on a miss; `ER_TOOL_CLASS_READTHROUGH=0` turns it off. Coverage
  is the limit: 5 of 102 pipeline drugs with odds carry a mechanism; 0 events today.
- Effect fields (endpoint, hazard ratio, effect quote, analysis, design) now reach the
  clinical scorecard beside the scores, never in them.

**Also (9 December).** The SEC identifier now goes to the SEC only: other services get the
project's name alone unless `CONTACT_EMAIL` is set (`contact.py`). Tests no longer reach a
live model or write the committed registers.
