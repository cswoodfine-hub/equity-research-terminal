# claude/project-thread-52w2wz: the top bar on one line

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/`
but its tests changes and nothing under `data/`, so all 76 companies are valued by the same code on the
same inputs before and after.

- **One row of 46px where there were two of 107 to 113px.** The company, the tabs, the engine and the last
  refresh share a line, in the type of Key insights and the Universe board. Pages that size themselves to
  the window take the room back through `--bar-saved` (`frontend/assets/topbar.css`), which is 0 while the
  tabs are on a row of their own.
- **`frontend/topbar.py` builds the labels, `topbar.css` places them.** Pure builders; the page owns the
  state. The tab strip is still `st.tabs` where the page draws it, and the stylesheet lifts it into the
  bar. It sits on a second row of 34px where it would not fit: under 1370px wide with 12 tabs, under
  1400px with 14 (biotech, cell and gene), with the sidebar open, and under the time machine's banner.
- **Each control is a drawn label with the Streamlit widget laid over it unseen.** The widget still does
  the work, so the keyboard and type-to-find reach it. A test drives the widget, never the label.
- **The company list holds all 76 and is the search.** It opens on the company in hand; typing a ticker or
  a name finds any company, and the tab stays where it is. The separate search box is gone, and
  `company_home.find` with it. The list's order never changes with the engine: Streamlit 1.50 treats a
  select box with new options as a new widget and puts it back on its first line.
- **The engine stays, as a list:** the three engines with their companies counted, the Strategy lab and
  the engine dial. An engine opens on the company last read there in the session.
- **Last refresh and Refresh all are one control.** The bar shows the time and, where the run was not
  clean, the word for it. It opens on what that means, each failed source's own words after a refresh
  started from the page, and the button. The banner a partial run laid over the page is gone.
- **A page at work is a green line running along the bar's foot,** in place of Streamlit's own mark, which
  sat over the bar.
- Works on Streamlit 1.50 (the Mac) and 1.68 (the scheduled run). The two draw tabs and select boxes with
  different elements, so a rule for either names both.
