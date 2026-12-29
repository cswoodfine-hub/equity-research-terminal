# claude/project-thread-3dygc0: a drug card from every drug named on Key insights

Label: facts (display only; no company's value moves)

- Charles, 2026-12-29: "make the assets clickable and a drug card appear which has all the useful info on that drug", under the standing rule that a tab is one fixed screen with no scroll.
- A drug's name on Key insights opens its card: a row of Key assets or of Loss of exclusivity, the name in a readout's row, and a drug named in the morning note. The rest of a readout's row still opens the event, which now has a button to the drug.
- The card covers the page and has one way out, Close (or Escape). Nothing on it scrolls: a list shows the rows its panel has room for and turns pages. A panel with nothing on file gives its room to the others, and one line says what is missing. Under 1,000 pixels it shows one panel at a time.
- What it holds: value a share and share of the price, sales and growth, peak, protection; reported and forecast sales by year on one chart; mechanism, what the US label covers and what trials go beyond it, the label's own words and boxed warning; protection, copies, Medicare use and Part D coverage; for a drug in trials the dated events ahead with their size and what our value does either way; trials ahead and results; rivals by disease; every input of ours with what kind of source it has, and the source itself on a click; news naming the drug.

## Where it comes from

- `backend/drug_cards.py`, `GET /companies/{ticker}/drugs`: one read a company, rows on file only. It values nothing, asks no outside source and writes nothing. `frontend/drug_view.py` words it and sets `drug` on each row of the page; `frontend/components/companypage/drug.js` and `drug.css` draw it. The page waits for this read no longer than for any other, and names open cards once it lands.
- The figures the page already shows (value, odds, sales, peak, readout size) are the page's own, never worked out again.
- "US label covers" is read from the label's sentences by rule (`treats`): a disease under "Limitations of Use" or "not indicated" does not count, nor does a therapy the patient is "receiving". A miss shows as "trials beyond it"; the label's words stand beside it.
- "Last listed patent" counts patents only. The `exclusivities` table also holds regulatory, orphan and 12-year exclusivity, which the date above it already covers.
- A drug shared by two covered companies (Dupixent) borrows the label, approvals, mechanism and news on file under the other's asset, and names the partner.
- A drug past its best year shows the reported peak and its year (Trulicity: $7.4bn in 2022), not our forecast's lower one.

## Limits

- Rivals are only those at the 76 companies covered, and the card says so. A rival's sales are the newest full year on file.
- An input's label (Filed, Published, Similar drugs, Rule of thumb, Judgement) is the evidence grade the book holds; the card grades nothing.
- A study's name is the registry's where no short name is on file.

## Checked

- About 380 cards for 12 companies at 1440 by 790, 1130 by 700, 1160 by 790, 1920 by 1080, 820 by 1100 and 390 by 844: nothing overflows, no panel scrolls, no page error.
- `backend/` and `data/` differ from main only by the new module and its route.
