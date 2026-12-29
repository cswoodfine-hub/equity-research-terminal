# Financials tab

As built 2026-12-29, from the mock-up Charles approved that day. The question it answers: what did the
company report, what moved it, and what does it have in the bank. It is what the company filed, set beside
what analysts and the company itself expected. No valuation figure is on it.

## The page

One screen with no scrolling down to 1000px wide; narrower, the panels stack. One frame,
`frontend/components/financials/`, fills the window under the tabs.

| Panel | What it says | Where it comes from |
| --- | --- | --- |
| The report | The verdict in words, then eight figures, each with its last twelve periods and its change on the year | `/report`, `/statements`, `/cashflow`; `/runway` for a clinical company |
| The business, period by period | The chart over the open statement, on one time axis. Three views (revenue to profit, growth and margin, where the cash went), three statements, three lenses. A row pressed is drawn above | `/statements` |
| What drove sales | Each product's newest period, its change and what it added; "Everything else" makes the list add to reported revenue | `/financials-tab`, from `asset_revenue` |
| What drove profit | The change in net income on a year, a line at a time | `/statements` |
| Readouts the cash pays for | Only for a company with no sales | `/runway` |
| How it landed | Four reports: EPS against the analysts' figure, the share's day; then guidance raised, cut, held or not re-read | `/report` |
| The year so far | Revenue to date against last year and against guidance, and what guidance leaves for the rest | `/financials-tab` |
| What the cash reaches | In its place for a clinical company: cash run down at the last year's burn, with the readouts on the line | `/runway` |
| Cash and debt | EBITDA, free cash flow, net debt, and twelve periods of cash over debt | `/cashflow`, `/statements` |
| Against the group | Where the company ranks on seven measures (five for a clinical company) | `/financials-tab` |

## Rules it keeps

- **Quarters and Years switch the whole page.** Both bases are sent at the start, so nothing is asked
  again. A filer with only one basis has the other greyed out, with the reason on hover.
- **Parts add up.** The profit bridge ends on the reported change exactly, with "Everything else" for what the
  filed lines leave. The product list adds to reported revenue; where the products on file pass
  reported revenue (a partner's sales, another currency) no such row is drawn.
- **Net debt has one meaning**: total debt less the cash the terminal counts, which takes in investments
  the company can sell. The statement's own row left those out for 32 companies, so two figures stood on one
  page. Where a past balance sheet cannot rebuild today's figure, only the latest point is drawn.
- **A figure not on file is a dash or says so.** "No Q3 25" beside a product means the year before is not
  on file. A loss is never given a growth rate: it widens, narrows or turns.
- **A rank says where, not whether it is good.** The group is the companies on the same engine at the same
  stage. Amounts of money are ranked between dollar filers only.
- **Worked-out figures are in italics.** A fourth quarter is the year less nine months. Cash flow columns run
  from the start of the year, as a 10-Q files them, and the name of each column says so.
- **A period's name opens its filing**, the first 10-Q, 10-K or 20-F after its end, and only an https link.
- **A read that fails costs its own panel** and is named at the top of the page.

## Code

`backend/financials_tab.py` makes the one new read, `GET /companies/{ticker}/financials-tab`.
`frontend/financials_tab_page.py` asks for everything at once, `financials_tab_view.py` is the pure builder,
and the frame's `core.js` is the arithmetic, `panels.js` the panels, `main.js` the clicks and the fitting.
The page it replaced is `_financials_before` in `streamlit_app.py`: `ER_FINANCIALS_PAGE=0` draws it, and it
is drawn where the statements cannot be read.
