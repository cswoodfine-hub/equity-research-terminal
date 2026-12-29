# claude/project-thread-966gy7: no page moves

Label: `facts`. Display only. No file under `backend/` changes but a test, no seed, register or
migration, so all 76 values are the same before and after.

Charles, 29 December 2026: every tab fixed to the window, "no x and y scroll options".

## What changed

- **The page is the window.** At 900px and wider nothing on the outer page scrolls, down or
  across (`frontend/assets/fixedpage.css`, injected last by `theme.css()`). The top bar and the
  tabs stay still; the open tab gets the height left. A long list still moves inside its own
  panel. Under 900px (a phone, a tablet held upright) the page runs down as before and never
  across.
- **A tab that is still too tall moves inside its own panel**, so nothing is out of reach.
  On the day this is the old Forecast, Trading, Comps and Portfolio tabs only. Their new
  versions are built in their own pull requests to fit the window.
- **The top bar was one pixel too wide**, which let every page slide sideways. It now ends at
  the window's edge, a phone included.
- **Themes and Runway are drawn to one screen** (`frontend/cohort_page.py`,
  `components/companypage/cohort.js`). Every figure of the old pages is kept. A theme opens
  its programmes, its companies and its written brief beside the list; a programme's trials
  and source sit on its row.
- **Investment Portfolio**: the holdings table fits its twenty rows to the window. The Gate
  cockpit and the M&A lab show their two halves side by side in panels of their own. All pairs
  the read returns are listed, where some were behind a fold.
- **Gold is our fair value** as recorded each day on the Price tab, and our value in the
  Universe company card. The bridge's price line, which was gold, is now grey.
- **The Novatalis 12-month target is green above the price and red below it** on the Price tab,
  the Key insights chart and the Universe company card (`core.js` `aimInk`). The analysts'
  target stays grey.

## Building on it

- A page outside the company tabs puts its content in `st.container(key="fx_page")` and gets
  the locked height. A side-by-side pane is a container keyed `fx_pane_<name>`; its offset from
  the top is the `--fx-pane` variable.
- `--fx-top` (in `topbar.css`) is where the content of a tab starts.
- The Universe tab's view switch is untouched: another branch removes it.

## Checked

Measured in a browser on Streamlit 1.50: page scroll 0 down and 0 across on all 14 tabs and the
six Investment Portfolio pages, at 1280x720, 1366x680, 1440x790, 1180x820 and with the settings
panel open. `backend/tests/test_fixed_page.py` holds the rules.
