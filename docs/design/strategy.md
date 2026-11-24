# The Strategy page

The middle of the engine dial. Agreed with the user on 2026-11-24.

## What it is for

One page across all three engines that frames the book's reads by theme and by horizon:

- **Growth.** Who grows revenue, the book's value against the price, whose results the
  book has just read.
- **Catalysts and volatility.** The priced gates ahead, each with the change in the book's
  value per share if it passes or fails, ranked by that swing against the price.
- **Buyouts.** Acquisitions announced and reported, deals agreed and not completed, and
  the procurement lab.

Three horizons, as the user set them: **day** (the next five sessions, and the week behind
for what has happened), **swing** (two to twelve weeks ahead, 90 days behind) and
**growth** (past twelve weeks ahead, five years behind). Risk is a separate factor on
every row, not a horizon: high where a gate carries a fifth or more of the book's value,
or under 12 months of cash, or volatility of 60% a year or more; low where none of those
holds, the company generates cash or has 24 months of it, and volatility is under 30%;
medium otherwise. A fact the book does not hold is named as unknown and never makes a
name low.

## The layout

Revised with the user the same day: the page reads like an engine's pages. Day, Swing and
Growth are the tabs along the top, where an engine has Universe and Key insights; risk
and engine are filters above them, shared by all three. Each tab leads with a price chart
(the Trading tab's own price panel, `trading_page._price`), empty until a stock is chosen
from the picker above it or by clicking any ticker in that tab's lists, which opens
`?engine=strategy&h=<tab>&pick=<ticker>`. The Ask box sits beside the chart, as on the
Trading tab, told that tab's horizon. Under the chart: the three themes at that horizon,
size and exit (the chosen stock's gates offered first), and on the Growth tab the
procurement lab.

## The rule it is built under

Research, not advice. The page frames the book's reads. It does not issue buy, sell,
size or exit instructions. Size and exit are the book's own arithmetic for a sum the
reader types: shares at the price the last refresh recorded, and the change in the book's
value of those shares at each leg of the chosen gate. That is not a price forecast, and
the page says so where it shows it.

Every view carries the signal register's verdict (`/signals`, `data/signals.csv`) and the
model's record against the street (`call_log.score`, what `lens_track_record` reads).
On 2026-11-24 no signal had passed, the model's one-month information coefficient was
-0.15 against the street's +0.25, and the Phase 3 odds had not ranked outcomes. So the
page calls nothing an edge, and the day view carries that most.

## The procurement lab

The user's words: a tool for business development at a pharma company, to work out which
biotechs are the likeliest strategic acquisitions and by whom, with aligned research.

The book cannot give a probability of a bid without a measured rule, so the lab counts
six stated conditions for every small or mid-cap target (under $10bn, outside big pharma)
against every big pharma acquirer:

| Condition | Holds when |
|---|---|
| area | the acquirer has a marketed or Phase 2 or later asset in the target's lead area (`disease_areas.index`) |
| platform | both run assets in one modality theme (`themes_view`) |
| bought there | the acquirer announced an acquisition in that area inside five years (`deals`, area by `therapeutic_areas.classify`) |
| needs | a fifth or more of the acquirer's revenue loses exclusivity inside five years (`/screen`) |
| affordable | the target is worth a tenth of the acquirer or less (`/comps` market values) |
| late | the target's lead asset is in Phase 3, filed or marketed |

The target's lead asset is its furthest-advanced active asset, the book's per-share value
breaking a tie, placed in an area by `product_areas.area_for`. A condition the book cannot
judge is unknown and not counted. The rule ("four or more of the six") is registered in
`data/signals.csv` as `takeover_fit`, written first, status registered, and not measured:
the companies already bought have left the book, so a test needs names outside it, dated
as they stood before each bid.

## How it stays current

- `GET /strategy` is held by the response cache against the database's stamp, so it is
  fresh after the refresh and after any watch pass that writes. `strategy.inputs_for`
  holds the inputs in memory against the database's modification time, so a change of
  filter costs milliseconds, not the three seconds of a full read.
- The page's themes are a fragment that re-reads every five minutes, and the page shows the
  watch's last pass.
- `lens_strategy` and `lens_procurement` read the same routes, so the Ask box and any MCP
  client see what the page shows. The page's Ask box is told the horizon and filters, as
  words `desk_chat.strategy_line` checks against its own list, and never a figure.
- The three themes are also panels on the Trading board (group "Strategy"), each for the
  panel's company at all three horizons, through the board's own registry.

## Routes

| Route | Returns |
|---|---|
| `GET /strategy?horizon=&risk=&engine=&ticker=` | the three themes at one horizon, filtered, with the standing lines |
| `GET /strategy/lab?target=&acquirer=&max_cap_bn=` | target and acquirer pairs with the conditions that hold |
| `GET /strategy/size?catalyst_id=&size=&exit_by=` | the size and exit arithmetic for one priced gate |

## What was built

- `backend/strategy.py`, the three routes in `main.py`, `/strategy` reads in the cache's
  warm list, `takeover_fit` in `data/signals.csv`.
- `mcp_tools.lens_strategy`, `mcp_tools.lens_procurement`; `desk_chat.strategy_line` and
  the board's three panel names in `ON_SCREEN`; `AskIn.strategy`.
- `frontend/strategy_view.py` (pure), `frontend/strategy_page.py`, `charts.swing_bars`,
  the `.sg-` styles, the hub as a fourth target in `components/enginepick`.
- Tests: `test_strategy.py`, `test_strategy_view.py`, and cases in `test_desk_chat.py`
  and `test_mcp_tools.py`.

## Known gaps

- The deals reader names counterparties loosely ("Austin" for Austin's Ollin Biosciences,
  "Billion Takeover" from a headline), and `deals.is_party` accepts them. The page groups
  one buyer's same-day headlines into one row naming every party; the reader itself is
  not fixed here.
- Growth's swing view uses dated catalysts only. The book holds no results calendar, so
  "results due inside twelve weeks" cannot be asked.
- A revenue of $100m or more is the floor for ranking growth. IPSC shows +1,557% on
  $109m, which is the screen's figure and a collaboration payment, not a business
  growing at that rate.
- The model's twelve-month value gap is from its last recorded call, which covers 51
  companies; the rest show as not valued.
