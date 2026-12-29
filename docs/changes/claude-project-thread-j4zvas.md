# claude/project-thread-j4zvas: the Financials tab on one screen

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: no module a valuation reads
changes, nothing under `data/` changes and nothing is written, so all 76 companies are valued by the same
code on the same inputs before and after.

- **`frontend/components/financials/`: one frame, the whole tab** (`docs/design/financials-tab.md`). The
  chart and the statements share one time axis, Quarters or Years switches the page, and what drove sales,
  what drove profit, the year so far, cash against debt and the company's place in its group are panels
  beside them. A clinical company gets its burn, runway and the readouts its cash pays for instead.
- **`backend/financials_tab.py`, `GET /companies/{ticker}/financials-tab`**: products by period, the year
  so far, the filing behind each period, the guidance readings, analysts' EPS and the group. It reads the
  book and writes nothing. Analysts' EPS comes from `consensus.latest`, not `/street`, which works out the
  company's whole forecast to answer (5.4 seconds for Lilly) and would hold the tab for it.
- **A full year's product row carries no `period_end`** (`asset_revenue`, `period` FY). Match it on
  `fiscal_year`.
- **Net debt on the page** counts the investments a company can sell, as `/cashflow` does. The statement
  row does not, and differed from it for 32 companies. The page redraws the row; `/statements` is as it was.
- **The page it replaced stands behind it**: `ER_FINANCIALS_PAGE=0`, or where neither basis of the
  statements can be read. It is `_financials_before` in `streamlit_app.py`, moved and otherwise unchanged.
- **Checked** on the published book of 2026-12-29: 30,466 statement and product figures given to the frame
  against the rows they came from, none different; all 76 companies in both bases at 1280x720, 1366x768,
  1440x790, 1512x860 and 1920x1080, none scrolling.
- **A test that passed by accident.** `test_the_catalysts_tab_prices_the_casgevy_readout` looked for "0.95" and
  "0.40" anywhere on the page. It had been finding a font size in the stylesheet and a figure in the old
  Financials table. It now reads the Catalysts tab's own read and the fork that prints both legs.
- **Errors in the data found on the way, not fixed here.**
  - Novo Nordisk's SG&A holds administrative costs only (DKK 6.0bn in 2025). Its selling costs appear to sit in
    other operating costs (DKK 64.6bn).
  - Novo Nordisk's EPS and share count before 2021 are not restated for its share split.
  - Exelixis's quarters are named a year ahead: the quarter to 2 October 2026 reads "Q3 27".
  - Sanofi has no 2015 year and only R&D for 2013 and 2014, and no depreciation, so no EBITDA.
  - AstraZeneca has no net income or EPS for the first half of 2026.
  - Bayer has two years of accounts on file and Roche one, neither with interim revenue.
  - Product sales a year before are missing for AstraZeneca, Sanofi and Novo Nordisk, so growth by product
    cannot be shown for them.
  - Lilly's 2026 EPS guidance reads "not re-read" at $36.00 while the sentence stored from the 29 October
    release gives $35.00 to $36.00.
