# claude/project-thread-g1l1nk: the Portfolio tab on one screen

For `CLAUDE.md`, with the notes on the frontend. Label: facts. No value moves: nothing under `backend/` but
tests changes, nothing under `data/` changes and nothing is written, so all 76 companies are valued by the
same code on the same inputs before and after.

- **`frontend/components/portfolio/`: one frame, the whole tab** (`docs/design/portfolio-tab.md`). Marketed:
  sales build, products, loss of exclusivity, Medicare demand and access. Pipeline: map, filling the gap, road
  to market, compounds. Any drug opens as one card over the page.
- **The page is fixed to the window at every size.** `frame.js` gives the frame the height left in the window,
  never more, and a small window shows one panel at a time (`oneOf` in `main.js`). 260 views at ten sizes from
  390x844 to 1366x768, none scrolling. What still moves sideways is the shared top bar's row, one pixel wide of the
  window on every tab, which is not this branch's to change.
- **No new route.** `portfolio_tab_page.py` asks eighteen existing reads at once (Lilly: 1.4 seconds cold,
  0.05 warm) and `portfolio_tab_view.py` builds the page from them.
- **Two draws where a read is slow.** The first names what is still coming; the second is a frame of its own,
  because Streamlit allows a key once a run. What the reader opened meanwhile is handed on in `sessionStorage`.
- **The older tab stands behind it**: `ER_PORTFOLIO_PAGE=0`, or where neither side can be read.
  `test_portfolio_medicare_ui.py`'s in-app test sets it, since the layer it looks for is the older page's.
- **Checked** on the published book of 2026-12-29: 16,152 figures given to the frame against the terminal's own
  answers, two different (below); 2,380 printed figures against the frame's, none different; all 76 companies,
  both sides, every switch and list and up to three cards each, at 1280x720, 1440x800 and 1920x1080, no
  overflow, no error. Eight companies again on main at e5c85aa, after the exchange rate and cost changes: 5,009
  figures, none different.
- **Under the locked page (PR 148).** Merged on a scratch copy with main at efb65bd and that branch, with no
  conflict: on Streamlit 1.50, GSK, the frame ends 18 pixels above the window's foot and nothing scrolls,
  page or panel, at 1280x720, 1366x680, 1440x790, 1920x1080, 1180x820 and 900x700. The tab draws no
  12-month target, so the green and red target colours do not apply.
- **Errors in the data found on the way, not fixed here.**
  - A drug's value a share divides by the shares as filed and the company's by the count with awards. Summed by
    drug, Axsome's marketed side is 192.60 against 204.68, Incyte's 88.29 against 88.60 and Praxis's
    pipeline 201.64 against 195.32. The page heads each side with the company's own figure.
  - The older tab's "rolling off by 2031" counts products already past their date, and its "tagged revenue"
    adds years as old as 2022 to 2025's. The page uses neither.
  - Alnylam carries two lines of contract revenue as products ("C 5 Monotherapy Obligation", "C 5 Co Co
    Obligation").
  - No approval on file for Ionis's Salanersen, Lantheus's TechneLite or Novartis's Gleevec. No area or date
    for Casgevy.
  - No register date, though the forecast uses a year, for Datroway, Gadavist, Casgevy, Legend's Carvykti,
    Khondaya, Octagam, Bosulif, Livsayis and Wilserdly.
  - Ultragenyx's DTX401 is still listed in development after its approval as Genglycos.
  - Merck's Intismeran is modelled selling from 2028, before its earliest approval of June 2030.
  - Six valued compounds have a next event already past, and three of Praxis's have none.
  - Olumiant is filed under Metabolic.
