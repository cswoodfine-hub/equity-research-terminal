# claude/project-thread-966gy7: each readout says how big an event it is, and Key insights fills in by itself after a restart

Label: facts (display only; no company's value moves)

- On 2026-12-29 Pfizer's first load after a restart read "No value: the rating did not load; reload in a minute" and stayed that way until the page was refreshed, with the API already answering. Two causes, both in `frontend/streamlit_app.py`:
  - The frame's own question ("ask again") is a fragment rerun, and Streamlit runs it only when the whole app has finished. Just after a restart the tabs after this one can take minutes.
  - The run that answered it waited for every read, so the slowest (`breakpoints`, over three minutes cold on the cloud machine) held back a value that was ready.
- Now a read not back in 8 seconds keeps going in the session and is never asked for twice while it runs. The page is drawn without it. In the same run it waits up to 90 seconds for the value, the forecast and the dated events (`_KI_FIRST`) and is drawn again when they land. The rest fill in one by one as they land, and what has landed is kept.
- A figure still on its way says so: the call reads "Working it out", and the note, the bridge, the lists and the news each say they are still being worked out. "Did not load" is kept for a read that failed.
- Checked by running the old and the new app side by side against an API slowed to give the value at 60 seconds and the breakpoints at 130: `test_the_page_draws_each_slow_read_as_it_lands_and_asks_for_none_twice` holds the reads.

## How big an event a readout is

- Charles, 2026-12-29: the shares' moves if a readout works or fails were too hard to read. Three causes: four figures and two bars a row with no figure leading, bars drawn to the widest move on the page (so Lilly's 3% filled the bar as Dyne's 64% did), and nothing that said "big" or "small".
- One rule sizes every event, `share_range_view.event_size`: Minor under 1.5%, Small from 1.5%, Medium from 4%, Big from 10%, Huge from 25%. It is the larger of two figures, and the row says which. The first is the shares' usual move on results like it (`typical` in `/readout-ranges`). The second is the move in our own value on this one, its two sides weighed by their odds, as a share of the price. The record knows the company and the phase and not the drug, so a flagship at a large company is sized by our stake: Maridebart Cafraglutide at Amgen reads Medium (about 8% of the price in our value) where the record of results at Amgen's size says 1.5%.
- An FDA decision has no past record, and the book prices no gate for most small companies, so the events that matter most there had no size at all (Dyne's and Intellia's decisions, uniQure's AMT-130). `insights_view.on_the_drug` sizes those from the value the page already shows on the drug: never approved takes it away, approved lifts it to its value before the odds. The row and the card say it is our value and not the shares. A Phase 1 or 2 study settles only part of that and is left "not sized", as is a label decision on a product already sold.
- The row now leads with one figure an outcome, the usual (middle) move, with the point one result in ten goes past under it in small type, over one bar with nought in the middle and the same scale for every company (75% either way).
- A click opens the event in full: its size in words, how many times an ordinary two days that is, and each outcome as a price. Our own gain and loss moved from the row to that card. "Biggest" orders the list by the same size. Minor and small events are dimmed on the month strip.
- Limits. The ranges are the shares' over two sessions, less the sector. The sizes' cut-offs are a judgement. The record cannot tell a company's lead drug from a minor one: Praxis's vormatrigine reads Big on a drug that is 1.9% of the price, and the card states both.

## Two faults in other pages

- The Strategy page raised `KeyError: 'record'` when it was opened while another request was filling `strategy.inputs_for`'s memo: the entry was put in before its record was. It goes in whole now, and each request answers from its own copy.
- On the Universe tab at about 1,000 pixels the bar wraps, and the view switch, set level with the middle of the bar, sat on the line "Still valuing the group". It is set level with the gap it leaves in the first line.
