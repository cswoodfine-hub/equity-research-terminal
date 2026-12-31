# Catalysts tab

As built 2026-12-29, from the mock-up Charles approved that day. The question it answers: which results
and decisions can move this company, when they come, how likely each is to work, and what each does to our
value and to the share.

## The page

One screen with no scrolling down to 1000px wide; narrower, the panels stack. One frame,
`frontend/components/catalysts/`, fills the window under the tabs.

| Panel | What it says | Where it comes from |
| --- | --- | --- |
| What is at stake | Our value if every priced readout in two years works, and if every one fails; what is next, how many carry a value, how many are overdue | `/catalysts/view` |
| When they land | One line by quarter. A priced readout stands up by what it adds and down by what it takes; the rest are dots. One year, two years, or by disease area | `/catalysts/view` |
| Likely share move on a result | The range eight in ten past results landed in, for a win and a miss, with how the method tested | `ranges` on `/catalysts/view` |
| Readouts and decisions | Every readout and decision, the biggest first; soonest first, one area, one month or all of them a press away. Paged, never scrolled | `/catalysts/view` |
| Selected | The one chosen: its two outcomes drawn to size by their odds, the share's likely move, the model's figures, the study, the same disease at other companies | both reads |
| Results | Every result in two years with the share's move over two sessions less its sector, then the company's older rows of the readout record; reports held for a person | `/catalysts/tab` |
| What else to watch | The dated events that are not this company's own readouts: a partner's study, results day, officers, deals, the 13F deadline, policy (31 Dec 2026, `what-to-watch.md`) | `/calendar` |
| Exclusivity, crowding, undated events, dates that moved, FDA news | One line each, opening over the column. Dates that moved have a panel of their own where the calendar has not answered | `/catalysts/view` |

"Everything on this readout" opens a sheet over the page: whether it is likely to pass, what points each
way, what the earlier trials showed, a chart of the doses, others that have tried, what to look for, the
last trial beside this one, whether it is big enough, then the value, the trial, the market and cost.

## Evidence read by hand

`evidence/readouts.json` holds a reading of 28 of the largest valued readouts, made on 2026-12-29 by Claude
from trial papers, registry results and company releases. Each point carries its source and link.

- **It moves nothing.** It is a reading for a person to accept or change. No odds and no value read it.
  The file sits outside `data/` and `backend/`, so a new reading changes no valuation's stamp or fingerprint.
- **The verdict word comes from the book's odds**, moved by the evidence to choose the word only: each step
  on the five-step scale counts as 15 points of odds, and none where the odds already carry the evidence
  (`in_odds`). The odds shown beside it are the book's own. The rule is `verdict` in `core.js`.
- **The book's odds are never typed in it.** `{odds}` in the text is filled in on the day.
- **A reading shows on the readout it was read for alone**: the same drug, stage and, where named, study.
  Once that study reports, the reading leaves the page with it.
- **Every other readout** shows the drug's earlier trials from the registry's posted results and the
  company's own announcements, and says no reading has been made.

To add one, add an entry with its sources. `tests/test_catalysts_tab.py` checks that every source it cites is
listed, that a point with a figure in it has a source, and the house style.

## Rules it keeps

- **A stake is the model's arithmetic, not an edge.** The odds' own track record stands under the list and in
  the sheet.
- **Our value and the share are two different things** and are never drawn on one scale. "Change in our value"
  is dollars a share; the likely share move is a percentage range from past results.
- **Colours.** Green works, red fails, blue is a regulator's decision, gold is late or moved. A hatched part of
  a loss waits for other studies of the drug.
- **A month is shown as a month.** A registry date is an estimate and says so; an FDA date says so.
- **What is not on file is left out or said.** A readout with no value says why in plain words.
- **Recording takes two presses.** Met or missed is offered only where the older page offered it, goes through the
  same routes, and the page checks again that it had offered it before it writes. An outcome recorded this way
  files no result day, so the results list says when it was recorded and gives no share move.
- **Size words** (Minor to Huge) are Key insights' own rule, `share_range_view.event_size`.

## Code

`backend/catalysts_tab.py` makes the one new read, `GET /companies/{ticker}/catalysts/tab`. It reads the book and
works out no value, so it is never cached. `frontend/catalysts_tab_page.py` asks for both reads and records an
outcome, `catalysts_tab_view.py` is the pure builder over the older page's own builders
(`catalysts_readouts.py`, `catalysts_view.py`), and the frame's `core.js` holds the rules, `panels.js` the
panels, `sheet.js` the sheet, `main.js` the clicks. `ER_CATALYSTS_PAGE=0` draws the page it replaced, which is
also drawn where the model or the view cannot be read; `ER_CATALYSTS_REDESIGN=0` draws the one before that.
