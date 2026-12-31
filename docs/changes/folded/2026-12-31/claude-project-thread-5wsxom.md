# claude/project-thread-5wsxom: stop losing news, and keep the watch running

Label: `model`. The three corrections are facts and can go in alone; the rules are the model
part. Charles chose this work on 2026-12-31 ("Fix the losses and the watch first").

## Facts: three drugs corrected

| Drug | What happened | Entry |
|---|---|---|
| AZN volrustomig (1761) | AstraZeneca is discontinuing the programme (6-K, 2026-12-22) | `data/discontinued_programmes.csv` |
| MRK nemtabrutinib (2567) | Merck discontinued the clinical programme (release, 2026-11-17) | `data/discontinued_programmes.csv` |
| NVS Khondaya, ianalumab (4539) | FDA approved it on 2026-12-14 (BLA 761479, openFDA) | `pos` 1.0 on `nvs_ianalumab.csv` |

Fair value a share, all 76 companies, on the book published 2026-12-30 19:51 UTC, each side with
its own seeds loaded as the morning refresh loads them:

| Company | Before | After | Change | Why |
|---|---|---|---|---|
| AZN | 184.84 | 184.08 | -0.41% | volrustomig out |
| NVS | 117.27 | 117.52 | +0.21% | Khondaya's odds 0.614 to 1 |
| VOR | 15.36 | 15.11 | -1.61% | telitacicept shares its Sjögren's patients with Khondaya |
| MRK | 149.19 | 149.15 | -0.03% | nemtabrutinib out |
| AMGN, BMY, JNJ | | | -0.01% | their Sjögren's drugs share the same patients |
| ROG | 54.767 | 54.766 | under 0.01% | not traced |

The other 68 do not move, and no rating changes. The rules
and the matching move nothing today: with the events since 9 December read again and every
rule run, all 76 values equal those with the three facts alone.

## Why correct readings were thrown away (`backend/quote_match.py`)

- `quote_match.names(document, drug)` and `states(document, quote)` are the one test of
  whether a document names a drug or states a quote. `regulatory_events.validate`,
  `trial_readouts.validate`, `pdufa.check` and `sizer.check` use it. They asked for the
  reader's words letter for letter, so "rese-cel (resecabtagene autoleucel)" was refused
  where the 8-K says 'resecabtagene autoleucel ("rese-cel")', and Cabaletta's clinical
  hold was filed as no news. It reads names in any order, character codes, typographic marks,
  a thousands comma and an ellipsis (each part, in order). A figure or a word that differs
  is still refused.
- Over the 57 stored regulatory readings that found something, the old check refused 10
  and the new one none; none that passed before is refused now.
- `quote_match.unreadable` knows an error page from a release (5 of 122 stored documents were
  error notices). Such a page is tried again and never filed as "none"; where the
  headline itself states the decision, the headline is read.
- A reading that is refused keeps its reason (`regulatory_events.dropped`, migration
  `202612310030`). A "none" from an older reader is read once more inside the 21-day
  look-back (`READER`).

## Events the reader could not say, and the rule for each (`asset_rules.stops`)

| Event | Rule |
|---|---|
| `programme_ended`, the whole drug, two reads agree | odds to nil (`rule:programme_ended`) |
| `clinical_hold`, the whole drug, two reads agree | odds x 23/33 and the launch a year later (`rule:clinical_hold`), the analyst's decision of 2026-12-30 |
| either, for part of the drug, or where the reads differ | held for a person |
| `trial_paused`, `manufacturing_problem`, `hold_lifted` | held for a person: no published record sizes them |

- Nothing is stepped where a person or a seed restated the odds after the news: rese-cel's
  stated 0.428 is not cut again. A drug on sale is always held.
- A first FDA approval with no decision gate on the calendar takes the odds to one
  (`_first_approvals`, from 2026-12-08), from the company's release or the FDA's record,
  counted once. Khondaya stood at 0.614 because no gate was there to close.
- `could_carry(title)` picks the headlines that are read. The stop words let in 12 more of
  1,191 headlines from October to December.

## An event follows its drug

- `asset_merge._absorb` moves `regulatory_events` and `trial_readouts` with the asset, and
  `regulatory_events.rematch` puts an event left on a deleted row back on the drug. Khondaya's
  approval sat on the registry's row, deleted on 18 December.
- `events.decided_before_a_merge` keeps a decision made on the old row from being made again.
- `match_in_words` reaches a drug the book holds by its code through the name the release or
  the company's own filings introduce it by. About 118 valued drugs are held by a code alone.

## The watch

- `deploy/watch_alarm.py` is a launchd job of its own that tells a person when the watch has
  shown no sign of life for 30 minutes (`watch_files.beat`), again every six hours, and when
  it is back. It cannot tell anyone anything while the Mac is asleep or off.
- `watch._tell` sends a notification for an event held for a person and for news read and not
  used (refused, page would not open, no drug matched), once each.
- A drug the pulse says was stopped or paused, that no company source carried, is a lead of
  kind "stop" (`results_check.STOPPED`): the watch looks at once and tells a person if it finds
  nothing. The pulse still writes no value. On the 30 December book this adds one lead, GSK's
  pause of mocertatug rezetecan, which GSK stated on no page the book reads.
- `notify.send(..., phone=)` reaches a phone through ntfy.sh once
  `watch_alarm.py --phone-on` has made a topic. Off until then. It carries a ticker, a drug
  and the kind of event, never a figure of the book's.
- `trigger_refresh.py news` starts a news pass on time: 07:15, 12:30, 14:30, 21:45 and 23:00
  London time on weekdays. GitHub's own three began five to seven hours late through December.
  The watch looks every 15 minutes from 05:00 to 08:30 UTC too.

**On the Mac, after the merge:** `bash deploy/install_trigger.sh`, then
`watch_alarm.py --test`. Until it is run, the news passes stay on GitHub's schedule and
nothing says when the watch is silent.

## What was tested and what was not

- Every event since 9 December was replayed on a copy of the 30 December book with the replies
  the models gave then. The replies for the new kinds (volrustomig's end, Cabaletta's pause)
  and the scope of Cabaletta's hold were **written by hand**: no model has yet been asked the new
  question. The first real one is asked on the Mac.
- Five of the 20 documents read again have no stored reply to the new question (Praxis 15
  December, both copies of Glemway's approval, Novartis's VAYHIT1 and Vertex's VX-670 updates).
  The first pass after this goes live reads them with the model: look at its log line.
- Not covered: news that is only in a 10-Q, 10-K or amended filing (United Therapeutics'
  ralinepag plant problem). That is the plan's next step.
