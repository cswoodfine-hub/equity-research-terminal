# Footprint tab: where the medicines are made, and what rests on each place

Agreed with the analyst on 2026-12-28 and built the same day as a pilot: four views, five
researched companies (AZN, BMRN, KRYS, LEGN, VKTX). The other 71 open the tab and are told
that nothing has been researched, with any plant a researched company shares with them.

## What the page is for

One question a view, answered by a globe, a fact sheet and a sentence. The globe says where, the
sheet says why it matters and who says so.

| View | Question | What the marks say |
|---|---|---|
| Key plants | What depends on one place? | Size: sales of the medicines known to be made there. Solid where some are on sale |
| Regulatory standing | Could an inspection stop a drug? | The latest FDA result, by colour and sign, with a letter for a warning letter, a rejection or a decision ahead |
| US supply and tariffs | Where is each US product made? | Small marks on countries coloured by their tariff rate, with the rate written once a country |
| New capacity | Is growth being built, and when? | Outline, half or solid for announced, being built and standing, with the amount and the date |

In every view the shape says what the site is: a circle for the company's own plant, a diamond for
a contract or partner plant. A ring means a source says there is no other plant. A plant that is
merely the only one on file never gets one.

**Display only.** Nothing here reaches a forecast, a value or the odds, and the registers sit in
the top-level `footprint/` folder so that a corrected address does not make the terminal value 76
companies again. `footprint/README.md` is the contract for the registers and the ratings.

## How a figure is made

- **Sales at a plant** are the latest full year's sales of each product with a `commercial` link
  there, each product once, in full. No filing splits a product between plants, so two plants are
  never added together, and the page says so.
- **A product another company books** (Carvykti on Legend's page) is shown in full under that
  company's name, with no share of the reader's company.
- **A product last sold in another year** is named beside the figure and is not in it.
- **"Our value"** is the last valuation the API holds. The page never asks for one, because
  AstraZeneca's takes minutes: with none held it says so, and the medicine's Forecast is a click
  away.
- **The latest FDA result** is the worst on the newest date, over the manufacturing project areas
  only. A plant with none reads "None listed", with a line saying that is not a clean record.
- **A tariff** is the rate that applies to the country, beside the company's own agreement. It is
  never turned into a cost.
- **On a past date** a row is used only where evidence for it had been published by then.

## The page

- It is as tall as the window leaves under the terminal's bar, and does not scroll.
- The fact sheet fits too. Its lists shorten first ("5 more"), and then a plant's less important
  sections close to one line that still gives the answer: "FDA inspections: voluntary action, 9 Jun
  2026". Which section closes first follows the view, and what the reader opens stays open while
  something else gives way. Only a list the reader asks for whole scrolls, inside the sheet.
- In a frame under 860 pixels wide the sheet stands under the map, shortened to about a screen, and
  the page scrolls. The key starts closed there. Under 560 the views sit two by two.
- One sentence answers the view, with a second line for what is missing. The filters are one row,
  with the rarer ones behind Options.
- The globe and a flat map are two drawings of the same marks. The table takes their place rather
  than sitting under them, so the page keeps to one screen.
- Marks that would overlap are drawn as one with a count, except across tariff treatments. Clicking
  it zooms in, and lists the plants once zooming no longer separates them. Plants in one place are
  never split between two marks. A letter stands at a corner of its mark that covers no other plant.
- The key explains every sign on the map in the view that is open, and no others.
- A fact known only to the country shades the country. It is never a dot.
- Colour always comes with a shape or a word: the FDA result and the tariff treatment are both.
- Every fact in the sheet has its rating, its date and a link to its source.

## How it is built

- `backend/footprint.py` reads the registers with the book's revenue, catalysts and last valuation.
  Two routes serve it: `GET /companies/{ticker}/footprint` and `GET /sites/{site_id}`, both with
  `as_of`. `backend/footprint_words.py` writes each view's sentence from the same figures.
- `response_cache` leaves both routes out: they read files the cache's stamp does not cover, and
  answer in under a second.
- `backend/footprint_check.py` refuses a register that breaks a rule, and
  `backend/tests/test_footprint.py` runs it on the committed files.
- `frontend/footprint_page.py` is the Streamlit side. The frame is
  `frontend/components/footprint/`: `core.js` decides (tested under `node --test`), `globe.js`
  draws, `sheet.js` and `table.js` write, `fold.js` keeps the sheet to its room, `shell.js` holds
  the state.
- The maps are D3, topojson and the Natural Earth outlines, all vendored. The frame loads nothing
  from the network, and what the reader clicks goes nowhere but back to the page.

## Left out on purpose

Staff by city, shipping routes, climate or political scores of our own, property values and tax by
country. The first is rarely published, the next two would be guesses, and the last belongs with the
financials.

## Not built yet

China exposure, clinical trials, reaching patients, and people and sales. FDA's inspection file is
loaded by hand: no fetcher keeps it current yet.
