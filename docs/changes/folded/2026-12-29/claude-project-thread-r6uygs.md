# claude/project-thread-r6uygs: the Comps tab, four pages of one screen each

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/` but
tests changes, nothing under `data/` changes and nothing is written, so all 76 companies are valued by the same
code on the same inputs before and after: outside the tests, `backend/` and `data/` are byte for byte those of main at e5c85aa.

**Goes live after the clinical scorecard's rankings are put right.** Charles, 2026-12-29: "fix them as a separate
job before this goes live. then build it". The new Indications page puts the best drug in each disease at the top of
the page, so a wrong ranking is easier to see than it was.

- **`frontend/components/compsboard/`: one frame, the whole tab** (`docs/design/comps-tab.md`). Companies,
  Indications, Disease areas and Pipelines each have a large map, a ranked board and a panel that says why the
  company or drug pressed stands where it does.
- **It reads pull request 146's `proven` and `why_not`.** A drug is named the biggest win only where the API serves it as
  proven, in the served order; where none is, the page says there is no clear winner. A drug the scorecard leaves
  out is off the map and the board, and says why in the list of all drugs. Without 146 no drug is proven and every
  disease reads "no clear winner". Read with 146 merged in: all 250 diseases, 124 with a winner, none broken.
- **`core.js` has one home.** The board imports it from `components/compsval` at the address Streamlit serves that
  component at (`../components.compsval.compsval/core.js`), so `compsboard/__init__.py` imports `compsval` to
  register it. Renaming that component breaks the board; a test holds the name.
- **No new endpoint.** `comps_tab_view.part` cuts `/comps/valuation`, `/indications`, `/areas`, `/pipeline` and
  `/productivity/scorecard` to what is drawn. A page's figures are asked for when it is opened. The part names
  come from the browser, so a name the board does not use raises before anything is read.
- **The page it replaced stands behind it**: `ER_COMPS_PAGE=0`, or where the companies or their scorecard cannot be
  read. It is `_comps_before` in `streamlit_app.py`, moved and otherwise unchanged. The tests that drive it set that.
- **25 companies are on no engine** (`engine` is null). The older Pipelines view set them against the whole
  universe; the board sets them against the companies the scorecard ranks them with.
- **`companies[].areas` holds five areas**, the largest (`comps_valuation.py`). A share worked out over them is not a
  share of the company's work.
- **Not carried over**: the table's own columns, currency switch, saved layouts and undo, and a P/E column on the
  board (P/E is in the panels and the full table). The older page has them.
- **Checked** on the published book of 2026-12-29, all 76 companies, every page and every choice on it:
  1440x790 and 1280x720, and part of the list at 1920x1000, 1280x600, 1180x740, 1024x690, 820x1100 and 768x960. No page
  scrolls in either direction, no figure is cut off and no script fails. On Streamlit 1.50 with Python 3.9 and on 1.68.
- **The tab is fixed to the window** at every size (Charles, 2026-12-29). `frame.js` takes the height left under the tabs
  whatever it is; type shrinks to 8.5px before anything is lost. It does not stack and scroll on a narrow window, as
  the Financials frame does.
- **Failing before this branch and still failing**:
  `test_scorecard_consistency.py::test_live_the_readouts_name_catalyst_assets_soonest_first[VRTX]` ("mid-2027" is not
  a year), the same on main at e5c85aa.
- **Errors in the data found on the way, not fixed here** are in the terminal's fix list: disease areas for Wegovy,
  Nplate, Olumiant, Lenvima, Evenity, Tepezza and Botox; a Lilly Endowment grant held as a Lilly deal.
