# Footprint tab: where the medicines are made, tested and delivered

Agreed with the analyst on 2026-12-28 and built the same day as a pilot of four views on five
companies. Three more views followed, and on 2026-12-29 the eighth, with site records for all 76
companies. The layout below is from 2026-12-30. The analyst asked for a page that is easier to follow
and to read, in the manner of the other redesigned tabs, and for each medicine's whole supply chain,
the clinics that may give it included.

Trial sites are on file for the active trials of every company. Sixteen companies have no plant on
file, because no source read names one. Their pages open with that and with whom they depend on.

## What the page is for

One question a view. The answer is on the button that opens it, so all of a company's answers are on
the screen before anything is clicked.

| Tile | Question | What the map says |
|---|---|---|
| Plants | What depends on one place? | Size: sales of the medicines known to be made there. Solid where some are on sale |
| Supply chain | What does a medicine go through, and who can give it? | One medicine's places, numbered by step and joined in order, over the centres that can give it |
| FDA record | Could an inspection stop a drug? | The latest FDA result, by colour and sign, with a letter for a warning letter, a rejection or a decision ahead |
| US tariffs | Where is each US product made? | Small marks on countries coloured by their tariff rate, with the rate written once a country |
| Being built | Is growth being built, and when? | Outline, half or solid for announced, being built and standing, with the amount and the date. A cross for what is closing, being sold or dropped. Another company's project at a plant it uses is grey and carries that company's name |
| China | How much rests on China? | Its sites there with the medicines each makes, over the towns with trial sites |
| Trials | Where will the evidence come from? | A dot a town, its area the number of trial sites, with each country's share |
| Sales and staff | Where does it earn and employ? | Countries shaded by their share of sales or of staff, over the sites the company runs itself |

**Where the tab opens** follows what matters most for the company (`footprint_views.offered`): the
supply chain where all it sells is cell, gene or radioactive therapies (eight companies), plants where
it sells anything else and its sites are researched, and trials for those with nothing on sale. The
supply chain is offered to the 57 companies with something on file on how a medicine is made or kept.

In every view the shape says what the site is: a circle for the company's own plant, a diamond for
a contract or partner plant. "Own plant" means the company runs it, not that it holds the freehold.
A ring means a source says there is no other plant. A plant that is merely the only one on file
never gets one.

**Display only.** Nothing here reaches a forecast, a value or the odds, and the registers sit in
the top-level `footprint/` folder so that a corrected address does not make the terminal value 76
companies again. `footprint/README.md` is the contract for the registers and the ratings.

## The page, part by part

- **The tiles** carry each view's figure and a few words, and most of them a bar. Red needs attention,
  amber is worth watching, green is settled and blue only informs. Grey is not known or not relevant.
- **What stands out**, on the left, is at most six lines, each a rule over the record (`reads.js`): a
  plant with FDA's most serious finding or a recent warning letter, one place that much rests on, China,
  the tariff, sales with no plant on file, the next FDA decision, projects ahead, trials in one country
  and how many centres can give a therapy. The heaviest six stay and are then drawn worst first. A line
  leads to the view and the plant it is about. The decision is the next one that a plant on file waits
  on, and the next of any kind only where there is none.
- **Against its peers** sets the company beside the others of its kind, one dot each. The kinds are the
  valuation's own three engines. There are eight measures, each a share the company's own page already
  prints, and at most six are shown. A measure is left out where the record is thin: under three fifths
  of sales tied to a plant, under five working plants, under 20 late-stage trial sites, or fewer than
  five companies with a figure. Only two have a better end, the largest plant's share of sales and the
  sales using plants with serious FDA findings, and only those are coloured. Where one company in three
  has the same figure it has no rank, and the strip says how many share it (`backend/footprint_peers.py`).
- **Not known**, under them, is what no source read says, and each medicine FDA is to decide on whose
  plants are not on file. It leaves where there is no room, and stays one click away under the map.
- **The map** is a globe, a flat map or a table, three drawings of the same rows. One sentence over it
  answers the view, with a second for what is missing where both fit. The filters sit beside the title,
  the rarer ones behind one button.
- **On the right**, two or three panels answer the view's question. A plant or a medicine picked anywhere
  turns the column into its card. A trial, a country, a region and a few sites close together have a fact
  sheet there.
- **Along the foot** is one line of time: what changed in the last year and what is due. That is every
  FDA decision in the terminal's calendar or the registers, and the plants due to open, close or be sold.
  A date that is only the last day of a month, a quarter or a half is drawn there and says the period. A
  past day shows no decision from the calendar, which keeps no record of what was pending then. In the
  supply chain view the line is the medicine's steps instead.

**The page is as tall as the window leaves under the terminal's bar, and does not scroll.** A panel never
shows part of a row. Where rows are held back it offers "All 23", which opens that panel over the column.
Where the column is short of room, a panel that is only welcome leaves first.

With the terminal's sidebar open on a small laptop the page is about 980 pixels wide. The panels then take
a little of the map's width, and each table drops a column or two. Under 860 pixels the parts stand under
one another, the map first, and the page scrolls.

## The supply chain

- **A medicine's steps run along the foot, numbered as its places are on the map.** An ordinary medicine:
  ingredient, finished dose, packed, tested and released, sold on, taken. A cell therapy: virus, cells
  collected, cells made into the dose, tested, shipped, given. A gene therapy and a radioactive one have
  steps of their own (`ORDER` in `backend/footprint_chain.py`).
- **A step with nothing on file is drawn and says so.** Which steps are shown missing is a rule for each
  kind (`EXPECTED`), because some makers do not use a virus and many devices are not named.
- **A line between two places says that one step follows the other.** It is not a route that anything is
  known to travel, and the key says so.
- **How a medicine is kept and taken** is from its US label. **Who sells it on** is from the company's own
  report, by name only where the company gives the name. Regeneron, Incyte, GSK and Novo Nordisk give
  customers' shares without names, and the page leaves the names out. A medicine that comes with a
  purchase still open is sold by its own maker, so the buyer's line is never given for it.
- **The centres that can give a therapy are the company's own list**, with the day it was read, how many
  the company says there are where it says, and whose list it is. Three lists could only be read in part
  (Casgevy, Zolgensma, Otarmeni) and say so: a part is a floor and never a count. A centre that only
  collects cells, takes the tumour or is still in training is counted apart.
- **Where no list was found**, the page shows the hospitals accredited for that kind of therapy, and says
  that not all of them give this one. Accreditation is voluntary.
- **Medicare's stays** at a centre are a year of CAR-T inpatients there, for every CAR-T product together.
  Private Medicare plans and years under 11 stays are left out, and some large cancer hospitals are paid
  another way and show none.
- **Days from cells to dose** are the medians in the US labels. Labels count from different days, so
  each one's words are a click away.
- **Where it is thin** names the steps with nothing on file, the steps with one working plant on file,
  FDA's serious findings, what the maker says of its own supply, and an FDA decision ahead. It never says
  that a plant is the only one unless a source does. Where the company says it has two sources and one is on
  file, or another plant is named with no word that it makes this, the line says that in place of "No
  second is on file". A medicine with several active ingredients is read one ingredient at a time.

## How a figure is made

- **Sales at a plant** are the latest full year's sales of each product with a `commercial` link
  there, each product once, in full. No filing splits a product between plants, so two plants are
  never added together, and the page says so.
- **"No second plant on file"** is the part of those sales whose medicine has, for some step made there,
  no other plant on file. It is a fact about the record. A second may exist.
- **A medicine with several active ingredients** (Biktarvy has three) counts one at a time. A plant that
  makes emtricitabine is no second for the one that makes bictegravir, so its card says "1 of 3
  ingredients" and the medicine's card names which. The words come from the row's note
  (`footprint/README.md`, rule 20). Where no source says which a plant makes, the card says "not said
  which", and the medicine reads "Not clear" where that alone keeps it from having two of everything.
- **A scan dose made at dozens of plants** (Pylarify) is the exception. Its isotope lasts hours, so
  each plant serves the patients near it and no one plant holds up its sales. Each mark is lit and
  none is sized by it, and the sentence says how many plants make it.
- **A product another company books** (Carvykti on Legend's page) is shown in full under that
  company's name, with no share of the reader's company.
- **A sale counts for the company that reports it.** Regeneron's page holds the US sales of Eylea,
  which Bayer sells elsewhere, and says who has the rest. A figure another company reported before a
  deal is named as that company's (Galafold's 2025 sales are Amicus's), and one the terminal carries
  as a pace is called a pace and not a year's sales.
- **A product last sold in another year** is named beside the figure and is not in it.
- **"Our value"** is the last valuation the API holds. The page never asks for one, because
  AstraZeneca's takes minutes: with none held it says so, and the medicine's Forecast is a click
  away.
- **The latest FDA result** is the worst on the newest date, over the manufacturing project areas
  only. A plant with none reads "No record", with a line saying that is not a clean record.
- **A tariff** is the rate that applies to the country, beside the company's own agreement. It is
  never turned into a cost. On a day before the tariff began the page says when it does, and gives no
  country a rate.
- **A trial's sites** are what ClinicalTrials.gov lists. They are sites and not patients, and the
  page says so beside the bars. Late stage is Phase 3 and Phase 2/3. Terminated and withdrawn
  trials are left out. A site in Puerto Rico counts in the US, as FDA counts it.
- **A trial rests on one country** where more than half its sites are there. FDA sets no minimum US
  share, so a trial with no US site is named and not marked down.
- **China is the mainland.** Hong Kong, Macau and Taiwan are counted apart. Sales, late-stage trial
  sites, plants on file and staff stand side by side and are never added into one score. "None of
  180" is a count, and "Not reported" is not nought.
- **A trial goes by its study name.** Where the registry leaves the name out and the title gives it,
  as in "(MK-3475-676/KEYNOTE-676)", the title's is used.
- **Sales and staff are split no further than the company splits them.** A region under one figure is
  one shade and one line, and its panel lists the countries it counts. What is left of the world is
  hatched, with its share in the key. A part no map can draw, such as royalties, is a line in the
  panel. A country the company leaves blank is named with the reason, and is not nought.
- **Staff in the tax report is a total of its own.** The EU's country by country reports count people
  their own way (Novo Nordisk: 68,794 against 69,505), so the two are never mixed.
- **40 companies have a year's sales on file, 35 of them split by place. 75 have a staff count, 26 of
  them split, and 7 give staff by country in a tax report.**
- **A site with no position in the registry** is counted in its country and is not on the map. The
  page says how many.
- **Which market a plant is named for** is shown with each medicine: a US label or filing, the EU's
  product information, or a licence in Taiwan, Singapore or New Zealand. Many companies do not say in
  the US which plant makes a medicine and must say so there. A plant only such a licence names is on
  the map with those words, counts towards the sales at the plant, and never counts as a US source. Nor
  does one that a source says makes it for China, and an FDA decision is not tied to that plant.
- **A contract plant's record belongs to every company that uses it.** A warning letter there is on
  each of their pages, worded by the plant and not by one customer.
- **On a past date** a row is used only where evidence for it had been published by then, and nothing
  on the page leads to a plant that day did not know.

## How the opening sentence is written

- **It names the half of the making a plant does.** "Pylarify, its active ingredient made in Tianjin"
  is not "Pylarify, made in Tianjin". A plant that does both halves, or processes cells, "makes" the
  medicine.
- **It leads with the plant a source calls the only one**, once a tenth of sales rest on it, and names
  the half made there too. Where most sales pass through another plant, that one follows: Danbury is the
  only plant that fills Tyvaso DPI, and 98% of United Therapeutics' sales pass through Silver Spring.
- **It says whether another plant on file does the same**, one step at a time, and one active ingredient
  at a time. A plant that fills the dose is no stand-in for the one that makes its ingredient. This
  counts the plants on file and is no claim that the company has no other.
- **It never gives a plant the whole of what it makes part of.** Ansan makes some of the ingredients of
  Gilead's HIV medicines, so they are medicines "each with at least one active ingredient made in" Ansan.
- **A medicine's own sentence counts the places on file for it** and never says it goes through them all,
  since several can do the same step.
- **It is no surer than the record.** Where a company names a supplier and not the plant, the medicine
  is made "at one or more of three plants on file".
- **Where no source names a maker, it says so**, and the line below is the first thing not known,
  which is usually why.
- **It says when trade press alone ties the plant to its medicines** (Lilly's Concord). "Rated A or B
  only" then leaves the tie out, and the plant keeps the sales a better source gives it.
- **It names what a region leaves out**: "Europe outside Germany and Switzerland 18%". The rest of
  the world is said only beside every place it leaves out.
- **With no sales placed at a plant it says what the plants are for**: a medicine whose sales are not
  on file, one lined up to be made there, an approved one with no known maker, or trial supply. It
  opens with where the medicine is sold, or that nothing is. Signing off a batch is not making it.

## What the map does

- Marks that would overlap are drawn as one with a count, except across tariff treatments. Clicking
  it zooms in, and lists the plants once zooming no longer separates them. Plants in one place are
  never split between two marks. A letter stands at a corner of its mark that covers no other plant.
- The line under the map explains every sign it has drawn in the view that is open, and no others.
- A fact known only to the country shades the country. It is never a dot.
- Colour always comes with a shape or a word: the FDA result and the tariff treatment are both.
- One trial, or one medicine's trials, can be picked. The map then draws that one's towns and turns
  to keep most of them in sight.
- Changing the view leaves the globe where the reader turned it, unless the view's three heaviest
  places are all behind it. Then it turns to them. Sales and staff always shows its largest share.
- A country's name stands on the country. Where plants crowd it, the largest names stand further out
  with a line back. A place too near the rim to be named is listed above the globe, "Out of view".
- Dots shrink with the map, so a small window does not run them together. The key's circles are the
  size the map draws.
- The line of time leads with the plant where the news is another company's: "Bloomington: FDA rejected
  Zynyz in lung cancer" on the page of anyone else whose medicine is filled there.
- No name or sentence ends in dots for lack of room. A name takes a second line, a paragraph stops at
  the end of a sentence, a list says how many more there are, and a heading's note leaves. Only a
  trial's registered title is cut, after two lines, and it stands whole on hover and on its own page.
- Every fact has its rating, and the rating opens its date, its words and a link to its source.
- The foot of the frame credits the open data that is drawn: GeoNames for the towns, Natural Earth
  for the outlines, and Taiwan's FDA, Singapore's HSA and New Zealand's Medsafe where their
  registers name a plant.

## How it is built

- `backend/footprint.py` reads the registers with the book's revenue, catalysts and last valuation.
  Two routes serve it: `GET /companies/{ticker}/footprint` and `GET /sites/{site_id}`, both with
  `as_of`. `footprint_words.py` writes each view's sentence from the same figures, `footprint_views.py`
  says which views a company has, `footprint_chain.py` works out each medicine's chain and
  `footprint_peers.py` the strips.
- `response_cache` leaves both routes out: they read files the cache's stamp does not cover, and
  answer in under a second. The 76 companies' figures behind the peer strips take about three seconds.
  They are read once and kept until a new day, a refresh or a change to a register.
- `backend/footprint_check.py` refuses a register that breaks a rule, and
  `backend/tests/test_footprint.py` runs it on the committed files.
- `frontend/footprint_page.py` is the Streamlit side. The frame is `frontend/components/footprint/`, one
  style sheet in the terminal's own colours and a script for each part:
  - What is known, with no page in it: `core.js` for sites, `trials.js`, `people.js`, `chain.js` for a
    medicine's way, and `digest.js` for the shares the panels have in common. `views.js` puts them into
    one scene, so that the map, its key and the table can never tell different stories.
  - What is drawn: `tiles.js`, `reads.js`, `peers.js`, `globe.js`, `table.js`, `legend.js`, `tip.js`,
    `panels.js` with `evidence.js` for the right-hand column, `card.js` for one plant or medicine,
    `chain_view.js` for the supply chain, `strip.js` for the time line and `notes.js` for what opens
    under the map. `sheet.js`, `sheet_trials.js` and `sheet_people.js` write the fact sheets from
    `pieces.js`, and `fold.js` keeps them to their room.
  - `shell.js` holds what the reader has chosen and lays the page out.
- `backend/footprint_places.py` holds the countries and the regions companies report by.
  `middles.js` holds where each country's name goes, and a test works it out again from the outlines.
- The tests under `frontend/tests/footprint/` run with `node --test`. `paper.js` stands in for the
  browser's document, so what a reader would see is tested without one. `node real_pages.js FILE` takes
  real pages saved as one JSON file, opens every view, filter, plant, medicine, trial, country and
  centre in them, and prints what breaks a rule of the page.
- Trial sites come from two registers (`backend/footprint_registry.py`), counted by
  `backend/footprint_trials.py`. AstraZeneca's page is the largest, at 1.5 MB with 3,500 towns.
- The maps are D3, topojson and the Natural Earth outlines, all vendored. The frame loads nothing
  from the network, and what the reader clicks goes nowhere but back to the page.

## Left out on purpose

Staff by city, climate or political scores of our own, property values and tax by country. The first
is rarely published, the next would be guesses, and the last belongs with the financials. Shipping
routes are left out too: the supply chain gives the order of the steps and never a journey. Clinics
outside the US are not on file, because the lists found there name hospitals for a kind of therapy and
not for one product.

## How it is kept current

- **Trial sites** are read by the daily refresh, for the trials whose record has changed
  (`fetchers/trial_sites_ctgov.py`, `docs/feed_health.md`).
- **The rest is read by hand**, because each needs judgement or turns programs away. What to read, and
  when, is worked out by `backend/footprint_upkeep.py` and `footprint/upkeep.csv`. The company's page
  lists what its newer filings say about its plants and its records do not, as "newer items" at the foot
  of the map, each line a link to the filing. The API's `/book/data` counts the companies whose site
  records are current, with what is due behind it. No page draws that since the Universe tab became the
  Overview alone.
- **A line there is something to read and never a fact on the map.** It waits behind a button, with the
  day the records were read.
- **Plant changes join the terminal's change feed** (`footprint.for_feed`, `/changes`): a warning
  letter, an inspection FDA classed as official action indicated, a rejection, a project announced, an
  opening or a closure, over the last 120 days. Trouble with FDA goes to every company at the plant,
  high where it runs the plant or has a medicine made there. A rejection, a project or a change goes
  to the company named on it.
- The route adds them and `whatchanged.build_feed` does not, so nothing a value is made from can read
  them. The route's answer is held against the book's stamp, which these files do not move, so an edit
  here reaches the feed when the book next changes, the next morning at the latest. The tab itself is
  not held and shows it at once.
