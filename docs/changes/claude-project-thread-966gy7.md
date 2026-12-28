# claude/project-thread-966gy7: Key insights at the original's density

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: only files under
`frontend/`, `docs/` and `backend/tests/` change, none under `data/` or the backend's own modules.

- **Key insights** (`docs/design/key-insights.md`, R6) is back to three columns with every section in
  view: the call, twelve figures and the note over the readouts; the graph over the assets, marketed and
  pipeline together; the value, the peers, the expiries and the deals; and the news along the foot. The
  tabs are gone. Type is 11 to 15px with the window (`frame.js`, `scale`), where it was 13 to 19, and the
  Price tab shares it.
- `insights_view.figures` replaces `six`: our value today, the range, the audit tier, the analysts'
  target, the multiple and the year, then the day, the market cap, sales, and the counts of drugs.
- `heights()` in `insights.js` shares out each column. A panel's rows follow from the height it is given,
  so a change to a panel's padding or heading needs `HEAD` and `tight` changed with it.
- An asset's card printed its next gate as the record it came in (`{'label': 'FDA decision', 'month':
  ''}`). It now reads "FDA decision", with the month where there is one (`ki_cards._gate`).
