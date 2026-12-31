# What to watch: the weekly events task

A scheduled Claude Code task on the analyst's Mac, Mondays at 07:45 London, after the 06:00
refresh and the 06:50 sync. It finds dated events that no feed carries, and what came of the
ones already listed, for the "What to watch" lists on Key insights, Catalysts and Universe.
It drafts; `backend/watch_events.py` checks each draft and writes it. A row is shown at once,
marked unreviewed, and waits on the review list (News to value), where Stands clears the mark
and Reverse takes the row out. The task never edits `data/watch_events.csv` itself.

Paths: the repository is
`~/Library/Mobile Documents/com~apple~CloudDocs/Mac Handover Backup/Novatalis Lens/ER Tool`,
run Python as `backend/.venv/bin/python` from `backend/`. Drafts go to
`~/Library/Application Support/NovatalisLens/watch/drafts/`.

## Steps

1. `backend/.venv/bin/python watch_events.py due`. These rows are past their review day or
   their date. Read each one's source again and look for what happened. Draft an outcome, a
   moved date, or the same row with a later `review_by` where nothing has changed.
2. Look for new events in the next 90 days, for the covered companies in
   `data/companies_seed.csv`:
   - investor days, and conference slots whose release the book's feeds did not carry;
   - an antitrust second request, a court date or an outside date on a deal in
     `data/pending_acquisitions.csv` or `data/pending_takeovers.csv`;
   - lists and rules an agency owes by a date set in statute (Medicare price negotiation,
     the BIOSECURE list), and hearings with a date.
3. A second reader, run as a separate agent that has not seen the draft, opens the source and
   says what it states: who, what, which day. `agree` is true only when all three match.
4. Write the drafts as one JSON list and run `watch_events.py add <file>`. The code refuses a
   draft whose sentence is not on the page. Never edit a draft to get past a check.
5. Report one line a row: written, checked again, held or refused with the reason.

## What does not belong here

- A trial readout or an FDA decision. Those are `data/readout_timing.csv`,
  `data/curated_catalysts.csv` and `data/announced_readouts.csv`, and the code refuses them.
- A results day or a conference slot the company's own headline already gives. The book
  reads both.
- Anything from the daily pulse, a forum or an unsourced calendar. They are leads: find the
  company's, the court's or the agency's own page, or leave it out.
- A date worked out by the reader. Leave `date` empty and `firm` as `stated`; the list says
  "no date". A deadline that follows from a statute is `rule`, quoting the statute.
- A page that refuses automated readers. Use another copy of the same document or say so.

## Draft

```json
[{"ticker": "LNTH", "signal": "Deals and policy", "kind": "deal", "date": "2027-05-02",
  "end": "", "firm": "firm day", "what": "Curium's bid: outside date",
  "why": "Either side can walk away from here", "match": "",
  "source_url": "https://...", "review_by": "2027-02-01", "outcome": "", "happened_on": "",
  "quote": "one sentence, word for word from the page, that states the event and the day",
  "second_read": {"agree": true, "why": "..."}}]
```

- `ticker` is empty for an event that is every company's, such as a policy list.
- `signal`: Data, Management, Ownership, or Deals and policy.
- `kind`: conference, investor day, deal, policy, management or event.
- `firm`: `firm day`, `company period`, `rule`, `projected` or `stated`.
- `end` is the last day of an event that runs over several.
- `match` is the words a release uses for a meeting ("J.P. Morgan"). It joins each company's
  slot to the meeting's one row on the Universe tab.
- To record what happened, repeat `ticker` and `what` exactly and fill `outcome` in a word or
  two and `happened_on`.
- `review_by` is within 60 days: a week before the event, or the next time it is worth asking.

House style in `what` and `why`: sentence case, no em dashes, the fact and not the opinion.
