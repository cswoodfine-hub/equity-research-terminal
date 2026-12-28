# claude/project-thread-966gy7: Key insights and Price, each one screen

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: `company_verdict` for
all 76 companies is the same to the last digit on this branch and on `cc09f3e`, read off one copy of the
book published on 2026-12-28. The engine fingerprint moves, because files under `backend/` do.

- **`frontend/components/companypage/`: one frame, two pages.** Key insights (`insights.js`) and Price
  (`price.js`) are drawn by one component in the page's own colours. `frame.js` is what both share: the
  Streamlit protocol, the height, the side panel. `core.js` is the arithmetic, with no DOM, tested by
  `node --test` (`frontend/tests/companypage`, run by `test_companypage_js.py`). Each fills the window and
  never scrolls down to 1000px wide; narrower, the panels stack.
- **Key insights** (`docs/design/key-insights.md`, R5). The call, six figures and the morning note in one
  panel; the price or the sales forecast beside it; key assets with value, sales and peak sales in the row;
  what comes next with the odds and what a share gains or loses; and a panel of tabs (events, value, peers,
  exclusivity, deals, news). Each list shows the rows it has room for and the rest open beside the page.
  - `frontend/insights_view.py` builds what it is given. It picks and words figures the tab's own builders
    worked out (`_ki_call`, `_ki_key_assets`, `_ki_bridge`, `_ki_expiries`, all kept), and computes no
    value. The old markup builders are gone.
  - The first screen says nothing about how the model's value has moved. The recorded values are on the
    Price tab, off until asked for.
  - A drug's next readout is the soonest the page's own calendar expects. The registry goes on dating a
    study that has read out (VDPHL01's said December 2026 with its result announced in November).
  - A priced readout is dated by the catalyst's own best date, at its precision: the company's words where
    it has given any ("H1 2027", linked to the page that says so), else the registry's month. The Catalysts
    tab's context (`comps-context`) still carries the registry's date alone: Datroway's NCT05687266 is
    November 2027 there and the first half of 2027 in AstraZeneca's own appendix.
  - A read that takes over 8 seconds does not hold the page: it is drawn without it and the frame asks
    again (`{want: "all"}`, up to 120 seconds). A panel whose read failed says so.
- **Price** (`price_tab_view.py`, `price_tab_page.py`). Candles and volume on arrival, nothing else on.
  Line view; time frames from 5 minutes to a month; ranges from a day to ten years; scroll to zoom, drag to
  pan. Off until switched on: events, our fair value as recorded, the Novatalis and analysts' 12-month
  targets, the sector. The live read is the one it had: it writes nothing.
  - Drawings (lines, levels, boxes, pen, notes, measured moves) are saved by company through
    `/desk/drawings/{ticker}` to `backend/cache/price_drawings.json` (`chart_drawings.py`), outside `data/`
    and the database, so a save moves no stamp.
- **Three reads of the book, display only** (`chart_reads.py`): `/companies/{t}/price-events` (approvals,
  refusals, readouts, deals, results and lapsed exclusivity, each with its words and source),
  `/companies/{t}/sales-to-date` (the newest quarters of a product with no recent full year, named, never
  filled) and `/benchmarks/{symbol}/closes`.
- **Known and not fixed here.** The note's "points ahead of the sector" sets a price-only share return
  against a sector return with dividends (`comps.relative_performance`): Lilly reads 7 points over a year,
  about 9 with both price only. The graph's sector figure is price only on both sides, so the two differ.
