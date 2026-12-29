# claude/project-thread-8033o6: the Catalysts tab on one screen

For `CLAUDE.md`, with the notes on the frontend and on catalysts. Label: facts. No value moves: the only
changes under `backend/` are a new read (`catalysts_tab.py`), its route and one line that keeps it out of the
response cache. No valuation module imports it, nothing under `data/` changes, and so all 76 companies are
valued by the same code on the same inputs before and after.

- **The Catalysts tab is one frame on one screen** (`components/catalysts`, `docs/design/catalysts-tab.md`), from
  the mock-up approved on 2026-12-29: what is at stake, a two-year line by quarter, the likely share move, every
  readout and decision with the biggest first, the one selected, and the results. It replaces the page of
  2026-10 (`catalysts_page.py`), which stays: `ER_CATALYSTS_PAGE=0` draws it, and so does a view or a model that
  cannot be read. The older pages' tests run against that setting.
- **`GET /companies/{t}/catalysts/tab`** has what the frame draws beside `/catalysts/view`: the registry's row for
  each study, the drug's earlier trials, readouts at other covered companies that share a disease heading,
  results with the share's move by `readout_range_log`'s own measure, held reports and the evidence. It reads the
  book, writes nothing, and is never cached.
- **"Everything on this readout" reads the evidence.** `evidence/readouts.json` holds a reading of 28 of the largest
  valued readouts, each point with its source and link. It is Claude's reading, for a person to accept or change.
  It moves no odds and no value: the file sits outside `data/` and `backend/`, so a new reading moves no stamp and
  no fingerprint, and the page says it has not moved the odds. The verdict word is the book's odds, with 15 points
  a step for the evidence, used to choose the word and nothing else (`verdict` in `core.js`). The other
  readouts show the earlier trials on file and no reading.
- **An options figure belongs to a title and a date.** Every study of one drug at one phase carries the same title
  in `implied_moves`, so a figure matched on the title alone stood on several rows.
- **Partnered drugs have their studies.** A company's calendar lists events on assets it has a share of
  (Casgevy at CRISPR, Carvykti at Legend); the read follows `partner_ticker` as the calendar does.
- **Recording an outcome takes two presses inside the frame** and goes through the same two routes. The page checks
  again that it had offered it before it writes. The button files no result day (as before), so such an outcome is
  listed on the day it was recorded, with no share move.
- Works on Streamlit 1.50 with Python 3.9 (the Mac) and 1.68 with 3.11 (the scheduled run).
- Errors in the book found while building, none fixed here: eight priced readouts where a win lowers our value
  (AbbVie's AGN-151607, Alnylam's mivelsiran, Beam's BEAM-301, BioNTech's BNT166a, CRISPR's CTX340, Novartis's
  KAE609 and EYU688, Regeneron's ALN-ANG3), and Povetacicept's FDA date held twice.
