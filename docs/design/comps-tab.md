# Comps tab

As built 2026-12-29, from the third round of the mock-up Charles approved that day. The question it answers:
who is best, and why. Best company among its peers, best drug in a disease, best company in a
disease area, biggest pipeline.

## The pages

Four pages, each fixed to the window: nothing on the tab scrolls, up, down or sideways (Charles, 2026-12-29:
"unscrollable as in the whole screen is fixxed"). A short window has smaller type; an upright tablet, under 900px
wide, puts the board under the map. Only a long list opened over the page (all the drugs in a disease, how a score is
worked out) moves inside its own box. All four share one shape: a large map on the left, the ranked board on the right, and under the map a panel that
says why whatever is pressed stands where it does. One frame, `frontend/components/compsboard/`, fills the
window under the tabs. Big pharma has all four; the other companies have Companies and Pipelines.

| Page | Map | Ranked board | Beside it |
| --- | --- | --- | --- |
| Companies | Strength against price; growth and P/E; Novatalis and analysts | The company scorecard: six pillars, 0 to 100, then the share against Novatalis and the analysts | A share at its peers' multiples, the company against its peers measure by measure, every company in bars, the scorecard's own words |
| Indications | How well a drug works against how safe it is | The clinical scorecard for one disease, best first | The best drug in eleven leading diseases across the top; the effect on one shared measure, side effects, companies, the company's own drugs |
| Disease areas | Value today against pipeline, or every company in every area | The companies in one area, best first | The best company in each area across the top |
| Pipelines | Worth and cost; R&D and sales; drugs by disease area | Drugs by phase, worth, R&D, worth for each $1 of R&D, events ahead | Where the pressed company's drugs are |

A press on a company or a drug changes what the page explains. It does not leave the page; the button that
opens another company does, and moves every tab with it.

## Rules it keeps

- **Every score, rank and value is the terminal's own.** The company scores come from `/comps/valuation`, the
  clinical scores from `/indications/{id}/overview`, the areas from `/areas/{slug}`. Multiples, medians and the
  share at its peers' multiples are worked out by the older frame's `compsval/core.js`, imported and not
  copied, so there is one home for that arithmetic.
- **Peers and period are the reader's, and shared.** They are kept in the browser storage the Forecast tab's
  Peer multiples card reads, so a peer taken out here is out there.
- **A dash is a missing figure.** A company with no score on a pillar sorts last.
- **A best drug has won.** The biggest effect named is the first the API serves as `proven`: it beat its control
  with 50 people or more on the dose, 100 or more first. Where none did, the page says there is no clear winner. A
  result on under 100 people is drawn pale. Separate trials are never called head to head.
- **Pipelines sets a company beside its engine.** For the 25 companies on no engine it is the group the company
  scorecard ranks them with. Phase 1/2 is counted with Phase 2 and Phase 2/3 with Phase 3.
- **Five areas a company.** `/comps/valuation` holds each company's five largest areas and no more, so the page
  never gives a share of all its work.
- **A read that fails costs its own panel** and offers to try again. A disease nobody has opened since the API
  started takes a few seconds, and the page says it is reading.
- **The time machine does not reach this tab**, as before, and the tab says so when a past date is set.

## Code

`frontend/comps_tab_page.py` reads what the frame asks for, each part held until the book changes.
`frontend/comps_tab_view.py` cuts each read to what is drawn and works nothing out. In the frame, `state.js` holds the
figures and the choices, `charts.js` the maps, `panels.js` and `pages.js` the pages, `main.js` the clicks and the
asking. Tests: `frontend/tests/compsboard`, `backend/tests/test_comps_tab_page.py`.
The page it replaced is `_comps_before` in `streamlit_app.py`: `ER_COMPS_PAGE=0` draws it, and it is drawn
where the companies cannot be read.
