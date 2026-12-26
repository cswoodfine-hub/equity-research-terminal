# Nothing unaccounted: making the book match the world (9 December 2026)

The aim: every study that matters is on the calendar with the best date anyone has
stated, every result and regulatory decision that has landed has moved the odds and the
value or carries a written reason why it moves nothing, and a daily check proves it.

Research, not advice.

## What "100% accurate" can and cannot mean

It can mean **nothing is unaccounted**. Every result, approval and past-due gate sits in
exactly one named state, and the count of items in no state is zero, every day. That is
checkable, and the book can be held to it.

It cannot mean three things, and the plan does not pretend otherwise:

- **A specific day for every readout.** A company that has said "first half of 2027" has
  not chosen a day. The book can carry the tightest window anyone has stated and say
  whose it is. Inventing a day would be fabricating a value.
- **Correct odds.** The book can make sure every landed result has moved the odds. Whether
  the odds were right is what the track record measures, and it is unproven.
- **Every study on the registry.** The book covers the studies of the drugs it models.
  A drug it does not model is flagged the day a result names it.

## Where the book stands (measured 9 December, live book)

| Check | Today | Target |
|---|---|---|
| Results announced since August that changed the book | 33 of 76, 12 waiting for review, 31 neither | every one applied, held or dismissed with a reason |
| Closed gates since 29 October whose odds moved | 27 of 76 that could; 49 not reflected | 0 not reflected |
| Past-due readout gates still pending | 59 | 0 |
| Readout gates closed "unknown" | 230, 161 of them Phase 3 | each checked once by name; unknown only with a date checked |
| Review list | 99 items, 27 gates held | cleared, then kept under a week old |
| Readouts due in the next 12 months with a company-stated date | 21 of 431 (5%) | every Phase 3 on a valued drug: stated date, or "none given" with the date checked |
| Registry date against the real result date | median 46 days late, 12% within 30 days | shown as a window, not a day |
| Gates priced | 274 of 815; about 97 real gaps | the 97 closed |
| Size of a priced gate | median 0.25% of price, against real moves of +4.4% and -7.9% | within a factor of two of realised moves |
| Drugs with a pending readout and no model | 194 | every Phase 3 due inside 12 months modelled |
| Approvals in the last 180 days on file | 27, all on marketed products | new-indication approvals checked too (not yet measured) |

## The four states

Every item is in one of these, and the daily check counts what is in none.

1. **Applied.** It moved an input, and the ledger says which and by how much a share.
2. **Recorded nil.** It moves nothing, with the reason written (already in the base,
   not a value event, a second copy of news already applied).
3. **Held.** A person has to decide, and it is on the review list with its age.
4. **Checked, nothing found.** For a past-due gate: the study was searched for by name
   and registry number on a stated date and no result has been announced.

## Phase 1. Clear the past (one pass, then never again)

Ordered by how much value each step corrects.

1. **Step the 11 stale pipeline odds.** Empasiprubart (EMPASSION met, still 46%),
   retatrutide, sacituzumab tirumotecan, NTLA-2002, setrusumab and six more. Run the
   stepper from 29 October, each step listed for review with its per-share effect.
2. **Settle the 38 results on marketed products.** Each is a new-indication or
   supportive study on a drug valued from its revenue, so there is nothing for the odds
   to move. Per result: add an indication layer where the study opens a new population
   (Sotyktu, Tremfya, Ocrevus, Keytruda), or record nil where it is already in the base.
3. **Sweep the 161 unknown Phase 3 gates, then the 69 Phase 2.** For each, search the
   company's releases, filings and the registry's posted results by study name and
   registry number. Outcome per gate: met or missed with its source, "nothing announced"
   with the date checked, or "not a value event" (an extension, a pharmacokinetic or
   paediatric study) so it leaves the calendar. Done by parallel readers, each close
   listed for review; nothing closes on words alone.
4. **Close the 59 overdue gates** the same way.
5. **Finish the 31 unapplied results since August**, then run the same audit back to
   January 2025, as far as the reader's register reaches.
6. **Clear the review list**: 99 items and 27 held gates. This is your sitting; the
   list is ordered by per-share effect so the first twenty carry most of it.
7. **Check new-indication approvals.** The 27 approvals on file are product approvals.
   Compare FDA and EMA supplemental approvals of the last 24 months with each asset's
   approved indications, and mark the layers that are now certain.

Done when the four counts above read zero or "checked".

## Phase 2. A stated date on every readout that matters

Today 410 of the 431 readouts due inside a year sit on a registry estimate, 109 of them
only to the month, and that estimate runs a median 46 days early.

1. **Read the company's own timing.** Each quarter's results release, 10-Q and pipeline
   table states timing for most late-stage studies ("topline in the second half"). A
   reader extracts it per study into the guided date and its width (month, quarter,
   half, year), with the sentence quoted. Run for all 75 companies now, then each
   earnings season. The watch already catches a change between seasons.
2. **Take day-level dates where an agency or a congress sets them**: FDA decision dates,
   advisory committee dates, and late-breaking sessions at ASCO, ESMO, ASH and AAN.
3. **Open a result window when a study completes.** A primary completion marked actual
   starts a 120 day window; the gate shows "result due by" that date and the watch reads
   that company's releases first.
4. **Show the date as what it is.** Every gate carries its basis: agency date, company
   window, or registry estimate. A registry estimate is shown as a window, never a day.

Done when every Phase 3 gate due inside 12 months on a valued drug has a company or
agency date, or reads "no timing given, checked on" a date.

### Phase 2 as built (11 December 2026, branch claude/readout-timing)

- **The reader** (`backend/readout_timing.py`, migration 132). The model quotes the
  sentence and the words for when; the date is made by rule (`readout_dates.parse_period`,
  the period's last day and its width). Written only where the sentence is in the document
  word for word, the period is one period not yet ended (">2027", "late 2026 or early
  2027" and "in the next year" are refused), the study is named in the sentence or heads
  the block or bullet the line sits in, the event is the result (an interim, a dose cohort,
  an "update" or a clause about another phase is held), and a second read by a different
  model (Sonnet) states the same period. Rows go to `data/readout_timing.csv`, which every
  book applies; the curated file's dates win; the newest statement wins, then the narrower.
- **Agency and congress days.** FDA action dates and advisory committees were already on
  the calendar; each now says it is an agency day. A congress day counts only inside the
  meeting's dates in `data/congress_dates.csv` (ASH 2026, AAN, ASCO and ESMO 2027).
- **Result windows.** A study whose primary completion is actual carries `result_due_by`,
  120 days on; the watch asks those companies first.
- **Basis shown.** `readout_dates.basis` on every gate and calendar event; a registry
  estimate prints as a window ("est. Mar to Jul 2027"), never a day.
- **Evaluation** on the 32 hand-dated studies of `data/curated_catalysts.csv`: 18 right,
  0 wrong, 3 held, 11 missed (precision 1.0, recall 0.56; most misses are decks not on
  file). **Replay** over the 75 Phase 2 and 3 results of 15 July to 10 December: the
  reader would have dated 11 on their eve; 8 of the 9 genuine results came inside the
  company's window (the 2 others were wrong closes since reopened, where the company's
  date was right; Biogen's AMETHYST came three weeks before its stated H1 2027).
- **The pass for all 75 companies**, plus 15 company decks and appendices found by
  search (AstraZeneca's trials appendix dated 33 studies): 143 dated statements on 83
  studies and 571 "no timing given" rows (two added after a second backup at 14:24), after an audit of every row tied by the
  reader's choice and one in five of the rest, which removed 16 rows (dose cohorts, an
  update, clauses about another study). Dry run on a copy: 630 catalyst rows moved, 45
  companies valued before and after, none moved. Written to the live book with a backup
  (`book/backups/pre-readout-timing-20261211T130150.db`), every date read back, every
  value matching the dry run to the cent.
- **Measured on the live book after the write:** 268 Phase 3 readouts due inside a year
  on a valued drug; 32 carry the company's period, 236 "no timing given, checked on
  2026-12-11" (17 more moved past the year on the company's later date).
- **Not done:** decks on investor hosts that refuse automated reads (Regeneron, Biogen,
  Neurocrine, Vertex's and Incyte's slides); "next 12 months" lists (Pfizer, Merck) name
  no period; columnar tables where the reader cannot tell the column (GSK, Sanofi, AbbVie,
  Amgen) gave nothing. Held statements wait in `readout_timing` (status held) and are not
  yet on the review list.
- **The Mac's rows of 11 to 22 December, committed 26 December.** The watch appended 311
  rows to the Mac's register that main lacked (27 dated on 14 studies, 284 "no timing
  given"). No ledger held them, so the published book never had them and the Mac's book
  lost them at each swap. The same audit (every dated row by hand, one in five of the
  rest) held 2: AbbVie's sentence on INTREPID's 36-week extension data, from two copies
  of its release, tied by the reader's choice to the Phase 2 study in HS (NCT05139602).
  Dry run on the 26 December book: 3 readouts dated (ADEPT-2, LunairCF, IOLITE), 31
  checked marks newer, six companies valued before and after, none moved.

## Phase 3. Make sure nothing new slips

1. **Merge PR #18 and PR #20.** Until then the published book runs none of today's
   fixes: the re-read of finished studies, the completed-study gates, the subsidiary and
   partner sponsors, press through travel. Confirm tomorrow's 06:00 sync carries edits.
2. **The daily reconciliation.** One job computes the table above, writes it to Book and
   data as tiles, and turns a tile red when a count that should be zero is not. A result
   that ties to nothing becomes a named to-do the day it is read, with its reason: no
   asset, no alias, no gate, several studies.
3. **Keep the registers current from filings, not by hand.** Subsidiaries from each
   10-K's list of subsidiaries; licensing partners from the deals the reader already
   records; aliases from every release whose drug name matched nothing.
4. **One outcome per study, not per release.** The reader records a release naming
   three studies as one result, so 20 gates are held for you. Change the reader to
   return an outcome per named study, behind the existing evaluation and replay.
   *As built 11 December 2026 (branch claude/outcome-per-study, `study_outcomes.py`,
   migration 134):* each named study gets positive, negative, mixed or not stated and
   its sentence; a second model reads the release for that study alone; the code closes
   a study only on a sentence in the release word for word that names it, states a
   result, is not a restatement, with both reads agreeing and the usual tie passed.
   Measured on a copy of the book: 24 releases, 75 studies, 20 stated, 38 not stated,
   1 restated, 16 held. No gate closed: every gate still open on those releases was
   named without a result (AstraZeneca's CKD and aldosteronism studies, Summit's three,
   MUIR-3), except Bristol's two lupus studies, read right (SLE-1 met, SLE-2 missed)
   and left to a person because a person reopened them. The whole-release holds left
   the review list. Evaluation: close precision 1.0 before and after, recall 0.138 to
   0.169 (ISLEND-1 and ISLEND-2).
5. **Model what has a gate.** 194 drugs have a pending readout and no model, so their
   results can move nothing. Model the Phase 3s due inside 12 months first.
6. **Stub what is not modelled.** A result naming a drug the book does not hold creates
   the asset row and a to-do, instead of vanishing.

## Phase 4. Make the value move the right amount

1. **Fix gate size before anything else here.** The median priced swing is 0.25% of the
   share price against realised moves of +4.4% and -7.9%. Measure each closed gate's
   priced swing against the actual move, find which part is short (the layer's size,
   the asset's size or the odds step), and correct the model, then re-measure. The
   earlier studies in the book point at asset size, not odds.
2. **Close the 97 real pricing gaps**: gates with no indication link or no free data.
3. **Step rules for what the pipeline does not yet step**: a Phase 2 result, a filing
   acceptance, a complete response letter on a layer.
4. **Revenue and price stay current** through the quarterly re-base already running.

## Phase 5. Standing proof

- **Weekly**: the reconciliation table, with what entered and left each state.
- **Monthly**: twenty gates drawn at random and checked by hand against the company's
  own pages. The error rate is published on Book and data.
- **Every new rule** passes the reader evaluation and the replay before it writes.

## Order and effort

| Step | What | Rough effort |
|---|---|---|
| 1 | Merge the two pull requests; step the 11 odds | a day |
| 2 | Daily reconciliation and its tiles | 2 days |
| 3 | Sweep the unknown and overdue gates (289) | 3 to 4 days, mostly machine time, then your review |
| 4 | Company timing reader, all 75 companies | 3 days |
| 5 | Layers for the 38 marketed-product results | 3 days |
| 6 | Gate size study and correction | a week |
| 7 | One outcome per study; registers from filings | 3 days |
| 8 | Model the Phase 3s due inside 12 months | ongoing, about 10 a day |

Steps 1 to 3 make the book true about the past. Steps 4 to 6 make it true about what is
coming. Steps 7 and 8 keep it true.

## The three decisions, settled 9 December

### 1. Backfilling the odds (left to me)

Not a date cut-off. The dates on the odds rows say when a seed was last loaded (all 536
between October and December 2026), not what the seed knew, so "step everything after
29 October" would both miss results a seed never read and step results a seed already
priced. The rule instead is evidence against evidence:

- For every labelled result (met or missed) on a valued drug, read the source the
  drug's current odds row cites. If that source names this study or its result, the
  result is **in the odds already**: recorded nil, with the sentence that shows it.
- If it does not, the result is **not in the odds**: the stepper steps it, through the
  same resolve the terminal's button calls, and the step is logged with its per-share
  effect. A result that predates the source but is not named in it is treated the same
  way, since the seed may simply not have read it.
- A result on a study that is not the one the odds were built on (a second indication, a
  supportive study) goes to a layer or a recorded nil, never onto the lead odds.

This replaces the 11 named in phase 1, step 1: those 11 are what a date cut-off finds,
and the evidence check will find them and any the cut-off misses.

### 2. "Writes without you", explained

Two ways a change can reach the book:

- **Writes, then reviewed.** The odds or value change on the live book at once, and the
  change appears on the review list (Universe > News to value) with its evidence and
  per-share effect. You read it afterwards; Reverse restores the old value from the
  ledger. This is how live news has worked since 8 December, by your decision then.
- **Held.** Nothing changes until you approve it. It waits on the review list.

For the backfill and the sweep the line is drawn by the strength of the evidence, so a
weak match can never move a value on its own:

- **Writes, then reviewed** only when all four hold: a sentence quoting the result,
  from the company's own release, filing or the registry's posted results; the study
  named by registry number or acronym; the drug matching the gate's asset; and a step
  that moves the company's value by less than 5% a share.
- **Held** otherwise: a match by window or by words, a release naming several studies,
  a disagreement between two sources, or a step of 5% a share or more.

Confirmed 9 December: writes then reviewed, on the condition that every change to odds
or value is made with extra caution and no step skipped. That condition is the
procedure below, and it applies to every write in this plan.

### The write procedure (every change to odds or value)

Nothing reaches the live book until all eleven steps pass for that change. A change
that fails any step is held, with the step that failed written on it.

1. **Back up the book** before each batch (a dated copy beside the live one), so a
   batch can be undone whole as well as change by change.
2. **Fetch the source and quote it.** The sentence stating the result is read from the
   document itself, fetched now, and stored with its address. A result taken from
   memory, a summary or a third-party report is never enough on its own.
3. **Two independent reads.** A second reader, given only the document, must agree on
   the study, the outcome and the direction. Any disagreement holds the change.
4. **Match the study, not the drug.** The registry number or acronym in the source must
   be the gate's own study; a result for another study of the same drug goes to that
   study's layer or a recorded nil.
5. **Check the odds are not already priced** (decision 1): the current odds source is
   read, and a result it already names is recorded nil, not stepped again.
6. **Step only by the book's published rules.** The new odds come from the phase
   transition the book cites (data/pos_by_area.csv, data/pos_transitions.csv), never a
   figure written for the occasion, and the write passes the book's validation
   (validate.refuse_if_bad) before it is made.
7. **Dry run first.** The change is applied to a scratch copy of the book and the
   asset's and the company's values are computed before and after. A per-share move of
   5% or more, a value that turns negative, or a build that fails holds the change.
8. **Write one change at a time**, through the ledger (input_changes and
   assumption_edits), with old value, new value, evidence, rule and per-share effect.
9. **Verify after writing.** Read the value back from the live book and recompute the
   company's value; it must match the dry run to the cent. A mismatch undoes the change
   from the backup and holds it.
10. **Run the book's guards and the suite** after each batch (gate stakes, seed checks,
    the sensitivity grid), and push nothing until they pass.
11. **Independent audit.** A separate reviewer, not the one that made the change,
    re-checks one change in five against its source before the batch is marked done.
    One error found in the sample puts the whole batch back under review.

Each batch ends with a list for you: every change, its evidence, its per-share effect
and any step that held it.

### 3. How far back (left to me): January 2024

- **Values** need every result that the current odds could be missing. Because the
  check above is evidence-based, not date-based, it runs over every labelled result the
  book holds, and the reader's register starts in 2024: 22 results in 2024, 41 in 2025,
  130 so far in 2026, 193 in all. A result before 2024 has already moved the drug to
  the phase it now stands at, and the odds are built on that phase.
- **The record** (track record, calibration, base rates) needs every gate due since
  then scored or checked: 222 readout gates closed unknown, 3 from 2024, 62 from 2025
  and 157 from 2026, plus the 59 past due.
- Before 2024 the cost rises and nothing in today's values depends on it, so it is not
  swept. It can be added later for the record alone.

### What this changes in phase 1

- Step 1 becomes: check all 193 labelled results since January 2024 against the source
  of each drug's current odds; step what is missing, by the rule in decision 2.
- Step 3 covers the 222 unknown gates since January 2024 and step 4 the 59 past due.
- Step 5's audit runs back to January 2024, not 2025.
- Every write in phase 1 follows decision 2 and the write procedure: writes then
  reviewed with strong evidence, held otherwise.

Status 9 December: planned only. Nothing in it has been started, on your instruction.
