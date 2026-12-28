# claude/project-thread-nw47rn: the Universe tab on one screen, and a company card over it

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/`
but its tests changes and nothing under `data/`, so all 76 companies are valued by the same code on the
same inputs before and after. The page only reads: every request it makes is a GET the API already served.

- **`frontend/components/universeboard/`: one frame, the group and a card.** The overview of the Universe
  tab for big pharma, biotech, and cell and gene (`docs/design/universe-board.md`). It fills the window and
  never scrolls down to 1000px wide; narrower, the panels stack. `core.js` is the arithmetic with no DOM,
  `panels.js` the board, `card.js` the company card, `frame.js` the Streamlit protocol and the height.
- **Two builders, both pure.** `universe_board_view.board` makes the board from `/universe/command`, each
  company's `/catalysts/stakes` and `/runway`. `company_card_view.card` makes a card from the company's
  verdict, forecast, revenue, financials, runway and revenue at risk, read when the card is opened. Neither
  works out a value: the bridge's last part ("Central costs, tax") is what the filed parts leave of
  `equity_per_share`, and pipeline sales are the forecast's at the asset's own odds.
- **A click is a value the frame hands back**: `{"card": ticker, "nonce": ...}`, acted on once. `stamp` is
  a hash of the board, so a rerun that brings a card leaves the board as the reader has it.
- **A card opened during the page's first load waits for that load.** On Streamlit 1.50 every tab is drawn
  before a fragment may run. The card opens at once with what the board holds (price, targets, readouts)
  and its other panels fill when the load ends. After it, 0.4 to 0.5 seconds with the API warm.
- **The page it replaced stands behind it.** `ER_UNIVERSE_BOARD=0` draws it, and it is drawn where a board
  cannot be built, with the reason in the log. `test_universe_tab_ui.py` tests that page.
- **"Cheap to expensive" after a live update.** The strip reads `/universe/command`, which values each
  company on the live book. After an update the API can first answer with its saved copy: Bayer was shown at
  -86.4%, the last recorded call, against about -16% on the updated book. The page asks past a stale copy
  and, while the group is still being valued, asks again every 15 seconds and says how many are ready.
- **Errors in the reads, not fixed here.** The board leaves the first out and words the next two; the rows
  behind them stand.
  - AstraZeneca's $10.1bn for Rhythm is filed as Novo Nordisk's deal (a misread headline, `deals`).
  - Amgen and Soufflé holds a total of $200m under an upfront of $500m.
  - Registry titles read as drug names ("Also known as DYNE-251)", "Randomized Clinical").
  - Novo's obesity decision is still dated 31 December, though Glemway was approved on 17 December.
  - Vaxcyte's VAX-31 readout carries odds of 100%, so success adds nothing.
