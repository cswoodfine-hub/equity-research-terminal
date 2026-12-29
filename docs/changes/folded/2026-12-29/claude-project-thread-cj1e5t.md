# claude/project-thread-cj1e5t: the Trading tab opens on opportunities

For `CLAUDE.md`, with the notes on the frontend and the desk tools. Label: facts. No value moves: no module
a valuation reads changes and nothing is written to the book. Four rows are added to `data/signals.csv`, which
no valuation reads, so the cache's stamp and `inputs_fingerprint` move once and every value is worked out
again to the same figure.

- **`backend/opportunities.py`, `GET /trading/opportunities`**: five yes or no steps from every covered company
  to a buying or selling opportunity (a big move against the sector, news that day, a value the audit lets a
  page rate, the price 15% from it today and before the news, a move larger than all the book carries for the
  drug named). It reads values from the response cache and works none out. Built before every value it needs is
  warm, it says `complete: false`, is not cached, and the board asks again. It is a screen, not advice, and
  changes no value or rating.
- **The value before the news is the first call recorded on a price day.** `model_calls` can hold two calls on
  one price: Gilead's on 2026-12-21's price was made again on the 23rd, after an approval on the 22nd, at 138
  against 147. Anything that asks what the book thought before an event must take the first.
- **`GET /trading/record`** measures the funnel's rules through `signal_test`. All four are on the register,
  written before any result was seen. `news_fall` and `news_rise` are dropped (282 and 321 events since 2021,
  42% against a placebo's 44%, 59% against 57%); the two that add our value have 3 measured cases each and
  stay registered.
- **`GET /trading/universe`**: a year of closes for every company on one calendar, with figures read from the
  comps valuation and the screen. `strategy.lab_rows` now also returns `best`, each company's twelve closest
  pairs. All three routes are warmed late (`LATE_GLOBAL_READS`).
- **`frontend/components/tradingboard/`, `trading_tab_page.py`, `trading_tab_view.py`**: the whole tab in one
  frame (`docs/design/trading-tab.md`, last section). A board is a tree of rows and columns, kept beside the old
  list of panels in the same store (`desk_layout.clean_tree`), so older saved boards still open.
- **A new panel** is an entry in `trading_tab_view.PANELS`, a function of the same name in `panels.js` or
  `opportunities.js`, and, unless it is in `UNNAMED`, a name in `desk_chat.ON_SCREEN`. Tests hold the three
  together. An id may not contain "position", "portfolio" or "holding".
- **The page it replaced stands behind it**: `ER_TRADING_BOARD=0`, a past date set in the sidebar, or where the
  funnel or the universe read cannot be had. The board has no panel on the reader's own account.
- **Checked** on the published book of 2026-12-29 in the Mac's environment (Python 3.9, Streamlit 1.50) and on
  Streamlit 1.68: all 76 companies on every board at 1024x768, 1130x900, 1180x820, 1280x720, 1440x900 and
  1710x1010, nothing overflowing, cut off or in error; the page itself scrolls neither way. The whole suite in
  the Mac's environment: 7,638 passed and 6 failed, the same 6 as on `main` at e5c85aa with the same book.
- **No value moves.** Of the 118 modules reached from `forecast_view`, `fair_value`, `assumptions` and
  `forecast`, one changes: `response_cache`, by three paths added to the list it warms.
- **On the 2026-12-28 close** the funnel runs 76, 40, 23, 9, 2, 2: Bristol Myers Squibb a buying opportunity
  and Biogen a selling one.
- **Our 12-month target on the price chart** is green above the price and red below it (`panels.aimInk`), the
  rule the other pages take from pull request 148; the price's own line is grey, so the two never look alike.
  Checked on a merge of the two branches: the page fits at 1440x900, 1130x900, 1180x820 and 1280x720.
