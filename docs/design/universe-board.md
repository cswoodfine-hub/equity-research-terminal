# Universe board, as built

The overview of the Universe tab, 28 Dec 2026 (`frontend/components/universeboard`). The user asked for the original's structure, density and colours with a map, an index and the readouts added; every section on one screen without scrolling; the morning read small and top left with its type filling the box; the week as cards of one size that grow on hover and stay on a click; and a company opening as a card over the whole screen, never in the side panel.

## Layout

Four columns, 28, 16, 21 and 35 parts of 100, filling the window from 1000px wide. Type runs from 11 to 15px with the window.

| Panel | Holds |
|---|---|
| Morning read | the day's AI summary of the trade press, set as large as the box allows |
| Equal-weighted index | the group set to 100 at the window's start, against the sector fund and the S&P 500 |
| Market map | each company by size, coloured by its move, our 12-month value or the analysts' |
| This week, ranked | a button a day for the last fortnight, with how many stories it holds; under them the week's stories at one size; hover lifts one, a click keeps it open |
| What to watch | the dated events of every covered company, 30 days or 90 (`what-to-watch.md`) |
| Sector news, or cash runway | news beyond our coverage for big pharma, with "All" for the fortnight; months of cash for the other two groups |
| Company board | a row a company: its year, its week, its next date and its news |
| Readouts ahead | what each does to our value, as a share of the price, if it works and if it fails |
| FDA approvals | the year's, by day |
| Cheap to expensive | the group in the order of our 12-month value against the price |

## Lists that open over the panels (31 Dec 2026)

- **A day** opens every story of that day over the week and the readouts: what it is, whose, the headline, who says so and the shares' move that session. It covers every company we follow, not the open group alone.
- **Sector news, All** opens the fortnight's stories on companies outside the group, by the briefing that carried them, whole or one kind.
- **What to watch, "more"** opens every dated event of the window, in date order.
- One is open at a time. Its button, Close, Escape or a click outside shuts it. Where the panels stack it opens in the side panel.
- **A story is told once.** A release, its filing and the pulse's line on it are one row, joined on a name they share; one story told by two companies is one row naming both. The pulse's words head a story it tells, because a release may say no more than "update", and the row links to the company's own release.
- **No move is shown on a story that only names the company.** Otherwise the move is the session's and claims no cause.
- FDA's drug news feed is left out of the day lists: it dates a page by its last edit, and on 29 December it carried approvals of 2022.

## Rules

- The tab opens on the board: no view selector and no row above the panels (29 Dec 2026, the user's decision). One window switch (day to a year) sits in the index panel's heading and drives the index, the map and the line under that heading.
- The side panel is for a story, a readout or the whole morning read. A company opens the card.
- The card has one control, Close. Escape and a click outside it close it too.
- The card is laid out once at 1360px and scaled to the window, so every panel keeps its place.
- A panel that needs the company's own read holds its place until that arrives, and says so if it does not.
- A missing figure is said to be missing. A value below zero is written as such and has no percentage.
- Our value is labelled "Novatalis". The card names the reliability tier beside the call, and a company that is not rated is grey in the strip.
- The board says nothing about how much our values have moved lately.
- A readout's two figures are the change in our value, never a forecast of the share's move.
