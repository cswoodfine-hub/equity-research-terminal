# Holdings tab, as built

The user's own Trading 212 account beside the model, 29 Dec 2026 (`frontend/components/holdingsboard`). The user asked for the style of the Universe and Key insights pages, built on the original: its structure, colours and small type, more information, one screen without scrolling. The passcode comes first (`frontend/holdings_lock.py`): until it is given the tab asks the API for nothing.

## Layout

One line of figures, then five panels and a strip, filling the window from 980px wide. Type runs from 11 to 15px with the window; a narrower window stacks the panels.

| Panel | Holds |
|---|---|
| Top line | account value, what it made, the same money in the S&P 500 and in PPH, cash, how concentrated it is, how much Novatalis covers |
| Trades from the terminal | each trade placed or wanted, its reason, its price since, and PPH over the same days; first, because the user asked for that |
| Account | the account against the S&P 500 and PPH from 100, or in pounds against what was put in, with money in and out marked |
| What you hold | a map by size, coloured by return, by return against the S&P 500, or by the week |
| Holdings | a row a holding: price since bought, weight, value, gain, return, the S&P 500 over the same days, the week |
| Covered by Novatalis | the price, our 12-month value and the analysts on one line over our range, then the results ahead and what each does to the holding |
| Where the gain came from | price, currency, dividends, sales and fees, adding up to what was made |
| By theme | the share of the account in each theme; pressing one picks it out above |

A holding opens as a card over the whole window: its price since it was bought, what made the gain, and for a covered company the results that matter, the week's changes and the holding's worth at each value. A trade opens the same way.

## Rules

- Every figure is Trading 212's, the price series' or the model's recorded call. The page compares and draws; it values nothing and advises nothing.
- One read, `GET /portfolio/board` (`backend/holdings_board.py`), never cached by the API. A part that fails is left out and said to be missing; where the whole read fails the page this replaced is drawn. `ER_HOLDINGS_BOARD=0` brings that page back.
- Hide £ turns every amount into a share of the account. No amount is left on the page.
- Our value is labelled "Novatalis", with the call the reliability tier allows and the tier beside it.
- A covered company is set against the price its call was recorded at, in dollars. The holding's worth at our value is its worth today moved by the same percentage.
- A target far off the price is drawn at the edge as an arrow with its percentage, so that it does not flatten the price line.
- A holding shows the ticker it trades under now, and its card names the old one Trading 212 still lists.
- A missing figure is said to be missing.
- The tab runs as a fragment, so the passcode and the Lock button draw this tab again and not the whole app. The board tells Python now and then that it is in use, or the passcode would lock it under the reader.

## Known limits

- The S&P 500 beside a holding counts from its first purchase, so it is approximate where shares were added later.
- The S&P 500 and PPH are price only; the account includes dividends.
- The trades come from the journal on the Mac. An order placed later and not written there is in the account and not in the trade.

## Tests

`backend/tests/test_holdings_board.py` builds the read on a made-up account and runs the frame's own tests on it. `backend/tests/test_holdings_board_page.py` holds the lock, the fallback and what the board says back. The repository is public: no real holding or amount goes into a fixture.
