# Universe board, as built

The overview of the Universe tab, 28 Dec 2026 (`frontend/components/universeboard`). The user asked for the original's structure, density and colours with a map, an index and the readouts added; every section on one screen without scrolling; the morning read small and top left with its type filling the box; the week as cards of one size that grow on hover and stay on a click; and a company opening as a card over the whole screen, never in the side panel.

## Layout

Four columns, 28, 16, 21 and 35 parts of 100, filling the window from 1000px wide. Type runs from 11 to 15px with the window.

| Panel | Holds |
|---|---|
| Morning read | the day's AI summary of the trade press, set as large as the box allows |
| Equal-weighted index | the group set to 100 at the window's start, against the sector fund and the S&P 500 |
| Market map | each company by size, coloured by its move, our 12-month value or the analysts' |
| This week, ranked | stories at one size; hover lifts one, a click keeps it open |
| Sector news, or cash runway | news beyond our coverage for big pharma; months of cash for the other two groups |
| Company board | a row a company: its year, its week, its next date and its news |
| Readouts ahead | what each does to our value, as a share of the price, if it works and if it fails |
| FDA approvals | the year's, by day |
| Cheap to expensive | the group in the order of our 12-month value against the price |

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
