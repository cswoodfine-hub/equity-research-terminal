# The Strategy lab

The middle of the engine dial (`?engine=strategy`). First built on 2026-11-24 as a page of
the book's reads by horizon; rebuilt the same day, at the user's ask, as a lab: "a place
to draft and create ideas, detect high alpha signals, hunting profit".

## What it is for, and what "alpha" means here

The book already had the measurement and nothing on screen that used it:
`backend/signal_test.py` (entry at the next close, against XBI and a placebo on the same
days, after one spread a round trip, t by month and by company, both halves, four
liquidity floors), the register of every rule tried (`data/signals.csv`) and the thesis
log (`backend/thesis_log.py`). On 2026-11-24 the register held five rules, none passed,
and the one lead that had looked real (officer purchases, t 2.9 on the book's names) had
died on companies outside the book.

So in the lab a high-alpha signal is a rule that survives the bench, and hunting is
drafting, testing and dropping rules quickly while keeping count of how many were tried,
because that count is what a survivor is weighed against.

## The page

Five tabs along the top, one drawn at a time (a segmented control, `sg_tab`, so a button
can move between them; `?t=` opens one):

- **Hunt.** A price chart (the Trading tab's own panel, `trading_page._price`) for a
  chosen stock, with every day a rule on the register fired on it as a strip under it (a
  dropped rule's mark is hollow). **Firing now**: where each live rule, and each
  forward-only block, fired in the last 30 days, newest first. **Price against the book**:
  `/gate-odds`, gates whose swing is a fifth of their company, the odds the price implies
  against the book's and whether the gap is about the odds or the payoff. **Leads**: the
  book's reads by theme (growth, catalysts and volatility, buyouts) at a day, swing or
  growth horizon, filtered by risk and engine, from `/strategy`. "Draft a read on X"
  opens Draft with a read on the chosen stock.
- **Draft.** The analyst's drafts in a rail, the open one in the middle, the Ask box
  beside it. A **rule** is one event block, its parameters, four dated filters, a side
  and a horizon, laid out as the sentence reads; "Write it down" puts it on the register,
  "Test" measures it and keeps the try. A **read** is a claim on one company, what it
  rests on and what would show it wrong; "Put on the record" appends it to the thesis
  log. Size and exit on a priced gate sits folded underneath.
- **Gate cockpit.** One gate that carries a fifth of its company, picked from a list
  soonest first (`?t=gates&g=TICKER-ASSET` opens one; every row of Price against the book
  links here). It leads with the breakeven odds, the odds at which the book's value equals
  the price. That is the same number as the odds the price pays for (`gate_odds`), because
  both come from price = rest + failure + p x (success - failure), so it is shown once.
  Beside it, the book's odds, the gap, and where the price sits outside both outcomes,
  what payoff it needs (the asset worth N times the book's value if it passes). Settings
  (peak sales, net price, launch year, discount rate) and a tornado re-run the asset's
  forecast through `forecast.build`; the legs move with the ratio of the varied NPV to the
  base, the rest of the company and the odds at each leg held. A lever the model does not
  read is named, not applied. On a patient-built model the size lever is the peak share of
  patients, which moves revenue less than in proportion, so it is not called peak sales.
  As built, 2026-11-30: above that list the tab draws "Sized by the market", the events
  ahead ordered by the options market's priced move with the book's stake beside each or
  the reason there is none, and one sentence from `/lab/gates/calibration` on how the
  book's stakes have compared with what shares did. The fifth-of-the-company rule stays
  for the cockpit itself, since the inversion means nothing below it; the market's list
  is what shows a gate the book sizes too small, or a company it does not value.
  As built, 2026-12-01: each row of that list says when its figure was quoted as well as
  read, since the options source runs a day behind. Under the list a fold draws one
  event's priced move by the day it was read (`/companies/{ticker}/implied`), from the
  second read on, with the sentence that it is the share's whole move to the expiry and
  that the days are not evenly spaced. A second fold lists every signed readout as one
  line: what the share did, the stake the book had recorded on that outcome, and the
  move the options had priced before it. Three measures, kept apart and not netted.
- **Record.** The register with each rule's verdict, the reads on the record with their
  marks, and the lab's recent tests.
- **M&A lab.** The procurement lab, unchanged.

## The rules that keep the hunt honest

- **Every test is a try, and every try is kept**, one line in `ledger/lab_tries.ndjson`,
  keyed by a hash of the rule (`lab_blocks.spec_hash`). Changing any field makes a new
  rule and a new try. Every result says how many times this rule and the lab have been
  tested.
- **Tested before written down is searched.** A rule put on the register after any test of
  it enters as `searched` and needs t of 3; only a rule written down first is
  `written_first` and needs 2. The page says so before Test is pressed.
- **Dated facts only.** A block or filter may read only what was known on the event day.
  `signal_test.UNDATED_COLUMNS` are refused, and a test reads every finder's source for
  them. Engine is today's and every result filtered by it says so.
- **Not enough history, no verdict.** A block whose history is shorter than the
  harness's minimums is forward only: shown where it fires, never measured.
- **Nothing is ranked by its backtest.** Hunt orders by date and status.
- **The model writes nothing.** The Ask box is told the tab and the open idea's kind,
  block, side and horizon as words (`desk_chat.lab_line`), and is told not to write the
  rule, the claim or what would prove it wrong. `lens_lab` reads the register, the firing
  list and the count of tests, and runs no test, so a model cannot search through cuts.

## Event blocks (`backend/lab_blocks.py`)

| Block | Source | Dated by |
|---|---|---|
| 8-K item (2.02, 5.02, 1.01, 8.01, 2.01, 3.02, 1.02) | `filings`, title from `edgar_items` | EDGAR's acceptance time |
| Trial result, positive or negative, any phase or Phase 3 | `trial_readouts` | the filing's acceptance time, else the day |
| First approval of a drug, US or any | `approvals`, placed with today's owner | the approval day |
| Deal announced, by type | `deals` | the announcement day |
| One-day move of X% up or down | `prices` | the close it happened at |
| Down X% from the year's high | `prices`, highest close of 252 sessions | the close it happened at |
| Runway under N months | `signal_test.short_runway` | 60 days after a quarter, 90 after a year |
| Gate ahead that carries the company (forward only) | `gate_calls` against `model_calls` | the day the book recorded it |

A filing accepted before the New York close is dated the day before, so the harness
enters at that session's close; after the close, or with no time, the entry is the next
session's close (`lab_blocks.known_day`).

Filters: market value at the event (that day's close times the last diluted share count
public by then, 60 days after its period), engine (today's), first event in N days, and
the liquidity floor the harness applies.

## Storage

- Drafts: `backend/cache/lab_drafts.json` (`ER_TOOL_LAB_DRAFTS`), outside `data/`, so a
  save moves no stamp.
- Tries: `ledger/lab_tries.ndjson` (`ER_TOOL_LAB_TRIES`), beside the thesis log.
- A registered rule: a row in `data/signals.csv` with its `spec` as JSON (`ER_TOOL_SIGNALS`
  moves the file for a copy of the book; `signal_test.REGISTER` and the lab read the same
  one). A registration moves the data stamp, which is right: `/signals` reads that file.
- `/lab/` is never cached; `/lab/test` and `/lab/drafts` clear nothing.

## Routes

| Route | Returns |
|---|---|
| `GET /lab/blocks` | the blocks, filters, sides, horizons and the bar a rule must clear |
| `POST /lab/test` | one rule measured: verdict, counts, the path figure, floors, other horizons, tries |
| `POST /lab/register` | the rule put on the register, written first or searched; 409 if there |
| `GET /lab/firing?days=` | where live rules and forward-only blocks fired, newest first |
| `GET /lab/marks/{ticker}` | every day each rule on the register fired on one company |
| `GET /lab/gates` | the gates that carry a fifth of their company, soonest first |
| `GET /lab/gates/{ticker}/{asset_id}?peak=&price=&launch=&wacc=` | one gate in the cockpit: breakeven, needs, tornado; saves nothing |
| `GET /lab/tries` | how many tests on how many rules, and the latest |
| `GET`, `PUT /lab/drafts`, `DELETE /lab/drafts/{id}` | the drafts, each rule with its register status and test count |
| `GET /strategy`, `/strategy/size`, `/strategy/lab` | the leads, size and exit, the M&A lab (unchanged) |

## First measurements (2026-11-24)

The two rules registered on 2026-11-23 with no event source got one from the 8-K block
and were measured for the first time, against a copy of the book:

- `leadership_change` (item 5.02, which also covers appointments): 361 events, 65
  companies, median -4.5% against XBI at three months, but 59% on the rule's side against
  59% for the placebo; t 0.77 by month and 0.32 by company after costs. Dropped.
- `results_release` (item 2.02): 896 events, 65 companies, median -6.0%, 61% against 59%
  for the placebo; t 1.03 and 0.76. Dropped.

The change feed's -8.8% and -10.3% were the book's names lagging XBI, which any day shows.

## Known gaps

- Testing on companies outside the book needs prices for XBI members the book does not
  cover. A rule that passes here is still `survivors_only` until it holds there.
- Combining two blocks ("A within N days of B") is not built.
- A test's full result lives in the page session; the try line keeps its counts and
  verdict, not the figure.
- The deals reader still names some counterparties loosely and does not say which side
  of a deal a company was on, so the deal block is by type only.

## As built, 2026-12-06: the Hunt tab laid out like Key insights

At the user's ask, the Hunt tab reads the way Key insights does: bands on one screen, with
no toggle hiding a horizon.

**Band 1, signals by horizon.** One grid, `.ki-band.c3e.sg-band`, in three equal columns:
- Short term · this week;
- Short term · next 12 weeks;
- Long term · 12 months and more.

They come from `/strategy` at the day, swing and growth horizons, under the same risk and
engine filters. Each column holds three short lists in the Key insights row (date, name,
one figure; 22 px, hairline, mono), five rows and then a fold
(`strategy_view.horizons_band_html`):
- **Events:** the figure is the book's gap between passing and failing, as a share of
  the price. ○ marks a date the company has not confirmed. In the long-term column the
  largest stake comes first.
- **Growth:** results read this week, growers with an event in the window, or a year
  out against the book, valued companies first and the largest gap first.
- **Deals.**

A horizon that fails to load says so in its own column. Below 1180 px the columns stack.

**Band 2:** Firing now beside Price against the book.

**Band 3:** Look up a stock, with the picker, the price chart with the days each rule
fired, and Ask the book.

The horizon toggle and the per-theme figures (scatter, strip, catalyst bars) left the tab.

**Implied volatility and the biggest moves ahead (2026-12-06).** Two additions:
- **The opportunities band.** Above the horizons sits "Biggest upcoming opportunities":
  six lead boxes for the events ahead, ordered by the move the options price on the
  event alone (`implied_record.event_only`, served by `/lab/gates` as `market`).
  - **Each box shows:** the move, the chain's implied volatility a year, and the book's
    stake (its gap between passing and failing, as a share of the price) or that the
    book's last call holds none.
  - **The flag:** an amber "× the book" chip marks an options move at twice the book's
    stake or more.
  - **Opened:** the event, the move to the expiry, the ordinary days' volatility, the
    book's odds and the day it was quoted.
  - **One chain, one box:** a chain whose window holds several events is named once.
- **The options column.** Every event row in the horizon columns carries an options
  column beside the book's, joined by catalyst number and then by ticker and month. A
  dash means no read on file.

`gate_calibration.market` rows now carry `iv` and `catalyst_id` for the join. Under the
band, the note says what the figure is: a move's size, not its direction, and the book's
stake against the options has not ranked realised moves (rank correlation −0.15 on 58).

## As built, 2026-12-06: the Hunt tab on one screen

- The Hunt tab is one grid the height of the window (`strategy_view.deck_html`, `.sg-deck`):
  the biggest moves ahead, the price against the book and the firing list in the first
  column, then this week, the next 12 weeks and 12 months and more. A column scrolls on
  its own under a sticky head; the page does not scroll. Under 1100px the grid drops to
  two columns and the page scrolls again.
- The filters and the stock lookup sit on the tab bar's line. The lookup opens over the
  deck as a dialog (`_lookup`): the price chart, the days each rule fired, a draft and
  the Ask box. A ticker in any list opens it.
- A company with several trials in a window is one row (`company_events`). Its key trial
  leads and the rest fold under a `+N`. The order (`trial_rank`): the stake the book
  prices (pass less fail, as a share of the price), then the move the options price on
  that event, then the phase, then a drug the book models. On 2026-12-06 the next twelve
  weeks held 107 trials across 29 companies; AstraZeneca carried 13.
- A date is a day only where the FDA or the company has set one (`when`, `confirmed` or
  `stated`, drawn in bold). A registry estimate is shown as its month, because the
  registry's day is when the study's last data is due, not when results are shared.
  Quarter and half guidance read Q4 2026 and H1 2027. Of 776 pending catalysts on
  2026-12-06, 10 carried a day the FDA or the company set.
- The company's own period wins over the registry's (`strategy.company_dates`, and the
  options list in `gate_calibration.market`): the guided date of migration 110, or a
  curated row the company or the FDA dated. It is drawn in full colour (`.d.g`) and the
  registry's month in grey. A curated row that copies a registry estimate stays grey.
  Two periods were added for what companies say: "2027" (`year`, held as 31 December)
  and "mid-2027" (`mid`, held as 31 August and read as May to August).
- Researched 2026-12-06 for the deck's key trials: 20 rows in
  `data/curated_catalysts.csv` dating 22 studies from the companies' Q3 2026 releases,
  filings, decks and calls, each quote checked against its source. No company had named
  a day for any of them. Several moved later than the registry suggested (Exelixis
  STELLAR-304 and Pfizer MEVPRO-1 to Q1 2027, Bristol's ADEPT-2 to 2027, Axsome SUSTAIN
  to H2 2027, Rocket RP-A501 to mid-2028).
- The standing lines, the watch, pending deals and the legend fold into one line at the
  foot.


## As built, 2026-12-06: quicker to read

- **Noise out.** A readout that will not make a headline is tagged `quiet` in
  `strategy.quiet_reason`: one the settled register has read (`settled_readouts`, a
  kind that decides nothing, such as already read out or not pursued), or an extension,
  access or long-term safety study by its registry title. Each column leaves them out and
  lists them under one fold with the reason ("18 left out" at twelve weeks on
  2026-12-06). AbbVie's INTREPID (met 2026-10-22) went into `announced_readouts.csv` and
  Gilead's Asian Trodelvy study (reported 2023) into `settled_readouts.csv`.
- **The unsized fold.** Companies whose trials carry neither a stake in the book nor an
  options read of their own fold under one line, so a sized trial is never pushed off
  the screen by one nobody has sized.
- **This week is honest.** Three lists: a day the FDA or the company set in the next
  seven days; a period the company guided to that ends this month (`strategy.due_in`,
  so a Q4 2026 readout is this week's as well as the twelve weeks'); and the registry's
  estimates for the month, folded.
- **Days left.** A set day within the year shows the days to it (`days_to`, from the
  API, since the builders read no clock).
- **The next 90 days** (`timeline_svg`, above the columns): a dot a set day, sized by
  the larger of the book's stake and the options' move, the eight largest named; a bar a
  company's own period ending inside the window. Registry estimates are left off.
- **The card.** A ticker or a drug in any row opens the popup on that trial
  (`?pick=&ev=`): the verdict in one line (which side sizes it larger), when and on whose
  word with the company's own sentence and its page (`date_note`, `date_url`), the
  book's pass and fail values, the options' move and its path, and the record on signed
  readouts at the same phase. Then the chart as before.


## As built, 2026-12-24: sizes, not edges (roadmap R7)

- **The book's odds have not beaten a constant** (`backend/odds_calibration.py`, audit
  W2-09 and W7-04). On the 2026-12-24 book the gate odds scored Brier 0.20 against 0.18
  for a constant on 13 resolved gates, AUC 0.58, so `edge_shown` is False. Until it holds,
  a stake and a gap are the book's arithmetic: every list that shows them ends on the
  report's own line, built on read, never a figure fixed in the copy.
- **The price against the book** is now "Gates that carry their company": the book's odds
  and the odds the price pays for, soonest first, called sizes and readings. `/gate-odds`
  orders by date and then by the gate's share of its company, never by the gap, and would
  order by the gap only once an edge is shown.
- **×stake** replaces ×book: the options' move over the book's stake, two sizes.
- **The legend** (`strategy_view.deck_legend`) and the Gate cockpit's note
  (`lab_view.calibration_words`) take the live report's figures in place of the rank
  correlation and the AUC they quoted, which were other studies' and stale. The cockpit
  shows its gap with the line.
- **Odds print to two significant figures** (`frontend/odds_text.py`, the pages' copy of
  `odds_display.sig2`).
