# claude/project-thread-abag4y: an answer's figures are rounded

For `CLAUDE.md`, with the notes on the desk tools. Label: facts. No value moves: no file under `data/`
and no valuation module changes, so all 76 companies are valued by the same code on the same inputs
before and after.

- **A per-share value or a price in an answer takes two decimals.** The first live answer on the Ask tab
  opened "$7.61019188466279 a share", because the prompt told the model never to round one.
  `desk_chat.STYLE` now asks for two decimals, and `desk_chat.house_style` rounds a figure copied out with
  its tail, in every Ask box: money with three places or more and no unit after it, anything else with five
  or more. Two decimals at one and above, three significant figures below. The figure is still traced to
  its read. A rate quoted to four places is left alone.
- **Labels on the Ask tab in a narrow frame** (the sidebar open): the count beside "Where this came from",
  the first year under the exclusivity picture and the headlines on the news card are no longer cut short.
- The sideways scroll bar on the Ask tab was the top bar's, one pixel too wide on every tab. The fixed page
  (pull request 148) takes it out; measured on this tab with the sidebar open, nothing scrolls either way.
