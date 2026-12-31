# claude/project-thread-odby22

For `CLAUDE.md`, as a section of its own with the tabs. Label: facts. No value moves: all 76
companies were valued on the base commit and on this branch, on copies of one book, and every
payload was identical.

- **The Footprint tab** (`docs/design/footprint.md`) draws where a company's medicines are made.
  - It is display only. Its registers are in the top-level `footprint/` folder, not `data/`: a file
    under `data/` moves the cache's stamp and every valuation with it. Keep them there.
  - `footprint/README.md` is the contract for a row. Run `python backend/footprint_check.py` after an
    edit. A "sole plant" needs the source's own words.
  - Five companies are researched: AZN, BMRN, KRYS, LEGN and VKTX. To add one, add its rows and a line
    in `footprint/coverage.csv`; no code changes.
  - Neither route is in the response cache, and the page never asks for a valuation of its own accord.
- **A company on no engine opens and stays open** (`frontend/company_home.py`).
  - 25 companies are on none, BioMarin and Legend among them. A link to one fell back to big pharma's
    first company on the next click, and the search box never found them.
  - The engine now follows the company in hand. Search reads the whole universe, exact tickers first.
  - The reader stays on the tab they are on when the next company has different tabs.
  - Streamlit 1.50 takes a selector whose list has changed for a new one, which opens on its first
    entry. So a pick that changes the engine is written back before the selector is drawn.
- **Links that open a tab** used to look for Streamlit 1.50's tab markup, which 1.68 no longer has.
  `_uv_tab_click` now works on both. Three frames still look for the old markup, so on 1.68 (the
  hosted app and CI, not the Mac) their links do nothing: `components/covnav/index.html`,
  `components/approvnav/index.html` and `components/compsval/shell.js`.
