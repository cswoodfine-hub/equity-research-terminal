# claude/project-thread-fckzlr: the Universe tab is the overview alone

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/`
but its tests changes and nothing under `data/`, so all 76 companies are valued by the same code on the
same inputs before and after.

- **The view selector is gone** (the owner, 2026-12-29: "just the overview but remove the selector for its
  so theres more space"). Markets, Policy, Coverage, News to value and Book and data are no longer drawn,
  and the code that drew them in `streamlit_app.py` is removed. The tab opens on the board, and on the
  older overview where the board's read fails.
- **The board has no row above its panels.** The window switch (Day, Week, 1M, 3M, 1Y) sits in the index
  panel's heading, and the line on the group, its peers and the open company sits under that heading with
  the day of the closes. The panels take the row's height.
- **At 1280px wide and under** (the sidebar open) the board gives the next event more room, so a drug's name is
  no longer cut to four letters, and "below 0" and "no value" stay on one line in the strip at the foot.
- **Every read behind the five views still runs.** `/completeness`, `/book/data`, `/book/unreviewed`,
  `/book/registers`, the policy and rates routes and their checks are untouched, and so are
  `news_value_view.py` and `book_data_view.py` with their tests, so a view can be put back from history.
- **What no page shows now.** News to value held the only buttons that accept or reverse an automatic
  change to the book. `POST` to the review routes still works; nothing on screen calls it. The top bar's
  "Last refresh" no longer points to Book and data for a partial run: it points to the run's log, and a
  refresh started from the page still lists each failed source. Where the sections above say something is
  a tile on Book and data, the check runs and is served by the API, and no page draws it.
