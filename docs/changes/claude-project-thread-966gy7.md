# claude/project-thread-966gy7: Key insights at the original's density

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: only files under
`frontend/`, `docs/` and `backend/tests/` change, none under `data/` or the backend's own modules.

- **Key insights** (`docs/design/key-insights.md`, R6) is back to three columns with every section in
  view: the call, twelve figures and the note over the readouts; the graph over the assets, marketed and
  pipeline together, with the news between them; and the value, the peers, the expiries and the deals. The
  tabs are gone. Type is 11 to 15px with the window (`frame.js`, `scale`), where it was 13 to 19, and the
  Price tab shares it.
- `insights_view.figures` replaces `six`: our value today, the range, the audit tier, the analysts'
  target, the multiple and the year, then the day, the market cap, sales, and the counts of drugs.
- `heights()` in `insights.js` shares out each column. A panel's rows follow from the height it is given,
  so a change to a panel's padding or heading needs `HEAD` and `tight` changed with it.
- An asset's card printed its next gate as the record it came in (`{'label': 'FDA decision', 'month':
  ''}`). It now reads "FDA decision", with the month where there is one (`ki_cards._gate`).
- **Readouts and decisions** opens with a strip of the next thirteen months, a block a readout, green for
  a marketed drug, purple for the pipeline and gold for the FDA; a month pressed starts the list there. A
  row is the date and a stage tag, the drug and its disease in plain words (`insights_view.disease`,
  display only), the odds as a split bar, the share's likely move if it works and if it fails, and what our
  value would do. The move is `/readout-ranges` read as it stands (`insights_view.share_moves`), so it is
  the share price and never our value, and a company or an event with no range says so. An FDA date the
  calendar lists twice for one drug is one row (`_one_decision`).
- **Lists drop down** over their own column in full (`insights.js`, `drop` and `ALL`) instead of opening in
  the side panel, which now holds one record at a time and the note.
- **The value bridge** is redrawn (`bridge`): gradients, the running total shaded behind, the price named on
  its line, and words on each bar when it is pointed at. Its figures are `insights_view.bridge`'s, unchanged.
- **News** is stories, not lines (`insights_view.news`): each has its kind, read off the headline by rule,
  its day, who says so, and the shares' move that session. Lines of one kind within three days that share
  two telling words are one story, led by the company's own release. Two releases are never merged. An
  appearance at a conference, a notice of a date and a bare filing are kept in the full list alone.
- `ki_news.relevant` keeps a pulse item about another company where it states this one's share move
  ("AbbVie licenses ...; Viking (VKTX) -21%"). Viking's page had left out the story behind its fall.
- **Events are off the price** on both charts (`events.js`, `lane`). They sit in a row under it: ticks on
  Key insights, lettered marks on Price (R readout, A approval, X turned down, D deal, Q results,
  P exclusivity), and a number where days are too close to tell apart. Pointing at one names what happened
  and draws a line to its day. `eventLabels` is gone.
