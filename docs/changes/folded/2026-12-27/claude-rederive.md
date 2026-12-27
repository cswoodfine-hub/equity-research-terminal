# Rows a parser derived are derived again when the parser is newer (audit FR-6)

For `CLAUDE.md`, a new subsection after "The call log follows the committed record":

### A merged parser fix reaches the rows at once

- A fetched payload used to be parsed and thrown away, so the rows it gave stood until the
  next fetch whatever happened to the parser. PR #62 took acquired in-process R&D out of
  the R&D run-rate on 2026-12-26; Merck was worth $135 a share on the new code and the book
  said $93 until EDGAR was asked again.
- Now the EDGAR company facts fetcher keeps the bytes it parsed, in the same write as its
  rows (`source_payloads`, migration `202612271040_source_payloads.sql`; 73 filers are
  142 MB as fetched and about 10 MB stored, replaced in place by each fetch).
- Each parser that can be run again is a row of `rederive.READERS`: its version (a date,
  raised by hand in the same change as any edit that can change the rows parsed from the
  same payload), its source files, the rows it owns and how it derives them. Today one:
  `companyfacts` (`companyfacts.py`, `statements.py`, version 2026-12-26). **Raise its
  version when you change either file in a way that can change a parsed row.**
- `python backend/rederive.py` derives again every reader whose version is above the one
  its payloads were derived at, on a copy of the book, and prints what would move;
  `--apply` writes it, `--status` says how each reader stands. It runs the fetcher's own
  `normalise` and `upsert` over the stored bytes, so the rows are those a fresh fetch of
  the same payload writes. Each row that moves is recorded in `rederivations`.
- A version is ordered on purpose: a checkout behind the code that derived the book (this
  Mac's, some days) never derives again by itself, because that would put back the older
  reading. A code change with no change of version is derived again only inside a refresh,
  which is about to derive those rows with that code anyway.
- The whole-universe refresh runs it before it fetches (`rederived` in the run's detail),
  so the record shows what a change of program moved apart from what the day's data moved.
- After a live update that changes a registered parser, run
  `backend/.venv/bin/python backend/rederive.py --apply` on the live book before the
  rewarm (S0's live-update job). The payloads reach the Mac's book with the first published
  book a run with this code has fetched.
- Not yet registered: the product revenue readers (`revenue_earnings`, `revenue_mdna`)
  read documents the book already keeps (`filing_sections`) and join once PR #63's re-read
  rule is merged; the model readers are not functions of their documents and re-reading
  costs calls.

Measured on the 2026-12-26 book with the 73 filers' company facts as fetched on 26 Dec:
the parser before #62 then a re-derivation gives 463 new `ResearchLessExpensedIprd` rows
and no changed row, and the financials table equals a fresh read of the same payloads,
110,345 rows. Valued: MRK 93.04 to 135.36 (+45.5%, +$104.9bn), BMRN 72.10 to 71.20, EXEL
36.55 to 36.58, the other 73 identical; the same 76 figures as a fresh read. With no
payloads stored, as on every book until a run with this code has fetched, 76 of 76 are
identical to main.
