# Portfolio tab

As built 2026-12-29, from the mock-up Charles approved that day after five rounds. The question it answers:
what does the company sell, what is it developing, and how does one take over from the other. Every figure is
one the terminal already works out; nothing is computed here that moves a value.

## The page

Two sides, Marketed and Pipeline, each fixed to the window: the page never scrolls, up or sideways, at any
size (Charles, 2026-12-29). Where the window is too small for every panel at once, under 1000px wide or with
under 500px below the tabs, it shows one panel at a time with a picker. The long lists scroll inside their own
panels, as Charles asked the same day. One frame, `frontend/components/portfolio/`. A company opens on the side that holds more of its value,
and the reader's own choice holds from company to company.

| Panel | What it says | Where it comes from |
| --- | --- | --- |
| The strip | Products valued, revenue, value a share, peak, share losing protection by 2031, next to open, reliability tier; Sources says where each panel comes from | `/verdict`, `/approvals`, `/revenue`, `/fair-value?rating_only=true` |
| Sales build | Every product, reported then forecast, with the pipeline on top. Loads as waves, bars are the option. The ring and table beside it follow the year pointed at | `/revenue`, `/verdict` |
| Products | One scrolling block of cards: sales now, value a share, the line into the forecast, copies filed or selling, Medicare price | the approvals, patents and Medicare reads |
| Loss of exclusivity | A table, soonest first: the date and what sets it. Detail opens every product | the date the forecast uses, else the register's |
| Medicare demand, Access | Every product, scrolling; the "Typical Part D brand" line stays in view | the CMS files and RxNorm, with NLM's statement |
| Pipeline map | Area by phase; the compounds worth most are named, "+N" lists the rest | `/programmes`, `/verdict` |
| Filling the gap | Marketed sales against pipeline sales, year by year | `/verdict` |
| Road to market | Each compound's readout and earliest approval, soonest first | `/programmes`, `/trials` |
| Compounds | One scrolling block: the phase strip and one large odds figure, green from 70%, amber from 40%, red under | `/verdict` |

A drug pressed anywhere opens as one card over the page, with only Close.

## Rules it keeps

- **Dollars throughout.** A filer in another currency is turned at the rate its company value uses; the Sales
  build's heading and the Sources drawer give the rate and its day.
- **The company's own share.** Where a drug is partnered the page carries the company's part on both sides of
  the forecast, and the card gives the whole drug's peak beside it.
- **The build adds up.** Reported years add to the company's reported revenue, with "Not split out" for what
  the filing gives to no product. Forecast years add to the products and the pipeline drawn.
- **A drug the terminal leaves out of the company total is marked** "not in the total" and is in no sum.
- **The charts stop in the last year every forecast reaches** (2035 for 24 companies), or in 2036, so a line that ends is never
  read as a fall.
- **A date the forecast chose is said to be ours.** Where no register dates a product, the year reads "year
  used in our forecast".
- **A product approved since is not a compound too.** An asset the forecast treats as marketed is on that side only.
- **Nothing missing becomes a nought.** A read that fails is named on the strip and costs its own part.

## Code

`frontend/portfolio_tab_page.py` asks for the eighteen reads at once, draws when the main ones are in and at
most four seconds later, and fills in the rest; `portfolio_tab_view.py` is the pure builder. In the frame,
`state.js` holds the reader's choices, `core.js` the arithmetic, `charts.js` the drawings, `panels.js` the
panels, `sheets.js` the cards and tables, `main.js` the clicks. The older tab stays in `streamlit_app.py`:
`ER_PORTFOLIO_PAGE=0` draws it, and it is drawn where neither products nor programmes can be read.
