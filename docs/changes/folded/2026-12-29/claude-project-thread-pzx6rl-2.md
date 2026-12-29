# claude/project-thread-pzx6rl: the Holdings tab on one screen

For `CLAUDE.md`, with the notes on the frontend. Label: facts. Display only: nothing that values a
company changes and nothing under `data/`, so all 76 values are the same before and after. The passcode in
front of the tab came first, in #137.

- **The tab is one screen** (`frontend/components/holdingsboard`, contract in `docs/design/holdings.md`), in the
  style of the Universe board: the trades from the terminal first, the account against the S&P 500 and PPH, a map
  of the holdings, a row a holding, what Novatalis covers with the results ahead in pounds for the holding, where
  the gain came from and the themes. A holding or a trade opens as a card over the window.
- **One read feeds it**, `GET /portfolio/board` (`backend/holdings_board.py`). It joins the reads the tab had and
  uses the daily closes `portfolio_history.build` has just fetched, so Yahoo is asked for no listing twice. It
  writes nothing and is under `/portfolio/`, which `response_cache` never keeps.
- **Hide £** turns every amount into a share of the account.
- **The tab is a fragment.** The passcode and the Lock button run this tab alone; on Streamlit 1.50 they
  otherwise wait for every tab to be drawn again.
- `ER_HOLDINGS_BOARD=0` brings the older page back, and it stands in by itself where the read fails.
- The repository is public: fixtures are made up, and no holding or amount is in it.
