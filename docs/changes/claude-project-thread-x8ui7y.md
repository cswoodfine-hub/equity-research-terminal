# claude/project-thread-x8ui7y: the Forecast tab on one screen, and an asset card over it

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/`
but its tests changes and nothing under `data/`, so all 76 companies are valued by the same code on the
same inputs before and after. The one write the page can make is the assumption editor it already had.

- **`frontend/components/forecasttab/`: one frame, the company and a card** (`docs/design/forecast-tab.md`).
  `core.js` is the arithmetic and the words with no DOM, `panels.js` the page, `card.js` the asset's card,
  `frame.js` the Streamlit protocol and the height (the Universe board's, less its view switch).
- **One builder, pure.** `forecast_tab_view.board` makes the page from the forecast board, fair value,
  street, breakpoints, development, verdict, Medicare prices and catalysts; `asset` makes the card from the
  asset's forecast, verdict, cash profile, two sensitivity grids and change log. The bands, the value steps
  and the "what the price needs" rows come from `forecast_board_view`, as before.
- **The page is fixed to the window** (the owner's rule for every tab, 2026-12-29). `frame.fit` sizes the
  type from the room there is, so a small window gets a smaller page and never a scroll; the frame marks
  itself `data-fixed` and `theme.py` holds `stMain` still while that frame's tab is the open one. A phone
  (under 600px) is the one window that still stacks and scrolls.
- **What the page asks is a value it hands back**, acted on once by its `nonce` (`forecast_tab_page._act`):
  a card, a moved slider, an edit, a workbook, the peers, an older card, or the reads still to come. `stamp`
  is a hash of the page, so a card or a slider leaves the page as the reader has it.
- **Nothing waits for the slowest read.** The page is drawn after four seconds with whatever has answered and
  a card after 1.5; the frame then asks again, a little later each time, until all is in. An answer the API
  gives from before the book moved (`x-cache: stale`) is shown and asked for again, never held.
- **On Streamlit 1.50 the tab waits for the tabs before it on a first load**, as every tab there does. With
  the API warm a card opens in about a third of a second.
- **The page it replaced stands behind it.** `ER_FORECAST_PAGE=0` draws it, and it is drawn where there is no
  company forecast or this page cannot be built. `test_forecast_tab_ui.py` and the asset-card tests in
  `test_gates_ui.py` and `test_forecast_medicare_layer_ui.py` test that page.
- **Errors in the reads, not fixed here.** The page words or works round the first four; the reads stand.
  - This year's sales leave out products whose forecast opens next year ($12.2bn for Lilly in 2026).
  - Casgevy is $9.41 a share on CRISPR's page and $14.11 on its own, which uses Vertex's 60%.
  - `/cash-profile` counts a forecast that shows past years from the first of them, so Casgevy's cash starts
    two years early.
  - Gates dated in the past are still the next event for VX-880, Ixo-vec and Eltrekibart.
  - CRISPR's 2025 bar is all of Casgevy's sales, which Vertex books.
  - Kalydeco's and Orkambi's verdicts fail with an error.
  - Lilly's 2026 earnings guidance on file is August's, not October's.
